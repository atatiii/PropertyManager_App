# Changelog

All notable changes to `PropertyManager_App` are documented in this file.

## [1.0.0] - 2026-12-15

### Added
- **SQL Server Foundation:** 6-table normalized schema (`PropertyManagerDB.sql`) with `NVARCHAR` Persian Unicode support, 64-bit `BIGINT` Toman currency columns, parameterized `pyodbc` connection helper (`db.py`), Beekeeper Studio diagnostic queries (`inspect_queries.sql`), and idempotent fictional demo seeder (`seed_demo.py`).
- **Authenticated FastAPI Backend:** `PyJWT` + `bcrypt` owner authentication (`security.py`, `routers/auth.py`), 5/min/IP login rate limiting, `scripts/hash_password.py`, unmounted protected file vault (`routers/files.py`), portfolio REST routers (`dashboard`, `units`, `leases`, `payments`, `legal`, `export`), and non-PII Bruno collection (`bruno/`).
- **Dark RTL Persian UI:** Zero-build vanilla ES-module frontend (`static/`) with vendored `Vazirmatn`, strict CSP, XSS-safe `dom.js` builder, lock screen with `sessionStorage` + 30-minute auto-lock, `Ctrl + K` quick search, Dashboard KPIs & 60-day attention alerts, Unit Slide-Over Drawer, Monthly Collection Queue, and 12-Month Payment Grid.
- **Iranian Legal Pipeline & Portfolio Tools:** 9-stage Iranian court timeline (`legal_events`) with PDF attachments, 1376 Act Article 2 fast-track eviction & Article 522 notice-served badges, refundable `خسارت احتمالی` toggle, Renewal & Vacancy Break-Even Calculator, Unit Drawer Follow-Up Log (`follow_up_notes`) & Municipal Fees CRUD, and 1-click `@media print` Persian Account Statement (`صورت‌حساب اجاره‌بها`).
- **GitHub Standards, CI & Local Backup:** `requirements.txt`, `requirements-dev.txt`, `pyproject.toml` (Ruff), MIT `LICENSE`, `SECURITY.md`, GitHub PR/Issue templates, offline GitHub Actions CI (`.github/workflows/ci.yml`), `tests/test_offline_security.py`, `scripts/backup_local.py`, demo screenshots (`docs/screenshots/`), and `README.md`.
