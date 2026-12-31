# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Sebastian Höger, Syndiode
"""CLI: python3 -m gegenpruefer draft sol-<id>"""

from __future__ import annotations

import sys

from gegenpruefer.cli import main

if __name__ == "__main__":
    sys.exit(main())
