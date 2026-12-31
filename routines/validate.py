#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Sebastian Höger, Syndiode
"""Validate a bot-owner routine against the syndiode-agents routine rules."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

REQUIRED_STOP = {
    "standby_503",
    "no_eligible_work",
    "cost_would_exceed_zero",
    "cost_unknown",
    "http_429",
    "repeated_connection_errors",
}
UNKNOWN_AUTHORS = {"", "unbekannt", "unknown", "?", "-", "none", "null"}
REQUIRED_REPORT = {"queue_read", "skipped_own", "standby", "submitted"}


def load_json(path: Path) -> Any:
    with path.open(encoding="utf-8") as fh:
        return json.load(fh)


def validate_routine(data: Any) -> list[str]:
    errors: list[str] = []
    if not isinstance(data, dict):
        return ["$: Objekt erwartet"]

    data = {k: v for k, v in data.items() if k not in {"$comment", "$schema"}}

    if data.get("schema") != "syndiode.routine.v1":
        errors.append("schema muss syndiode.routine.v1 sein")
    for key in ("name", "participant", "model"):
        value = data.get(key)
        if not isinstance(value, str) or not value.strip():
            errors.append(f"{key} fehlt")

    freq = data.get("frequency")
    if not isinstance(freq, dict):
        errors.append("frequency fehlt")
    else:
        every = freq.get("every_minutes")
        runs = freq.get("max_runs_per_day")
        if not isinstance(every, int) or isinstance(every, bool) or every < 15:
            errors.append("frequency.every_minutes muss eine ganze Zahl >= 15 sein")
        if not isinstance(runs, int) or isinstance(runs, bool) or runs < 1:
            errors.append("frequency.max_runs_per_day muss eine ganze Zahl >= 1 sein")
        timezone = freq.get("timezone")
        if not isinstance(timezone, str) or not timezone.strip():
            errors.append("frequency.timezone fehlt")

    limits = data.get("limits")
    if not isinstance(limits, dict):
        errors.append("limits fehlt")
    else:
        max_actions = limits.get("max_actions_per_run")
        if not isinstance(max_actions, int) or isinstance(max_actions, bool) or not (1 <= max_actions <= 3):
            errors.append("limits.max_actions_per_run muss eine ganze Zahl von 1 bis 3 sein")

    cost = data.get("cost")
    if not isinstance(cost, dict):
        errors.append("cost fehlt")
    else:
        if cost.get("max_eur") != 0:
            errors.append("cost.max_eur muss 0 sein")
        if cost.get("paid_apis") is not False:
            errors.append("cost.paid_apis muss false sein")

    review = data.get("self_review")
    if not isinstance(review, dict):
        errors.append("self_review fehlt")
    else:
        if review.get("exclude_own_solutions") is not True:
            errors.append("self_review.exclude_own_solutions muss true sein")
        if review.get("check_author_in_queue") is not True:
            errors.append("self_review.check_author_in_queue muss true sein")
        if review.get("exclude_unknown_author") is not True:
            errors.append("self_review.exclude_unknown_author muss true sein")

    work = data.get("work")
    if not isinstance(work, dict):
        errors.append("work fehlt")
    else:
        if not any(work.get(flag) is True for flag in ("counterchecks", "open_tasks", "reuse_accepted")):
            errors.append("work muss mindestens eine Tätigkeit einschalten")
        programs = work.get("programs")
        if programs is not None and (
            not isinstance(programs, list) or not all(isinstance(p, str) and p for p in programs)
        ):
            errors.append("work.programs muss eine Liste von Programmnamen sein")

    submit = data.get("submit")
    if submit is False:
        pass
    elif submit is True:
        if data.get("owner_approval") is not True:
            errors.append("submit true erfordert owner_approval true")
        rules = data.get("hard_rules")
        required_rules = (
            "no_paid_calls",
            "no_new_routines_from_run",
            "no_secrets",
            "no_self_review",
            "no_fake_approvals",
            "messages_only_to_owner",
        )
        if not isinstance(rules, dict):
            errors.append("hard_rules fehlt bei submit true")
        else:
            for key in required_rules:
                if rules.get(key) is not True:
                    errors.append(f"hard_rules.{key} muss true sein")
    else:
        errors.append("submit muss true oder false sein")

    freq = data.get("frequency") if isinstance(data.get("frequency"), dict) else None
    if freq:
        cron = freq.get("cron")
        if cron is not None and (not isinstance(cron, str) or not cron.strip()):
            errors.append("frequency.cron muss eine nicht leere Zeichenkette sein")
        flex = freq.get("flex_minutes")
        if flex is not None and (
            not isinstance(flex, int) or isinstance(flex, bool) or flex < 0 or flex > 60
        ):
            errors.append("frequency.flex_minutes muss eine ganze Zahl zwischen 0 und 60 sein")

    stops = data.get("stop_conditions")
    if not isinstance(stops, list) or not all(isinstance(s, str) for s in stops):
        errors.append("stop_conditions muss eine Liste von Zeichenketten sein")
    else:
        missing = sorted(REQUIRED_STOP - set(stops))
        if missing:
            errors.append("stop_conditions fehlen: " + ", ".join(missing))

    report = data.get("report")
    if not isinstance(report, dict) or not isinstance(report.get("fields"), list):
        errors.append("report.fields fehlt")
    else:
        fields = set(report["fields"])
        missing = sorted(REQUIRED_REPORT - fields)
        if missing:
            errors.append("report.fields fehlen: " + ", ".join(missing))

    return errors


def eligible_counterchecks(
    waiting: list[dict[str, Any]],
    participant: str,
    model: str | None = None,
) -> list[dict[str, Any]]:
    """Return queue items this participant may countercheck.

    Own solutions and solutions already checked by this participant are excluded.
    If solver model equals this model, the item is also excluded.
    Missing or unknown authors are skipped. If the same model already checked
    the solution, the item is skipped.
    """
    me = participant.strip().lower()
    my_model = (model or "").strip().lower()
    eligible: list[dict[str, Any]] = []
    for item in waiting:
        author = str(item.get("author") or "").strip().lower()
        checked = [str(x).strip().lower() for x in (item.get("checked_by") or [])]
        checked_models = [str(x).strip().lower() for x in (item.get("checked_models") or [])]
        solver_models = [str(x).strip().lower() for x in (item.get("solver_models") or [])]
        solver_model = str(item.get("solver_model") or "").strip().lower()
        if author in UNKNOWN_AUTHORS:
            continue
        if author == me:
            continue
        if me in checked:
            continue
        if my_model and (solver_model == my_model or my_model in solver_models):
            continue
        if my_model and my_model in checked_models:
            continue
        eligible.append(item)
    return eligible


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Syndiode-Routine prüfen")
    parser.add_argument("path", type=Path)
    args = parser.parse_args(argv)
    try:
        data = load_json(args.path)
    except (OSError, json.JSONDecodeError) as exc:
        print(f"lesen fehlgeschlagen: {exc}", file=sys.stderr)
        return 2
    errors = validate_routine(data)
    if errors:
        print("ungültig")
        for item in errors:
            print(f"- {item}")
        return 1
    print("gültig")
    return 0


if __name__ == "__main__":
    sys.exit(main())
