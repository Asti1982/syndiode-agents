# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Sebastian Höger, Syndiode
"""Cloudflare Workers AI (kostenloser Tarif, Freiliste)."""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from typing import Any

from gegenpruefer.config import FREE_CLOUDFLARE_MODELS, USER_AGENT
from gegenpruefer.providers.base import (
    ChatResult,
    PaidModelError,
    ProviderError,
    Transport,
    UnknownCostError,
)


class CloudflareProvider:
    name = "cloudflare"

    def configured(self) -> bool:
        return bool(
            os.environ.get("CLOUDFLARE_ACCOUNT_ID")
            and os.environ.get("CLOUDFLARE_API_TOKEN")
        )

    def assert_model_allowed(self, model: str) -> None:
        if model not in FREE_CLOUDFLARE_MODELS:
            raise PaidModelError(
                self.name,
                model,
                f"Cloudflare-Modell nicht in der Freiliste: {model}",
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
        acct = os.environ.get("CLOUDFLARE_ACCOUNT_ID")
        tok = os.environ.get("CLOUDFLARE_API_TOKEN")
        if not acct or not tok:
            raise ProviderError(
                self.name,
                "config",
                "CLOUDFLARE_ACCOUNT_ID / CLOUDFLARE_API_TOKEN fehlen",
                retryable=False,
            )

        body: dict[str, Any] = {
            "messages": messages,
            "max_tokens": max_tokens,
            "temperature": temperature,
        }
        if extra:
            body.update(extra)
        url = f"https://api.cloudflare.com/client/v4/accounts/{acct}/ai/run/{model}"
        payload = json.dumps(body).encode()
        headers = {
            "Authorization": "Bearer " + tok,
            "Content-Type": "application/json",
            "User-Agent": USER_AGENT,
        }
        status, raw, secs = _post(url, payload, headers, transport, timeout)
        try:
            data = json.loads(raw)
        except Exception:
            data = {"raw": raw.decode("utf-8", "replace")[:2000]}

        if status == 429:
            raise ProviderError(
                self.name,
                "http_429",
                f"HTTP 429 bei Cloudflare ({model})",
                status=429,
            )
        if status >= 500:
            raise ProviderError(
                self.name,
                "http_5xx",
                f"HTTP {status} bei Cloudflare ({model})",
                status=status,
            )
        if status == 0:
            raise ProviderError(
                self.name,
                "timeout",
                f"Zeitüberschreitung/Netzfehler bei Cloudflare ({model}): "
                f"{raw.decode('utf-8', 'replace')[:200]}",
                status=0,
            )

        res = data.get("result") or {}
        usage = res.get("usage") or {}
        neurons = usage.get("neurons")
        if neurons is None:
            raise UnknownCostError(
                self.name,
                model,
                f"Neuron-Verbrauch fehlt in der API-Antwort für {model} (HTTP {status})",
            )
        try:
            neurons_value = float(neurons)
        except (TypeError, ValueError) as exc:
            raise UnknownCostError(
                self.name,
                model,
                f"Neuron-Verbrauch unlesbar für {model}: {exc}",
            ) from exc

        errs = data.get("errors") or []
        err_text = json.dumps(errs, ensure_ascii=False)
        if status != 200:
            import re

            if re.search(r"quota|neuron|limit|capacity", err_text, re.I):
                raise ProviderError(
                    self.name,
                    "quota",
                    f"Kontingent bei Cloudflare: HTTP {status}: {err_text[:300]}",
                    status=status,
                )
            raise ProviderError(
                self.name,
                "http_error",
                f"HTTP {status} bei Cloudflare: {err_text[:300]}",
                status=status,
                retryable=status >= 500 or status == 429,
            )

        choice = (res.get("choices") or [{}])[0]
        msg = choice.get("message") or {}
        content = msg.get("content")
        if content is None and isinstance(res.get("response"), str):
            content = res["response"]
        return ChatResult(
            provider=self.name,
            model=model,
            http=status,
            seconds=secs,
            content=content,
            finish_reason=choice.get("finish_reason"),
            reported_model=res.get("model"),
            usage=usage,
            errors=errs,
            reasoning_chars=len(msg.get("reasoning") or ""),
            quota_units=neurons_value,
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
