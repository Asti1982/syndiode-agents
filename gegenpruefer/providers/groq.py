# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Sebastian Höger, Syndiode
"""Groq (kostenlose Stufe) über die OpenAI-kompatible Chat-API."""

from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.request
from typing import Any

from gegenpruefer.config import FREE_GROQ_MODELS, USER_AGENT
from gegenpruefer.providers.base import (
    ChatResult,
    PaidModelError,
    ProviderError,
    Transport,
    UnknownCostError,
)

GROQ_CHAT_URL = "https://api.groq.com/openai/v1/chat/completions"


class GroqProvider:
    name = "groq"

    def configured(self) -> bool:
        return bool(os.environ.get("GROQ_API_KEY"))

    def assert_model_allowed(self, model: str) -> None:
        if model not in FREE_GROQ_MODELS:
            raise PaidModelError(
                self.name,
                model,
                f"Groq-Modell nicht in der Freiliste: {model}",
            )

    def chat(
        self,
        model: str,
        messages: list[dict[str, str]],
        *,
        max_tokens: int,
        temperature: float,
        extra: dict[str, Any] | None = None,
        transport: Transport | None = None,
        timeout: float = 120.0,
    ) -> ChatResult:
        self.assert_model_allowed(model)
        key = os.environ.get("GROQ_API_KEY")
        if not key:
            raise ProviderError(
                self.name,
                "config",
                "GROQ_API_KEY fehlt",
                retryable=False,
            )

        body: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "max_tokens": max_tokens,
            "temperature": temperature,
        }
        if extra:
            body.update(extra)
        payload = json.dumps(body).encode()
        headers = {
            "Authorization": "Bearer " + key,
            "Content-Type": "application/json",
            "User-Agent": USER_AGENT,
        }
        status, raw, secs = _post(GROQ_CHAT_URL, payload, headers, transport, timeout)
        try:
            data = json.loads(raw)
        except Exception:
            data = {"raw": raw.decode("utf-8", "replace")[:2000]}

        if status == 429:
            raise ProviderError(
                self.name,
                "http_429",
                f"HTTP 429 bei Groq ({model})",
                status=429,
            )
        if status >= 500:
            raise ProviderError(
                self.name,
                "http_5xx",
                f"HTTP {status} bei Groq ({model})",
                status=status,
            )
        if status == 0:
            raise ProviderError(
                self.name,
                "timeout",
                f"Zeitüberschreitung/Netzfehler bei Groq ({model}): "
                f"{raw.decode('utf-8', 'replace')[:200]}",
                status=0,
            )

        err_obj = data.get("error") or {}
        err_text = json.dumps(err_obj if err_obj else data.get("errors") or [], ensure_ascii=False)
        if status != 200:
            if re.search(r"quota|rate|limit|capacity|insufficient", err_text, re.I):
                raise ProviderError(
                    self.name,
                    "quota",
                    f"Kontingent bei Groq: HTTP {status}: {err_text[:300]}",
                    status=status,
                )
            raise ProviderError(
                self.name,
                "http_error",
                f"HTTP {status} bei Groq: {err_text[:300]}",
                status=status,
                retryable=status >= 500 or status == 429,
            )

        usage = data.get("usage") or {}
        # Freikontingent: Verbrauchseinheit = Gesamttokens (oder 1 Aufruf, falls fehlt)
        total = usage.get("total_tokens")
        if total is None:
            pt = usage.get("prompt_tokens")
            ct = usage.get("completion_tokens")
            if pt is None and ct is None:
                raise UnknownCostError(
                    self.name,
                    model,
                    f"Token-Verbrauch fehlt in der Groq-Antwort für {model}",
                )
            total = (pt or 0) + (ct or 0)
        try:
            units = float(total)
        except (TypeError, ValueError) as exc:
            raise UnknownCostError(
                self.name,
                model,
                f"Token-Verbrauch unlesbar für {model}: {exc}",
            ) from exc

        choice = (data.get("choices") or [{}])[0]
        msg = choice.get("message") or {}
        return ChatResult(
            provider=self.name,
            model=model,
            http=status,
            seconds=secs,
            content=msg.get("content"),
            finish_reason=choice.get("finish_reason"),
            reported_model=data.get("model"),
            usage=usage,
            errors=[],
            reasoning_chars=0,
            quota_units=units,
        )


def _post(
    url: str,
    payload: bytes,
    headers: dict[str, str],
    transport: Transport | None,
    timeout: float,
) -> tuple[int, bytes, float]:
    t0 = time.time()
    if transport is not None:
        status, raw = transport(url, payload, headers, timeout)
        return status, raw, round(time.time() - t0, 1)
    req = urllib.request.Request(url, data=payload, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read(), round(time.time() - t0, 1)
    except urllib.error.HTTPError as e:
        return e.code, e.read(), round(time.time() - t0, 1)
    except TimeoutError as e:
        return 0, f"timeout: {e}".encode(), round(time.time() - t0, 1)
    except Exception as e:
        msg = str(e).lower()
        reason = "timeout" if "timed out" in msg or "timeout" in msg else "error"
        return 0, f"{reason}: {e}".encode(), round(time.time() - t0, 1)
