# Security Policy & Threat Model

## Threat Model & Implemented Controls

`PropertyManager_App` is designed as a single-owner, self-hosted property portfolio and legal-case manager handling sensitive tenant contracts, payment receipts, and court filings.

1. **Localhost Network Binding**
   - `dev.ps1` binds Uvicorn exclusively to `127.0.0.1:8001` so the application is never exposed on a public or LAN interface by default. If you ever expose it remotely, place it behind a TLS-terminating reverse proxy.

2. **Authentication & Session Lifecycle (`security.py`, `routers/auth.py`, `static/js/session.js`)**
   - Passwords are verified directly with `bcrypt` (`ADMIN_PASSWORD_HASH` stored in gitignored `.env`).
   - Sessions use signed `HS256` JWTs via `PyJWT` (`JWT_EXPIRE_HOURS=12`).
   - All `/api/...` routes require `Authorization: Bearer <token>` via `get_current_owner` except `GET /api/health` and `POST /api/auth/login`.
   - Frontend tokens live exclusively in `sessionStorage` (cleared when closing the tab, clicking Lock, receiving `401`, or after 30 minutes of inactivity).

3. **Brute-Force Rate Limiting**
   - `POST /api/auth/login` enforces an in-memory per-IP sliding window allowing at most 5 failed login attempts per 60 seconds before returning `429 Too Many Requests`.

4. **Protected Private File Vault (`routers/files.py`)**
   - The `uploads/` directory (`receipts/`, `contracts/`, `legal/`) is **never** mounted as a static directory.
   - Files are served solely through authenticated `GET /api/files/{category}/{filename}` with category allow-listing, separator blocking, and `Path.resolve().is_relative_to(...)` path-traversal protection.
   - Uploads enforce an extension allow-list (`.pdf`, `.jpg`, `.jpeg`, `.png`, `.webp`), a 10 MB maximum size, and randomized UUID filenames.
   - The frontend fetches protected files and Excel exports using `Authorization: Bearer <token>` into short-lived Blob URLs (never direct `<a href>` links).

5. **Strict Content Security Policy & XSS Prevention (`main.py`, `static/js/dom.js`)**
   - Responses serve `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, `X-Frame-Options: DENY`, and a strict `Content-Security-Policy` (`default-src 'self'`, `script-src 'self'`, `style-src 'self'`, `font-src 'self'`, `object-src 'self' blob:`) using a locally vendored `Vazirmatn` font.
   - All database-sourced text in the UI is rendered exclusively via `textContent` and `dom.js` `h()` helpers — zero `innerHTML`, `outerHTML`, `insertAdjacentHTML`, `document.write`, or inline `on*=` attributes.

6. **SQL Injection Prevention (`db.py`, `routers/`)**
   - All SQL Server queries use parameterized `pyodbc` `?` placeholders; dynamic partial updates validate column names against strict allow-lists.

7. **Repository Privacy**
   - Real spreadsheets (`data/`), uploaded files (`uploads/`), private import scripts (`local_private/`), `.env`, and `backups/` are excluded via `.gitignore`.

## Reporting a Vulnerability

Please **do not** open a public GitHub issue for security vulnerabilities. Report security issues privately to the repository maintainer with steps to reproduce and affected files.
