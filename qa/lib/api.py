"""Sözleşme v4 için ince httpx istemcisi ve doğrulama yardımcıları."""
from __future__ import annotations

from pathlib import Path
from typing import Dict, Iterable, List, Optional

import httpx

from . import oracle

PHOTOS = Path(__file__).resolve().parents[1] / "fixtures" / "photos"
PREFIX = "/api/v1"


def photo_path(name: str) -> Path:
    """`safe_` gibi bir önek ya da tam dosya adı alır."""
    for p in (PHOTOS / name, PHOTOS / (name + "table.jpg")):
        if p.exists():
            return p
    hits = sorted(PHOTOS.glob(name + "*"))
    if not hits:
        raise FileNotFoundError(name)
    return hits[0]


def assert_error(resp: httpx.Response, status: int, code: Optional[str] = None) -> dict:
    assert resp.status_code == status, f"{resp.request.method} {resp.request.url.path}: beklenen {status}, gelen {resp.status_code}: {resp.text[:400]}"
    body = resp.json()
    assert set(body) == {"error"}, f"Hata gövdesi biçimi yanlış: {body}"
    err = body["error"]
    assert isinstance(err.get("code"), str) and err["code"], body
    assert isinstance(err.get("message"), str) and err["message"].strip(), body
    if code is not None:
        assert err["code"] == code, f"beklenen kod {code}, gelen {err['code']}"
    return err


def ok(resp: httpx.Response, status: int = 200) -> dict:
    assert resp.status_code == status, f"{resp.request.method} {resp.request.url.path}: beklenen {status}, gelen {resp.status_code}: {resp.text[:400]}"
    return resp.json() if resp.content else {}


class Api:
    def __init__(self, base_url: str, origin: Optional[str] = None):
        self.base_url = base_url
        headers = {"Origin": origin} if origin else {}
        self.c = httpx.Client(base_url=base_url + PREFIX, timeout=30.0, headers=headers)

    def close(self) -> None:
        self.c.close()

    # ham istekler
    def get(self, path, **kw):
        return self.c.get(path, **kw)

    def post(self, path, **kw):
        return self.c.post(path, **kw)

    def delete(self, path, **kw):
        return self.c.delete(path, **kw)

    # oturum (sözleşme v4: e-posta kodu, davet, demo girişi)
    def demo(self, account: str) -> httpx.Response:
        return self.post("/auth/demo", json={"account": account})

    def login_admin(self) -> "Api":
        ok(self.demo("admin"))
        return self

    def login_teacher(self) -> "Api":
        ok(self.demo("teacher"))
        return self

    def login_demo_parent(self) -> "Api":
        ok(self.demo("parent"))
        return self

    def request_code(self, email: str) -> httpx.Response:
        return self.post("/auth/request-code", json={"email": email})

    def verify_code(self, email: str, code: str) -> httpx.Response:
        return self.post("/auth/verify-code", json={"email": email, "code": code})

    def outbox(self) -> List[dict]:
        return ok(self.get("/test/outbox"))["mails"]

    def last_mail(self, email: str, field: str) -> Optional[str]:
        """Outbox'ta bu adrese giden, `field` (code/link) dolu en yeni mail."""
        mails = [m for m in self.outbox() if m.get("to", "").lower() == email.lower() and m.get(field)]
        if not mails:
            return None
        return max(mails, key=lambda m: m.get("created_at") or "")[field]

    def login_email(self, email: str) -> httpx.Response:
        assert self.request_code(email).status_code == 202
        code = self.last_mail(email, "code")
        assert code, f"outbox'ta {email} için kod yok"
        return self.verify_code(email, code)

    def invite_parent(self, student_id: str, email: str) -> httpx.Response:
        return self.post(f"/teacher/students/{student_id}/invites", json={"email": email})

    def invite_teacher(self, email: str) -> httpx.Response:
        return self.post("/admin/invites", json={"email": email})

    def invite_info(self, token: str) -> httpx.Response:
        return self.get(f"/invites/{token}")

    def accept_invite(self, token: str, name: str) -> httpx.Response:
        return self.post(f"/invites/{token}/accept", json={"name": name})

    def register(self, name: str = "Test Veli", student_id: str = "s_demo", email: Optional[str] = None) -> httpx.Response:
        """v4: Elif Hanım (demo öğretmen) bu öğrenci için davet oluşturur, bu istemci daveti kabul eder."""
        email = email or unique_email("veli")
        self.registered_email = email
        t = Api(self.base_url).login_teacher()
        try:
            inv = ok(t.invite_parent(student_id, email), 201)
        finally:
            t.close()
        return self.accept_invite(token_from_link(inv["link"]), name)

    def logout(self) -> httpx.Response:
        return self.delete("/session")

    # ön tanıma
    def onboarding(self) -> dict:
        return ok(self.get("/parent/onboarding"))

    def submit_onboarding(self, answers: Dict[str, str], consent=True) -> httpx.Response:
        body = {"answers": [{"question_id": k, "value": v} for k, v in answers.items()]}
        if consent is not None:
            body["consent"] = consent
        return self.post("/parent/onboarding", json=body)

    def home(self) -> dict:
        return ok(self.get("/parent/home"))

    # fotoğraf / plan / sonuç
    def analyze(self, photo: str, headers=None, filename: Optional[str] = None, content_type: Optional[str] = None) -> httpx.Response:
        p = photo_path(photo)
        ct = content_type or {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp"}.get(p.suffix.lower(), "application/octet-stream")
        with open(p, "rb") as f:
            return self.post("/parent/analyses", files={"photo": (filename or p.name, f.read(), ct)}, headers=headers or {})

    def plan(self, analysis_id, material_ids: Iterable[str], exclude_method_id=None, confirmed=True, headers=None) -> httpx.Response:
        return self.post(
            "/parent/plans",
            json={
                "analysis_id": analysis_id,
                "material_ids": list(material_ids),
                "confirmed": confirmed,
                "exclude_method_id": exclude_method_id,
            },
            headers=headers or {},
        )

    def photo_plan(self, prefix: str = "safe_", exclude_method_id=None, headers=None) -> dict:
        a = ok(self.analyze(prefix))
        assert a["status"] == "ready", a
        ids = [m["id"] for m in a["candidates"]][:3]
        return ok(self.plan(a["analysis_id"], ids, exclude_method_id, headers=headers), 201)

    def attempt(self, plan_id: str, outcome: Optional[str] = None, note: Optional[str] = None, headers=None) -> httpx.Response:
        body: dict = {"plan_id": plan_id}
        if outcome is not None:
            body["outcome"] = outcome
        if note is not None:
            body["note"] = note
        return self.post("/parent/attempts", json=body, headers=headers or {})

    def dashboard(self) -> dict:
        return ok(self.get("/teacher/dashboard"))


DEMO_EMAILS = {"admin": "yonetici@demo.test", "teacher": "elif@demo.test", "parent": "ayse@demo.test"}
OTHER_EMAILS = {"admin": "diger-yonetici@demo.test", "teacher": "diger@demo.test"}
_seq = 0


def unique_email(prefix: str = "test") -> str:
    global _seq
    import os
    import time
    _seq += 1
    return f"{prefix}-{os.getpid()}-{int(time.time() * 1000) % 10**8}-{_seq}@qa.test"


def token_from_link(link: str) -> str:
    """`{APP_PUBLIC_URL}/davet/{token}` → token."""
    assert link and "/davet/" in link, f"davet bağlantısı beklenen biçimde değil: {link!r}"
    return link.rstrip("/").rsplit("/davet/", 1)[1].split("?")[0]


def demo_student(dashboard: dict) -> dict:
    return next(s for s in dashboard["students"] if s["id"] == "s_demo")


def answers_with(one_step: str = "sometimes", matching: str = "sometimes", **over) -> Dict[str, str]:
    """Bütün sorulara geçerli cevap üretir; hedef sorularını parametreyle ayarlar."""
    base = {}
    for q in oracle.onboarding()["questions"]:
        base[q["id"]] = q["options"][0]["value"]
    base["q_one_step"] = one_step
    base["q_matching"] = matching
    base.update(over)
    return base


def new_parent(base_url: str, name: str = "Test Veli", answers: Optional[Dict[str, str]] = None, onboard: bool = True,
               student_id: str = "s_demo") -> Api:
    api = Api(base_url)
    r = api.register(name, student_id=student_id)
    ok(r, 201)
    if onboard:
        ok(api.submit_onboarding(answers or answers_with()))
    return api


def register_and_onboard(base_url: str, name: str = "Test Veli", student_id: str = "s_demo") -> Api:
    """Davetle kaydolup ön tanımayı bitiren veli; adresi `registered_email`de."""
    return new_parent(base_url, name=name, student_id=student_id)


def material_ids(items: List[dict]) -> List[str]:
    return [m["id"] for m in items]
