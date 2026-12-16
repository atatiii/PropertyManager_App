"""Offline unit and security tests (runnable without SQL Server)."""

from __future__ import annotations

import asyncio
import io
import os
import re
import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import bcrypt
import jwt
from fastapi import HTTPException, UploadFile
from fastapi.testclient import TestClient

import main
import routers.files as files_router
import security
from routers.payments import _compute_amounts
from routers.utils import generate_12_month_schedule, parse_jalali_date

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"


class JalaliScheduleTests(unittest.TestCase):
    def test_due_day_31_clamps_across_leap_esfand_and_year_rollover(self) -> None:
        schedule = generate_12_month_schedule(parse_jalali_date("۱۴۰۳/۱۱/۰۱"), 31, 8_000_000)
        self.assertEqual([row["month_index"] for row in schedule], list(range(1, 13)))
        self.assertEqual(
            [(row["jalali_month_label"], row["due_date_gregorian"]) for row in schedule[:3]],
            [("اسفند 1403", date(2025, 3, 20)), ("فروردین 1404", date(2025, 4, 20)),
             ("اردیبهشت 1404", date(2025, 5, 21))],
        )
        self.assertEqual(schedule[-1]["jalali_month_label"], "بهمن 1404")
        self.assertTrue(all(row["expected_amount_toman"] == 8_000_000 for row in schedule))
        self.assertTrue(all(row["status"] == "در انتظار سررسید" for row in schedule))

    def test_esfand_clamps_to_29_in_common_year(self) -> None:
        for due_day in (29, 30, 31):
            with self.subTest(due_day=due_day):
                schedule = generate_12_month_schedule(parse_jalali_date("1403/12/01"), due_day, 0)
                self.assertEqual(schedule[11]["jalali_month_label"], "اسفند 1404")
                self.assertEqual(schedule[11]["due_date_gregorian"], date(2026, 3, 20))

    def test_esfand_keeps_day_30_in_a_leap_year(self) -> None:
        esfand = generate_12_month_schedule(parse_jalali_date("1403/01/01"), 30, 0)[10]
        self.assertEqual(esfand["jalali_month_label"], "اسفند 1403")
        self.assertEqual(esfand["due_date_gregorian"], date(2025, 3, 20))

    def test_parse_jalali_date_rejects_invalid_day_in_common_year(self) -> None:
        with self.assertRaises(HTTPException) as invalid:
            parse_jalali_date("۱۴۰۴/۱۲/۳۰")
        self.assertEqual(invalid.exception.status_code, 422)


class OfflineSecurityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.client = TestClient(main.app)
        cls.username = "ci_owner"
        cls.password = "OfflineTestPass!2026"
        cls.password_hash = bcrypt.hashpw(
            cls.password.encode("utf-8"),
            bcrypt.gensalt(rounds=4),
        ).decode("utf-8")
        cls.secret = "offline-test-jwt-secret-key-minimum-32-chars"

    def setUp(self) -> None:
        security.reset_rate_limiter()

    def _env(self) -> dict[str, str]:
        return {
            "ADMIN_USERNAME": self.username,
            "ADMIN_PASSWORD_HASH": self.password_hash,
            "JWT_SECRET_KEY": self.secret,
            "JWT_EXPIRE_HOURS": "12",
        }

    def test_bcrypt_password_and_owner_verification(self) -> None:
        with patch.dict(os.environ, self._env()):
            self.assertTrue(security.verify_password(self.password, self.password_hash))
            self.assertFalse(security.verify_password("wrong", self.password_hash))
            self.assertFalse(security.verify_password("", self.password_hash))
            self.assertFalse(security.verify_password(self.password, "not-a-bcrypt-hash"))
            self.assertTrue(security.verify_owner_credentials(self.username, self.password))
            self.assertFalse(security.verify_owner_credentials("other_user", self.password))

    def test_jwt_issuance_validation_and_expiry(self) -> None:
        with patch.dict(os.environ, self._env()):
            token, expires_in = security.create_access_token(self.username)
            self.assertEqual(expires_in, 12 * 3600)

            ok_res = self.client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
            self.assertEqual(ok_res.status_code, 200)
            self.assertEqual(ok_res.json(), {"username": self.username})

            # Missing header -> 401
            self.assertEqual(self.client.get("/api/auth/me").status_code, 401)

            # Tampered signature -> 401
            bad_sig = jwt.encode(
                {"sub": self.username, "exp": int((datetime.now(timezone.utc) + timedelta(hours=1)).timestamp())},
                "wrong-secret-key-padded-to-at-least-32-bytes",
                algorithm="HS256",
            )
            self.assertEqual(
                self.client.get("/api/auth/me", headers={"Authorization": f"Bearer {bad_sig}"}).status_code,
                401,
            )

            # Expired token -> 401
            expired_tok = jwt.encode(
                {"sub": self.username, "exp": int((datetime.now(timezone.utc) - timedelta(seconds=10)).timestamp())},
                self.secret,
                algorithm="HS256",
            )
            self.assertEqual(
                self.client.get("/api/auth/me", headers={"Authorization": f"Bearer {expired_tok}"}).status_code,
                401,
            )

    def test_login_per_ip_rate_limiting(self) -> None:
        with patch.dict(os.environ, self._env()):
            for _ in range(5):
                res = self.client.post(
                    "/api/auth/login",
                    json={"username": self.username, "password": "bad-password"},
                )
                self.assertEqual(res.status_code, 401)

            blocked = self.client.post(
                "/api/auth/login",
                json={"username": self.username, "password": self.password},
            )
            self.assertEqual(blocked.status_code, 429)

    def test_payment_shortfall_calculation_rules(self) -> None:
        self.assertEqual(_compute_amounts("پرداخت‌شده", 10_000_000, None, 0), (10_000_000, 0))
        self.assertEqual(_compute_amounts("پرداخت‌ناقص", 10_000_000, 4_000_000, 0), (4_000_000, 6_000_000))
        self.assertEqual(_compute_amounts("پرداخت‌ناقص", 10_000_000, 12_000_000, 0), (12_000_000, 0))
        self.assertEqual(_compute_amounts("پرداخت‌نشده", 10_000_000, 5_000_000, 0), (0, 10_000_000))
        self.assertEqual(_compute_amounts("در انتظار سررسید", 10_000_000, None, 0), (0, 0))
        self.assertEqual(_compute_amounts("در انتظار تایید", 10_000_000, None, 0), (0, 0))
        with self.assertRaises(HTTPException) as ctx:
            _compute_amounts("نامعتبر", 10_000_000, None, 0)
        self.assertEqual(ctx.exception.status_code, 400)

    def test_upload_validator_extensions_size_and_uuid(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            with patch.object(files_router, "UPLOADS_ROOT", Path(tmpdir)):
                bad_ext = UploadFile(filename="payload.exe", file=io.BytesIO(b"MZ"))
                with self.assertRaises(HTTPException) as ctx_ext:
                    asyncio.run(files_router.save_validated_upload(bad_ext, "receipts"))
                self.assertEqual(ctx_ext.exception.status_code, 400)

                empty_file = UploadFile(filename="empty.pdf", file=io.BytesIO(b""))
                with self.assertRaises(HTTPException) as ctx_empty:
                    asyncio.run(files_router.save_validated_upload(empty_file, "receipts"))
                self.assertEqual(ctx_empty.exception.status_code, 400)

                oversized = UploadFile(
                    filename="huge.pdf",
                    file=io.BytesIO(b"a" * (files_router.MAX_UPLOAD_BYTES + 1)),
                )
                with self.assertRaises(HTTPException) as ctx_size:
                    asyncio.run(files_router.save_validated_upload(oversized, "receipts"))
                self.assertEqual(ctx_size.exception.status_code, 413)

                valid = UploadFile(filename="receipt.png", file=io.BytesIO(b"\x89PNG\r\n\x1a\nok"))
                rel_path = asyncio.run(files_router.save_validated_upload(valid, "receipts"))
                self.assertRegex(rel_path, r"^receipts/[0-9a-f]{32}\.png$")
                self.assertTrue((Path(tmpdir) / rel_path).is_file())

                # delete_stored_upload rejects traversal / invalid categories and deletes valid files
                self.assertFalse(files_router.delete_stored_upload(None))
                self.assertFalse(files_router.delete_stored_upload("unknown/file.pdf"))
                self.assertFalse(files_router.delete_stored_upload("contracts/../.env"))
                self.assertFalse(files_router.delete_stored_upload("contracts/sub/file.pdf"))
                self.assertTrue(files_router.delete_stored_upload(rel_path))
                self.assertFalse((Path(tmpdir) / rel_path).is_file())
                self.assertFalse(files_router.delete_stored_upload(rel_path))

                # Contracts category accepts PDF and images
                contract_pdf = UploadFile(filename="lease.pdf", file=io.BytesIO(b"%PDF-1.4 contract"))
                contract_rel = asyncio.run(files_router.save_validated_upload(contract_pdf, "contracts"))
                self.assertRegex(contract_rel, r"^contracts/[0-9a-f]{32}\.pdf$")
                self.assertTrue(files_router.delete_stored_upload(contract_rel))

    def test_contract_replace_db_failure_preserves_old_file(self) -> None:
        import routers.leases as leases_router

        class _FailingCursor:
            def execute(self, *_args, **_kwargs) -> None:
                pass

            def close(self) -> None:
                pass

        class _FailingConn:
            def __init__(self) -> None:
                self.rolled_back = False

            def cursor(self) -> _FailingCursor:
                return _FailingCursor()

            def commit(self) -> None:
                raise RuntimeError("Simulated DB commit failure")

            def rollback(self) -> None:
                self.rolled_back = True

        with tempfile.TemporaryDirectory() as tmpdir:
            contracts_dir = Path(tmpdir) / "contracts"
            contracts_dir.mkdir(parents=True, exist_ok=True)
            old_file = contracts_dir / "existing_contract.pdf"
            old_file.write_bytes(b"%PDF-1.4 original")

            conn = _FailingConn()
            new_upload = UploadFile(filename="replacement.pdf", file=io.BytesIO(b"%PDF-1.4 replacement"))

            with (
                patch.object(files_router, "UPLOADS_ROOT", Path(tmpdir)),
                patch.object(
                    leases_router.db,
                    "fetch_one",
                    return_value={"id": 1, "contract_file_path": "contracts/existing_contract.pdf"},
                ),
            ):
                with self.assertRaises(RuntimeError):
                    asyncio.run(leases_router.upload_lease_contract(1, new_upload, conn))

            self.assertTrue(conn.rolled_back)
            self.assertTrue(old_file.is_file(), "Existing contract must survive a failed DB commit")
            self.assertEqual(list(contracts_dir.iterdir()), [old_file], "Orphan replacement file must be cleaned up")

    def test_protected_file_vault_auth_category_and_traversal(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            legal_dir = Path(tmpdir) / "legal"
            legal_dir.mkdir(parents=True, exist_ok=True)
            sample_pdf = legal_dir / "sample_doc.pdf"
            sample_pdf.write_bytes(b"%PDF-1.4 sample")

            with patch.dict(os.environ, self._env()), patch.object(files_router, "UPLOADS_ROOT", Path(tmpdir)):
                token, _ = security.create_access_token(self.username)
                headers = {"Authorization": f"Bearer {token}"}

                self.assertEqual(self.client.get("/api/files/legal/sample_doc.pdf").status_code, 401)
                self.assertEqual(
                    self.client.get("/api/files/unknown/sample_doc.pdf", headers=headers).status_code,
                    400,
                )
                self.assertIn(
                    self.client.get("/api/files/legal/..%5C.env", headers=headers).status_code,
                    (400, 404),
                )
                self.assertIn(
                    self.client.get("/api/files/legal/..%2F.env", headers=headers).status_code,
                    (400, 404),
                )
                ok = self.client.get("/api/files/legal/sample_doc.pdf", headers=headers)
                self.assertEqual(ok.status_code, 200)
                self.assertTrue(ok.content.startswith(b"%PDF-1.4"))

    def test_xss_safe_dom_rendering_across_static_files(self) -> None:
        unsafe_js = re.compile(r"\b(innerHTML|outerHTML|insertAdjacentHTML|document\.write)\b")
        for js_file in (STATIC_DIR / "js").rglob("*.js"):
            cleaned = re.sub(r"//.*?$|/\*.*?\*/", "", js_file.read_text(encoding="utf-8"), flags=re.M | re.S)
            self.assertIsNone(unsafe_js.search(cleaned), f"Unsafe DOM sink in {js_file}")


if __name__ == "__main__":
    unittest.main()
