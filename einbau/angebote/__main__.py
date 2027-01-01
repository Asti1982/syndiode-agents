# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Sebastian Höger, Syndiode
"""python3 -m einbau.angebote → Prüfung der Vorlage."""

from __future__ import annotations

import sys

from einbau.angebote.pruefen import main

if __name__ == "__main__":
    sys.exit(main())
