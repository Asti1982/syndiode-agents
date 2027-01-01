# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Sebastian Höger, Syndiode
"""Gemeinsame Typen und Fehler für Modell-Anbieter."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Protocol

Transport = Callable[[str, bytes, dict[str, str], float], tuple[int, bytes]]


class ProviderError(Exception):
    """Fehler eines Anbieters; Fallback möglich, wenn retryable."""

    def __init__(
        self,
        provider: str,
        reason: str,
        message: str,
        *,
        status: int | None = None,
        retryable: bool = True,
    ):
        super().__init__(message)
        self.provider = provider
        self.reason = reason
        self.status = status
        self.retryable = retryable
        self.message = message


class PaidModelError(ProviderError):
    """Kostenpflichtiges oder nicht freigegebenes Modell — harter Abbruch."""

    def __init__(self, provider: str, model: str, message: str):
        super().__init__(
            provider,
            "paid_model",
            message,
            retryable=False,
        )
        self.model = model


class UnknownCostError(ProviderError):
    """Kosten unbekannt — Lauf abbrechen, nicht raten."""

    def __init__(self, provider: str, model: str, message: str):
        super().__init__(
            provider,
            "unknown_cost",
            message,
            retryable=False,
        )
        self.model = model


@dataclass
class ChatResult:
    provider: str
    model: str
    http: int
    seconds: float
    content: Any
    finish_reason: str | None = None
    reported_model: str | None = None
    usage: dict[str, Any] = field(default_factory=dict)
    errors: list[Any] = field(default_factory=list)
    reasoning_chars: int = 0
    quota_units: float = 0.0


class Provider(Protocol):
    name: str

    def configured(self) -> bool:
        """True, wenn die nötigen Umgebungsvariablen gesetzt sind."""

    def assert_model_allowed(self, model: str) -> None:
        """Wirft PaidModelError / UnknownCostError bei unzulässigen Modellen."""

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
        """Führt einen Chat-Aufruf aus oder wirft ProviderError."""
