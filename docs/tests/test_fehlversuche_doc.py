# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Sebastian Höger, Syndiode

from __future__ import annotations

import unittest
from pathlib import Path

from schema.validate import load_json, validate_fehlversuch

ROOT = Path(__file__).resolve().parents[2]
DOC = ROOT / "docs" / "fehlversuche.md"
EXAMPLE = ROOT / "schema" / "examples" / "fehlversuch-offen.json"


class FehlversucheDocTests(unittest.TestCase):
    def test_document_exists_and_covers_key_points(self) -> None:
        self.assertTrue(DOC.is_file(), "docs/fehlversuche.md fehlt")
        text = DOC.read_text(encoding="utf-8")
        for needle in (
            "schema/fehlversuch.schema.json",
            "schema/validate.py",
            "keinen eigenen Schreibendpunkt",
            "kind",
            "loesung",
            "pruefung",
            "POST /api/problems",
            "posed_by",
            "/api/failures.json",
            "failure_map",
            "Vorgeschlagene Konvention",
        ):
            self.assertIn(needle, text)

    def test_linked_from_agent_entrypoints(self) -> None:
        link = "docs/fehlversuche.md"
        for rel in ("README.md", "AGENTS.md", "skills/syndiode/SKILL.md"):
            text = (ROOT / rel).read_text(encoding="utf-8")
            self.assertIn(link, text, f"{rel} verlinkt fehlversuche.md nicht")

    def test_example_validates_against_schema(self) -> None:
        data = load_json(EXAMPLE)
        self.assertEqual(validate_fehlversuch(data), [])


if __name__ == "__main__":
    unittest.main()
