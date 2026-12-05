"""Test sunucusu yönetimi.

İki çalışma biçimi var:
- Yerel (varsayılan): `backend/` dizininden uvicorn'u alt süreç olarak başlatır. Her sunucu
  kendi geçici SQLite dosyasıyla açılır, yani temiz seed'le başlar. Durum isteyen testler
  (haftalık sayılar, uyarlama) her biri için ayrı sunucu açar.
- Harici: `QA_BASE_URL` verilirse var olan sunucu kullanılır (ör. tünel). Bu durumda temiz
  durum isteyen testler atlanır.
"""
from __future__ import annotations

import os
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Dict, Optional

import httpx

REPO_ROOT = Path(__file__).resolve().parents[2]

DEFAULT_CODES = {
    "TEACHER_CODE": "246810",
    "PARENT_CODE": "135790",
    "INVITE_CODE": "DENIZ2026",
    "INVITE_CODE_2": "ELA2026",  # v3.1 çok öğrenci: s_demo2 ("Ela")
}


def env_code(name: str) -> str:
    return os.environ.get("QA_" + name) or os.environ.get(name) or DEFAULT_CODES[name]


def backend_dir() -> Path:
    return Path(os.environ.get("QA_BACKEND_DIR") or (REPO_ROOT / "backend")).resolve()


def backend_python() -> str:
    """Backend'in sanal ortamı varsa onu kullan, yoksa QA_BACKEND_PYTHON, yoksa bu yorumlayıcı."""
    if os.environ.get("QA_BACKEND_PYTHON"):
        return os.environ["QA_BACKEND_PYTHON"]
    bd = backend_dir()
    for cand in (bd / ".venv" / "Scripts" / "python.exe", bd / ".venv" / "bin" / "python"):
        if cand.exists():
            return str(cand)
    return sys.executable


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Server:
    def __init__(self, extra_env: Optional[Dict[str, str]] = None, frontend_dist: Optional[str] = None):
        self.port = free_port()
        self.base_url = f"http://127.0.0.1:{self.port}"
        self.tmp = tempfile.TemporaryDirectory(prefix="ols-qa-")
        self.sqlite_path = Path(self.tmp.name) / "qa.sqlite3"
        self.log_path = Path(self.tmp.name) / "server.log"
        self.env = dict(os.environ)
        # Test ortamı backend/.env dosyasından etkilenmesin diye bütün değerler açıkça verilir.
        self.env.update(
            {
                "APP_MODE": "mock",
                "SQLITE_PATH": str(self.sqlite_path),
                "APP_ORIGIN": f"{self.base_url},http://localhost:{self.port}",
                "COOKIE_SECURE": "false",
                "SESSION_SECRET": "qa-only-session-secret",
                "RATE_LIMIT_PER_MIN": "100000",
                "FRONTEND_DIST": frontend_dist or "",
                "OPENROUTER_API_KEY": "",
                # v4: mail outbox'a, demo girişi açık (yardımcı girişler için), davet bağlantısı kökü
                "MAIL_MODE": "console",
                "DEMO_MODE": "true",
                "APP_PUBLIC_URL": self.base_url,
                "RESEND_API_KEY": "",
                "PYTHONUNBUFFERED": "1",
            }
        )
        for k in DEFAULT_CODES:
            self.env[k] = env_code(k)
        if extra_env:
            self.env.update(extra_env)
        self.proc: Optional[subprocess.Popen] = None

    def start(self, timeout: float = 30.0) -> "Server":
        self._log = open(self.log_path, "wb")
        self.proc = subprocess.Popen(
            [
                backend_python(), "-m", "uvicorn", "app.main:get_app", "--factory",
                "--host", "127.0.0.1", "--port", str(self.port), "--no-access-log",
            ],
            cwd=str(backend_dir()),
            env=self.env,
            stdout=self._log,
            stderr=subprocess.STDOUT,
        )
        deadline = time.time() + timeout
        while time.time() < deadline:
            if self.proc.poll() is not None:
                raise RuntimeError("Sunucu başlamadı:\n" + self.read_log())
            try:
                r = httpx.get(self.base_url + "/api/v1/health", timeout=1.0)
                if r.status_code == 200:
                    return self
            except httpx.HTTPError:
                pass
            time.sleep(0.2)
        self.stop()
        raise RuntimeError("Sunucu zamanında yanıt vermedi:\n" + self.read_log())

    def read_log(self) -> str:
        try:
            return self.log_path.read_text(encoding="utf-8", errors="replace")
        except FileNotFoundError:
            return ""

    def stop(self) -> None:
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self.proc.kill()
        if getattr(self, "_log", None):
            self._log.close()

    def cleanup(self) -> None:
        self.stop()
        self.tmp.cleanup()


class External:
    """QA_BASE_URL ile verilen, yönetmediğimiz sunucu."""

    def __init__(self, base_url: str):
        self.base_url = base_url.rstrip("/")
        self.sqlite_path = None
        self.log_path = None

    def read_log(self) -> str:
        return ""

    def cleanup(self) -> None:
        pass
