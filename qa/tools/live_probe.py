"""Canlı prova: APP_MODE=live çalışan bir sunucuda iki sentetik fotoğraf ve iki notla
Glimmer ve Spark aşamalarını dener, süreleri ve kaynak işaretlerini yazar.

Deterministik test değildir; çıktısı RESULTS.md'de "live gözlem" olarak ayrı raporlanır.
Anahtar bu betiğe verilmez, yalnız sunucunun ortamında durur.

    python tools/live_probe.py --base http://127.0.0.1:8000 --parent-code <PARENT_CODE>
    python tools/live_probe.py --base https://<tunel>.trycloudflare.com --parent-code <KOD> --photo ~/masa.jpg

`--photo` (tekrarlanabilir) gerçek bir fotoğrafı gönderir; aday/elenen nesneleri adlarıyla,
süreyi ve aday listesinde reject/küçük nesne olup olmadığını yazar (v3.1 yarı açık tanıma).
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lib.api import Api, ok  # noqa: E402

PHOTOS = ["safe_table.jpg", "unsafe_table.jpg"]
NOTES = ["Bardağı önce ben gösterdim, sonra kendisi verdi.", "Bugün hiç ilgilenmedi, masadan kalktı."]


def timed(fn):
    t = time.perf_counter()
    r = fn()
    return r, time.perf_counter() - t


SMALL_IDS = {"size_small", "size_unsure"}


def probe_real_photo(api: Api, path: Path):
    """Gerçek fotoğraf: bulunan (aday), elenen ve süre. Reject/küçük nesne adaylara girmemeli."""
    ct = {".png": "image/png", ".webp": "image/webp"}.get(path.suffix.lower(), "image/jpeg")
    data = path.read_bytes()
    t = time.perf_counter()
    r = api.post("/parent/analyses", files={"photo": ("kamera" + path.suffix.lower(), data, ct)})
    dt = time.perf_counter() - t
    body = r.json()
    print(f"[glimmer] {path.name} ({len(data) / 1024:.0f} KB): {r.status_code} status={body.get('status')} "
          f"reason={body.get('reason_code')} {dt:.2f}s")
    if r.status_code != 200:
        print(f"  hata: {body}")
        return None
    for m in body.get("candidates", []):
        kind = "dinamik" if m["id"].startswith("d_") else "katalog"
        print(f"  aday   : {m.get('label')!r:28} id={m['id']} ({kind})")
    for e in body.get("excluded", []):
        print(f"  elenen : {e.get('label')!r:28} sebep={e.get('id')}")
    excluded_labels = {(e.get("label") or "").lower() for e in body.get("excluded", [])}
    leaked = [m for m in body.get("candidates", []) if (m.get("label") or "").lower() in excluded_labels]
    print(f"  kontrol: elenen nesne adaylarda {'VAR → HATA' if leaked else 'yok'}; "
          f"küçük/emin değil elenen sayısı={sum(1 for e in body.get('excluded', []) if e.get('id') in SMALL_IDS)}")
    if body.get("status") != "ready" or not body.get("candidates"):
        return None
    ids = [m["id"] for m in body["candidates"]][:3]
    t = time.perf_counter()
    r = api.plan(body["analysis_id"], ids)
    dt = time.perf_counter() - t
    pb = r.json()
    print(f"[spark plan] {r.status_code} source={pb.get('source')} goal={pb.get('goal_id')} method={pb.get('method_id')} {dt:.2f}s")
    for s in pb.get("steps", []):
        print(f"  adım: {s}")
    return pb if r.status_code == 201 else None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True)
    ap.add_argument("--parent-code", required=True)
    ap.add_argument("--photo", action="append", default=[], help="gerçek fotoğraf yolu (tekrarlanabilir)")
    ap.add_argument("--skip-notes", action="store_true", help="not (Spark) adımını atla")
    args = ap.parse_args()
    api = Api(args.base.rstrip("/"))
    mode = ok(api.get("/health"))["mode"]
    print(f"health.mode = {mode}")
    if mode != "live":
        print("UYARI: sunucu live modda değil; sonuçlar canlı gözlem sayılmaz.")
    ok(api.login("parent", args.parent_code))
    plans = []
    for path in args.photo:
        rc = probe_real_photo(api, Path(path).expanduser())
        if rc is not None:
            plans.append(rc)
    if args.photo and args.skip_notes:
        return 0
    for name in ([] if args.photo else PHOTOS):
        r, dt = timed(lambda: api.analyze(name, filename="kamera.jpg"))
        body = r.json()
        print(f"[glimmer] {name}: {r.status_code} status={body.get('status')} reason={body.get('reason_code')} "
              f"candidates={[m['id'] for m in body.get('candidates', [])]} excluded={[h['id'] for h in body.get('excluded', [])]} {dt:.2f}s")
        if body.get("status") == "ready" and body.get("candidates"):
            ids = [m["id"] for m in body["candidates"]][:3]
            r, dt = timed(lambda: api.plan(body["analysis_id"], ids))
            pb = r.json()
            print(f"[spark plan] {r.status_code} source={pb.get('source')} goal={pb.get('goal_id')} method={pb.get('method_id')} {dt:.2f}s")
            if r.status_code == 201:
                plans.append(pb)
    if not plans:
        r, dt = timed(lambda: api.plan(None, ["m_cup_pair", "m_book"]))
        pb = r.json()
        print(f"[spark plan, elle] {r.status_code} source={pb.get('source')} goal={pb.get('goal_id')} method={pb.get('method_id')} {dt:.2f}s")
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
