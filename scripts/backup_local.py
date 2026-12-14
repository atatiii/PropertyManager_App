"""Daily-driver local backup CLI for PropertyManager_App.

Exports a full RTL Persian Excel workbook from SQL Server (using the shared
export builder) and archives `uploads/` into a timestamped folder under
gitignored `backups/`.
"""

from __future__ import annotations

import sys
import zipfile
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import db  # noqa: E402
from routers.export import build_portfolio_workbook  # noqa: E402


def create_local_backup() -> Path:
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_dir = PROJECT_ROOT / "backups" / f"backup_{timestamp}"
    backup_dir.mkdir(parents=True, exist_ok=True)

    xlsx_path = backup_dir / f"portfolio_{timestamp}.xlsx"
    zip_path = backup_dir / f"uploads_{timestamp}.zip"

    with db.get_db() as conn:
        wb = build_portfolio_workbook(conn)
        wb.save(xlsx_path)

    uploads_dir = PROJECT_ROOT / "uploads"
    file_count = 0
    with zipfile.ZipFile(zip_path, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        if uploads_dir.is_dir():
            for path in sorted(uploads_dir.rglob("*")):
                if path.is_file():
                    zf.write(path, arcname=path.relative_to(PROJECT_ROOT))
                    file_count += 1

    print("=== Local Backup Created ===")
    print(f"Directory : {backup_dir}")
    print(f"Workbook  : {xlsx_path}")
    print(f"Uploads   : {zip_path} ({file_count} files archived)")
    print("Security Reminder: Encrypt this backup folder (e.g., 7-Zip AES-256 or VeraCrypt) before moving off-device.")
    return backup_dir


if __name__ == "__main__":
    create_local_backup()
