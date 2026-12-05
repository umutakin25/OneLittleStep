"""Mail gönderimi (v4): tek arayüz, iki gerçekleme.

- console: mail sunucu loguna ve bellek içi outbox'a yazılır (`GET /test/outbox`, yalnız mock).
- resend: Resend REST API (`POST https://api.resend.com/emails`). Log'a kod ya da token yazılmaz.

Gönderim hatası çağırana sızmaz: `send` hiçbir zaman istisna fırlatmaz, log'a `mail_error` yazar
ve False döner.
"""
from __future__ import annotations

import logging
import threading
from collections import deque
from dataclasses import dataclass

import httpx

from .config import Settings
from .timeutil import now_iso

log = logging.getLogger("ols.mail")
RESEND_URL = "https://api.resend.com/emails"
OUTBOX_SIZE = 20


@dataclass(frozen=True)
class Mail:
    to: str
    subject: str
    text: str
    kind: str  # login_code | invite_admin | invite_teacher | invite_parent
    code: str | None = None
    link: str | None = None


# --- Şablonlar (Türkçe; bağlantı ve kod dışında kişisel veri yok) -------------

def login_code_mail(to: str, code: str) -> Mail:
    return Mail(
        to=to,
        subject="OneLittleStep giriş kodunuz",
        text=f"OneLittleStep giriş kodunuz: {code}. 10 dakika geçerlidir.",
        kind="login_code",
        code=code,
    )


def invite_mail(to: str, kind: str, link: str, *, center_name: str, teacher_name: str = "",
                student_label: str = "") -> Mail:
    if kind == "parent":
        subject = f"{teacher_name} sizi {student_label} için OneLittleStep'e davet etti"
    elif kind == "teacher":
        subject = f"{center_name} sizi OneLittleStep'e öğretmen olarak davet etti"
    else:
        subject = f"{center_name} için OneLittleStep yönetici davetiniz"
    text = (
        f"{subject}.\n\nDaveti kabul etmek için bağlantıyı açın (7 gün geçerlidir, tek kullanımlıktır):\n{link}\n\n"
        "Bu daveti beklemiyorsanız bu maili yok sayabilirsiniz."
    )
    return Mail(to=to, subject=subject, text=text, kind=f"invite_{kind}", link=link)


# --- Gönderiçiler ------------------------------------------------------------

class Mailer:
    def send(self, mail: Mail) -> bool:  # pragma: no cover - arayüz
        raise NotImplementedError

    def outbox(self) -> list[dict]:
        return []

    def close(self) -> None:
        pass


class ConsoleMailer(Mailer):
    def __init__(self) -> None:
        self._box: deque[dict] = deque(maxlen=OUTBOX_SIZE)
        self._lock = threading.Lock()

    def send(self, mail: Mail) -> bool:
        item = {"to": mail.to, "subject": mail.subject, "kind": mail.kind, "code": mail.code,
                "link": mail.link, "created_at": now_iso()}
        with self._lock:
            self._box.append(item)
        # Yalnız console modunda kod ve bağlantı log'a düşer (geliştirme/test).
        log.info("mail mode=console kind=%s to=%s code=%s link=%s", mail.kind, mail.to, mail.code or "-",
                 mail.link or "-")
        return True

    def outbox(self) -> list[dict]:
        with self._lock:
            return list(reversed(self._box))  # yeniden eskiye


class ResendMailer(Mailer):
    def __init__(self, api_key: str, mail_from: str, timeout_s: float = 10.0) -> None:
        self._key = api_key
        self._from = mail_from
        self._http = httpx.Client(timeout=httpx.Timeout(timeout_s))

    def send(self, mail: Mail) -> bool:
        try:
            r = self._http.post(
                RESEND_URL,
                headers={"Authorization": f"Bearer {self._key}", "Content-Type": "application/json"},
                json={"from": self._from, "to": [mail.to], "subject": mail.subject, "text": mail.text},
            )
            if r.status_code >= 400:
                log.warning("mail mode=resend kind=%s error=mail_error status=%s", mail.kind, r.status_code)
                return False
            log.info("mail mode=resend kind=%s status=%s", mail.kind, r.status_code)
            return True
        except Exception as e:  # ağ hatası kullanıcıya sızmaz
            log.warning("mail mode=resend kind=%s error=mail_error class=%s", mail.kind, type(e).__name__)
            return False

    def close(self) -> None:
        self._http.close()


def make_mailer(settings: Settings) -> Mailer:
    if settings.mail_mode == "resend" and not settings.is_mock:
        return ResendMailer(settings.resend_api_key, settings.mail_from)
    return ConsoleMailer()
