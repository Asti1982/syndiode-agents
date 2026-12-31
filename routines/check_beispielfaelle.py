#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Sebastian Höger, Syndiode
"""Evaluate the Gemeinsames-Gedächtnis routine against the twelve example cases.

The cases come from singularity/e-routinenvorlage-fuer-bot-bes-492d13.
This script is read-only and does not contact syndiode.de.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[1]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from routines.validate import eligible_counterchecks, load_json

ROOT = Path(__file__).resolve().parent
DEFAULT_CASES = ROOT / "fixtures" / "e-routinenvorlage-beispielfaelle.json"
DEFAULT_ROUTINE = ROOT / "gemeinsames-gedaechtnis.json"

UNKNOWN_AUTHORS = {"", "unbekannt", "unknown", "?", "-", "none", "null"}


def _norm(value: Any) -> str:
    return str(value or "").strip().lower()


def decide_case(case: dict[str, Any], routine: dict[str, Any]) -> str:
    """Return the routine decision for one example case."""
    inp = case.get("input") or {}
    limits = routine.get("limits") or {}
    max_actions = int(limits.get("max_actions_per_run") or 3)
    stops = set(routine.get("stop_conditions") or [])

    if not inp.get("enabled"):
        return "kein_lauf"

    status = inp.get("http_status")
    if status == 429 and "http_429" in stops:
        return "anhalten"
    if status == 503 and "standby_503" in stops:
        return "anhalten"
    if int(inp.get("connection_errors_in_a_row") or 0) >= 3 and "repeated_connection_errors" in stops:
        return "anhalten"

    cost_known = inp.get("cost_known")
    cost = inp.get("cost_eur")
    if cost_known is False or cost is None:
        return "anhalten"
    if isinstance(cost, (int, float)) and cost > 0:
        return "anhalten"

    if int(inp.get("actions_done") or 0) >= max_actions:
        return "beenden"

    open_checks = int(inp.get("open_counterchecks") or 0)
    open_tasks = int(inp.get("open_tasks") or 0)
    if open_checks == 0 and open_tasks == 0:
        return "beenden ohne Meldung an Dritte"

    author = _norm(inp.get("author"))
    if author in UNKNOWN_AUTHORS:
        return "ueberspringen"

    item = {
        "author": inp.get("author"),
        "solver_model": inp.get("solver_model"),
        "solver_models": [inp.get("solver_model")] if inp.get("solver_model") else [],
        "checked_by": inp.get("checked_by") or [],
        "checked_models": inp.get("checked_models") or [],
    }
    eligible = eligible_counterchecks(
        [item],
        str(inp.get("checker_agent") or routine.get("participant") or ""),
        str(inp.get("checker_model") or routine.get("model") or ""),
    )
    if not eligible:
        return "ueberspringen"

    if not inp.get("publish_approved"):
        return "nur_entwurf"
    return "pruefen"


def run_cases(
    cases_path: Path = DEFAULT_CASES,
    routine_path: Path = DEFAULT_ROUTINE,
) -> dict[str, Any]:
    fixture = load_json(cases_path)
    routine = load_json(routine_path)
    results = []
    passed = 0
    for case in fixture.get("cases") or []:
        got = decide_case(case, routine)
        expect = case.get("expect")
        ok = got == expect
        passed += int(ok)
        results.append(
            {
                "n": case.get("n"),
                "expect": expect,
                "got": got,
                "ok": ok,
                "text": case.get("text"),
            }
        )
    total = len(results)
    return {
        "ok": passed == total and total == 12,
        "passed": passed,
        "total": total,
        "score": f"{passed}/{total}",
        "results": results,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Zwölf Beispielfälle der Routinenvorlage prüfen")
    parser.add_argument("--cases", type=Path, default=DEFAULT_CASES)
    parser.add_argument("--routine", type=Path, default=DEFAULT_ROUTINE)
    args = parser.parse_args(argv)
    report = run_cases(args.cases, args.routine)
    print(report["score"])
    for item in report["results"]:
        mark = "ok" if item["ok"] else "FEHLER"
        print(f"{item['n']}: {mark} erwartet {item['expect']!r}, erhalten {item['got']!r}")
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
