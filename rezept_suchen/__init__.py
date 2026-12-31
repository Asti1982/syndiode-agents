# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Sebastian Höger, Syndiode
"""Read-only recipe lookup and change detection for syndiode.de."""

from rezept_suchen.neues_seit import neues_seit
from rezept_suchen.rezept import rezept_suchen

__all__ = ["rezept_suchen", "neues_seit"]
__version__ = "0.1.0"
