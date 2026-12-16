"""Start PropertyManager quietly from the Windows desktop shortcut."""

from __future__ import annotations

import ctypes
import json
import subprocess
import time
import urllib.request
import webbrowser
from pathlib import Path


ROOT = Path(__file__).resolve().parent
URL = "http://127.0.0.1:8001/"
OPENAPI_URL = URL + "openapi.json"
LOG_FILE = ROOT / "property_manager_start.log"


def is_ready(timeout: float = 1) -> bool:
    try:
        with urllib.request.urlopen(OPENAPI_URL, timeout=timeout) as response:
            schema = json.load(response)
            return schema.get("info", {}).get("title") == "PropertyManager API"
    except (OSError, ValueError, AttributeError):
        return False


def main() -> int:
    if is_ready(timeout=0.25):
        webbrowser.open(URL)
        return 0

    python = ROOT / "venv" / "Scripts" / "python.exe"
    if not python.is_file():
        raise RuntimeError("The virtual environment is missing. See the Quick Start in README.md.")

    with LOG_FILE.open("a", encoding="utf-8") as log:
        log.write(f"Starting PropertyManager at {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
        server = subprocess.Popen(
            [str(python), "-m", "uvicorn", "main:app", "--host", "127.0.0.1", "--port", "8001"],
            cwd=ROOT,
            stdout=log,
            stderr=subprocess.STDOUT,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )

    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        if is_ready():
            webbrowser.open(URL)
            return 0
        if server.poll() is not None:
            raise RuntimeError(f"The server exited with code {server.returncode}. See {LOG_FILE}")
        time.sleep(0.3)

    raise RuntimeError(f"The server did not respond within 20 seconds. See {LOG_FILE}")


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, RuntimeError) as error:
        ctypes.windll.user32.MessageBoxW(None, str(error), "Property Manager", 0x10)
        raise SystemExit(1) from error
