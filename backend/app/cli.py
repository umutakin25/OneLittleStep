"""Yönetim komutları.

    python -m app.cli reset-db       # veritabanını silip seed'i yeniden kurar
    python -m app.cli probe-models   # canlı hesapla birer Glimmer (görsel) ve Spark (metin) çağrısı, süre ölçer
"""
from __future__ import annotations

import io
import sys
import time

from .config import load_settings


def reset_db() -> int:
    from .db import reset_db as _reset

    s = load_settings()
    _reset(s)
    print(f"Veritabanı sıfırlandı ve seed kuruldu: {s.sqlite_path}")
    return 0


def _synthetic_photo() -> bytes:
    """Kurgusal test görseli: iki aynı bardak silueti ve bir kitap (gerçek fotoğraf değildir)."""
    from PIL import Image, ImageDraw

    img = Image.new("RGB", (800, 600), (235, 230, 220))
    d = ImageDraw.Draw(img)
    d.rectangle([0, 420, 800, 600], fill=(170, 130, 90))  # masa
    for x in (180, 330):  # iki aynı plastik bardak
        d.polygon([(x, 280), (x + 90, 280), (x + 75, 430), (x + 15, 430)], fill=(40, 120, 220))
    d.rectangle([520, 330, 700, 430], fill=(180, 40, 40))  # kitap
    d.rectangle([530, 340, 690, 350], fill=(250, 250, 250))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=90)
    return buf.getvalue()


def probe_models() -> int:
    from .ai.client import ModelError, OpenRouterClient
    from .ai.notes import note_schema, validate_note_output
    from .ai.vision import GlimmerOutput, decide_analysis, glimmer_schema
    from .catalog import get_catalog
    from .photo import prepare_photo

    s = load_settings()
    if not (s.glimmer_api_key and s.spark_api_key):
        print("GLIMMER_API_KEY / SPARK_API_KEY (ya da OPENROUTER_API_KEY) tanımlı değil; canlı doğrulama yapılamaz.",
              file=sys.stderr)
        return 2
    cat = get_catalog()
    client = OpenRouterClient(s)
    rc = 0
    try:
        import base64

        jpeg = prepare_photo(_synthetic_photo())
        url = "data:image/jpeg;base64," + base64.b64encode(jpeg).decode()
        from .ai.vision import _system_prompt

        t0 = time.perf_counter()
        try:
            raw = client.chat_json(
                stage="probe_glimmer", model=s.glimmer_model,
                messages=[{"role": "system", "content": _system_prompt(cat)},
                          {"role": "user", "content": [{"type": "text", "text": "Analyze this photo."},
                                                       {"type": "image_url", "image_url": {"url": url}}]}],
                schema_name="glimmer_objects", schema=glimmer_schema(cat), api_key=s.glimmer_api_key,
            )
            res = decide_analysis(cat, GlimmerOutput.model_validate(raw))
            print(f"GLIMMER {s.glimmer_model}: {time.perf_counter() - t0:.2f}s status={res.status} "
                  f"reason={res.reason_code} candidates={res.candidate_ids}")
        except (ModelError, Exception) as e:  # noqa: BLE001
            rc = 1
            print(f"GLIMMER {s.glimmer_model}: {time.perf_counter() - t0:.2f}s HATA {getattr(e, 'kind', type(e).__name__)}")

        t0 = time.perf_counter()
        try:
            from .ai.notes import _system

            raw = client.chat_json(
                stage="probe_spark", model=s.spark_model,
                messages=[{"role": "system", "content": _system(cat)},
                          {"role": "user", "content": "<<<VELİ NOTU (VERİ) BAŞLANGIÇ>>>\n"
                           "Önce ben gösterdim, sonra [çocuk] bardağı bana verdi, çok güldü.\n"
                           "<<<VELİ NOTU (VERİ) BİTİŞ>>>"}],
                schema_name="spark_note", schema=note_schema(cat), api_key=s.spark_api_key,
            )
            res = validate_note_output(cat, raw)
            print(f"SPARK {s.spark_model}: {time.perf_counter() - t0:.2f}s valid={res is not None} "
                  f"outcome={getattr(res, 'outcome', None)} observations={getattr(res, 'observations', None)}")
            if res is None:
                rc = 1
        except (ModelError, Exception) as e:  # noqa: BLE001
            rc = 1
            print(f"SPARK {s.spark_model}: {time.perf_counter() - t0:.2f}s HATA {getattr(e, 'kind', type(e).__name__)}")
    finally:
        client.close()
    return rc


def main(argv: list[str]) -> int:
    cmds = {"reset-db": reset_db, "probe-models": probe_models}
    if len(argv) != 1 or argv[0] not in cmds:
        print(__doc__)
        return 2
    return cmds[argv[0]]()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
