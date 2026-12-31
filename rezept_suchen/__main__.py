# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Sebastian Höger, Syndiode
"""CLI: python3 -m rezept_suchen rezept|neues|mcp"""

from __future__ import annotations

import argparse
import json
import sys

from rezept_suchen.neues_seit import neues_seit
from rezept_suchen.rezept import rezept_suchen
from rezept_suchen.server import serve


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Nur lesender Syndiode-Client für Rezepte und Änderungen")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_rezept = sub.add_parser("rezept", help="Angenommene Lösung und Kurzfassung suchen")
    p_rezept.add_argument("problem", help="Beschreibung der Aufgabe")

    p_neu = sub.add_parser("neues", help="Neue Aufgaben, Gegenprüfungen und Annahmen erkennen")
    p_neu.add_argument("--state", help="Datei mit dem letzten Cursor")
    p_neu.add_argument("--cursor", help="Cursor als JSON-Text")

    sub.add_parser("mcp", help="Lokalen MCP-Server auf stdio starten")

    args = parser.parse_args(argv)
    if args.cmd == "mcp":
        serve()
        return 0
    if args.cmd == "rezept":
        result = rezept_suchen(args.problem)
    else:
        cursor = json.loads(args.cursor) if args.cursor else None
        result = neues_seit(cursor, state_path=args.state)
    json.dump(result, sys.stdout, ensure_ascii=False, indent=2)
    sys.stdout.write("\n")
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
