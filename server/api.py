import errno
import hmac
import ipaddress
import logging
import multiprocessing
import os
import json
import asyncio
import signal
import socket
import sys
import threading
from pathlib import Path
from contextlib import asynccontextmanager
from datetime import date
from typing import List, Literal
from urllib.parse import urlsplit

import uvicorn
from pydantic import BaseModel, Field, field_validator
from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse

import applog
import config
from jobs import LAST_RUN_FILE, JobBusy, JobManager, JobSnapshot
from modules.briefing import get_daily_brief
from modules.etl import JSON_FILE
from modules.pipeline import run_pipeline
from modules.run_config import (
    AGE_YEARS_MAX, AGE_YEARS_MIN, HEIGHT_CM_MAX, HEIGHT_CM_MIN, WEIGHT_KG_MAX, WEIGHT_KG_MIN,
    EtlConfig, Profile, age_on)

# Change working directory so relative paths in config.py work correctly
os.chdir(os.path.dirname(os.path.abspath(__file__)))

TOKEN_ENV = "FITSTATS_API_TOKEN"
ORIGINS_ENV = "FITSTATS_ALLOWED_ORIGINS"
WS_PROTOCOL = "fitstats"
WS_TOKEN_PREFIX = "token."
OPEN_PATHS = {"/api/health"}

# Origins of the application itself: desktop webview and Vite dev server.
APP_ORIGINS = [
    "tauri://localhost",
    "http://tauri.localhost",
    "http://localhost:5173",
    "http://127.0.0.1:5173",
]

applog.configure_logging()
logger = applog.get_logger("api")


def build_allowed_origins(extra: str = "") -> List[str]:
    """App origins plus the comma-separated extra web origins (never '*')."""
    origins = list(APP_ORIGINS)
    for origin in (extra or "").split(","):
        origin = origin.strip()
        if origin and origin != "*" and origin not in origins:
            origins.append(origin)
    return origins


# Computed once; shared by the CORS middleware and the WebSocket origin check.
ALLOWED_ORIGINS = build_allowed_origins(os.environ.get(ORIGINS_ENV, ""))


DEFAULT_PORTS = {"http": 80, "https": 443, "ws": 80, "wss": 443}


def _normalized_host(hostname: str):
    """Lower-cased host name; IP literals in their canonical form (so IPv6 spellings compare equal)."""
    try:
        return ipaddress.ip_address(hostname)
    except ValueError:
        return hostname.lower()


def origin_matches_host(origin: str, host: str) -> bool:
    """True when the host and port of `origin` are those the request was sent to.

    `host` is the request's Host header. The scheme is ignored, because behind a
    TLS-terminating proxy the server does not see it; only the port that the
    origin's scheme implies is used when either side omits it. An unparsable or
    "null" origin, a Host that is missing or not a plain host[:port], never match.
    """
    if not origin or not host or any(c in host for c in "/@?# "):
        return False
    try:
        parts = urlsplit(origin)
        scheme = parts.scheme.lower()
        if scheme not in DEFAULT_PORTS or not parts.hostname or parts.path or parts.query \
                or parts.fragment or parts.username is not None:
            return False
        origin_port = DEFAULT_PORTS[scheme] if parts.port is None else parts.port
        target = urlsplit("//" + host)
        if not target.hostname:
            return False
        # A Host without a port is the default one: for the origin's own scheme.
        host_port = DEFAULT_PORTS[scheme] if target.port is None else target.port
    except ValueError:  # malformed port or bracketed host
        return False
    return (_normalized_host(parts.hostname) == _normalized_host(target.hostname)
            and origin_port == host_port)


def expected_token() -> str:
    return os.environ.get(TOKEN_ENV, "")


def token_matches(candidate: str, expected: str) -> bool:
    return hmac.compare_digest(candidate.encode(), expected.encode())


def _header(scope, name: bytes) -> str:
    for key, value in scope.get("headers", []):
        if key == name:
            return value.decode("latin-1")
    return ""


def request_token(scope) -> str:
    """Token offered by the caller: Authorization header, or WebSocket subprotocol."""
    if scope["type"] == "websocket":
        for proto in _header(scope, b"sec-websocket-protocol").split(","):
            proto = proto.strip()
            if proto.startswith(WS_TOKEN_PREFIX):
                return proto[len(WS_TOKEN_PREFIX):]
        return ""
    scheme, _, value = _header(scope, b"authorization").partition(" ")
    return value.strip() if scheme.lower() == "bearer" else ""


class TokenMiddleware:
    """Checks the WebSocket origin and, when FITSTATS_API_TOKEN is set, the token."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "websocket":
            # Browsers do not apply CORS to WebSockets, so check the origin here.
            # A missing Origin (non-browser client) is left to the token check.
            # Accepted: the listed origins, and a page served from the very
            # host and port the request was sent to (the web UI behind its proxy).
            origin = _header(scope, b"origin")
            if (origin and origin not in ALLOWED_ORIGINS
                    and not origin_matches_host(origin, _header(scope, b"host"))):
                return await self._reject_websocket(receive, send)
        expected = expected_token()
        # Preflight requests carry no credentials by design; CORS answers them.
        is_preflight = scope["type"] == "http" and scope["method"] == "OPTIONS"
        if (scope["type"] not in ("http", "websocket") or not expected
                or is_preflight or scope["path"] in OPEN_PATHS):
            return await self.app(scope, receive, send)
        if token_matches(request_token(scope), expected):
            return await self.app(scope, receive, send)
        if scope["type"] == "websocket":
            return await self._reject_websocket(receive, send)
        response = JSONResponse({"detail": "Unauthorized"}, status_code=401)
        await response(scope, receive, send)

    @staticmethod
    async def _reject_websocket(receive, send):
        await receive()  # websocket.connect
        await send({"type": "websocket.close", "code": 1008})


class UnhandledErrorMiddleware:
    """Answers an exception that no endpoint handled with a normal 500 JSON response.

    Without it the exception reaches the server's outermost handler, which sends a bare
    plain-text 500 from outside CORSMiddleware: no Access-Control-Allow-Origin header, so
    the desktop webview (another origin than the API) reports a network failure, "server
    not reachable", instead of an HTTP error. The error is logged with its traceback; the
    answer never carries the exception message (it can hold file paths).
    Only for http requests. If the response has already started it is too late to
    answer: the exception goes on. WebSocket and lifespan scopes pass through untouched.
    """

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        started = False

        async def tracking_send(message):
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
            await send(message)

        try:
            await self.app(scope, receive, tracking_send)
        except Exception:
            if started:
                raise
            logger.exception("Unhandled error in %s %s", scope["method"], scope["path"])
            response = JSONResponse({"detail": "Internal server error"}, status_code=500)
            await response(scope, receive, send)


@asynccontextmanager
async def lifespan(_app):
    if expected_token():
        logger.info("API access token required (per-launch token is set).")
    else:
        logger.info("No API access token configured: requests are not token-protected.")
    job_manager.load()
    yield


app = FastAPI(title="FitStats Config API", lifespan=lifespan)

# Order matters, and the last one added is the outermost: token check (innermost), then the
# error answer, then CORS. CORS wraps both, so the 401 and the 500 answers carry the
# Access-Control-* headers for the app's own origins. The error answer wraps the token
# check, so a failure in the check itself also gets a normal answer; it must stay inside
# CORS: outside it, the 500 would again have no CORS headers.
app.add_middleware(TokenMiddleware)
app.add_middleware(UnhandledErrorMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=False,
    allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)


class ConfigPayload(BaseModel):
    dob: date
    gender: Literal["male", "female"]
    height: int = Field(..., ge=HEIGHT_CM_MIN, le=HEIGHT_CM_MAX)
    weight: float = Field(..., ge=WEIGHT_KG_MIN, le=WEIGHT_KG_MAX)
    data_path: str

    @field_validator("dob")
    @classmethod
    def dob_in_range(cls, value: date) -> date:
        age = age_on(value, date.today())
        if age < AGE_YEARS_MIN or age > AGE_YEARS_MAX:
            raise ValueError(
                f"date of birth must give an age between {AGE_YEARS_MIN} and {AGE_YEARS_MAX} years")
        return value


EXPORT_FOLDER = "Global Export Data"


@app.get("/api/check-path")
async def check_path(path: str):
    """Checks that the path is an export root: it must contain the 'Global Export Data' folder with JSON files."""
    # Resolve relative paths from the current working directory ('server' folder)
    target_path = path
    if not os.path.isabs(path):
        target_path = os.path.abspath(path)

    if not os.path.exists(target_path):
        return {"valid": False, "reason": f"Path '{target_path}' does not exist"}

    if not os.path.isdir(target_path):
        return {"valid": False, "reason": f"Path '{target_path}' is not a folder"}

    export_dir = os.path.join(target_path, EXPORT_FOLDER)
    if not os.path.isdir(export_dir):
        if os.path.basename(os.path.normpath(target_path)) == EXPORT_FOLDER:
            reason = (f"This is the '{EXPORT_FOLDER}' folder itself. "
                      "Select its parent folder instead.")
        else:
            reason = f"Folder '{EXPORT_FOLDER}' not found in '{target_path}'"
        return {"valid": False, "reason": reason}

    if not any(name.endswith(".json") for name in os.listdir(export_dir)):
        return {"valid": False, "reason": f"Folder '{EXPORT_FOLDER}' contains no JSON data files"}

    return {"valid": True, "path": target_path}


class ConnectionManager:
    """The open status WebSockets, and the way to reach them from the run thread."""

    def __init__(self):
        self.active_connections: List[WebSocket] = []
        self.loop: asyncio.AbstractEventLoop | None = None
        self._tasks: set = set()

    async def connect(self, websocket: WebSocket, subprotocol: str = None):
        """Accepts the connection and sends it the current snapshot.

        The connection is registered before the snapshot is read: a change that
        happens in between reaches it as a broadcast, and a snapshot that
        arrives out of order is dropped by the client through its `seq`.
        """
        await websocket.accept(subprotocol=subprotocol)
        self.loop = asyncio.get_running_loop()
        self.active_connections.append(websocket)
        await websocket.send_json(job_manager.snapshot().to_dict())

    def disconnect(self, websocket: WebSocket):
        if websocket in self.active_connections:
            self.active_connections.remove(websocket)

    async def broadcast(self, message: dict):
        for connection in list(self.active_connections):
            try:
                await connection.send_json(message)
            except Exception:
                self.disconnect(connection)

    def notify(self, snapshot: JobSnapshot) -> None:
        """Sends a snapshot to every client. Safe to call from any thread."""
        loop = self.loop
        if loop is None or not self.active_connections:
            return

        def send():
            task = loop.create_task(self.broadcast(snapshot.to_dict()))
            self._tasks.add(task)
            task.add_done_callback(self._tasks.discard)

        try:
            loop.call_soon_threadsafe(send)
        except RuntimeError:
            pass  # the loop is closed: nobody is left to tell


manager = ConnectionManager()


def _run_pipeline(cfg, progress, warnings):
    # Looked up at call time, so a test can replace api.run_pipeline.
    return run_pipeline(cfg, progress, warnings)


def _last_run_path() -> Path:
    return Path(config.CLIENT_PUBLIC_DIR) / LAST_RUN_FILE


job_manager = JobManager(_run_pipeline, _last_run_path, on_change=manager.notify)


def _save_session_config(payload: ConfigPayload) -> None:
    """Saves the form values to session_config.json so the next launch can prefill the form."""
    session_config = {
        "dob": payload.dob.isoformat(),
        "gender": payload.gender,
        "height": payload.height,
        "weight": payload.weight,
        "data_path": payload.data_path
    }
    config_path = os.path.join(config.CLIENT_PUBLIC_DIR, "session_config.json")
    with open(config_path, "w") as f:
        json.dump(session_config, f)


@app.post("/api/start", status_code=202)
async def start_etl(payload: ConfigPayload):
    """Starts an ETL run in the background and answers with the status of the job.

    Answers 409, saving nothing and starting nothing, while another run is in
    progress; the body then carries the status of that run.
    """
    cfg = EtlConfig(
        data_dir=Path(payload.data_path),
        output_dir=Path(config.CLIENT_PUBLIC_DIR),
        profile=Profile(dob=payload.dob, gender=payload.gender,
                        height_cm=payload.height, weight_kg=payload.weight),
    )
    try:
        snapshot = job_manager.start(cfg, prepare=lambda: _save_session_config(payload))
    except JobBusy as busy:
        return JSONResponse(
            {"detail": "An ETL run is already in progress", "job": busy.snapshot.to_dict()},
            status_code=409)
    return snapshot.to_dict()


@app.get("/api/status")
async def get_status():
    """Status of the ETL job: idle, running, finished or error, with progress and warnings."""
    return job_manager.snapshot().to_dict()


@app.websocket("/ws/status")
async def websocket_status(websocket: WebSocket):
    """Sends the job snapshot on connection and again on every change."""
    offered = websocket.scope.get("subprotocols", [])
    try:
        await manager.connect(websocket, WS_PROTOCOL if WS_PROTOCOL in offered else None)
        while True:
            # Wait passively (keep-alive)
            await websocket.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        manager.disconnect(websocket)


@app.get("/api/data")
async def get_data():
    """The daily records of the last run, exactly as the pipeline wrote them.

    Answers an empty list, not 404, while there is no data: a 404 from a
    misrouted proxy then stays distinguishable from "nothing calculated yet".
    The pipeline replaces the file atomically, so a reader always gets a whole file.
    """
    no_store = {"Cache-Control": "no-store"}
    path = Path(config.CLIENT_PUBLIC_DIR) / JSON_FILE
    if not path.is_file():
        return JSONResponse([], headers=no_store)
    return FileResponse(path, media_type="application/json", headers=no_store)


@app.get("/api/config")
async def get_config():
    """Retrieves the current user session configuration if it exists."""
    config_path = os.path.join(config.CLIENT_PUBLIC_DIR, "session_config.json")
    if os.path.exists(config_path):
        with open(config_path, "r") as f:
            return json.load(f)
    return {}


@app.delete("/api/clear")
async def clear_data():
    """Erases session config, computed dashboard data and the last run status (a factory reset).

    Answers 409 and erases nothing while a run is in progress: it would write
    its files again when it ends.
    """
    client_dir = config.CLIENT_PUBLIC_DIR

    files_to_remove = [
        os.path.join(client_dir, "session_config.json"),
        os.path.join(client_dir, "dashboard_data.json"),
        os.path.join(client_dir, "fitbit_analysis.csv"),
    ]
    cleared = []

    def erase():
        for filepath in files_to_remove:
            try:
                if os.path.exists(filepath):
                    os.remove(filepath)
                    cleared.append(filepath)
            except Exception as e:
                logger.warning("Could not remove %s (%s)", os.path.basename(filepath), type(e).__name__)

    try:
        job_manager.reset(erase)
    except JobBusy as busy:
        return JSONResponse(
            {"detail": "A calculation is running. Wait for it to finish before deleting data.",
             "job": busy.snapshot.to_dict()},
            status_code=409)
    return {"status": "ok", "cleared": cleared}


@app.post("/api/brief")
async def run_brief(payload: dict = None):
    """Generates a structured daily health briefing."""
    date = payload.get("date") if payload else None
    try:
        brief = get_daily_brief(date)
    except Exception as e:
        # The log is where the details go; the answer must not carry the message (it can hold paths).
        logger.exception("Daily brief failed")
        raise HTTPException(status_code=500, detail="Could not generate the brief") from e
    if "error" in brief:
        raise HTTPException(status_code=404, detail=brief["error"])
    return brief


@app.get("/api/health")
async def health():
    """Simple health check endpoint to verify API uptime."""
    return {"status": "ok"}

# --- Process entry point ------------------------------------------------------
#
# The desktop shell (client/src-tauri/src/sidecar.rs) starts this file as a
# frozen executable and talks to it through the environment, stdout and the
# exit code. Change either side only together with the other:
#
#   FITSTATS_PORT  port to listen on on 127.0.0.1; 0 asks the system for a free
#                  one. The default is 8000, which is what everything outside
#                  the desktop shell (running the file by hand) expects.
#   FITSTATS_READY one line on stdout, `FITSTATS_READY {"port":N,"pid":P}`,
#                  printed once the socket accepts connections. It is the only
#                  way the shell learns the port.
#   exit code 3    the port is already in use.
#   FITSTATS_EXIT_ON_STDIN_EOF=1  stop when stdin closes, or when a line `shutdown`
#                  arrives on it. The shell holds the other end of the pipe, so the
#                  server never outlives a shell that crashed or was killed. Only the
#                  shell sets it: a server run by hand or in Docker ignores stdin.
#   CLIENT_PUBLIC_DIR the folder for the app's files (session, results, last run);
#                  the shell passes its own data folder (see config.py).

PORT_ENV = "FITSTATS_PORT"
DEFAULT_PORT = 8000
READY_PREFIX = "FITSTATS_READY"
EXIT_PORT_IN_USE = 3
ADDRESS_IN_USE_WINERROR = 10048  # WSAEADDRINUSE


def listen_port(environ=None) -> int:
    """The port to listen on, from FITSTATS_PORT (default 8000; 0 means any free port)."""
    environ = os.environ if environ is None else environ
    raw = environ.get(PORT_ENV, "").strip()
    if not raw:
        return DEFAULT_PORT
    try:
        port = int(raw)
    except ValueError:
        port = -1
    if not 0 <= port <= 65535:
        raise SystemExit(f"{PORT_ENV} must be a port number between 0 and 65535")
    return port


def bind_socket(port: int) -> socket.socket:
    """A socket bound to 127.0.0.1:`port`, not yet listening.

    Exits with EXIT_PORT_IN_USE when the port is taken. The caller keeps the
    socket from here to the server, so nobody can take the port in between.
    """
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    if os.name != "nt":
        # Like uvicorn: a port left in TIME_WAIT by the previous run is not "in use".
        # Not on Windows, where this option would let a second process share the port.
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        sock.bind(("127.0.0.1", port))
    except OSError as e:
        sock.close()
        if e.errno == errno.EADDRINUSE or getattr(e, "winerror", None) == ADDRESS_IN_USE_WINERROR:
            print(f"Port {port} is already in use.", file=sys.stderr, flush=True)
            raise SystemExit(EXIT_PORT_IN_USE) from None
        raise
    return sock


class _Server(uvicorn.Server):
    """A uvicorn server that announces its port once it is listening."""

    async def startup(self, sockets=None) -> None:
        await super().startup(sockets=sockets)
        if self.started and sockets:
            ready = {"port": sockets[0].getsockname()[1], "pid": os.getpid()}
            print(f"{READY_PREFIX} {json.dumps(ready, separators=(',', ':'))}", flush=True)


STDIN_EOF_ENV = "FITSTATS_EXIT_ON_STDIN_EOF"
SHUTDOWN_COMMAND = "shutdown"
# After the request to stop, how long a server that is still running is given
# before it ends itself (a request that never finishes must not keep it alive).
FORCE_EXIT_SECONDS = 5


def lead_process_group() -> bool:
    """Makes this process the leader of a group of its own; True if it worked.

    The worker processes of the ETL's pool belong to it, which lets `end_process_tree`
    end them together with the server. Not available on Windows.
    """
    try:
        os.setpgid(0, 0)
    except (AttributeError, OSError):
        return False
    return True


def end_process_tree(own_group: bool) -> None:
    """Ends the pool's worker processes of a server that is stopping.

    Workers are children of the server: left alone they go on parsing their file
    when it stops, and one that is just being started would be missed by any list
    of them. With a process group of our own (`lead_process_group`) the whole group
    is ended in one go, workers started a moment ago included. Without a group the
    workers known to multiprocessing are terminated.

    The group signal reaches this process too. From the main thread (the server
    stopped by itself) SIGTERM is ignored first, so the process leaves normally.
    From any other thread (the forced exit, run by a timer) the handler cannot be
    changed, and a SIGTERM aimed at the group would race with the exit that
    follows: SIGKILL ends the group and this process at one instant, which is what
    a forced exit is for. The exit status of that process is then "killed".
    """
    if own_group:
        if threading.current_thread() is threading.main_thread():
            signal.signal(signal.SIGTERM, signal.SIG_IGN)
            os.killpg(os.getpgrp(), signal.SIGTERM)
        else:
            os.killpg(os.getpgrp(), signal.SIGKILL)
        return
    for child in multiprocessing.active_children():
        child.terminate()


def _force_exit(own_group: bool = False) -> None:
    logging.shutdown()
    end_process_tree(own_group)
    os._exit(0)


def watch_stdin(server: uvicorn.Server, stdin=None, force_exit=_force_exit,
                own_group: bool = False) -> threading.Thread | None:
    """Asks `server` to stop when stdin reaches its end or a `shutdown` line arrives.

    If the server is still running FORCE_EXIT_SECONDS later, `force_exit` ends the process.
    """
    stdin = sys.stdin if stdin is None else stdin
    if stdin is None:
        return None

    def run():
        try:
            for line in stdin:
                if line.strip() == SHUTDOWN_COMMAND:
                    break
        except (OSError, ValueError):
            pass  # a closed or broken pipe means the same as the end of it
        logger.info("Stopping: the desktop application asked for it or is gone.")
        server.should_exit = True
        timer = threading.Timer(FORCE_EXIT_SECONDS, force_exit, args=(own_group,))
        timer.daemon = True
        timer.start()

    thread = threading.Thread(target=run, name="stdin-watch", daemon=True)
    thread.start()
    return thread


def main(environ=None) -> None:
    """Runs the API until it is stopped."""
    environ = os.environ if environ is None else environ
    sock = bind_socket(listen_port(environ))
    # No access log: every request line would carry its query string, which
    # can hold a folder of the user (the path check), and the page asks for
    # the health check twice a second while it waits.
    server_config = uvicorn.Config(app, access_log=False)
    applog.scrub_uvicorn_logs()
    server = _Server(server_config)
    under_shell = environ.get(STDIN_EOF_ENV) == "1"
    own_group = lead_process_group() if under_shell else False
    if under_shell:
        watch_stdin(server, own_group=own_group)
    server.run(sockets=[sock])
    if under_shell:
        # Stopped in the middle of a calculation: its workers must not outlive the server.
        end_process_tree(own_group)


if __name__ == "__main__":
    # Needed so the ETL process pool works in the frozen (PyInstaller) sidecar.
    multiprocessing.freeze_support()
    main()
