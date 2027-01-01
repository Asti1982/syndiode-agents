# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Sebastian Höger, Syndiode
"""Anbieter-Reihenfolge und Registry."""

from __future__ import annotations

import os
from typing import Any

from gegenpruefer.config import DEFAULT_PROVIDER_ORDER
from gegenpruefer.providers.cloudflare import CloudflareProvider
from gegenpruefer.providers.groq import GroqProvider
from gegenpruefer.providers.openrouter import OpenRouterProvider

_FACTORY = {
    "cloudflare": CloudflareProvider,
    "groq": GroqProvider,
    "openrouter": OpenRouterProvider,
}


def provider_order_from_env(override: str | None = None) -> list[str]:
    """Reihenfolge aus Argument, GEGENPRUEFER_PROVIDER_ORDER oder Standard."""
    raw = (override or os.environ.get("GEGENPRUEFER_PROVIDER_ORDER") or "").strip()
    if not raw:
        return list(DEFAULT_PROVIDER_ORDER)
    order = [p.strip().lower() for p in raw.split(",") if p.strip()]
    unknown = [p for p in order if p not in _FACTORY]
    if unknown:
        raise ValueError(f"unbekannte Anbieter in der Reihenfolge: {unknown}")
    return order


def build_providers(
    order: list[str] | None = None,
) -> dict[str, Any]:
    """Erzeugt Anbieter-Instanzen in der gewünschten Reihenfolge (als dict)."""
    names = order or provider_order_from_env()
    out: dict[str, Any] = {}
    for name in names:
        if name not in _FACTORY:
            raise ValueError(f"unbekannter Anbieter: {name}")
        out[name] = _FACTORY[name]()
    # Auch nicht in der Order genannte Anbieter bereithalten (z. B. Tests)
    for name, cls in _FACTORY.items():
        if name not in out:
            out[name] = cls()
    return out
