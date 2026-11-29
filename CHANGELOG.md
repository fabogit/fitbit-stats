# Changelog

All notable changes to this project are documented in this file.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

## [3.1.0] - 2026-12-XX

Feature and robustness release. The desktop server is now a one-directory bundle on a free local port, the Docker stack is reduced to the API and the frontend behind one port, the client shows errors instead of failing silently, and the server code was restructured with a test suite behind it. The changes were verified on Linux (desktop app, Docker stack and web client); the Windows and macOS builds were not tested by hand.

### Upgrade notes

- **Docker:** run `docker compose up --build --remove-orphans` once. The `engine-watcher` service no longer exists, and `--remove-orphans` removes its old container. Rebuild the images, since the build contexts changed.
- **Docker:** data files left in `client/public/` by earlier versions (such as `dashboard_data.json`, `session_config.json` and `last_run.json`) are no longer used and can be deleted by hand. They are no longer copied into the web image, but a stale copy in an image built earlier is served until the image is rebuilt.
- **Docker:** the API is no longer published on port 8000 of the host. The web UI on port 8080 reaches it through a proxy, so use `http://<host>:8080/api/` to call it from the host. The UI also works when opened from another machine on your network; anyone who can reach port 8080 can use the whole API, so expose it only to machines you trust.
- **Docker:** the stack no longer watches the `data/` folder. After adding or changing files there, recalculate from the web interface, as in the desktop app.
- **Desktop:** the local server no longer listens on port 8000. It picks a free port at every start, so another program using 8000 no longer interferes with it.
- **Desktop:** the app now writes `FitStats.log` in the log folder of your system (for example `~/Library/Logs/com.fitstats/` on macOS), and the error screens show its path.
- **Desktop, Linux:** the data folder now follows `XDG_DATA_HOME` when it is set. Earlier versions used `~/.local/share/com.fitstats` even when `XDG_DATA_HOME` pointed elsewhere, and there is no automatic migration: in that case the app shows the start page once and calculates again from your export.
- **Development:** a server started from the sources writes its files to `server/output/` instead of `client/public/`. The old files in `client/public/` can be deleted.

### Added

- `GET /api/status` returns the state of the ETL, and the state of the last run is saved: a run interrupted by a restart is reported as interrupted. Progress over the WebSocket carries a sequence number and the full state, so it also shows after a page reload and in a second tab (#36).
- Warnings about export files that could not be read, showing only the file name (#43).
- Error boundaries for the page and for each view, with Try again and Reload; a banner when the live connection is lost; a notice when a server restart is refused (#84).
- In the desktop app, a failed server shows a screen or a banner with the reason, the path of the log and a Restart server button; the app restarts the server by itself after a failure, at most twice in five minutes (#38).
- A "Starting local server…" screen at launch, with a Retry button if the server does not answer within 60 seconds (#37).
- About 110 unit tests for the parsers, the metrics and the ETL, using a small hand-written export (#34).
- Pull request CI: lint and type check of the client, ruff and pytest for the server, and `cargo check`; the Python dependencies are pinned (#33).

### Changed

- The desktop server is built as a one-directory bundle shipped as a Tauri resource, instead of a single file unpacked at every launch. On the test machine the dashboard appears in about 2.6 s instead of 4.6 s; this was measured on Linux with a warm cache, and the Windows and macOS times were not compared. The server went from 153 to 106 MB on Linux (#38, #45).
- The dashboard data is read from `GET /api/data` in the same way on desktop and web, with a single load. A reload that fails keeps the previous data and shows a banner; a reset always clears the data (#37, #84).
- The start page appears only when there is no saved configuration and no data. With a saved configuration but no data, the empty dashboard invites you to calculate (#37).
- The ETL runs with an immutable per-run configuration through a single pipeline used by the API and the CLI, files are written through a temporary file, and a second start while a run is active is refused (`POST /api/start` answers 202 or 409). `DELETE /api/clear` answers 409 during a run (#35, #36).
- The export sources are declared once in a typed load plan, read by two generic readers (daily JSON and CSV files) and five dedicated parsers (#41).
- Settings form: errors are shown under each field, the reset is confirmed in an in-app dialog, the start result appears as an in-app notice, there are no browser pop-ups left, and there is no folder picker on the web. Values typed while the saved configuration is still loading are no longer overwritten (#42).
- The Docker web frontend proxies `/api/` and `/ws/` to the API, with gzip for JSON, JavaScript, CSS and SVG; the web client uses relative URLs. The `frontend` service no longer mounts the data volume (#39, #37).
- Charts are no longer redrawn on every progress update (#37).
- Release builds are published as drafts and made public only when every build succeeds; the release workflow smoke-tests the server and the installed app on each system. UPX is disabled and pnpm is pinned to 10.34.9. `apt-get` steps retry and have timeouts (#46, #85, #38).
- The bundled server runs Python with the `u` and `X utf8` options, so its output is unbuffered and output with non-ASCII paths no longer depends on the console encoding (#38).
- Unknown routes show the app instead of a blank page, and `/dashboard` stays in the address bar (#45).

### Fixed

- Days split across two export files are now combined; before, only the last file was kept. On exports where this happens, steps, distance, exercises and heart-rate values change: they are now complete (#90).
- Unreadable files are no longer skipped silently, and a corrupted data file shows an error screen instead of the "no data" state (#43).
- A malformed heart-rate sample skips only that sample, unknown heart-rate zones are combined like the others, a missing required column is always reported as a warning, and aerobic efficiency is empty when no session has heart-rate data (#41).
- On the desktop, relative paths are rejected in the data folder field, which starts empty; before, they resolved against the temporary folder of the server (#78).
- The Data Grid shows the empty-range message and the ETL progress, like the other views (#79).
- Docker: the old data files in `client/public/` were copied into the web image and survived a reset until the next rebuild; the build contexts of the client and the server now exclude host dependencies, build output, caches, local data and environment files (#99).
- An unreadable saved configuration is reported in the form and on the dashboard instead of "server unreachable"; a failed Daily Brief shows the cause and where the logs are; an invalid saved chart order is ignored instead of crashing the Timeline; unhandled server errors answer a JSON 500 (#84).
- Focus returns to the page after the settings dialog closes (#84).
- The server started from the sources no longer writes generated files into tracked folders of the repository; it uses the ignored `server/output/` folder (#106).

### Security

- Content Security Policy for the desktop app and the web frontend, and reduced desktop permissions (#44).

### Removed

- The `engine-watcher` service and its code; the Docker stack no longer watches the `data/` folder (#35, #40).
- Dead client code, the unused `matplotlib` and `seaborn` packages with the packages only they needed, and `react-router-dom` (#45).
- The Tauri `fs` plugin, the Nginx alias for the data files and the frontend data volume (#37).
- Publishing of port 8000 in the Docker compose file (#39).

## [3.0.3] - 2026-11-18

Bug fix release. The Windows and macOS builds of this release were not tested by hand; the fixes were verified on Linux (desktop app, Docker stack and web client).

### Added

- `LICENSE` file with the MIT License terms.
- Progress banner with step and percentage, shown above every view while the ETL runs.
- `pytest` setup for the server, with tests for the fixes in this release.
- `scripts/generate_sample_export.py`, which writes a deterministic synthetic Fitbit export in the real file formats, for trying the app without personal data.
- The app version is shown in the header and in the page title.

### Changed

- A single version number is now used in `package.json`, `tauri.conf.json`, `Cargo.toml` and `Cargo.lock`; Cargo package metadata filled in; the web page title and icon replaced with the FitStats ones.
- README developer setup rewritten around the `fitstats-server` sidecar, and its macOS and Docker watcher notes corrected.
- `client/README.md` replaced the Vite template text with a description of this client.
- Heart-rate files are parsed without pandas and in parallel processes; a full ETL run on a large export takes seconds instead of minutes.
- The data folder check requires a `Global Export Data` folder containing `.json` files, instead of accepting any existing folder.
- The desktop app waits for the local server on first launch, with a retry button, instead of reporting it unreachable.

### Fixed

- The dashboard refreshes after a recalculation or a reset instead of keeping stale data, and shows the empty state when no data is left.
- The ETL date range is taken from the merged data instead of from the names of the calories files, which cut the output at the first day of the last monthly file. `START_DATE` and `END_DATE` apply only when set explicitly, and the detected range is no longer written to the configuration, so a later run is not pinned to the dates of the first one.
- Docker: the `api-server` health check used `curl`, which the image does not contain, so the service never became healthy and the frontend never started. It now uses the Python interpreter in the image.
- The ETL completion event could be missed because the status connection was opened after the ETL started.
- The Python server kept running after the desktop app was closed.
- TRIMP, training monotony and strain were always 0 because the heart-rate zone names did not match the export; days without zone data are now empty instead of 0.
- Gender, date of birth, height and weight are validated with the same limits on the client and on the server.
- The custom date range can no longer be inverted, and a period without records shows its own message instead of the first-run prompt.
- `POST /api/brief` returns 404 instead of 500 when there is no data.
- `dashboard_data.json` is written once per ETL run.
- The Health Trend chart showed its legend twice.
- Days without a sleep record are empty instead of 0, so they no longer lower the sleep debt of the following days.
- In the desktop app, clicking the data folder field selects its text again.

### Security

- Access to the local API is restricted. See "Access to the API" in the README for the Docker setup.

### Removed

- The unused `fitstats-engine` sidecar, from the Tauri configuration, the capabilities, the release workflow and the PyInstaller spec.
- The second copy of `dashboard_data.json` written into the client `dist` folder, which nothing read.

## [3.0.2] - 2026-04-16

### Fixed

- Windows: the client now reaches the local API at `127.0.0.1` instead of `localhost`, which could resolve to IPv6 while the server listened on IPv4 only. The Content Security Policy was updated to match.

### Changed

- Client package version set to 3.0.2 and Tauri package version to 3.0.0.

## [3.0.1] - 2026-04-13

### Added

- Real-time ETL progress over WebSocket, shown during the first calculation; the ETL runs in the background.
- Daily Brief returned as structured JSON by a Python module, with an error and empty state in the Brief view.
- New charts: RHR correlation and sedentary trend. Recovery Score calculated per day.
- Advanced metrics: sleep efficiency, sleep debt, autonomic balance, TRIMP, training monotony and strain, illness flags, HRV variation and ACWR flags; parsers for steps, distance and exercise sessions.
- Factory reset and Python 3.14 support.
- Release workflow builds for Linux x64, macOS arm64 (ad-hoc signed) and Windows x64, and builds the `fitstats-server` sidecar.
- Version synchronised from `client/package.json` into the Tauri configuration during release builds.
- Health checks for the Docker services; backend services renamed (`api-server`, `engine-watcher`).
- Minimum and maximum data dates tracked in the dashboard state.

### Changed

- Client and server communicate only through the backend API; the native Tauri sidecar logic was removed.
- Application identifier changed to `com.fitstats`.
- Biometric inputs are now required for the metabolic metrics.
- Chart components memoized; tooltip component improved.
- Analytics dashboard layout and chart sizing revised; pnpm workspace configured.
- `standalone` branch merged into `main`.

### Removed

- The `visualize.py` plotting script and the subprocess-based daily briefing script.
- The macOS Intel (`x86_64`) build target from the release workflow.
- Unused deployment CLI dependencies.

## [3.0.0] - 2026-03-25

The release was published on 2026-04-13. Its tag points to a commit made on 2026-03-25, and its installers were published with the version label 1.0.0.

### Added

- Client-server architecture: FastAPI backend, Docker stack (API, watcher, Nginx frontend) and an onboarding flow.
- Tauri v2 desktop application with a PyInstaller sidecar, and a release workflow that builds it.
- Content Security Policy for the web client.

### Changed

- BMR uses the age on each record's date.
- Dashboard KPI calculations and charts memoized to avoid unnecessary re-renders; chart tooltips are keyboard accessible, with better placement and value precision.
- Chart type errors fixed.

### Removed

- The previous V1 dashboard code.

## [2.1] - 2025-12-16

### Added

- Data Grid view, activity heatmap, advanced analytics view.
- Light and dark themes, responsive layout, sidebar redesign.
- Data caching in the client store.

### Changed

- Chart tooltips restyled.

## [2.0] - 2025-12-11

### Added

- React, TypeScript, Redux Toolkit and Recharts front end with sidebar navigation, KPI grid and synchronised charts.
- Backend split into `etl`, `parsers` and `metrics` modules.
- Parsers for sleep stages, HRV and stress.

### Changed

- Project restructured into `server`, `client` and `dashboard-v1` folders; V1 kept as a legacy branch.

## [1.0] - 2025-12-08

### Added

- `analyze.py` ETL script that merges the Fitbit export, computes a readiness score, Basal Metabolic Rate, active calories and an intensity index, and exports the result to JSON and CSV.
- `visualize.py` script producing matplotlib and seaborn charts, and `daily_brief.py` command-line summary.
- Local Chart.js dashboard.

[Unreleased]: https://github.com/fabogit/fitbit-stats/compare/v3.1.0...HEAD
[3.1.0]: https://github.com/fabogit/fitbit-stats/compare/v3.0.3...v3.1.0
[3.0.3]: https://github.com/fabogit/fitbit-stats/compare/v3.0.2...v3.0.3
[3.0.2]: https://github.com/fabogit/fitbit-stats/compare/v3.0.1...v3.0.2
[3.0.1]: https://github.com/fabogit/fitbit-stats/compare/v3.0.0...v3.0.1
[3.0.0]: https://github.com/fabogit/fitbit-stats/compare/v2.1...v3.0.0
[2.1]: https://github.com/fabogit/fitbit-stats/compare/v2.0...v2.1
[2.0]: https://github.com/fabogit/fitbit-stats/compare/v1.0...v2.0
[1.0]: https://github.com/fabogit/fitbit-stats/releases/tag/v1.0
