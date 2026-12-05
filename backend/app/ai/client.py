"""Tek OpenRouter istemcisi. Mock modda hiç oluşturulmaz, dış ağ çağrısı olmaz.

Model gövdesi ve istek içeriği loglanmaz; yalnız aşama, süre ve hata sınıfı.
"""
from __future__ import annotations

import json
import logging
import re
import time
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout

import httpx

from ..config import Settings

log = logging.getLogger("ols.model")


class ModelError(Exception):
    """Model çağrısı başarısız: kind = timeout | unauthorized | http | network | invalid."""

    def __init__(self, kind: str):
        super().__init__(kind)
        self.kind = kind


_FENCE = re.compile(r"^\s*```(?:json)?\s*|\s*```\s*$", re.IGNORECASE)


def parse_json_content(content: str) -> dict:
    text = _FENCE.sub("", content or "").strip()
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")
        if start < 0 or end <= start:
            raise ModelError("invalid")
        try:
            data = json.loads(text[start : end + 1])
        except json.JSONDecodeError:
            raise ModelError("invalid")
    if not isinstance(data, dict):
        raise ModelError("invalid")
    return data


class OpenRouterClient:
    def __init__(self, settings: Settings):
        self.settings = settings
        self._http = httpx.Client(
            timeout=httpx.Timeout(max(settings.glimmer_timeout_s, settings.spark_timeout_s)),
            headers={
                "Content-Type": "application/json",
                "X-Title": "OneLittleStep demo",
            },
        )

        # Toplam süre bütçesi için: httpx zaman aşımı aşama başınadır (bağlantı/okuma),
        # toplamı sınırlamaz. İstek bir iş parçacığında koşar, en fazla aşamanın bütçesi kadar beklenir.
        self._pool = ThreadPoolExecutor(max_workers=8, thread_name_prefix="openrouter")

    def close(self) -> None:
        self._pool.shutdown(wait=False, cancel_futures=True)
        self._http.close()

    def budget_for(self, stage: str) -> float:
        """Toplam süre bütçesi: Glimmer aşamaları 20 sn, Spark etkinlik üretimi 16 sn (v5.2), diğer Spark 12 sn."""
        if "glimmer" in stage:
            return self.settings.glimmer_timeout_s
        if stage == "spark_generate":
            return self.settings.spark_generate_timeout_s
        return self.settings.spark_timeout_s

    def chat_json(
        self,
        *,
        stage: str,
        model: str,
        messages: list[dict],
        schema_name: str,
        schema: dict,
        api_key: str,
        request_id: str = "-",
        budget: float | None = None,
        temperature: float = 0,
    ) -> dict:
        """Tek çağrı, aşamanın toplam bütçesiyle (budget verilirse ondan küçük olanı), otomatik retry yok."""
        budget = self.budget_for(stage) if budget is None else min(budget, self.budget_for(stage))
        body = {
            "model": model,
            "messages": messages,
            "response_format": {
                "type": "json_schema",
                "json_schema": {"name": schema_name, "strict": True, "schema": schema},
            },
            "reasoning": {"effort": self.settings.reasoning_effort, "exclude": True},
            "temperature": temperature,
        }
        t0 = time.perf_counter()
        kind = None
        try:
            fut = self._pool.submit(
                self._http.post, self.settings.openrouter_url, json=body,
                headers={"Authorization": f"Bearer {api_key}"},
            )
            try:
                resp = fut.result(timeout=budget)
            except FutureTimeout:
                fut.cancel()
                kind = "timeout"
                raise ModelError(kind)
            if resp.status_code in (401, 403):
                kind = "unauthorized"
                raise ModelError(kind)
            if resp.status_code >= 400:
                kind = "http"
                raise ModelError(kind)
            payload = resp.json()
            if "error" in payload:
                kind = "http"
                raise ModelError(kind)
            content = payload["choices"][0]["message"]["content"]
            if isinstance(content, list):  # bazı sağlayıcılar parça listesi döner
                content = "".join(p.get("text", "") for p in content if isinstance(p, dict))
            return parse_json_content(content)
        except httpx.TimeoutException:
            kind = "timeout"
            raise ModelError(kind)
        except httpx.HTTPError:
            kind = "network"
            raise ModelError(kind)
        except ModelError as e:
            kind = e.kind
            raise
        except (KeyError, IndexError, TypeError, ValueError):
            kind = "invalid"
            raise ModelError(kind)
        finally:
            ms = int((time.perf_counter() - t0) * 1000)
            log.info("rid=%s stage=%s duration_ms=%d error=%s", request_id, stage, ms, kind or "-")
