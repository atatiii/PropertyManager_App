# PLAN.md — Phase 1 (Complete CRUD & Contract Vault) & Phase 2 (Lease Lifecycle, Renewal & History)

## 1. Scope

### In Scope
- **Phase 1 — Complete CRUD & Contract PDF Vault:**
  - **Tenants API (`routers/tenants.py`):** `GET /api/tenants` (optional `?search=`), `POST /api/tenants`, `PATCH /api/tenants/{tenant_id}`, and `DELETE /api/tenants/{tenant_id}` (blocked with `409` if referenced by any lease).
  - **Safe Unit Deletion (`routers/units.py`):** `DELETE /api/units/{unit_id}` (blocked with `409` if referenced by any lease, municipal fee, or follow-up note).
  - **Contract File Vault (`routers/leases.py`, `routers/files.py`):** `POST /api/leases/{lease_id}/contract` accepting `.pdf`, `.jpg`, `.jpeg`, `.png`, `.webp` (≤ 10 MB) saved under `uploads/contracts/`. Replacing a contract safely removes the previous file from disk; `DELETE /api/leases/{lease_id}/contract` removes the file and clears `contract_file_path`.
  - **Frontend Creation/Edit UIs:**
    - **Add Unit** modal on the Dashboard + safe Delete button for unreferenced units in the Unit Drawer.
    - **Edit Tenant** inline card in the Unit Drawer (`full_name`, `father_name`, `national_id`, `phone`, `reliability_notes`).
    - **Contract Vault** controls in the Unit Drawer (upload/replace, Blob preview via `openFilePreview`, remove).
    - **Create Legal Case** modal on the Legal Pipeline view (and quick action in the Unit Drawer) wired to existing `POST /api/legal`.
- **Phase 2 — Full Lease Lifecycle, Renewal Wizard & Lease History:**
  - **Lease Creation & Renewal API (`routers/leases.py`):**
    - `POST /api/leases` — Create a new lease for a unit (picking an existing tenant or creating a new tenant inline), blocking with `409 Conflict` if the unit already has an `active` or `legal` lease. Auto-generates 12 monthly `rent_payments` rows from `start_date_jalali` (status `"در انتظار سررسید"`, `due_date_gregorian` computed from Jalali month + clamped `due_day`, `expected_amount_toman = monthly_rent_toman`).
    - `POST /api/leases/{lease_id}/renew` — Atomically marks the old lease `renewed`, creates the new lease (defaulting `start_date_jalali` to the day after old `end_date_jalali`, pre-filling editable `prior_debt_toman` with the old lease's total arrears), and auto-generates 12 new `rent_payments` rows.
    - `GET /api/units/{unit_id}` enhancement — Return `lease_history` (all past `renewed`/`vacated` leases for that unit with tenant name & summary arrears) alongside `active_lease`.
  - **Frontend Lease Lifecycle UI:**
    - **Create New Lease** modal in the Unit Drawer (for vacant/unleased units) with existing-tenant selector + inline "مستاجر جدید" creation toggle.
    - **Renewal Wizard** modal launched from the Unit Drawer (and optionally pre-filled from the Renewal Calculator's proposed deposit/rent) with editable arrears rollover (`prior_debt_toman`), Jalali date validation, and 12-month preview summary.
    - **Lease History** collapsible card in the Unit Drawer listing past leases (`renewed`/`vacated`), with quick preview of archived contract files if present.
- **Sync & Verification:** Update `bruno/` collection, `inspect_queries.sql`, `tests/test_api.py`, and `tests/test_ui_shell.py`.

### Out of Scope (YAGNI)
- No schema migrations / DDL changes needed — all columns (`leases.contract_file_path`, `leases.prior_debt_toman`, `tenants.*`, `rent_payments.*`) already exist in `PropertyManagerDB.sql`.
- No soft-delete (`is_archived`) flags on units/tenants; history is preserved by blocking hard deletes on referenced records.
- No multi-tenant/co-tenant simultaneous active leases on a single unit.
- No automated WhatsApp/SMS sending, cash-flow charts, or expense tracking (reserved for future releases).

---

## 2. Architecture & Design Notes

### Backend Contracts
- **Shared Jalali Helpers (`routers/utils.py`):**
  - `parse_jalali_date(date_str: str) -> jdatetime.date` (validates `YYYY/MM/DD`, normalizes Persian digits).
  - `generate_12_month_schedule(start_date: jdatetime.date, due_day: int, monthly_rent_toman: int) -> list[dict]` — produces 12 entries (`month_index` 1..12, `jalali_month_label` like `"آذر 1405"`, `due_date_gregorian` clamped to month length, `expected_amount_toman`, `status="در انتظار سررسید"`).
- **Safe File Cleanup (`routers/files.py`):**
  - `delete_stored_upload(rel_path: str | None) -> None` — resolves inside `UPLOADS_ROOT`, verifies `is_relative_to`, and unlinks quietly if present (called after DB commit succeeds so failed transactions never orphan/lose files).
- **New/Updated Routers:**
  - `routers/tenants.py` (registered in `main.py` under `/api`).
  - `routers/units.py` (`DELETE /{unit_id}`, plus `lease_history` in `GET /{unit_id}`).
  - `routers/leases.py` (`POST ""`, `POST /{lease_id}/renew`, `POST /{lease_id}/contract`, `DELETE /{lease_id}/contract`).

### Frontend & RTL UI Notes
- **Strict XSS & CSP Compliance:** All new modals/forms built solely with `h()` / `mount()` from `static/js/dom.js`; zero `innerHTML` or inline handlers.
- **Modular JS:** Keep `drawer.js` lean by extracting modal builders into focused modules:
  - `static/js/unit-modal.js` (Add Unit modal)
  - `static/js/legal-modal.js` (Create Legal Case modal)
  - `static/js/lease-modal.js` (Create Lease & Renewal Wizard modals)
- **RTL & Persian Polish:** Proper ZWNJ (`\u200c`), LTR numeric/date inputs (`class="input ltr-input"`), Persian digit normalization before API submission, and Toman formatting via `format.js`.

---

## 3. Phased Milestones (Vertical Slices)

### Milestone 1.1 — Backend: Tenants CRUD, Safe Unit Delete & Contract Vault
- **Files:** `routers/tenants.py` (new), `main.py`, `routers/units.py`, `routers/files.py`, `routers/leases.py`, `tests/test_api.py`, `bruno/`
- **Verify:**
  - `.\venv\Scripts\ruff.exe check .`
  - `.\venv\Scripts\python.exe -m unittest -v tests/test_offline_security.py tests/test_ui_shell.py`
  - `.\venv\Scripts\python.exe -m unittest -v tests/test_api.py` (covering tenant CRUD, `409` on referenced unit/tenant delete, contract upload/replace/delete & disk cleanup).

### Milestone 1.2 — Frontend: Add Unit, Edit Tenant, Contract Vault & Create Legal Case UIs
- **Files:** `static/js/api.js`, `static/js/unit-modal.js` (new), `static/js/legal-modal.js` (new), `static/js/views/dashboard.js`, `static/js/views/legal.js`, `static/js/drawer.js`, `static/css/components.css`
- **Verify:**
  - `tests/test_ui_shell.py` (asset 200s + zero unsafe DOM sinks).
  - Live browser/Playwright smoke test: create unit, edit tenant inline, upload/preview/replace contract file, create legal case, delete unreferenced test unit.

### Milestone 2.1 — Backend: Lease Creation, Renewal Transaction & Lease History
- **Files:** `routers/utils.py`, `routers/leases.py`, `routers/units.py`, `tests/test_api.py`, `bruno/`, `inspect_queries.sql`
- **Verify:**
  - Unit tests for Jalali 12-month schedule edge cases (Esfand 29/30/leap year, `due_day=31`).
  - Live API tests: `POST /api/leases` (happy path + `409` duplicate active lease), `POST /api/leases/{id}/renew` (atomic status flip, editable arrears rollover, 12 new `rent_payments`), and `GET /api/units/{id}` returning `lease_history`.

### Milestone 2.2 — Frontend: Create Lease, Renewal Wizard & Lease History UI
- **Files:** `static/js/api.js`, `static/js/lease-modal.js` (new), `static/js/drawer.js`, `static/js/calculator.js`, `static/css/components.css`
- **Verify:**
  - `ruff check .` + full `unittest` suite (`test_ui_shell.py`, `test_offline_security.py`, `test_api.py`).
  - Live browser/Playwright end-to-end test: create lease for vacant unit → verify 12 payment pills appear → run Renewal Wizard (with arrears pre-fill) → verify old lease moves into Lease History and new lease + 12 months are active.
