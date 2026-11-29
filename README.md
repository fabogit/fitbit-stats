# showcase-fitbit-stats

> FitStats is a local-first health analytics dashboard for Fitbit exports, engineered with Tauri v2, React 19 / Redux Toolkit, and a FastAPI + Pandas ETL engine that ships as a PyInstaller sidecar in the desktop app and as a Docker stack (Nginx + API) for home-lab use, with readiness, metabolic, training-load and illness-early-warning metrics computed entirely offline.

**Inception (First Commit):** `2025-11-26` • **Batch / Horizon:** `2025–2026` • **Architecture Domain:** `Local-First Desktop Analytics / Health Data ETL`

---

## 📌 Architecture & Overview

FitStats is a **cross-platform Desktop Application** designed to locally analyze, visualize, and benchmark personal health data exported from Fitbit. Since V3.0 it is a standalone desktop app: a **Tauri v2** shell hosts a **React/Redux** dashboard and starts a **Python PyInstaller** analytics engine as a sidecar. No Docker, no manual script executions, and no dependency setup are required for the end user. The same FastAPI server also runs unchanged in a Docker stack for people who prefer a web interface or a home-lab deployment.

- **Key Patterns:**
  - **Python Sidecar (Engine):** A standalone program compiled with PyInstaller (one folder, shipped with the app as a bundle resource declared in `client/src-tauri/tauri.conf.json`). It uses Pandas for ETL and metabolic math without requiring the user to have Python installed.
  - **Tauri v2 Wrapper:** Provides a native OS window (the system webview) and native directory pickers, with Tauri permissions reduced to what the frontend uses. The shell supervises the sidecar (`client/src-tauri/src/sidecar.rs`): it starts the server on a free port of `127.0.0.1`, learns the port from a `FITSTATS_READY` line on the server's stdout, and restarts the server if it stops.
  - **Unified FastAPI Backend (`server/api.py`):** One API centralizes ETL, metabolic math, and health briefing logic, and serves both the Tauri desktop environment and standalone Docker deployments.
  - **Asynchronous Processing:** Heavy Data Merging (ETL) runs in a background thread managed by a `JobManager` (`server/jobs.py`), so no HTTP route is blocked; a second run is refused with `409` while one is in progress.
  - **Calculation Status:** The server keeps the status of the last calculation (`GET /api/status`: progress, outcome, skipped files). A **WebSocket (`/ws/status`)** sends that status as soon as a client connects and on every change, so reloading the page, opening a second window or restarting the server never loses track of a run; the last status is saved in `last_run.json` next to the dashboard data.
  - **Privacy-First (100% Offline):** Your health data never leaves your computer. The Python engine computes the metrics and writes them to your local app data folder (`com.fitstats`; the paths are listed under Getting Started). The dashboard loads them from there through the local API.

### Execution Modes & Data Flow

```mermaid
flowchart LR
    EXPORT[("Fitbit export folder<br/>(Global Export Data, ...)")]

    subgraph DESKTOP["Desktop app (Tauri v2)"]
        direction TB
        SHELL["Tauri shell (Rust)<br/>sidecar supervisor,<br/>native folder picker"]
        WEBVIEW["React 19 + Redux<br/>dashboard (webview)"]
        SIDECAR["fitstats-server<br/>(PyInstaller sidecar)<br/>127.0.0.1, free port"]
        SHELL -- "spawns, restarts<br/>FITSTATS_READY handshake" --> SIDECAR
        SHELL -- "server port + per-launch token" --> WEBVIEW
        WEBVIEW -- "HTTP /api + WebSocket /ws<br/>(token)" --> SIDECAR
    end

    subgraph DOCKER["Docker stack"]
        direction TB
        BROWSER["Browser<br/>React build"]
        NGINX["frontend: Nginx<br/>port 8080"]
        API["api-server: FastAPI + Uvicorn<br/>port 8000 (internal only)"]
        BROWSER -- "http://host:8080" --> NGINX
        NGINX -- "proxy /api/ and /ws/" --> API
    end

    ETL["ETL pipeline (Pandas)<br/>parsers, metrics, briefing"]
    OUT[("App data folder:<br/>dashboard_data.json, fitbit_analysis.csv,<br/>session_config.json, last_run.json")]

    EXPORT -- "read" --> ETL
    SIDECAR --- ETL
    API --- ETL
    ETL -- "write (atomic replace)" --> OUT
    SIDECAR -- "GET /api/data reads" --> OUT
    API -- "GET /api/data reads" --> OUT
```

**Two execution modes, one server.** The React client talks to the API only through `/api` and `/ws`:

- **Desktop mode (Tauri):** the shell starts the bundled `fitstats-server` sidecar with `FITSTATS_PORT=0`, so the server binds a free port on `127.0.0.1` by itself. The port reaches the shell only through the `FITSTATS_READY` line on the server's own stdout, and the shell hands it to the webview together with a per-launch API token. Files are kept in the app's data folder (`CLIENT_PUBLIC_DIR`, passed by the shell).
- **Docker mode:** the `frontend` service serves the web build with Nginx on port 8080 and proxies `/api/` and `/ws/` to the `api-server` service (FastAPI/Uvicorn, port 8000, not published on the host). The page and the API share one origin, so the browser only ever talks to port 8080. There is no token in this mode.
- **Web development:** `pnpm run dev` serves the client with Vite, which proxies `/api` and `/ws` to a server running on `127.0.0.1:8000`.

**Data flow.** The user enters biometrics and selects the unzipped export folder (the API checks it with `GET /api/check-path`), then `POST /api/start` launches a run in the background. The pipeline (`server/modules/pipeline.py`) parses the export (`etl.py`, `parsers.py`), computes the metrics (`metrics.py`), and replaces `fitbit_analysis.csv` and `dashboard_data.json` atomically, so a reader always gets a whole file. Progress is pushed over `/ws/status`; when the run ends the client loads the records with `GET /api/data` into the Redux store and renders the dashboard. The daily briefing (`POST /api/brief`) is computed from `fitbit_analysis.csv` and the saved session configuration.

### 🏛 Legacy Versions

If you are looking for older versions of the project:

- **[v1 (Legacy)](../../tree/v1):** The original Python scripts and basic data parsing. [Live demo](https://fitbit-dashboard-v1.netlify.app/) (synthetic data)
- **[v2 (Legacy)](../../tree/v2):** The first React web interface with Docker support. [Live demo](https://fitbit-dashboard-v2.netlify.app/) (synthetic data)
- **[Standalone](../../tree/main):** The current active development branch (v3.x).

---

## 🛠 Tech Stack

### Server (`server/`)

- **Runtime & Framework:** Python 3.14, FastAPI (`0.162.0`), Uvicorn (`0.54.0`), `websockets` (`17.4`)
- **Data & ETL:** Pandas (`3.1.1`) for parsing, merging and metabolic math
- **Packaging:** PyInstaller one-directory build (`server/fitstats-server.spec`)
- **Testing & Linting:** pytest, httpx, Ruff (pinned in `server/requirements-dev.txt`)

### Client (`client/`)

- **Runtime & Bundler:** React 19, TypeScript, Vite
- **State & Data:** Redux Toolkit, TanStack Table
- **Charts & UI:** Recharts, `react-activity-calendar`, Tailwind CSS with Radix UI primitives, Lucide icons, `date-fns`
- **Linting:** ESLint, `tsc -b`
- **Details:** see [`client/README.md`](client/README.md)

### Desktop Shell (`client/src-tauri/`)

- **Shell:** Tauri v2 (Rust), with the shell, dialog and log plugins

### Delivery

- **Docker:** `python:3.14-slim` (API), `node:24-alpine` build stage and `nginx:alpine` (frontend), orchestrated by Docker Compose
- **CI/CD:** GitHub Actions (`.github/workflows/ci.yml`, `.github/workflows/release.yml`)
- **Package Managers:** pnpm (client), pip with pinned requirements (server), Cargo (desktop)

---

## ✨ Features & Endpoints

### Analytics & Metrics

- **Readiness Score (Z-Score):** Custom algorithm combining Sleep Quality and Resting Heart Rate deviation.
- **Metabolic Analysis:** **BMR** (Mifflin-St Jeor) vs **Active Calories** breakdown.
- **Physiology & Sleep:** Tracking of **HRV**, **Stress Score**, and deep breakdown of Sleep architecture.
- **Advanced Training Load:** **TRIMP** (Training Impulse), **Training Monotony**, and **Strain** derived from detailed Heart Rate Zones and workout parsing (Steps/Distance/Exercises).
- **Illness Predictor:** Dual-flag early warning system tracking abnormal short-term (Daily) and long-term (Trend) deviations in Nightly Skin Temperature and Respiratory Rate.
- **HRV Coefficient of Variation (CV):** Dynamic tracking of autonomous nervous system adaptability and recovery capacity.

### API Endpoints

The API is served by `server/api.py`. In the desktop app it listens on a free port of `127.0.0.1`; in Docker it is reached through the frontend at `/api/` and `/ws/`.

| Method | Route | Description |
|---|---|---|
| `GET` | `/api/check-path` | Checks that a path is an export root: it must contain the `Global Export Data` folder with JSON files. |
| `POST` | `/api/start` | Starts an ETL run in the background and answers `202` with the job status; answers `409`, saving and starting nothing, while another run is in progress. |
| `GET` | `/api/status` | Status of the ETL job: idle, running, finished or error, with progress and warnings (skipped files). |
| `WS` | `/ws/status` | Sends the job status on connection and again on every change. |
| `GET` | `/api/data` | The daily records of the last run (`dashboard_data.json`); an empty list while there is no data. |
| `GET` | `/api/config` | The saved session configuration (biometrics and data path), if it exists. |
| `DELETE` | `/api/clear` | Factory reset: erases the session config, the computed dashboard data and the CSV; answers `409` while a run is in progress. |
| `POST` | `/api/brief` | Generates a structured daily health briefing (optional `date`). |
| `GET` | `/api/health` | Health check (used by the Docker health check). |

### Dashboard Views

- **Onboarding:** Biometrics form (Date of Birth, Height, Weight) and a data-path field validated against the server.
- **Overview:** KPI cards (Recovery Score, Readiness, HRV, Stress Score, Resting HR, Restorative Sleep, Sleep Score, SpO2, Daily Calories).
- **Timeline** and **Analytics:** Interactive charts (Recharts) and an activity heatmap.
- **Daily Brief:** The structured daily briefing for a chosen date.
- **Data Grid:** A dynamic heatmap table (TanStack Table) with colors relative to the currently filtered range.
- **Date filter and theme:** Presets `1M`, `3M`, `6M`, `1Y`, `YTD` and `ALL`, and a light / dark / system theme.

### 📸 Screenshots

All screenshots use synthetic data generated by `scripts/generate_sample_export.py`; no real health data is shown.

![Overview: KPI cards for the selected period](.github/assets/screenshots/overview.png)

| ![Timeline: Health Trend and HRV and Stress charts](.github/assets/screenshots/timeline.png)<br>**Timeline** | ![Analytics: workout heatmap, activity zones and weekly readiness pattern](.github/assets/screenshots/analytics.png)<br>**Analytics** |
|:---:|:---:|
| ![Daily Brief: structured briefing for a chosen date](.github/assets/screenshots/daily-brief.png)<br>**Daily Brief** | ![Data Grid: heatmap table of the daily records](.github/assets/screenshots/data-grid.png)<br>**Data Grid** |
| ![Onboarding form with the biometric profile and the data path](.github/assets/screenshots/onboarding.png)<br>**Onboarding** | ![Progress of a calculation in progress](.github/assets/screenshots/calculating.png)<br>**Calculation in progress** |

---

## 🚀 Getting Started

### End Users (Desktop App)

You do **not** need to touch any code or terminal to use this application!

1. Head over to the [**Releases**](../../releases) tab on this GitHub repository.
2. Download the pre-compiled installer for your system:
   - `.exe` / `.msi` for Windows
   - `.dmg` / `.app` for macOS
   - `.AppImage` / `.deb` for Linux
3. Run the application!
4. On the onboarding screen, enter your biometrics (Date of Birth, Height, Weight).
5. **Browse** and select your completely unzipped RAW Fitbit Export folder (the overarching one containing folders like `Physical Activity`, `Sleep`, etc.).
6. Click **Calculate**. The app will do the heavy lifting in the background and load your interactive dashboard.

#### 🍎 Special Note for macOS Users (M1/M2/M3/M4)

As the application is currently distributed without a paid Apple Developer certificate, macOS Gatekeeper may flag it as "damaged" or from an "unidentified developer."

To fix this, open your **Terminal** and run:

```bash
xattr -cr /Applications/FitStats.app
```

_(Or drag the app icon into the terminal after typing `xattr -cr `)._ This removes the quarantine flag and allows the app to start normally.

_(Note: The app remembers your biometrics and folder path in your app data folder for subsequent launches!)_

#### 🩺 If the app reports a problem with the local server

The calculations run in a small local server that the app starts for you, on a free port of your own computer. If it stops while the app is open, the app restarts it (at most twice in five minutes) and shows a message at the top of the window; if it cannot, the message offers a **Restart server** button. The same button appears on the start screen if the server could not start at all.

The app keeps a log of what the server says in `FitStats.log`, in the log folder of your system, and the failure messages show its full path:

| System | Log folder |
| --- | --- |
| Windows | `%LOCALAPPDATA%\com.fitstats\logs` |
| macOS | `~/Library/Logs/com.fitstats` |
| Linux | `~/.local/share/com.fitstats/logs` (under `$XDG_DATA_HOME` if it is set) |

A log file is closed at 1 MB and renamed with its date; a few older files are kept (about 4 MB at most) and the oldest are deleted. The server replaces your home folder and the folders of your export with placeholders in what it writes, but look through the file before you share it. The app's data lives next to it: in the same folder on Linux (`com.fitstats`), under `%APPDATA%\com.fitstats` on Windows and `~/Library/Application Support/com.fitstats` on macOS. On Linux with `XDG_DATA_HOME` set to a folder other than `~/.local/share`, versions before this one kept the data in `~/.local/share/com.fitstats`: the app now follows `XDG_DATA_HOME` and shows the start page once, then calculates again from your export.

### Sample Data

No Fitbit export at hand? A small script generates a deterministic, fully synthetic export (about 60 days, invented values) in the same folder layout and file formats the app reads. It uses only the Python standard library:

```bash
python scripts/generate_sample_export.py /path/to/sample-export
# optional: --days 60 --start 2024-01-01 --seed 42
```

The output folder is required and nothing is written inside the repository unless you point it there. Then, in the onboarding form (desktop app or Docker web UI), enter any biometrics and select the generated folder as the data path (for Docker, mount it as the `data` volume). The generated data is not committed: regenerate it whenever you need it.

### Docker Deployment

For users who prefer a web-based interface or home lab deployment, a full Docker stack is provided.

#### Quick Start

1. Ensure you have **Docker** with **Docker Compose v2** (the `docker compose` command) installed.
2. Clone this repository.
3. Place your unzipped Fitbit export in a folder named `data` in the project root (or modify the volume mount in `docker-compose.yml`).
4. Run the stack:
   ```bash
   docker compose up -d --build
   ```
5. Open your browser to [**http://localhost:8080**](http://localhost:8080), or to `http://<host>:8080` from another machine on your network.

#### Services

- **Frontend (port 8080):** The web dashboard served by Nginx. It also proxies the API (`/api/...`) and the status WebSocket (`/ws/...`) to the API server, so the browser only ever talks to this port.
- **API Server:** The Python/FastAPI engine handling calculations. Its port (8000) is not published on the host: it is reachable only from inside the Docker network, through the frontend.

The stack does not watch the `data/` folder. After adding or changing files there, recalculate from the web interface, as in the desktop app.

**Upgrading from an earlier version:** older stacks also ran an `engine-watcher` service, which no longer exists. Start the stack with `docker compose up -d --build --remove-orphans` once so the old container is removed instead of being left behind.

#### Access to the API

The API is reached at `http://<host>:8080/api/` (and the status WebSocket at `/ws/status`); port 8000 is no longer published on the host. If you used to call the API directly on port 8000, use the `/api/` path on port 8080 instead.

The API only accepts a status WebSocket from an explicit list of allowed origins (the desktop app and the Vite development server), or from a page served at the host and port the request was sent to. That second rule is what lets the web UI work from whatever address you open it at. The `FITSTATS_ALLOWED_ORIGINS` environment variable (comma-separated, optional, commented out in `docker-compose.yml`) adds further origins; you only need it if something in front of the frontend, such as another proxy, changes the `Host` header.

The desktop app additionally protects the API with a token generated at every launch. The Docker stack has no desktop shell to issue one, so it does not use a token (the server notes this once in its log at startup). Anyone who can reach port 8080 can use the API, so expose that port only to machines you trust.

### Development Setup

If you wish to modify the code, you will need to run the hybrid stack locally.

#### Prerequisites

1. **Python 3.14+**
2. **Node.js 24.12+** & **pnpm 10+**
3. **Rust Toolchain:** Install via [rustup.rs](https://rustup.rs/).
4. **System Dependencies:**
   - **Linux (Debian/Ubuntu):**
     ```bash
     sudo apt-get update
     sudo apt-get install -y libwebkit2gtk-4.1-dev build-essential curl wget file libssl-dev libgtk-3-dev libayatana-appindicator3-dev librsvg2-dev
     ```
   - **macOS:** Install Xcode Command Line Tools: `xcode-select --install`.
   - **Windows:** Install [WebView2 runtime](https://developer.microsoft.com/en-us/microsoft-edge/webview2/) and C++ Build Tools.

#### 1. Compile the Python Sidecar

Tauri needs the Python API server (`fitstats-server`) built as a folder in `client/src-tauri/sidecar/` before launching or building. Without it, `pnpm tauri dev` and `pnpm tauri build` fail.

```bash
cd server
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pip install pyinstaller

# Build the one-directory bundle (output: dist/fitstats-server/, with the
# executable and an _internal/ folder next to it)
pyinstaller --clean fitstats-server.spec

# Copy the whole folder, not only the executable
mkdir -p ../client/src-tauri/sidecar
cp -R dist/fitstats-server ../client/src-tauri/sidecar/
```

The folder is declared in `client/src-tauri/tauri.conf.json` as a bundle resource, so the installers ship it next to the application (the same layout on every system, with no target-triple suffix). The server does not unpack itself into a temporary folder at launch, so it starts faster than the single-file build it replaces. On Windows, copy the `dist\fitstats-server` folder into `client\src-tauri\sidecar\` with Explorer or PowerShell (`Copy-Item -Recurse`) instead of using `cp`.

#### 2. Run the Tauri App

```bash
cd client
pnpm install

# Option A: Development mode (with Hot Reload and Debug Console)
pnpm tauri dev

# Option B: Build a final production installer (DMG, MSI, AppImage, etc.)
pnpm tauri build
```

#### Running the Server from Sources

```bash
cd server
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python api.py   # listens on 127.0.0.1:8000 (FITSTATS_PORT changes the port)
```

Run from sources, the server writes its files (session, results, last run) to `server/output/`, whatever folder you start it from, unless `CLIENT_PUBLIC_DIR` names another one. The folder is ignored by git and by the Docker build context.

#### Running the CI Checks Locally

Every pull request runs the same checks (`.github/workflows/ci.yml`). To run them on your machine:

```bash
# Client: lint and type check
cd client
pnpm install --frozen-lockfile
pnpm run lint
pnpm exec tsc -b --noEmit

# Server: pinned dependencies, lint, tests (Python 3.14 as in CI)
cd ../server
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
ruff check .
python -m pytest

# Desktop: Rust type check (needs the Linux WebKitGTK packages listed above).
# Tauri's build script requires the sidecar resource to exist; an empty placeholder file is enough here.
cd ../client/src-tauri
mkdir -p sidecar/fitstats-server && touch sidecar/fitstats-server/fitstats-server
cargo check --locked
```

`server/requirements.txt` and `server/requirements-dev.txt` pin exact versions. Bump them deliberately, in a pull request that passes CI.

### CI/CD Workflow (GitHub Actions)

This repository has an automated release pipeline that builds the application for Windows, macOS and Linux on GitHub-hosted runners, without needing physical hardware for each system.

- **Trigger:** The workflow is triggered automatically when a new Git tag starting with `v` is pushed to the repository (e.g., `git tag v3.1.0 && git push origin v3.1.0`).
- **Matrix Strategy:** It spins up three parallel cloud instances (`ubuntu-latest`, `macos-latest`, `windows-latest`).
- **Version Automation:** The CI/CD pipeline uses `client/package.json` as the single source of truth. The version defined there is automatically injected into the Tauri configuration and used to name all generated artifacts (e.g., `FitStats_3.1.0_aarch64.dmg`).
- **Signing:** Includes automated ad-hoc signing for macOS binaries (the bundled server and the App Bundle) to ensure compatibility with Apple Silicon security requirements. The workflow checks the signatures of the bundled server before building the installers.
- **Smoke tests:** The server is started and queried right after it is built, and again from inside the installers on every system, before a release is published.

---

## 📄 License & Author

Released under the [MIT License](LICENSE). See [`CHANGELOG.md`](CHANGELOG.md) for the release history.

Developed by [@fabogit](https://github.com/fabogit).
