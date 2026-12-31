# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Sebastian Höger, Syndiode

from __future__ import annotations

import json
import unittest
from pathlib import Path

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
            "the owner",
            "your bot",
            "Grok Bot",
            "Syndiode",
            "://",
            "Standby",
            "Daten",
            "Keine Selbstprüfung",
        ):
            self.assertIn(needle, text)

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


if __name__ == "__main__":
    unittest.main()
