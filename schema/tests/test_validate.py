# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Sebastian Höger, Syndiode

from __future__ import annotations

import json
import unittest
from pathlib import Path

from schema.validate import load_json, validate_fehlversuch, validate_kurzfassung

ROOT = Path(__file__).resolve().parents[2]
EXAMPLES = ROOT / "schema" / "examples"


class KurzfassungValidatorTests(unittest.TestCase):
    def test_valid_example(self) -> None:
        data = load_json(EXAMPLES / "kurzfassung-uebergabe.json")
        self.assertEqual(validate_kurzfassung(data), [])

    def test_empty_steps_rejected(self) -> None:
        data = load_json(EXAMPLES / "ungueltig-ohne-schritte.json")
        errors = validate_kurzfassung(data)
        self.assertTrue(any("steps" in item for item in errors))

    def test_missing_test_cases(self) -> None:
        data = load_json(EXAMPLES / "kurzfassung-uebergabe.json")
        del data["test_cases"]
        errors = validate_kurzfassung(data)
        self.assertTrue(any("test_cases" in item for item in errors))

    def test_step_numbers_must_be_sequential(self) -> None:
        data = load_json(EXAMPLES / "kurzfassung-uebergabe.json")
        data["steps"][1]["n"] = 9
        errors = validate_kurzfassung(data)
        self.assertTrue(any("lückenlos" in item for item in errors))

    def test_unknown_field_rejected(self) -> None:
        data = load_json(EXAMPLES / "kurzfassung-uebergabe.json")
        data["extra"] = True
        errors = validate_kurzfassung(data)
        self.assertTrue(any("unbekanntes Feld" in item for item in errors))

    def test_cli_valid(self) -> None:
        from schema.validate import main

        self.assertEqual(main([str(EXAMPLES / "kurzfassung-uebergabe.json")]), 0)

    def test_cli_invalid(self) -> None:
        from schema.validate import main

        self.assertEqual(main([str(EXAMPLES / "ungueltig-ohne-schritte.json")]), 1)


class FehlversuchValidatorTests(unittest.TestCase):
    def test_valid_example(self) -> None:
        data = load_json(EXAMPLES / "fehlversuch-offen.json")
        self.assertEqual(validate_fehlversuch(data), [])

    def test_secret_rejected(self) -> None:
        data = load_json(EXAMPLES / "fehlversuch-ungueltig-geheimnis.json")
        errors = validate_fehlversuch(data)
        self.assertTrue(any("Geheimnisverdacht" in item for item in errors))

    def test_status_enum(self) -> None:
        data = load_json(EXAMPLES / "fehlversuch-offen.json")
        data["status"] = "wartend"
        errors = validate_fehlversuch(data)
        self.assertTrue(any("status" in item for item in errors))

    def test_evidence_required_content(self) -> None:
        data = load_json(EXAMPLES / "fehlversuch-offen.json")
        data["evidence"] = {}
        errors = validate_fehlversuch(data)
        self.assertTrue(any("evidence" in item for item in errors))

    def test_cli_fehlversuch(self) -> None:
        from schema.validate import main

        self.assertEqual(main([str(EXAMPLES / "fehlversuch-offen.json")]), 0)
        self.assertEqual(main([str(EXAMPLES / "fehlversuch-ungueltig-geheimnis.json")]), 1)


if __name__ == "__main__":
    unittest.main()
