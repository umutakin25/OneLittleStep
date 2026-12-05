"""Sabit sentetik test fotoğraflarını üretir (gerçek fotoğraf değildir).

Çıktılar `qa/fixtures/photos/` altına commit edilir; bu betik yalnız yeniden üretmek içindir:
    python tools/make_photos.py

Mock modda analiz sonucunu dosya adı öneki belirler; görüntü içeriği yalnız sunucunun
gerçek çözme/yeniden kodlama yolundan geçmesi içindir. Canlı provada `safe_` ve
`unsafe_` görselleri basit, tanınabilir şekiller içerir (bardak, kitap, kase / pil).
"""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw

OUT = Path(__file__).resolve().parents[1] / "fixtures" / "photos"
W, H = 800, 600


def base(color=(244, 248, 252)):
    img = Image.new("RGB", (W, H), color)
    d = ImageDraw.Draw(img)
    d.rectangle([0, 420, W, H], fill=(205, 170, 125))  # masa
    return img, d


def cup(d, x, color=(66, 137, 220)):
    d.polygon([(x, 250), (x + 90, 250), (x + 75, 420), (x + 15, 420)], fill=color, outline=(30, 43, 58))


def book(d, x):
    d.rectangle([x, 330, x + 170, 420], fill=(238, 104, 86), outline=(30, 43, 58), width=3)
    d.line([x + 10, 345, x + 160, 345], fill=(255, 255, 255), width=4)


def bowl(d, x):
    d.pieslice([x, 300, x + 180, 460], 0, 180, fill=(255, 224, 101), outline=(30, 43, 58), width=3)


def scissors(d, x):
    d.ellipse([x, 360, x + 40, 400], outline=(30, 43, 58), width=6)
    d.ellipse([x + 50, 360, x + 90, 400], outline=(30, 43, 58), width=6)
    d.line([x + 35, 365, x + 160, 300], fill=(150, 150, 160), width=7)
    d.line([x + 55, 365, x + 160, 320], fill=(150, 150, 160), width=7)


def battery(d, x):
    d.ellipse([x, 380, x + 40, 410], fill=(190, 190, 195), outline=(60, 60, 60), width=2)
    d.text((x + 14, 388), "+", fill=(0, 0, 0))


def scene(kind: str) -> Image.Image:
    img, d = base()
    if kind in ("safe", "scissors", "timeout", "invalid"):
        cup(d, 90)
        cup(d, 200)
        book(d, 340)
        bowl(d, 560)
    if kind == "scissors":
        scissors(d, 330)
    if kind == "pair":
        cup(d, 280)
        cup(d, 420)
    if kind == "unsafe":
        cup(d, 120)
        battery(d, 420)
        battery(d, 500)
    if kind == "open":
        # v3.1 yarı açık tanıma: katalog dışı nesneler (oyuncak, tahta kaşık, küçük kalem)
        d.ellipse([120, 220, 300, 330], fill=(96, 170, 90))
        d.ellipse([270, 190, 330, 240], fill=(96, 170, 90))
        d.rectangle([420, 250, 620, 270], fill=(170, 120, 70))
        d.ellipse([600, 235, 660, 285], fill=(170, 120, 70))
        d.rectangle([700, 300, 760, 308], fill=(40, 60, 160))
    if kind == "unknown":
        for i in range(12):
            d.ellipse([60 + i * 55, 200 + (i % 3) * 40, 110 + i * 55, 260 + (i % 3) * 40], fill=(120 + i * 9, 90, 160))
    d.text((12, 12), "QA sentetik gorsel / gercek fotograf degil", fill=(107, 122, 140))
    return img


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for kind in ("safe", "scissors", "pair", "unsafe", "unknown", "invalid", "timeout", "open"):
        scene(kind).save(OUT / f"{kind}_table.jpg", "JPEG", quality=85)
    # Öneksiz dosya: kamerayla çekilen "image.jpg" gibi davranmalı (safe_ ile aynı sonuç)
    scene("safe").save(OUT / "image.jpg", "JPEG", quality=85)
    # v5: gen_ öneki mock'ta safe_ ile aynı adayları döner, plan Spark'ın sabit etkinliğidir
    scene("safe").save(OUT / "gen_table.jpg", "JPEG", quality=85)
    # PNG ve WebP de kabul edilmeli
    scene("safe").save(OUT / "safe_table.png", "PNG")
    scene("safe").save(OUT / "safe_table.webp", "WEBP", quality=80)
    # Hatalı tür: GIF (desteklenmez → 415)
    scene("safe").convert("P").save(OUT / "safe_badtype.gif", "GIF")
    # Uzantısı jpg ama içeriği metin olan dosya: gerçekten çözülmediği sürece yakalanmaz (→ 415)
    (OUT / "safe_fake.jpg").write_bytes(b"Bu bir JPEG degil, duz metin.\n" * 20)
    # Hatalı boyut: geçerli küçük JPEG + EOI sonrası dolgu ile 5 MiB + 1 bayt üstü (→ 413).
    # Dolgu sıfırlardan oluştuğu için git'te birkaç KB yer tutar.
    small = OUT / "safe_table.jpg"
    data = small.read_bytes()
    (OUT / "safe_oversize.jpg").write_bytes(data + b"\x00" * (5 * 1024 * 1024 + 1 - len(data) + 1024))


if __name__ == "__main__":
    main()
