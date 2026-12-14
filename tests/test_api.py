"""Automated FastAPI TestClient verification suite for PropertyManager_App."""

from __future__ import annotations

import io
import os
import unittest
from pathlib import Path
from unittest.mock import patch

import bcrypt
import openpyxl
from fastapi.testclient import TestClient

import db
import main
import security


class PropertyManagerAPITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.client = TestClient(main.app)
        cls.test_username = "test_owner"
        cls.test_password = "TestOnlyPassword!2026"
        cls.test_hash = bcrypt.hashpw(
            cls.test_password.encode("utf-8"),
            bcrypt.gensalt(rounds=4),
        ).decode("utf-8")

    def setUp(self) -> None:
        security.reset_rate_limiter()

    def _auth_env(self) -> dict[str, str]:
        return {
            "ADMIN_USERNAME": self.test_username,
            "ADMIN_PASSWORD_HASH": self.test_hash,
            "JWT_SECRET_KEY": os.getenv("JWT_SECRET_KEY", "test-secret-key-for-unit-tests"),
            "JWT_EXPIRE_HOURS": "12",
        }

    def _get_auth_headers(self) -> dict[str, str]:
        with patch.dict(os.environ, self._auth_env()):
            res = self.client.post(
                "/api/auth/login",
                json={"username": self.test_username, "password": self.test_password},
            )
            self.assertEqual(res.status_code, 200)
            token = res.json()["access_token"]
            return {"Authorization": f"Bearer {token}"}

    def test_01_public_health_endpoint(self) -> None:
        res = self.client.get("/api/health")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json(), {"status": "ok", "database": "connected"})

    def test_02_unauthenticated_routes_return_401(self) -> None:
        for path in (
            "/api/auth/me",
            "/api/dashboard/summary",
            "/api/files/legal/test.pdf",
            "/api/units",
            "/api/payments/monthly-queue",
            "/api/payments/grid",
            "/api/legal",
            "/api/export/excel",
        ):
            res = self.client.get(path)
            self.assertEqual(res.status_code, 401, f"Expected 401 for {path}, got {res.status_code}")

    def test_03_uploads_not_mounted_publicly(self) -> None:
        res = self.client.get("/uploads/legal/test.pdf")
        self.assertEqual(res.status_code, 404)

    def test_04_login_success_bad_password_and_rate_limit(self) -> None:
        with patch.dict(os.environ, self._auth_env()):
            # Valid login
            ok_res = self.client.post(
                "/api/auth/login",
                json={"username": self.test_username, "password": self.test_password},
            )
            self.assertEqual(ok_res.status_code, 200)
            body = ok_res.json()
            self.assertEqual(body["token_type"], "bearer")
            self.assertTrue(body["access_token"])
            self.assertGreater(body["expires_in"], 0)

            # /api/auth/me with issued token
            me_res = self.client.get(
                "/api/auth/me",
                headers={"Authorization": f"Bearer {body['access_token']}"},
            )
            self.assertEqual(me_res.status_code, 200)
            self.assertEqual(me_res.json(), {"username": self.test_username})

            # 5 failed logins -> 401, 6th -> 429
            for _ in range(5):
                bad_res = self.client.post(
                    "/api/auth/login",
                    json={"username": self.test_username, "password": "wrong-password"},
                )
                self.assertEqual(bad_res.status_code, 401)

            locked_res = self.client.post(
                "/api/auth/login",
                json={"username": self.test_username, "password": self.test_password},
            )
            self.assertEqual(locked_res.status_code, 429)

    def test_05_dashboard_summary_exact_totals(self) -> None:
        with patch.dict(os.environ, self._auth_env()):
            headers = self._get_auth_headers()
            res = self.client.get("/api/dashboard/summary", headers=headers)
            self.assertEqual(res.status_code, 200)
            data = res.json()
            self.assertEqual(data["total_units"], 8)
            self.assertEqual(data["active_leases"], 8)
            self.assertEqual(data["total_deposits_toman"], 760000000)
            self.assertEqual(data["total_monthly_rent_toman"], 86000000)
            self.assertEqual(data["total_arrears_toman"], 74500000)
            self.assertIn("needs_attention", data)
            self.assertIn("overdue_leases", data["needs_attention"])
            self.assertIn("expiring_leases", data["needs_attention"])
            self.assertIn("active_legal_cases", data["needs_attention"])

    def test_06_units_leases_payments_legal_and_export_reads(self) -> None:
        with patch.dict(os.environ, self._auth_env()):
            headers = self._get_auth_headers()

            units_res = self.client.get("/api/units", headers=headers)
            self.assertEqual(units_res.status_code, 200)
            units = units_res.json()
            self.assertEqual(len(units), 8)

            unit_detail_res = self.client.get(f"/api/units/{units[0]['id']}", headers=headers)
            self.assertEqual(unit_detail_res.status_code, 200)
            self.assertEqual(len(unit_detail_res.json()["rent_payments"]), 12)

            lease_id = units[0]["active_lease_id"]
            lease_res = self.client.get(f"/api/leases/{lease_id}", headers=headers)
            self.assertEqual(lease_res.status_code, 200)
            self.assertEqual(len(lease_res.json()["rent_payments"]), 12)

            queue_res = self.client.get("/api/payments/monthly-queue?jalali_month=1405/09", headers=headers)
            self.assertEqual(queue_res.status_code, 200)
            self.assertGreater(queue_res.json()["count"], 0)

            grid_res = self.client.get("/api/payments/grid", headers=headers)
            self.assertEqual(grid_res.status_code, 200)
            grid_data = grid_res.json()
            self.assertEqual(grid_data["count"], 8)
            for item in grid_data["items"]:
                self.assertEqual(len(item["cells"]), 12)

            legal_res = self.client.get("/api/legal", headers=headers)
            self.assertEqual(legal_res.status_code, 200)
            self.assertGreaterEqual(len(legal_res.json()), 1)

            export_res = self.client.get("/api/export/excel", headers=headers)
            self.assertEqual(export_res.status_code, 200)
            wb = openpyxl.load_workbook(io.BytesIO(export_res.content))
            self.assertEqual(
                wb.sheetnames,
                ["خلاصه داشبورد", "واحدها و قراردادها", "پرداخت‌های ۱۲ ماهه", "پرونده‌های حقوقی"],
            )

    def test_07_unit_create_patch_payment_shortfall_and_vault_roundtrip(self) -> None:
        created_unit_id: int | None = None
        uploaded_paths: list[Path] = []
        original_payment: dict | None = None

        with patch.dict(os.environ, self._auth_env()):
            headers = self._get_auth_headers()
            try:
                # Create & Patch unit
                create_res = self.client.post(
                    "/api/units",
                    headers=headers,
                    json={
                        "complex_name": "مجتمع تست واحد",
                        "unit_number": "TEST-901",
                        "floor": "1",
                        "notes": "ایجاد تستی",
                    },
                )
                self.assertEqual(create_res.status_code, 201)
                created_unit_id = create_res.json()["id"]

                patch_res = self.client.patch(
                    f"/api/units/{created_unit_id}",
                    headers=headers,
                    json={"area_sqm": 42.5, "estimated_price_per_sqm": 100000000},
                )
                self.assertEqual(patch_res.status_code, 200)
                self.assertEqual(patch_res.json()["estimated_price_per_sqm"], 100000000)

                # Snapshot payment 1, patch to partial, verify shortfall, then upload & retrieve receipt
                with db.get_db() as conn:
                    original_payment = db.fetch_one(conn, "SELECT TOP 1 * FROM dbo.rent_payments ORDER BY id ASC")
                self.assertIsNotNone(original_payment)
                pid = original_payment["id"]
                expected = int(original_payment["expected_amount_toman"])

                p_patch = self.client.patch(
                    f"/api/payments/{pid}",
                    headers=headers,
                    json={"status": "پرداخت‌ناقص", "paid_amount_toman": 1000000},
                )
                self.assertEqual(p_patch.status_code, 200)
                self.assertEqual(p_patch.json()["shortfall_toman"], max(0, expected - 1000000))

                # Reject bad extension
                bad_up = self.client.post(
                    f"/api/payments/{pid}/receipt",
                    headers=headers,
                    files={"file": ("malware.exe", b"MZ", "application/octet-stream")},
                )
                self.assertEqual(bad_up.status_code, 400)

                # Valid receipt upload + protected download + traversal block
                ok_up = self.client.post(
                    f"/api/payments/{pid}/receipt",
                    headers=headers,
                    files={"file": ("receipt.png", b"\x89PNG\r\n\x1a\ntest", "image/png")},
                )
                self.assertEqual(ok_up.status_code, 200)
                rel_path = ok_up.json()["receipt_file_path"]
                uploaded_paths.append(Path(__file__).resolve().parent.parent / "uploads" / rel_path)

                dl_res = self.client.get(f"/api/files/{rel_path}", headers=headers)
                self.assertEqual(dl_res.status_code, 200)
                self.assertTrue(dl_res.content.startswith(b"\x89PNG"))

                trav_res = self.client.get("/api/files/legal/..%5C.env", headers=headers)
                self.assertIn(trav_res.status_code, (400, 404))
            finally:
                with db.get_db() as conn:
                    cur = conn.cursor()
                    if original_payment is not None:
                        cur.execute(
                            """
                            UPDATE dbo.rent_payments
                            SET status = ?, paid_amount_toman = ?, shortfall_toman = ?,
                                paid_date_jalali = ?, receipt_file_path = ?, notes = ?
                            WHERE id = ?
                            """,
                            (
                                original_payment["status"],
                                original_payment["paid_amount_toman"],
                                original_payment["shortfall_toman"],
                                original_payment["paid_date_jalali"],
                                original_payment["receipt_file_path"],
                                original_payment["notes"],
                                original_payment["id"],
                            ),
                        )
                    if created_unit_id is not None:
                        cur.execute("DELETE FROM dbo.units WHERE id = ?", (created_unit_id,))
                    cur.close()
                for up_path in uploaded_paths:
                    if up_path.is_file():
                        up_path.unlink()


if __name__ == "__main__":
    unittest.main()
