"""UI shell, CSP headers, static asset serving, and XSS safety checks."""

from __future__ import annotations

import re
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

import main

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"


class UIShellTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.client = TestClient(main.app)

    def test_root_serves_rtl_shell_with_csp(self) -> None:
        res = self.client.get("/")
        self.assertEqual(res.status_code, 200)
        self.assertIn("text/html", res.headers.get("content-type", ""))
        self.assertEqual(res.headers.get("x-content-type-options"), "nosniff")
        self.assertIn("default-src 'self'", res.headers.get("content-security-policy", ""))
        self.assertIn('dir="rtl"', res.text)
        self.assertIn('lang="fa"', res.text)
        self.assertNotIn("760000000", res.text)

    def test_docs_exempt_from_strict_csp(self) -> None:
        res = self.client.get("/api/docs")
        self.assertEqual(res.status_code, 200)
        self.assertNotIn("content-security-policy", {k.lower() for k in res.headers.keys()})

    def test_static_assets_return_200(self) -> None:
        for asset in (
            "/static/css/styles.css",
            "/static/css/tokens.css",
            "/static/css/base.css",
            "/static/css/layout.css",
            "/static/css/components.css",
            "/static/css/print.css",
            "/static/fonts/Vazirmatn-Variable.woff2",
            "/static/js/app.js",
            "/static/js/api.js",
            "/static/js/dom.js",
            "/static/js/calculator.js",
            "/static/js/statement.js",
            "/static/js/unit-modal.js",
            "/static/js/legal-modal.js",
            "/static/js/lease-modal.js",
            "/static/js/views/legal.js",
            "/static/js/views/calculator.js",
        ):
            res = self.client.get(asset)
            self.assertEqual(res.status_code, 200, f"Expected 200 for {asset}, got {res.status_code}")

    def test_no_unsafe_dom_sinks(self) -> None:
        unsafe_js = re.compile(r"\b(innerHTML|outerHTML|insertAdjacentHTML|document\.write)\b")
        inline_handler = re.compile(r"<[a-z][^>]*\bon[a-z]+\s*=", re.I)

        for path in list((STATIC_DIR / "js").rglob("*.js")) + [STATIC_DIR / "index.html"]:
            content = path.read_text(encoding="utf-8")
            if path.suffix == ".js":
                content = re.sub(r"//.*?$|/\*.*?\*/", "", content, flags=re.M | re.S)
            self.assertIsNone(unsafe_js.search(content), f"Unsafe DOM sink in {path}")
            if path.suffix == ".html":
                self.assertIsNone(inline_handler.search(content), f"Inline event handler in {path}")


if __name__ == "__main__":
    unittest.main()
