"""Fotoğraf doğrulama ve hazırlık. Sonuç yalnız bellekte tutulur, hiçbir yere yazılmaz."""
from __future__ import annotations

import io
import warnings

from PIL import Image, ImageOps, UnidentifiedImageError

from .errors import ApiError

MAX_BYTES = 5 * 1024 * 1024
MAX_PIXELS = 40_000_000  # çözülen görüntü için üst sınır (decompression bomb koruması)
LONG_EDGE = 1024
ALLOWED = {"JPEG", "PNG", "WEBP"}


def too_large() -> ApiError:
    return ApiError(413, "PHOTO_TOO_LARGE", "Fotoğraf en fazla 5 MiB olabilir.")


def unsupported() -> ApiError:
    return ApiError(415, "PHOTO_TYPE_UNSUPPORTED", "Yalnız JPEG, PNG veya WebP fotoğraf yükleyebilirsiniz.")


def prepare_photo(data: bytes) -> bytes:
    """Gerçekten çözer, sınırları uygular, uzun kenarı 1024 px'e indirir, üst veriyi atar, JPEG döner."""
    if len(data) > MAX_BYTES:
        raise too_large()
    if not data:
        raise unsupported()
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(data)) as probe:
                if probe.format not in ALLOWED:
                    raise unsupported()
                w, h = probe.size
                if w * h > MAX_PIXELS:
                    raise too_large()
                probe.verify()
            with Image.open(io.BytesIO(data)) as img:
                img.load()
                img = ImageOps.exif_transpose(img)
                if img.mode not in ("RGB", "L"):
                    bg = Image.new("RGB", img.size, (255, 255, 255))
                    rgba = img.convert("RGBA")
                    bg.paste(rgba, mask=rgba.split()[-1])
                    img = bg
                else:
                    img = img.convert("RGB")
                img.thumbnail((LONG_EDGE, LONG_EDGE), Image.Resampling.LANCZOS)
                # Yeni bir görüntüye kopyalayarak EXIF/ICC/XMP gibi bütün üst veriyi bırakırız.
                clean = Image.new("RGB", img.size)
                clean.paste(img)
                out = io.BytesIO()
                clean.save(out, format="JPEG", quality=85, optimize=True)
                return out.getvalue()
    except ApiError:
        raise
    except (Image.DecompressionBombError, Image.DecompressionBombWarning):
        raise too_large()
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError):
        raise unsupported()
