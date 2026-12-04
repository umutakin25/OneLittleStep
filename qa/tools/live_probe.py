"""Canlı prova: APP_MODE=live çalışan bir sunucuda iki sentetik fotoğraf ve iki notla
Glimmer ve Spark aşamalarını dener, süreleri ve kaynak işaretlerini yazar.

Deterministik test değildir; çıktısı RESULTS.md'de "live gözlem" olarak ayrı raporlanır.
Anahtar bu betiğe verilmez, yalnız sunucunun ortamında durur.

    python tools/live_probe.py --base http://127.0.0.1:8000 --parent-code <PARENT_CODE>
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


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True)
    ap.add_argument("--parent-code", required=True)
    args = ap.parse_args()
    api = Api(args.base.rstrip("/"))
    mode = ok(api.get("/health"))["mode"]
    print(f"health.mode = {mode}")
    if mode != "live":
        print("UYARI: sunucu live modda değil; sonuçlar canlı gözlem sayılmaz.")
    ok(api.login("parent", args.parent_code))
    plans = []
    for name in PHOTOS:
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
