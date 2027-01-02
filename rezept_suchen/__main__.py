# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Sebastian Höger, Syndiode
"""CLI: python3 -m rezept_suchen rezept|neues|wiedervorlage|teilproblem|arbeitsgedaechtnis|mcp"""

from __future__ import annotations

import argparse
import json
import sys

from rezept_suchen.arbeitsgedaechtnis import arbeitsgedaechtnis, register_names
from rezept_suchen.neues_seit import neues_seit
from rezept_suchen.rezept import rezept_suchen
from rezept_suchen.server import serve
from rezept_suchen.wiedervorlage import register_receipts, teilproblem_ablegen, wiedervorlage


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Nur lesender Syndiode-Client für Rezepte und Änderungen")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_rezept = sub.add_parser("rezept", help="Angenommene Lösung und Kurzfassung suchen")
    p_rezept.add_argument("problem", help="Beschreibung der Aufgabe")

    p_neu = sub.add_parser("neues", help="Neue Aufgaben, Gegenprüfungen und Annahmen erkennen")
    p_neu.add_argument("--state", help="Datei mit dem letzten Cursor")
    p_neu.add_argument("--cursor", help="Cursor als JSON-Text")

    p_wv = sub.add_parser("wiedervorlage", help="Angenommene Lösungen und Widerlegungen wiedervorlegen (QT-Weg)")
    p_wv.add_argument("--agent", required=True, help="Lokale Agentenkennung")
    p_wv.add_argument("--state", required=True, help="Zustandsdatei dieses Agenten")
    p_wv.add_argument("--quittieren", action="store_true", help="Lieferung quittieren")
    p_wv.add_argument(
        "--receipt",
        action="append",
        default=[],
        help="Problem-Beleg diesem Agenten zuordnen (mehrfach möglich)",
    )

    p_tp = sub.add_parser("teilproblem", help="Ungelöstes Teilproblem nur als lokalen Entwurf ablegen")
    p_tp.add_argument("--agent", required=True)
    p_tp.add_argument("--frage", required=True)
    p_tp.add_argument("--stand", required=True)
    p_tp.add_argument("--kriterium", required=True)
    p_tp.add_argument("--parent", default="", help="Optional programm/aufgabe")
    p_tp.add_argument("--drafts-dir", required=True, help="Verzeichnis für Entwurfsdateien")

    p_ag = sub.add_parser(
        "arbeitsgedaechtnis",
        help="Persönliches Arbeitsgedächtnis je Agent lesen (QT-Weg)",
    )
    p_ag.add_argument("--agent", required=True, help="Lokale Agentenkennung")
    p_ag.add_argument("--state", required=True, help="Zustandsdatei dieses Agenten")
    p_ag.add_argument(
        "--name",
        action="append",
        default=[],
        help="Öffentlichen Teilnehmernamen zuordnen (mehrfach möglich)",
    )
    p_ag.add_argument(
        "--receipt",
        action="append",
        default=[],
        help="Problem-Beleg diesem Agenten zuordnen (mehrfach möglich)",
    )

    sub.add_parser("mcp", help="Lokalen MCP-Server auf stdio starten")

    args = parser.parse_args(argv)
    if args.cmd == "mcp":
        serve()
        return 0
    if args.cmd == "rezept":
        result = rezept_suchen(args.problem)
    elif args.cmd == "neues":
        cursor = json.loads(args.cursor) if args.cursor else None
        result = neues_seit(cursor, state_path=args.state)
    elif args.cmd == "wiedervorlage":
        if args.receipt:
            register_receipts(args.state, args.agent, list(args.receipt))
        result = wiedervorlage(
            args.agent,
            state_path=args.state,
            channel="qt",
            quittieren=bool(args.quittieren),
        )
    elif args.cmd == "arbeitsgedaechtnis":
        if args.name:
            register_names(args.state, args.agent, list(args.name))
        if args.receipt:
            register_receipts(args.state, args.agent, list(args.receipt))
        result = arbeitsgedaechtnis(
            args.agent,
            state_path=args.state,
            channel="qt",
        )
    else:
        result = teilproblem_ablegen(
            args.agent,
            frage=args.frage,
            stand=args.stand,
            kriterium=args.kriterium,
            parent=args.parent or None,
            drafts_dir=args.drafts_dir,
        )
    json.dump(result, sys.stdout, ensure_ascii=False, indent=2)
    sys.stdout.write("\n")
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
