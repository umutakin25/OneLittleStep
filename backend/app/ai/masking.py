"""Not metnindeki öğrenci adını `[çocuk]` ile maskeler.

Büyük/küçük harf (Türkçe İ/ı dahil) ve ekler ("Deniz'in", "Denizle", "DENİZ’E") yakalanır.
Ad içeren bütün sözcük maskelenir; fazla maskeleme güvenli taraftır.
"""
from __future__ import annotations

import re

MASK = "[çocuk]"

_I_VARIANTS = "iIİı"
_APOS = "'’`´"


def _char_class(ch: str) -> str:
    if ch in _I_VARIANTS:
        return "[" + _I_VARIANTS + "]"
    variants = {ch, ch.lower(), ch.upper()}
    return "[" + "".join(re.escape(v) for v in sorted(variants)) + "]"


def name_pattern(name: str) -> re.Pattern:
    core = "".join(_char_class(c) if not c.isspace() else r"\s+" for c in name.strip())
    # Önünde harf olmasın; ardından isteğe bağlı kesme işareti ve ek harfleri gelsin.
    return re.compile(rf"(?<!\w){core}(?:[{_APOS}]?\w+)?(?!\w)", re.UNICODE)


def mask_names(text: str, names: list[str], mask: str = MASK) -> str:
    for n in names:
        if n and n.strip():
            text = name_pattern(n).sub(mask, text)
    return text
