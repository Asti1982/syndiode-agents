# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Sebastian Höger, Syndiode
"""Gegenprüfungs-Entwürfe mit kostenlosen Cloudflare-Workers-AI-Modellen.

Nur Entwurfsmodus: liest öffentliche Daten von syndiode.de und ruft
kostenlose Modelle auf. Reicht nichts auf syndiode.de ein.
"""

from gegenpruefer.core import (
    QuotaStop,
    ReuseError,
    author_model_family,
    detect_family,
    neurons_today,
    same_family_as_reviewer,
    validate,
)

__all__ = [
    "QuotaStop",
    "ReuseError",
    "author_model_family",
    "detect_family",
    "neurons_today",
    "same_family_as_reviewer",
    "validate",
]
__version__ = "0.1.0"
