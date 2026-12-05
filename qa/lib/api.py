"""Sözleşme v3 için ince httpx istemcisi ve doğrulama yardımcıları."""
from __future__ import annotations

from pathlib import Path
from typing import Dict, Iterable, List, Optional

import httpx

from . import oracle
from .server import env_code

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

    # oturum
    def login(self, role: str, code: str) -> httpx.Response:
        return self.post("/session", json={"role": role, "access_code": code})

    def login_teacher(self) -> "Api":
        ok(self.login("teacher", env_code("TEACHER_CODE")))
        return self

    def login_demo_parent(self) -> "Api":
        ok(self.login("parent", env_code("PARENT_CODE")))
        return self

    def register(self, name: str = "Test Veli", invite: Optional[str] = None) -> httpx.Response:
        return self.post("/parent/register", json={"invite_code": invite or env_code("INVITE_CODE"), "parent_name": name})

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


def new_parent(base_url: str, name: str = "Test Veli", answers: Optional[Dict[str, str]] = None, onboard: bool = True) -> Api:
    api = Api(base_url)
    r = api.register(name)
    ok(r, 201)
    if onboard:
        ok(api.submit_onboarding(answers or answers_with()))
    return api


def material_ids(items: List[dict]) -> List[str]:
    return [m["id"] for m in items]
