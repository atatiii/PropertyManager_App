# PropertyManager_App

> A secure, RTL Persian dark-mode commercial & office property portfolio manager powered by **FastAPI**, **Microsoft SQL Server (`pyodbc`)**, and **zero-build vanilla ES Modules**.

[![CI](https://img.shields.io/github/actions/workflow/status/atatiii/PropertyManager_App/ci.yml?branch=main&label=CI)](https://github.com/atatiii/PropertyManager_App/actions/workflows/ci.yml)
[![Python](https://img.shields.io/badge/Python-3.14-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.168-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![SQL Server](https://img.shields.io/badge/SQL%20Server-ODBC%2017-CC2927?logo=microsoftsqlserver&logoColor=white)](https://www.microsoft.com/en-us/sql-server)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

---

## Key Capabilities

- **Portfolio Dashboard & 60-Day Alerts (`داشبورد و واحدها`):** Live KPIs in **Toman** (`BIGINT` 64-bit precision), overdue rent rankings, lease expiry countdowns (`<= 60` days), active legal alerts, `Ctrl + K` instant search, and a non-blocking missing-data indicator.
- **Monthly Collection Queue & 12-Month Grid (`صف وصول ماهانه` & `جدول ۱۲ ماهه اجاره`):** Jalali-month queue sorted by lease `due_day` with 1-click **"پرداخت شد"**, automatic `shortfall_toman` calculation for partial payments, and a full units × 12-month interactive matrix.
- **Iranian Legal Pipeline (`پرونده‌های قضایی`):** Tracks **1376 Act Article 2 (`ماده ۲`)** fast-track eviction eligibility (`عادی با دو شاهد` / `رسمی / کدرهگیری` without `سرقفلی`), **Article 522 (`ماده ۵۲۲`)** notice-served anchor dates, refundable **`خسارت احتمالی`** court deposits, and a **9-stage court timeline** with protected PDF attachments.
- **Renewal & Vacancy Break-Even Calculator (`ماشین‌حساب تمدید`):** Interactive deposit/rent sliders, editable conversion rate (default `3%`), expected vacancy (`0–3` months), agency commission, % property yield, and break-even months comparing staying vs. switching tenants.
- **Unit Slide-Over Vault & Printable Statements:** Inline unit/utility/lease editing, timestamped Follow-Up Log (`تماس`, `پیام`, `بازدید`, `تذکر`, `سایر`), Municipal Trade Fees (`عوارض صنفی`) CRUD, 1-click `@media print` Persian Account Statement (`صورت‌حساب اجاره‌بها`), and 4-sheet RTL `.xlsx` export.

---

## Screenshots (Fictional Demo Data)

| Dashboard & Attention Alerts | 12-Month Payment Grid |
|---|---|
| ![Dashboard](docs/screenshots/dashboard.png) | ![Payment Grid](docs/screenshots/payment-grid.png) |

| Iranian Legal Pipeline | Renewal & Vacancy Calculator |
|---|---|
| ![Legal Pipeline](docs/screenshots/legal-pipeline.png) | ![Renewal Calculator](docs/screenshots/renewal-calculator.png) |

---

## Architecture

```mermaid
flowchart LR
    Browser["Browser Dark RTL UI\n(Vanilla ES Modules + Vazirmatn)"]
    API["FastAPI Backend\n(JWT + bcrypt + 5/min/IP Rate Limit + Strict CSP)"]
    Vault["Protected File Vault\n(uploads/receipts, contracts, legal)"]
    DB[("Microsoft SQL Server\nPropertyManagerDB via Parameterized pyodbc")]

    Browser -- "HTTPS / Localhost 127.0.0.1:8001\nBearer Token in sessionStorage" --> API
    Browser -- "Authenticated fetch -> Blob URL\n(/api/files & /api/export/excel)" --> API
    API -- "UUID Filenames + Path Traversal Check\n(Never Mounted Publicly)" --> Vault
    API -- "Parameterized ? Queries\n(NVARCHAR + BIGINT Toman)" --> DB
```

---

## Architecture & Security Decisions

| Decision | Choice & Rationale |
|---|---|
| **Zero-Build Vanilla ES Modules** | `static/js/` uses native browser ES modules + modular CSS with zero Node/npm toolchain, keeping deployment a single `uvicorn` process (`.\dev.ps1`). |
| **Strict CSP & Vendored `Vazirmatn`** | `static/fonts/Vazirmatn-Variable.woff2` is served locally under `font-src 'self'` and `style-src 'self'` with zero external CDN runtime dependencies (CSP is exempted only on `/api/docs` & `/api/redoc` for Swagger UI). |
| **XSS-Safe DOM Construction** | Every database string is rendered through `dom.js` (`textContent` / allow-listed attributes). Zero `innerHTML`, `outerHTML`, `insertAdjacentHTML`, or inline `on*=` handlers exist — enforced in CI by `tests/test_ui_shell.py` and `tests/test_offline_security.py`. |
| **Unmounted `/uploads` Private Vault** | Sensitive receipts, contracts, and court PDFs are never mounted as public static files. `GET /api/files/{category}/{filename}` requires Bearer JWT, restricts categories, blocks `..` / separators via `Path.resolve().is_relative_to(...)`, and pairs with UUID upload naming (10 MB cap). |
| **`PyJWT` + `bcrypt` on Python 3.14** | Avoids legacy `passlib`/`python-jose` breakage on Python 3.14. Tokens are kept only in `sessionStorage` with a 30-minute inactivity auto-lock and 5/min/IP login brute-force rate limiting (`429`). |
| **Parameterized `pyodbc` + `NVARCHAR` + `BIGINT`** | Every SQL query uses `?` positional placeholders (`db.py`), `NVARCHAR` preserves Persian Unicode (`ی`/`ک`), and 64-bit `BIGINT` Toman columns prevent overflow on multi-billion Toman valuations. |

---

## 5-Minute Quick Start

### 1. Create Virtual Environment & Install Dependencies
```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 2. Configure Environment & Generate Admin Password Hash
```powershell
Copy-Item .env.example .env
.\venv\Scripts\python.exe scripts\hash_password.py
```
Update `.env` with your SQL Server settings, a random `JWT_SECRET_KEY`, and the generated single-quoted `ADMIN_PASSWORD_HASH='...'`.

### 3. Initialize SQL Server & Seed Fictional Demo Data
Create `PropertyManagerDB` in SQL Server, apply `PropertyManagerDB.sql`, and run the idempotent demo seeder:
```powershell
.\venv\Scripts\python.exe seed_demo.py
```

### 4. Launch the Application
```powershell
.\dev.ps1
```
- **Web UI:** http://127.0.0.1:8001/
- **OpenAPI / Swagger Docs:** http://127.0.0.1:8001/api/docs
- **API Collection:** Import `bruno/` into Bruno with the `Local` environment (`Login.bru` stores the JWT in memory via `bru.setVar`).

### 5. Local Backups & Tests
```powershell
# Export RTL Excel snapshot + zipped uploads/ into gitignored backups/
.\venv\Scripts\python.exe scripts\backup_local.py

# Run offline lint & security tests (no SQL Server required)
ruff check .
.\venv\Scripts\python.exe -m unittest -v tests/test_ui_shell.py tests/test_offline_security.py

# Run full live SQL Server integration suite
.\venv\Scripts\python.exe -m unittest -v tests/test_api.py
```
