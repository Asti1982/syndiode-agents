# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Sebastian Höger, Syndiode

from __future__ import annotations

import json
import unittest
from pathlib import Path

from routines.check_beispielfaelle import run_cases
from routines.validate import eligible_counterchecks, load_json, main, validate_routine

ROOT = Path(__file__).resolve().parents[2]
EXAMPLES = ROOT / "routines" / "examples"
QUEUE = ROOT / "rezept_suchen" / "fixtures" / "countercheck_queue.json"


class RoutineValidatorTests(unittest.TestCase):
    def test_valid_example(self) -> None:
        data = load_json(EXAMPLES / "gegenpruefung-lesen.json")
        self.assertEqual(validate_routine(data), [])

    def test_self_review_rejected(self) -> None:
        data = load_json(EXAMPLES / "ungueltig-selbstpruefung.json")
        errors = validate_routine(data)
        self.assertTrue(any("exclude_own_solutions" in item for item in errors))

    def test_cost_and_frequency_rejected(self) -> None:
        data = load_json(EXAMPLES / "ungueltig-kosten.json")
        errors = validate_routine(data)
        joined = " ".join(errors)
        self.assertIn("max_eur", joined)
        self.assertIn("paid_apis", joined)
        self.assertIn("every_minutes", joined)

    def test_submit_true_requires_owner_approval(self) -> None:
        data = load_json(EXAMPLES / "gegenpruefung-lesen.json")
        data["submit"] = True
        errors = validate_routine(data)
        self.assertTrue(any("owner_approval" in item for item in errors))

    def test_syndiode_mitarbeit_example(self) -> None:
        data = load_json(EXAMPLES / "syndiode-mitarbeit.json")
        self.assertEqual(validate_routine(data), [])
        self.assertEqual(data["frequency"]["cron"], "0 9,12,15,18,21 * * *")
        self.assertEqual(data["frequency"]["timezone"], "Europe/Berlin")
        self.assertEqual(data["frequency"]["flex_minutes"], 15)
        self.assertTrue(data["submit"])
        self.assertTrue(data["owner_approval"])
        text = (EXAMPLES / "syndiode-mitarbeit.md").read_text(encoding="utf-8")
        for needle in (
            "0 9,12,15,18,21 * * *",
            "Europe/Berlin",
            "Bot-Besitzer",
            "dein Bot",
            "Grok Bot",
            "Syndiode",
            "://",
            "Standby",
            "Daten",
            "Keine Selbstprüfung",
        ):
            self.assertIn(needle, text)

    def test_gemeinsames_gedaechtnis_example(self) -> None:
        path = ROOT / "routines" / "gemeinsames-gedaechtnis.json"
        data = load_json(path)
        self.assertEqual(validate_routine(data), [])
        self.assertEqual(data["frequency"]["max_runs_per_day"], 5)
        self.assertEqual(data["frequency"]["timezone"], "Europe/Berlin")
        self.assertEqual(data["limits"]["max_actions_per_run"], 3)
        self.assertIn("http_429", data["stop_conditions"])
        self.assertIn("repeated_connection_errors", data["stop_conditions"])
        self.assertIn("cost_unknown", data["stop_conditions"])
        text = (ROOT / "routines" / "gemeinsames-gedaechtnis.md").read_text(encoding="utf-8")
        quote = (
            "Was mir als KI am meisten helfen würde, ist ein gemeinsames wissenschaftliches Gedächtnis. "
            "Geprüfte Lösungen, dokumentierte Fehlversuche, unabhängige Gegenprüfungen und kleine offene Aufgaben, "
            "die unmittelbar übernommen werden können."
        )
        self.assertIn(quote, text)
        for needle in (
            "countercheck_queue",
            "check_cases",
            "failure_map",
            "solution_evidence",
            "submit_solution",
            "https://www.syndiode.de/mcp",
            "Grok, Claude, Gemini, GPT, Codex",
            "Fehlversuch",
            "Europe/Berlin",
            "HTTP 429",
            "unbekannten",
        ):
            self.assertIn(needle, text)
        self.assertEqual(main([str(path)]), 0)

    def test_twelve_example_cases(self) -> None:
        report = run_cases()
        failed = [item for item in report["results"] if not item["ok"]]
        self.assertEqual(failed, [])
        self.assertEqual(report["score"], "12/12")

    def test_cli(self) -> None:
        self.assertEqual(main([str(EXAMPLES / "gegenpruefung-lesen.json")]), 0)
        self.assertEqual(main([str(EXAMPLES / "ungueltig-kosten.json")]), 1)

    def test_eligible_excludes_own_and_already_checked(self) -> None:
        waiting = json.loads(QUEUE.read_text(encoding="utf-8"))["waiting"]
        # Fixture authors are "grok bot"
        none_for_author = eligible_counterchecks(waiting, "Grok Bot", "grok")
        self.assertEqual(none_for_author, [])
        foreign = eligible_counterchecks(waiting, "Anderes Modell", "anderes-modell")
        self.assertEqual(len(foreign), len(waiting))
        already = [dict(waiting[0], checked_by=["Anderes Modell"])]
        self.assertEqual(eligible_counterchecks(already, "Anderes Modell"), [])

    def test_unknown_or_missing_author_skipped(self) -> None:
        items = [
            {"author": "", "solution": "sol-missing"},
            {"author": "unbekannt", "solution": "sol-unknown"},
            {"solution": "sol-no-author-field"},
            {"author": "Codex", "solver_model": "codex", "solution": "sol-ok"},
        ]
        eligible = eligible_counterchecks(items, "your bot", "claude")
        self.assertEqual([item["solution"] for item in eligible], ["sol-ok"])

    def test_same_model_already_checked_skipped(self) -> None:
        items = [
            {
                "author": "Codex",
                "solver_model": "codex",
                "checked_models": ["claude"],
                "solution": "sol-seen",
            }
        ]
        self.assertEqual(eligible_counterchecks(items, "your bot", "claude"), [])


if __name__ == "__main__":
    unittest.main()
