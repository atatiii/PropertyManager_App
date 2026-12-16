# PropertyManager_App — Agent Guide

## Overview
Local-first, RTL Persian dark-mode commercial/office property portfolio manager.
- **Backend:** FastAPI (`main.py`, `routers/`, `db.py`, `security.py`) on Python 3.14 + `pyodbc` (Microsoft SQL Server `PropertyManagerDB`).
- **Frontend:** Zero-build vanilla ES Modules (`static/js/`) + modular CSS (`static/css/`) + vendored `Vazirmatn` font.

## Folder Map
- `main.py`, `db.py`, `security.py` — App entrypoint, strict CSP middleware, parameterized `pyodbc` helpers, PyJWT + bcrypt auth & rate limiter.
- `routers/` — API modules: `auth`, `dashboard`, `units` (+ notes & municipal fees), `leases`, `payments`, `legal` (+ events), `files`, `export`, `utils`.
- `static/` — `index.html`, `css/` (`tokens`, `base`, `layout`, `components`, `print`, `styles`), `js/` (`app`, `api`, `dom`, `state`, `drawer`, `views/`).
- `PropertyManagerDB.sql` — Idempotent SQL Server DDL (`NVARCHAR` Persian text, `BIGINT` Toman amounts).
- `tests/` — Offline UI/security tests (`test_ui_shell.py`, `test_offline_security.py`) & live SQL Server tests (`test_api.py`).
- `scripts/` — `hash_password.py`, `backup_local.py`.
- `bruno/` & `inspect_queries.sql` — Bruno API collection (`Local` env) and DB inspection queries.
- `openspec/` — Spec-driven change history (`openspec/specs/`).
- Gitignored: `.env`, `data/`, `uploads/` (`receipts/`, `contracts/`, `legal/`), `backups/`, `local_private/`.

## Run & Test Commands (PowerShell)
- **Dev server:** `.\dev.ps1` (runs `uvicorn main:app --reload --host 127.0.0.1 --port 8001`; docs at `/api/docs`).
- **Lint:** `.\venv\Scripts\ruff.exe check .`
- **Offline tests (CI):** `.\venv\Scripts\python.exe -m unittest -v tests/test_ui_shell.py tests/test_offline_security.py`
- **Live DB tests:** `.\venv\Scripts\python.exe -m unittest -v tests/test_api.py`
- **Demo seed / backup:** `.\venv\Scripts\python.exe seed_demo.py` | `.\venv\Scripts\python.exe scripts\backup_local.py`

## Key Conventions & Gotchas
- **XSS-safe DOM only:** Build all UI via `static/js/dom.js` (`h()`, `mount()`). Zero `innerHTML`, `outerHTML`, `insertAdjacentHTML`, `document.write`, or inline `on*=` handlers (enforced by `tests/test_ui_shell.py`).
- **Strict CSP & offline-first:** No external CDNs; keep fonts/assets local under `static/`. Only `/api/docs` & `/api/redoc` are CSP-exempt.
- **Private file vault:** Never mount `uploads/` publicly. Serve files only via `GET /api/files/{category}/{filename}` (JWT + path-traversal check) and fetch as Blob URLs on the frontend.
- **SQL & Persian hygiene:** Always use `?` positional params via `db.py`, `NVARCHAR` + `normalize_persian()` (Arabic `ي`/`ك` → Persian `ی`/`ک`), `BIGINT` for Toman amounts, and keep `bruno/` + `inspect_queries.sql` synced when APIs/schema change.
- **Auth & secrets:** JWT lives only in `sessionStorage` (30-min idle lock); never commit or edit `.env` without explicit approval.
