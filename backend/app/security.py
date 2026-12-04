"""Kod hash'leme, oturum belirteci ve basit hız sınırı."""
from __future__ import annotations

import hashlib
import hmac
import secrets
import threading
import time
from collections import defaultdict, deque


def hmac_hash(secret: str, kind: str, value: str) -> str:
    """Kod ve belirteçleri SESSION_SECRET ile HMAC-SHA256 olarak saklar (düz hali tutulmaz)."""
    msg = f"{kind}:{value}".encode()
    return hmac.new(secret.encode(), msg, hashlib.sha256).hexdigest()


def new_token() -> str:
    return secrets.token_urlsafe(32)


def new_id(prefix: str) -> str:
    return f"{prefix}_{secrets.token_urlsafe(12)}"


def new_access_code() -> str:
    return f"{secrets.randbelow(1_000_000):06d}"


def same(a: str, b: str) -> bool:
    return hmac.compare_digest(a.encode(), b.encode())


class RateLimiter:
    """Bellek içi kayan pencere. Anahtar: (kova, istemci)."""

    def __init__(self, limit: int, window_s: float = 60.0):
        self.limit = limit
        self.window = window_s
        self._hits: dict[tuple[str, str], deque] = defaultdict(deque)
        self._lock = threading.Lock()

    def hit(self, bucket: str, client: str) -> float | None:
        """İzin varsa None, yoksa saniye cinsinden bekleme süresi döner."""
        now = time.monotonic()
        key = (bucket, client)
        with self._lock:
            q = self._hits[key]
            while q and now - q[0] > self.window:
                q.popleft()
            if len(q) >= self.limit:
                return max(1.0, self.window - (now - q[0]))
            q.append(now)
            return None

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()
