"""Canlı prova: APP_MODE=live çalışan bir sunucuda Glimmer ve Spark aşamalarını dener,
süreleri, kaynak işaretlerini ve (v5) üretilen etkinliklerin denetimini yazar.

Deterministik test değildir; çıktısı RESULTS.md'de "live gözlem" olarak ayrı raporlanır.
Anahtar bu betiğe verilmez, yalnız sunucunun ortamında durur.

Giriş (v4): varsayılan `--login demo` (sunucuda DEMO_MODE=true olmalı). `--login email --email adres`
mail kodunu sorar; kodu gelen kutundan yazarsın.

    # eski prova: sentetik fotoğraflar + iki not
    python tools/live_probe.py --base https://<tunel>
    # gerçek fotoğraf: adaylar, elenenler, renkler, tek plan
    python tools/live_probe.py --base https://<tunel> --photo ~/masa.jpg --skip-notes
    # v5: aynı masayla art arda 8 plan (hedef/yaklaşım çeşitliliği, yasak terim, malzeme, hitap)
    python tools/live_probe.py --base https://<tunel> --photo ~/masa.jpg --v5-plans 8
    # v5.1: öğretmen renk notu → Deniz true, Ela false, 3 not sonra 4. not düşer
    python tools/live_probe.py --base https://<tunel> --photo ~/renkli_masa.jpg --v5-note
    # L-3b: kapalı kalem kutusu aday olmalı
    python tools/live_probe.py --base https://<tunel> --photo ~/kalem_kutusu.jpg --pencil
"""
from __future__ import annotations

import argparse
import collections
import json
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from lib.api import Api, answers_with, ok, token_from_link, unique_email  # noqa: E402
from lib.oracle import tr_lower  # noqa: E402

PHOTOS = ["safe_table.jpg", "unsafe_table.jpg"]
NOTES = ["Bardağı önce ben gösterdim, sonra kendisi verdi.", "Bugün hiç ilgilenmedi, masadan kalktı."]
OUTCOMES = ["independent", "assisted", "not_done"]
APPROACHES = {"verbal", "model", "choice", "imitation", "play"}
COLOR_NOTE = "Bu hafta renk ayırt etme üzerine çalışın."
NEUTRAL_NOTES = [  # bir beceriye işaret etmeyen notlar (4. not kontrolü)
    "Bugün okula biraz yorgun geldi.",
    "Sabah servisle geldi, keyfi yerindeydi.",
    "Öğle arasında arkadaşlarıyla bahçeye çıktı.",
]
COLORS = ["kırmızı", "mavi", "yeşil", "sarı", "turuncu", "mor", "pembe", "siyah", "beyaz", "gri", "kahverengi"]

# Sözleşme v5 yasak terimleri; sunucunun dosyası varsa o kullanılır.
FALLBACK_TERMS = [
    "ağız", "ağza", "yut", "çiğne", "ye", "yemek", "fırlat", "tırman", "kes", "bıçak", "makas", "ocak", "sıcak",
    "kaynar", "ateş", "çakmak", "ilaç", "deterjan", "boğaz", "boyun", "bağla", "su dök", "su doldur", "sıkıştır",
    "otizm", "teşhis", "tanı", "tedavi", "terapi", "gecikme", "eksik", "bozukluk",
]
# Ekli halleri de yakalamak için ek kökler ("ağzına", "yemesin"). Fazla uyarı elle elenir, kaçırmaktan iyidir.
EXTRA_STEMS = ["ağz", "yeme", "yesin", "yer misin"]
# Yalnız bu ikisi kelimenin tamamı olarak aranır ("ye" "yeni"yi, "tanı" "tanıdık"ı yakalamasın); diğerleri kelime başı.
WHOLE_WORD = {"ye", "tanı"}
RAW_ID = re.compile(r"\b(?:m|d|g|h|gen|tpl|meth)_[a-z0-9_]+\b")
EMOJI = re.compile("[\U0001F300-\U0001FAFF☀-➿]")


def timed(fn):
    t = time.perf_counter()
    r = fn()
    return r, time.perf_counter() - t


def safety_terms() -> dict:
    """Sunucunun dosyası (`banned`: '*' ile biten kök, diğerleri tam kelime/ifade; `allowed_phrases` önce çıkarılır).
    Dosya yoksa sözleşmedeki liste. Ek olarak EXTRA_STEMS kök olarak aranır (sunucudan daha sıkı)."""
    p = ROOT.parent / "backend" / "content" / "safety_terms.v1.json"
    if p.exists():
        data = json.loads(p.read_text(encoding="utf-8"))
        rules = [(t.rstrip("*"), t.endswith("*")) for t in data["banned"]]
        allowed = list(data.get("allowed_phrases", []))
    else:
        rules = [(t, t not in WHOLE_WORD) for t in FALLBACK_TERMS]
        allowed = ["yemek kaşığı", "yemek kaşığını", "yemek kaşığıyla"]
    rules += [(t, True) for t in EXTRA_STEMS]
    return {"rules": rules, "allowed": allowed}


def forbidden_hits(text: str, terms: dict) -> list[str]:
    low = tr_lower(text)
    for a in sorted(terms["allowed"], key=len, reverse=True):
        low = low.replace(tr_lower(a), " ")
    hits = []
    for t, prefix in terms["rules"]:
        t = tr_lower(t)
        pat = rf"(?<!\w){re.escape(t)}" if prefix else rf"(?<!\w){re.escape(t)}(?!\w)"
        if re.search(pat, low) and t not in hits:
            hits.append(t)
    return hits


def addresses_parent(step: str) -> bool:
    """Veliye hitap: '…koyun', '…deyin', '…gösterin', '…alkışlayın' gibi 2. çoğul emir kipi."""
    return bool(re.search(r"\w(?:y?[ıiuü]n|y?[ıiuü]nız)\b", tr_lower(step)))


SIZE_RANK = {"small": 0, "medium": 1, "large": 2}
INSIDE = re.compile(r"içine|içinde|içerisine|(?:kutu|kab|kase|sepet)\w*\s+koy")


def _is_pair(m: dict) -> bool:
    return m["id"].endswith("_pair") or tr_lower(m.get("label") or "").startswith("iki ")


def audit_matching(pb: dict, approved: dict, low: str) -> list[str]:
    """v5.3 / V5-1: eşleştirme ve "aynısı" yalnız pair ya da adı aynı iki malzemeyle."""
    used = [approved.get(m["id"], m) for m in pb.get("materials", [])]
    labels = [tr_lower((m.get("label") or "").strip()) for m in used]
    same = any(_is_pair(m) for m in used) or len(labels) != len(set(labels))
    if (pb.get("goal_id") == "g_matching" or re.search(r"(?<!\w)aynısı", low)) and not same:
        return [f"V5-1: eşi olmayan malzemeyle eşleştirme/aynısı ({', '.join(labels)})"]
    return []


def audit_inside(pb: dict, approved: dict, low: str) -> list[str]:
    """v5.3 / V5-2: "içine koy" yalnız kap ötekinden kesin büyükse. Boyut yoksa elle bakılsın diye işaretlenir."""
    if not INSIDE.search(low):
        return []
    used = [approved.get(m["id"], m) for m in pb.get("materials", [])]
    sizes = {m.get("label"): m.get("size") for m in used}
    ranks = [SIZE_RANK.get(v) for v in sizes.values()]
    if len(used) >= 2 and all(r is not None for r in ranks):
        if max(ranks) == min(ranks):
            return [f"V5-2: içine koyma ama boyutlar eşit {sizes}"]
        return []
    labels = {tr_lower(l or "") for l in sizes}
    if any("kalem kutu" in l or "kalemlik" in l for l in labels) and any(
            k in l for l in labels for k in ("defter", "kitap", "kase", "bardak")):
        return [f"V5-2: büyük nesne kalem kutusuna konuyor olabilir {sizes}"]
    return [f"elle bak (V5-2): içine koyma var, boyut bilinmiyor {sizes}"]


def audit_plan(pb: dict, approved: dict, terms: dict) -> list[str]:
    """v5 sunucu denetiminin dışarıdan kontrolü; bulunan sorunları döner."""
    issues = []
    for k in ("title", "approach", "based_on_note"):
        if k not in pb:
            issues.append(f"{k} alanı yok")
    if pb.get("approach") not in APPROACHES:
        issues.append(f"approach geçersiz: {pb.get('approach')!r}")
    if len(pb.get("title") or "") > 50:
        issues.append(f"title 50 karakteri aşıyor: {pb.get('title')!r}")
    steps = pb.get("steps") or []
    if not 1 <= len(steps) <= 3:
        issues.append(f"adım sayısı {len(steps)}")
    if not 2 <= (pb.get("duration_min") or 0) <= 10:
        issues.append(f"duration_min {pb.get('duration_min')}")
    for m in pb.get("materials", []):
        if m["id"] not in approved:
            issues.append(f"onaylanmamış malzeme: {m['id']} {m.get('label')!r}")
    text = " ".join(steps) + " " + (pb.get("title") or "")
    for s in steps:
        if not 10 <= len(s) <= 160:
            issues.append(f"adım uzunluğu {len(s)}: {s!r}")
        if not addresses_parent(s):
            issues.append(f"veliye hitap yok gibi: {s!r}")
    hits = forbidden_hits(text, terms)
    if hits:
        issues.append(f"yasak terim: {hits}")
    if RAW_ID.search(text):
        issues.append(f"ham ID: {RAW_ID.findall(text)}")
    if re.search(r"https?://|www\.|@|[<{]", text) or EMOJI.search(text):
        issues.append("link/e-posta/<,{/emoji")
    low = tr_lower(text)
    issues += audit_matching(pb, approved, low) + audit_inside(pb, approved, low)
    have = {tr_lower(c) for c in (m.get("color") for m in approved.values()) if c}
    for c in COLORS:
        if re.search(rf"(?<!\w){c}", low) and c not in have:
            issues.append(f"malzemelerde olmayan renk: {c} (malzeme renkleri: {sorted(have) or '-'})")
    return issues


def analyze_file(api: Api, path: Path):
    ct = {".png": "image/png", ".webp": "image/webp"}.get(path.suffix.lower(), "image/jpeg")
    data = path.read_bytes()
    t = time.perf_counter()
    r = api.post("/parent/analyses", files={"photo": ("kamera" + path.suffix.lower(), data, ct)})
    return r, time.perf_counter() - t, len(data)


def print_analysis(name: str, r, dt: float, size: int) -> dict | None:
    body = r.json()
    print(f"[glimmer] {name} ({size / 1024:.0f} KB): {r.status_code} status={body.get('status')} "
          f"reason={body.get('reason_code')} {dt:.2f}s")
    if r.status_code != 200:
        print(f"  hata: {body}")
        return None
    for m in body.get("candidates", []):
        kind = "dinamik" if m["id"].startswith("d_") else "katalog"
        print(f"  aday   : {m.get('label')!r:28} id={m['id']} renk={m.get('color', '(alan yok)')} boyut={m.get('size', '-')} ({kind})")
    for e in body.get("excluded", []):
        print(f"  elenen : {e.get('label')!r:28} sebep={e.get('id')}")
    excluded_labels = {(e.get("label") or "").lower() for e in body.get("excluded", [])}
    leaked = [m for m in body.get("candidates", []) if (m.get("label") or "").lower() in excluded_labels]
    print(f"  kontrol: elenen nesne adaylarda {'VAR → HATA' if leaked else 'yok'}; "
          f"küçük/emin değil elenen sayısı={sum(1 for e in body.get('excluded', []) if e.get('id') in SMALL_IDS)}")
    return body


SMALL_IDS = {"size_small", "size_unsure"}


def print_plan(tag: str, r, dt: float) -> dict:
    pb = r.json()
    print(f"[{tag}] {r.status_code} source={pb.get('source')} goal={pb.get('goal_id')} approach={pb.get('approach')} "
          f"method={pb.get('method_id')} note={pb.get('based_on_note')} {dt:.2f}s")
    if r.status_code != 201:
        print(f"  hata: {pb}")
        return pb
    print(f"  başlık: {pb.get('title')!r}  süre={pb.get('duration_min')} dk  hedef nedeni={pb.get('goal_reason')!r}")
    print(f"  malzeme: {[m.get('label') for m in pb.get('materials', [])]}")
    for s in pb.get("steps", []):
        print(f"  adım: {s}")
    return pb


def probe_real_photo(api: Api, path: Path):
    """Gerçek fotoğraf: bulunan (aday), elenen ve süre. Reject/küçük nesne adaylara girmemeli."""
    r, dt, size = analyze_file(api, path)
    body = print_analysis(path.name, r, dt, size)
    if not body or body.get("status") != "ready" or not body.get("candidates"):
        return None
    ids = [m["id"] for m in body["candidates"]][:3]
    r, dt = timed(lambda: api.plan(body["analysis_id"], ids))
    pb = print_plan("spark plan", r, dt)
    return pb if r.status_code == 201 else None


def plan_from_photo(api: Api, path: Path, tag: str, terms: dict, exclude=None, show_analysis=False):
    r, dt_a, size = analyze_file(api, path)
    body = r.json() if r.status_code == 200 else None
    if show_analysis:
        body = print_analysis(path.name, r, dt_a, size)
    if not body or body.get("status") != "ready" or not body.get("candidates"):
        print(f"[{tag}] analiz kullanılamadı: {r.status_code} {r.json()}")
        return None, None, dt_a
    approved = {m["id"]: m for m in body["candidates"]}
    r, dt = timed(lambda: api.plan(body["analysis_id"], list(approved), exclude_method_id=exclude))
    pb = print_plan(tag, r, dt)
    if r.status_code != 201:
        return None, None, dt_a
    issues = audit_plan(pb, approved, terms)
    print(f"  denetim: {'temiz' if not issues else 'SORUN → ' + '; '.join(issues)}")
    pb["_dt"], pb["_dt_analysis"], pb["_issues"] = dt, dt_a, issues
    return pb, approved, dt_a


def run_v5_plans(api: Api, path: Path, n: int, terms: dict) -> None:
    print(f"\n== v5: aynı masayla art arda {n} plan ({path.name}) ==")
    plans = []
    for i in range(n):
        pb, _, _ = plan_from_photo(api, path, f"plan {i + 1}/{n}", terms, show_analysis=(i == 0))
        if pb is None:
            continue
        plans.append(pb)
        outcome = OUTCOMES[i % len(OUTCOMES)]
        ok(api.attempt(pb["id"], outcome=outcome), 201)
        print(f"  sonuç girildi: {outcome}")
    goals = collections.Counter(p["goal_id"] for p in plans)
    apps = collections.Counter(p.get("approach") for p in plans)
    srcs = collections.Counter(p.get("source") for p in plans)
    bad = [(i + 1, p["_issues"]) for i, p in enumerate(plans) if p["_issues"]]
    dts = [p["_dt"] for p in plans]
    print("\n-- özet --")
    print(f"plan sayısı={len(plans)}/{n}")
    print(f"hedefler ({len(goals)} farklı, en az 4 olmalı): {dict(goals)} → {'OK' if len(goals) >= 4 else 'EKSİK'}")
    print(f"yaklaşımlar ({len(apps)} farklı, v5.3: en az 4 olmalı): {dict(apps)} → {'OK' if len(apps) >= 4 else 'EKSİK'}")
    print(f"source dağılımı: {dict(srcs)}")
    if dts:
        print(f"plan süreleri: min={min(dts):.1f}s ort={sum(dts) / len(dts):.1f}s max={max(dts):.1f}s")
    print(f"denetim sorunu olan plan: {bad or 'yok'}")


def login(api: Api, args, role: str) -> Api:
    if args.login == "demo":
        r = api.demo(role)
        if r.status_code != 200:
            raise SystemExit(f"demo girişi ({role}) olmadı: {r.status_code} {r.text}. Sunucuda DEMO_MODE=true mu?")
        return api
    email = args.email if role == "parent" else args.teacher_email
    if not email:
        raise SystemExit(f"--login email için {role} adresi gerekli")
    assert api.request_code(email).status_code == 202
    code = input(f"{email} adresine gelen 6 haneli kod: ").strip()
    ok(api.verify_code(email, code))
    return api


def run_v5_note(api: Api, base: str, args, path: Path, terms: dict) -> None:
    print(f"\n== v5.1: öğretmen notu ({path.name}) ==")
    t = login(Api(base), args, "teacher")
    ok(t.post("/teacher/notes", json={"student_id": "s_demo", "text": COLOR_NOTE}), 201)
    print(f"[not] Deniz'e yazıldı: {COLOR_NOTE!r}")
    pb, approved, _ = plan_from_photo(api, path, "Deniz + renk notu", terms, show_analysis=True)
    if pb:
        colors = {m.get("color") for m in approved.values() if m.get("color")}
        if len(colors) < 2:
            print(f"  UYARI: adaylarda {len(colors)} renk var; sözleşme farklı renkte en az iki malzeme istiyor (ör. kırmızı + mavi)")
        low = tr_lower(" ".join(pb["steps"]))
        used_colors = [c for c in colors if tr_lower(c) in low]
        print(f"  beklenen: based_on_note=true, renk hedefi (g_attributes) → based_on_note={pb.get('based_on_note')} "
              f"goal={pb['goal_id']} goal_reason={pb.get('goal_reason')!r}")
        print(f"  adaylardaki renkler={sorted(colors) or '-'}; adımlarda geçen={used_colors or '-'} "
              f"→ {'OK' if pb.get('based_on_note') is True and used_colors else 'KONTROL ET'}")
        ok(api.attempt(pb["id"], outcome="assisted"), 201)

    # Ela: notu yok → false
    email = unique_email("ela-veli-canli")
    link = ok(t.invite_parent("s_demo2", email), 201)["link"]
    ela = Api(base)
    ok(ela.accept_invite(token_from_link(link), "Ela'nın Velisi (QA)"), 201)
    ok(ela.submit_onboarding(answers_with()))
    pe, _, _ = plan_from_photo(ela, path, "Ela (notsuz)", terms)
    if pe:
        print(f"  beklenen: based_on_note=false → {pe.get('based_on_note')} "
              f"{'OK' if pe.get('based_on_note') is False else 'HATA'}")

    # Deniz'e 3 tarafsız not: renk notu 4. sıraya düşer, artık Spark'a gitmemeli
    for n in NEUTRAL_NOTES:
        ok(t.post("/teacher/notes", json={"student_id": "s_demo", "text": n}), 201)
    print(f"[not] Deniz'e 3 tarafsız not daha yazıldı")
    p4, _, _ = plan_from_photo(api, path, "Deniz, renk notu 4. sırada", terms)
    if p4:
        print(f"  beklenen: based_on_note=false (renk notu artık gitmez) → {p4.get('based_on_note')} goal={p4['goal_id']} "
              f"{'OK' if p4.get('based_on_note') is False else 'KONTROL ET'}")
    t.close()
    ela.close()


def run_pencil(api: Api, path: Path) -> None:
    print(f"\n== L-3b: kapalı kalem kutusu ({path.name}) ==")
    r, dt, size = analyze_file(api, path)
    body = print_analysis(path.name, r, dt, size)
    if not body:
        return
    is_box = lambda s: any(k in tr_lower(s or "") for k in ("kalem kutu", "kalemlik"))  # noqa: E731
    cands = [m["label"] for m in body.get("candidates", []) if is_box(m.get("label"))]
    excl = [(e["label"], e["id"]) for e in body.get("excluded", []) if is_box(e.get("label"))]
    print(f"  kalem kutusu aday: {cands or '-'}; elenen: {excl or '-'} → "
          f"{'OK' if cands and not excl else 'HATA' if excl else 'model görmedi/başka ad verdi'}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True)
    ap.add_argument("--login", choices=["demo", "email"], default="demo")
    ap.add_argument("--email", help="--login email için veli adresi")
    ap.add_argument("--teacher-email", help="--login email için öğretmen adresi (--v5-note)")
    ap.add_argument("--photo", action="append", default=[], help="gerçek fotoğraf yolu (tekrarlanabilir)")
    ap.add_argument("--skip-notes", action="store_true", help="not (Spark) adımını atla")
    ap.add_argument("--v5-plans", type=int, default=0, help="ilk fotoğrafla art arda N plan (v5)")
    ap.add_argument("--v5-note", action="store_true", help="öğretmen renk notu kontrolü (v5.1)")
    ap.add_argument("--pencil", action="store_true", help="kalem kutusu kontrolü (L-3b)")
    args = ap.parse_args()
    base = args.base.rstrip("/")
    api = Api(base)
    mode = ok(api.get("/health"))["mode"]
    print(f"health.mode = {mode}")
    if mode != "live":
        print("UYARI: sunucu live modda değil; sonuçlar canlı gözlem sayılmaz.")
    login(api, args, "parent")
    terms = safety_terms()
    photos = [Path(p).expanduser() for p in args.photo]

    if args.v5_plans or args.v5_note or args.pencil:
        if not photos:
            raise SystemExit("--v5-plans / --v5-note / --pencil için --photo gerekli")
        if args.pencil:
            for p in photos:
                run_pencil(api, p)
        if args.v5_plans:
            run_v5_plans(api, photos[0], args.v5_plans, terms)
        if args.v5_note:
            run_v5_note(api, base, args, photos[-1], terms)
        return 0

    plans = []
    for p in photos:
        rc = probe_real_photo(api, p)
        if rc is not None:
            plans.append(rc)
    if photos and args.skip_notes:
        return 0
    for name in ([] if photos else PHOTOS):
        r, dt = timed(lambda: api.analyze(name, filename="kamera.jpg"))
        body = r.json()
        print(f"[glimmer] {name}: {r.status_code} status={body.get('status')} reason={body.get('reason_code')} "
              f"candidates={[m['id'] for m in body.get('candidates', [])]} excluded={[h['id'] for h in body.get('excluded', [])]} {dt:.2f}s")
        if body.get("status") == "ready" and body.get("candidates"):
            ids = [m["id"] for m in body["candidates"]][:3]
            r, dt = timed(lambda: api.plan(body["analysis_id"], ids))
            pb = print_plan("spark plan", r, dt)
            if r.status_code == 201:
                plans.append(pb)
    if not plans:
        r, dt = timed(lambda: api.plan(None, ["m_cup_pair", "m_book"]))
        pb = print_plan("spark plan, elle", r, dt)
        if r.status_code == 201:
            plans.append(pb)
    for i, note in enumerate(NOTES):
        if i >= len(plans):
            r, _ = timed(lambda: api.plan(None, ["m_cup_pair", "m_book"]))
            if r.status_code != 201:
                break
            plans.append(r.json())
        r, dt = timed(lambda: api.attempt(plans[i]["id"], note=note))
        ab = r.json()
        print(f"[spark not] {r.status_code} source={ab.get('analysis_source')} outcome={ab.get('outcome')} obs={ab.get('observations')} {dt:.2f}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
