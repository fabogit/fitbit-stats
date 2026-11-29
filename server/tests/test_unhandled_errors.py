"""An exception no endpoint handled gets a normal 500 answer, with the CORS headers."""
import logging

import pytest
from fastapi.testclient import TestClient

import api
import config

ORIGIN = "tauri://localhost"
SECRET_PATH = "/home/someone/private"


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.delenv("FITSTATS_API_TOKEN", raising=False)
    monkeypatch.setattr(config, "CLIENT_PUBLIC_DIR", str(tmp_path))
    # The failure is the answer under test, not an exception raised into the test.
    with TestClient(api.app, raise_server_exceptions=False) as c:
        yield c


def test_an_unreadable_config_is_a_500_with_cors_headers(client, tmp_path, caplog):
    (tmp_path / "session_config.json").write_text("{")
    with caplog.at_level(logging.ERROR, logger="fitstats"):
        r = client.get("/api/config", headers={"Origin": ORIGIN})
    assert r.status_code == 500
    # Without this header a browser on another origin sees a network error, not a 500.
    assert r.headers["access-control-allow-origin"] == ORIGIN
    assert r.json() == {"detail": "Internal server error"}
    assert any(rec.exc_info and "Traceback" in logging.Formatter().formatException(rec.exc_info)
               for rec in caplog.records if rec.levelno == logging.ERROR)


def test_the_answer_never_carries_the_exception_message(client, monkeypatch, caplog):
    def boom():
        raise RuntimeError(f"cannot read {SECRET_PATH}/dashboard_data.json")

    monkeypatch.setattr(api.job_manager, "snapshot", boom)
    with caplog.at_level(logging.ERROR, logger="fitstats"):
        r = client.get("/api/status", headers={"Origin": ORIGIN})
    assert r.status_code == 500
    assert r.headers["access-control-allow-origin"] == ORIGIN
    assert SECRET_PATH not in r.text
    assert r.json() == {"detail": "Internal server error"}
    assert any(SECRET_PATH in str(rec.exc_info[1]) for rec in caplog.records if rec.exc_info)


def test_handled_errors_are_left_alone(client):
    r = client.post("/api/start", json={}, headers={"Origin": ORIGIN})
    assert r.status_code == 422  # validation error, not turned into a 500
    assert r.headers["access-control-allow-origin"] == ORIGIN


# --- the middleware on its own, with small ASGI apps ---

async def run(app, scope):
    sent = []

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message):
        sent.append(message)

    await api.UnhandledErrorMiddleware(app)(scope, receive, send)
    return sent


HTTP = {"type": "http", "method": "GET", "path": "/x", "headers": []}


@pytest.mark.anyio
async def test_an_error_after_the_response_started_goes_on():
    async def app(scope, receive, send):
        await send({"type": "http.response.start", "status": 200, "headers": []})
        raise RuntimeError("late")

    with pytest.raises(RuntimeError, match="late"):
        await run(app, HTTP)


@pytest.mark.anyio
async def test_websocket_and_lifespan_scopes_pass_through():
    seen = []

    async def app(scope, receive, send):
        seen.append(scope["type"])
        raise RuntimeError("not caught here")

    for kind in ("websocket", "lifespan"):
        with pytest.raises(RuntimeError, match="not caught here"):
            await run(app, {"type": kind})
    assert seen == ["websocket", "lifespan"]
