"""Yönetim komutları.

    python -m app.cli reset-db       # veritabanını silip seed'i yeniden kurar
    python -m app.cli probe-models   # canlı hesapla birer Glimmer (görsel) ve Spark (metin) çağrısı, süre ölçer
    python -m app.cli create-center --name "Merkez adı" --admin-email yonetici@ornek.com
                                     # işletmeyi oluşturur, yöneticiye kind=admin davet maili atar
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
        jpeg = prepare_photo(_synthetic_photo())
        from .ai.vision import glimmer_messages

        t0 = time.perf_counter()
        try:
            raw = client.chat_json(
                stage="probe_glimmer", model=s.glimmer_model, messages=glimmer_messages(cat, jpeg),
                schema_name="glimmer_objects", schema=glimmer_schema(cat), api_key=s.glimmer_api_key,
            )
            res = decide_analysis(cat, GlimmerOutput.model_validate(raw))
            print(f"GLIMMER {s.glimmer_model}: {time.perf_counter() - t0:.2f}s status={res.status} "
                  f"reason={res.reason_code} objects={len(raw.get('objects', []))} candidates={len(res.candidate_ids)} "
                  f"excluded={len(res.excluded)}")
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


def create_center(argv: list[str]) -> int:
    """İlk yönetici arayüzden oluşturulmaz: işletme + yönetici daveti (kind=admin)."""
    import argparse

    from .auth import create_invite, send_invite_mail
    from .db import connect, init_db, normalize_email, tx
    from .mail import make_mailer
    from .security import new_id
    from .timeutil import now_iso

    ap = argparse.ArgumentParser(prog="python -m app.cli create-center")
    ap.add_argument("--name", required=True)
    ap.add_argument("--admin-email", required=True)
    a = ap.parse_args(argv)
    name = " ".join(a.name.split())
    email = normalize_email(a.admin_email)
    if not name or "@" not in email:
        print("Geçerli bir işletme adı ve yönetici e-postası verin.", file=sys.stderr)
        return 2
    s = load_settings()
    init_db(s)
    conn = connect(s.sqlite_path)
    mailer = make_mailer(s)
    try:
        cid = new_id("c")
        with tx(conn):
            conn.execute("INSERT INTO centers (id, name, created_at) VALUES (?,?,?)", (cid, name, now_iso()))
            inv, link = create_invite(conn, s, kind="admin", center_id=cid, email=email)
        send_invite_mail(mailer, conn, inv, link)
    except Exception as e:
        print(f"İşletme oluşturulamadı: {getattr(e, 'message', type(e).__name__)}", file=sys.stderr)
        return 1
    finally:
        mailer.close()
        conn.close()
    print(f"İşletme oluşturuldu: {name} ({cid}). Yönetici daveti {email} adresine gönderildi.")
    print(f"Davet bağlantısı (7 gün, tek kullanımlık): {link}")
    return 0


def main(argv: list[str]) -> int:
    cmds = {"reset-db": reset_db, "probe-models": probe_models}
    if argv and argv[0] == "create-center":
        return create_center(argv[1:])
    if len(argv) != 1 or argv[0] not in cmds:
        print(__doc__)
        return 2
    return cmds[argv[0]]()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
