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
            "/api/units/1/notes",
            "/api/tenants",
            "/api/payments/monthly-queue",
            "/api/payments/grid",
            "/api/legal",
            "/api/legal/1/events",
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

    def test_05_dashboard_summary_invariants(self) -> None:
        with patch.dict(os.environ, self._auth_env()):
            headers = self._get_auth_headers()
            res = self.client.get("/api/dashboard/summary", headers=headers)
            self.assertEqual(res.status_code, 200)
            data = res.json()

            for key in (
                "total_units",
                "active_leases",
                "total_deposits_toman",
                "total_monthly_rent_toman",
                "total_arrears_toman",
                "unpaid_months_count",
                "expiring_soon_count",
            ):
                self.assertIsInstance(data[key], int)
                self.assertGreaterEqual(data[key], 0)

            self.assertIn("needs_attention", data)
            needs = data["needs_attention"]
            for section in ("overdue_leases", "expiring_leases", "active_legal_cases"):
                self.assertIsInstance(needs[section], list)

            units = self.client.get("/api/units", headers=headers).json()
            grid = self.client.get("/api/payments/grid", headers=headers).json()
            active_units = [u for u in units if u["active_lease_id"] is not None]

            self.assertEqual(data["total_units"], len(units))
            self.assertEqual(data["active_leases"], len(active_units))
            self.assertEqual(data["total_deposits_toman"], sum(u["deposit_toman"] or 0 for u in active_units))
            self.assertEqual(
                data["total_monthly_rent_toman"],
                sum(u["monthly_rent_toman"] or 0 for u in active_units),
            )
            self.assertEqual(data["total_arrears_toman"], sum(u["total_arrears_toman"] or 0 for u in active_units))
            self.assertEqual(
                data["total_arrears_toman"],
                sum(item["total_arrears_toman"] for item in needs["overdue_leases"]),
            )
            self.assertEqual(
                data["unpaid_months_count"],
                sum(1 for item in grid["items"] for cell in item["cells"] if cell["status"] == "پرداخت‌نشده"),
            )
            self.assertEqual(data["expiring_soon_count"], len(needs["expiring_leases"]))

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

    def test_08_phase4_schema_and_endpoints(self) -> None:
        created_event_id: int | None = None
        created_note_id: int | None = None
        created_fee_id: int | None = None
        uploaded_paths: list[Path] = []
        orig_case: dict | None = None
        orig_lease: dict | None = None
        case_id: int | None = None
        unit_id: int | None = None

        with db.get_db() as conn:
            cols = db.fetch_all(
                conn,
                """
                SELECT TABLE_NAME, COLUMN_NAME
                FROM INFORMATION_SCHEMA.COLUMNS
                WHERE (TABLE_NAME = ? AND COLUMN_NAME IN (?, ?, ?))
                   OR (TABLE_NAME = ? AND COLUMN_NAME = ?)
                """,
                ("leases", "contract_type", "has_sarghofli", "daily_eviction_penalty_toman",
                 "legal_cases", "probable_damages_refunded"),
            )
            self.assertEqual(len(cols), 4)
            tables = db.fetch_all(
                conn,
                "SELECT TABLE_NAME FROM INFORMATION_SCHEMA.TABLES WHERE TABLE_NAME IN (?, ?)",
                ("legal_events", "follow_up_notes"),
            )
            self.assertEqual(len(tables), 2)

            orig_case = db.fetch_one(conn, "SELECT TOP 1 * FROM dbo.legal_cases ORDER BY id ASC")
            orig_unit = db.fetch_one(conn, "SELECT TOP 1 * FROM dbo.units ORDER BY id ASC")
            orig_lease = db.fetch_one(conn, "SELECT TOP 1 * FROM dbo.leases ORDER BY id ASC")
        self.assertIsNotNone(orig_case)
        self.assertIsNotNone(orig_unit)
        self.assertIsNotNone(orig_lease)
        case_id = orig_case["id"]
        unit_id = orig_unit["id"]
        lease_id = orig_lease["id"]

        with patch.dict(os.environ, self._auth_env()):
            headers = self._get_auth_headers()
            try:
                # 1. Lease legal metadata patch
                l_res = self.client.patch(
                    f"/api/leases/{lease_id}",
                    headers=headers,
                    json={
                        "contract_type": "عادی با دو شاهد",
                        "has_sarghofli": False,
                        "daily_eviction_penalty_toman": 500000,
                    },
                )
                self.assertEqual(l_res.status_code, 200)
                self.assertEqual(l_res.json()["contract_type"], "عادی با دو شاهد")
                self.assertEqual(l_res.json()["daily_eviction_penalty_toman"], 500000)

                # 2. Legal case probable_damages_refunded toggle + enriched GET /api/legal
                c_res = self.client.patch(
                    f"/api/legal/{case_id}",
                    headers=headers,
                    json={"probable_damages_refunded": True},
                )
                self.assertEqual(c_res.status_code, 200)
                self.assertTrue(bool(c_res.json()["probable_damages_refunded"]))

                legal_list = self.client.get("/api/legal", headers=headers).json()
                self.assertIn("contract_type", legal_list[0])
                self.assertIn("events_count", legal_list[0])

                # 3. Legal events CRUD + optional PDF attachment
                ev_post = self.client.post(
                    f"/api/legal/{case_id}/events",
                    headers=headers,
                    data={
                        "event_date_jalali": "1405/09/15",
                        "stage": "ثبت دادخواست",
                        "title": "رویداد تستی دادخواست",
                        "notes": "توضیح تستی",
                    },
                    files={"file": ("order.pdf", b"%PDF-1.4 test", "application/pdf")},
                )
                self.assertEqual(ev_post.status_code, 201)
                created_event_id = ev_post.json()["id"]
                rel_pdf = ev_post.json()["document_file_path"]
                self.assertTrue(rel_pdf.startswith("legal/"))
                uploaded_paths.append(Path(__file__).resolve().parent.parent / "uploads" / rel_pdf)

                ev_list = self.client.get(f"/api/legal/{case_id}/events", headers=headers)
                self.assertEqual(ev_list.status_code, 200)
                self.assertTrue(any(e["id"] == created_event_id for e in ev_list.json()))

                ev_del = self.client.delete(f"/api/legal/{case_id}/events/{created_event_id}", headers=headers)
                self.assertEqual(ev_del.status_code, 200)
                created_event_id = None

                # 4. Unit follow-up notes CRUD
                n_post = self.client.post(
                    f"/api/units/{unit_id}/notes",
                    headers=headers,
                    json={
                        "note_date_jalali": "1405/09/15",
                        "category": "تماس",
                        "content": "گزارش تستی تماس",
                    },
                )
                self.assertEqual(n_post.status_code, 201)
                created_note_id = n_post.json()["id"]

                n_list = self.client.get(f"/api/units/{unit_id}/notes", headers=headers)
                self.assertEqual(n_list.status_code, 200)
                self.assertTrue(any(n["id"] == created_note_id for n in n_list.json()))

                u_detail = self.client.get(f"/api/units/{unit_id}", headers=headers).json()
                self.assertIn("follow_up_notes", u_detail)

                n_del = self.client.delete(f"/api/units/{unit_id}/notes/{created_note_id}", headers=headers)
                self.assertEqual(n_del.status_code, 200)
                created_note_id = None

                # 5. Municipal fees CRUD
                f_post = self.client.post(
                    f"/api/units/{unit_id}/municipal-fees",
                    headers=headers,
                    json={
                        "fee_type": "عوارض تستی",
                        "jalali_year": "1405",
                        "amount_toman": 500000,
                        "status": "در انتظار پرداخت",
                    },
                )
                self.assertEqual(f_post.status_code, 201)
                created_fee_id = f_post.json()["id"]

                f_patch = self.client.patch(
                    f"/api/units/{unit_id}/municipal-fees/{created_fee_id}",
                    headers=headers,
                    json={"status": "پرداخت‌شده"},
                )
                self.assertEqual(f_patch.status_code, 200)
                self.assertEqual(f_patch.json()["status"], "پرداخت‌شده")

                f_del = self.client.delete(
                    f"/api/units/{unit_id}/municipal-fees/{created_fee_id}",
                    headers=headers,
                )
                self.assertEqual(f_del.status_code, 200)
                created_fee_id = None
            finally:
                with db.get_db() as conn:
                    cur = conn.cursor()
                    if created_event_id is not None and case_id is not None:
                        cur.execute("DELETE FROM dbo.legal_events WHERE id = ?", (created_event_id,))
                    if created_note_id is not None:
                        cur.execute("DELETE FROM dbo.follow_up_notes WHERE id = ?", (created_note_id,))
                    if created_fee_id is not None:
                        cur.execute("DELETE FROM dbo.municipal_fees WHERE id = ?", (created_fee_id,))
                    if orig_case is not None:
                        cur.execute(
                            "UPDATE dbo.legal_cases SET probable_damages_refunded = ? WHERE id = ?",
                            (1 if orig_case.get("probable_damages_refunded") else 0, orig_case["id"]),
                        )
                    if orig_lease is not None:
                        cur.execute(
                            """
                            UPDATE dbo.leases
                            SET contract_type = ?, has_sarghofli = ?, daily_eviction_penalty_toman = ?
                            WHERE id = ?
                            """,
                            (
                                orig_lease.get("contract_type"),
                                1 if orig_lease.get("has_sarghofli") else 0,
                                orig_lease.get("daily_eviction_penalty_toman", 0),
                                orig_lease["id"],
                            ),
                        )
                    cur.close()
                for up_path in uploaded_paths:
                    if up_path.is_file():
                        up_path.unlink()

    def test_09_tenants_safe_unit_delete_and_contract_vault(self) -> None:
        with patch.dict(os.environ, self._auth_env()):
            headers = self._get_auth_headers()
            uploads_root = Path(__file__).resolve().parent.parent / "uploads"
            created_tenant_id: int | None = None
            created_unit_id: int | None = None
            orig_lease_id: int | None = None
            orig_contract_path: str | None = None
            created_files: list[Path] = []

            try:
                # 1. Tenant CRUD + Arabic normalization + 409 on referenced tenant
                t_list = self.client.get("/api/tenants", headers=headers)
                self.assertEqual(t_list.status_code, 200)
                tenants = t_list.json()
                self.assertGreaterEqual(len(tenants), 1)

                referenced_tenant = next(t for t in tenants if t["leases_count"] > 0)
                del_ref_t = self.client.delete(f"/api/tenants/{referenced_tenant['id']}", headers=headers)
                self.assertEqual(del_ref_t.status_code, 409)

                t_post = self.client.post(
                    "/api/tenants",
                    headers=headers,
                    json={
                        "full_name": "علي رضايي تستي",
                        "father_name": "كريم",
                        "national_id": "0011223344",
                        "phone": "09123334455",
                        "reliability_notes": "تست اوليه",
                    },
                )
                self.assertEqual(t_post.status_code, 201)
                created_tenant = t_post.json()
                created_tenant_id = created_tenant["id"]
                self.assertEqual(created_tenant["full_name"], "علی رضایی تستی")
                self.assertEqual(created_tenant["father_name"], "کریم")

                t_search = self.client.get("/api/tenants", params={"search": "رضایی تستی"}, headers=headers)
                self.assertEqual(t_search.status_code, 200)
                self.assertTrue(any(t["id"] == created_tenant_id for t in t_search.json()))

                t_patch = self.client.patch(
                    f"/api/tenants/{created_tenant_id}",
                    headers=headers,
                    json={"phone": "09129998877", "reliability_notes": "به‌روزرسانی شد"},
                )
                self.assertEqual(t_patch.status_code, 200)
                self.assertEqual(t_patch.json()["phone"], "09129998877")

                t_del = self.client.delete(f"/api/tenants/{created_tenant_id}", headers=headers)
                self.assertEqual(t_del.status_code, 200)
                self.assertTrue(t_del.json()["deleted"])
                created_tenant_id = None

                # 2. Safe Unit delete: 409 on referenced unit, 200 on empty unit
                units = self.client.get("/api/units", headers=headers).json()
                referenced_unit = next(u for u in units if u["active_lease_id"] is not None)
                del_ref_u = self.client.delete(f"/api/units/{referenced_unit['id']}", headers=headers)
                self.assertEqual(del_ref_u.status_code, 409)

                u_post = self.client.post(
                    "/api/units",
                    headers=headers,
                    json={
                        "complex_name": "مجتمع تست حذف",
                        "unit_number": "999-TMP",
                        "floor": "اول",
                        "area_sqm": 45.5,
                    },
                )
                self.assertEqual(u_post.status_code, 201)
                created_unit_id = u_post.json()["id"]

                u_del = self.client.delete(f"/api/units/{created_unit_id}", headers=headers)
                self.assertEqual(u_del.status_code, 200)
                self.assertTrue(u_del.json()["deleted"])
                created_unit_id = None

                # 3. Contract vault: upload PDF -> replace with PNG (old PDF removed) -> delete (PNG removed)
                orig_lease_id = referenced_unit["active_lease_id"]
                lease_before = self.client.get(f"/api/leases/{orig_lease_id}", headers=headers).json()["lease"]
                orig_contract_path = lease_before.get("contract_file_path")

                up1 = self.client.post(
                    f"/api/leases/{orig_lease_id}/contract",
                    headers=headers,
                    files={"file": ("contract_v1.pdf", io.BytesIO(b"%PDF-1.4 contract v1"), "application/pdf")},
                )
                self.assertEqual(up1.status_code, 200)
                rel1 = up1.json()["contract_file_path"]
                self.assertTrue(rel1.startswith("contracts/") and rel1.endswith(".pdf"))
                file1 = uploads_root / rel1
                created_files.append(file1)
                self.assertTrue(file1.is_file())

                dl1 = self.client.get(f"/api/files/{rel1}", headers=headers)
                self.assertEqual(dl1.status_code, 200)
                self.assertTrue(dl1.content.startswith(b"%PDF-1.4"))

                up2 = self.client.post(
                    f"/api/leases/{orig_lease_id}/contract",
                    headers=headers,
                    files={"file": ("contract_v2.png", io.BytesIO(b"\x89PNG\r\n\x1a\nv2"), "image/png")},
                )
                self.assertEqual(up2.status_code, 200)
                rel2 = up2.json()["contract_file_path"]
                self.assertTrue(rel2.startswith("contracts/") and rel2.endswith(".png"))
                file2 = uploads_root / rel2
                created_files.append(file2)
                self.assertTrue(file2.is_file())
                self.assertFalse(file1.exists(), "Old contract file should be removed after replace commits")

                del_c = self.client.delete(f"/api/leases/{orig_lease_id}/contract", headers=headers)
                self.assertEqual(del_c.status_code, 200)
                self.assertIsNone(del_c.json()["contract_file_path"])
                self.assertFalse(file2.exists(), "Contract file should be removed on delete")
            finally:
                with db.get_db() as conn:
                    cur = conn.cursor()
                    if created_tenant_id is not None:
                        cur.execute("DELETE FROM dbo.tenants WHERE id = ?", (created_tenant_id,))
                    if created_unit_id is not None:
                        cur.execute("DELETE FROM dbo.units WHERE id = ?", (created_unit_id,))
                    if orig_lease_id is not None:
                        cur.execute(
                            "UPDATE dbo.leases SET contract_file_path = ? WHERE id = ?",
                            (orig_contract_path, orig_lease_id),
                        )
                    cur.close()
                for fp in created_files:
                    if fp.is_file():
                        fp.unlink()

    def test_10_lease_create_renew_and_history(self) -> None:
        with patch.dict(os.environ, self._auth_env()):
            headers = self._get_auth_headers()
            created_unit_id: int | None = None
            created_lease_id: int | None = None
            renewed_lease_id: int | None = None
            try:
                unit = self.client.post(
                    "/api/units",
                    headers=headers,
                    json={"complex_name": "مجتمع تست اجاره", "unit_number": "LEASE-TMP"},
                )
                self.assertEqual(unit.status_code, 201)
                created_unit_id = unit.json()["id"]

                created = self.client.post(
                    "/api/leases",
                    headers=headers,
                    json={
                        "unit_id": created_unit_id,
                        "tenant": {"full_name": "مستاجر تستی"},
                        "start_date_jalali": "1403/11/01",
                        "due_day": 31,
                        "monthly_rent_toman": 8000000,
                    },
                )
                self.assertEqual(created.status_code, 201)
                created_lease = created.json()["lease"]
                created_lease_id = created_lease["id"]
                self.assertEqual(len(created.json()["rent_payments"]), 12)

                duplicate = self.client.post(
                    "/api/leases",
                    headers=headers,
                    json={
                        "unit_id": created_unit_id,
                        "tenant_id": created_lease["tenant_id"],
                        "start_date_jalali": "1404/01/01",
                        "due_day": 1,
                    },
                )
                self.assertEqual(duplicate.status_code, 409)

                renewed = self.client.post(
                    f"/api/leases/{created_lease_id}/renew",
                    headers=headers,
                    json={"prior_debt_toman": 123456, "monthly_rent_toman": 9000000},
                )
                self.assertEqual(renewed.status_code, 201)
                renewed_lease_id = renewed.json()["lease"]["id"]
                self.assertEqual(renewed.json()["lease"]["prior_debt_toman"], 123456)
                self.assertEqual(len(renewed.json()["rent_payments"]), 12)

                double_renew = self.client.post(
                    f"/api/leases/{created_lease_id}/renew",
                    headers=headers,
                    json={},
                )
                self.assertEqual(double_renew.status_code, 409)

                detail = self.client.get(f"/api/units/{created_unit_id}", headers=headers)
                self.assertEqual(detail.status_code, 200)
                self.assertEqual(detail.json()["active_lease"]["id"], renewed_lease_id)
                self.assertEqual(detail.json()["lease_history"][0]["id"], created_lease_id)
            finally:
                with db.get_db() as conn:
                    cur = conn.cursor()
                    if renewed_lease_id is not None:
                        cur.execute("DELETE FROM dbo.rent_payments WHERE lease_id = ?", (renewed_lease_id,))
                        cur.execute("DELETE FROM dbo.leases WHERE id = ?", (renewed_lease_id,))
                    if created_lease_id is not None:
                        cur.execute("DELETE FROM dbo.rent_payments WHERE lease_id = ?", (created_lease_id,))
                        cur.execute("DELETE FROM dbo.leases WHERE id = ?", (created_lease_id,))
                    if created_unit_id is not None:
                        cur.execute("DELETE FROM dbo.units WHERE id = ?", (created_unit_id,))
                    cur.close()


if __name__ == "__main__":
    unittest.main()
