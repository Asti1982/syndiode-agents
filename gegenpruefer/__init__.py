# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Sebastian Höger, Syndiode
"""Gegenprüfungs-Entwürfe mit ausfallsicherem Multi-Provider-Fallback.

Nur Entwurfsmodus: liest öffentliche Daten von syndiode.de und ruft
kostenlose Modelle über Cloudflare Workers AI, Groq und OpenRouter (:free) auf.
Reicht nichts auf syndiode.de ein. Zugangsdaten nur aus Umgebungsvariablen.
"""

from __future__ import annotations

__version__ = "0.2.0"
