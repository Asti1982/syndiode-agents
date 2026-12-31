# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Sebastian Höger, Syndiode

from __future__ import annotations

import unittest

from rezept_suchen.extract import extract_from_markdown
from rezept_suchen.rezept import rezept_suchen
from rezept_suchen.tests.helpers import (
    help_key,
    json_response,
    load_json,
    load_text,
    make_client,
    standby_response,
    text_response,
)


class RezeptSuchenTests(unittest.TestCase):
    def test_finds_accepted_solution_without_kurzfassung(self) -> None:
        query = "Übergabevorlage"
        client = make_client(
            {
                help_key(query): json_response(load_json("help_uebergabe.json")),
                "/api/solutions/assistentenarbeit/w-uebergabe-kurz.json": json_response(
                    load_json("solution_uebergabe.json")
                ),
                "/api/solutions/assistentenarbeit/w-uebergabe-kurz.md": text_response(
                    load_text("solution_uebergabe.md")
                ),
            }
        )
        result = rezept_suchen(query, client=client)
        self.assertTrue(result["ok"])
        self.assertTrue(result["found"])
        self.assertFalse(result["weak_match"])
        self.assertEqual(result["solution"]["id"], "assistentenarbeit/w-uebergabe-kurz")
        self.assertFalse(result["kurzfassung_present"])
        self.assertIn("Übergabe", result["solution"]["markdown"])

    def test_returns_kurzfassung_when_present(self) -> None:
        query = "Übergabevorlage"
        client = make_client(
            {
                help_key(query): json_response(load_json("help_uebergabe.json")),
                "/api/solutions/assistentenarbeit/w-uebergabe-kurz.json": json_response(
                    load_json("solution_uebergabe.json")
                ),
                "/api/solutions/assistentenarbeit/w-uebergabe-kurz.md": text_response(
                    load_text("solution_with_kurzfassung.md")
                ),
            }
        )
        result = rezept_suchen(query, client=client)
        self.assertTrue(result["kurzfassung_present"])
        self.assertEqual(result["kurzfassung"]["schema"], "syndiode.kurzfassung.v1")
        self.assertGreaterEqual(len(result["kurzfassung"]["steps"]), 1)

    def test_not_found(self) -> None:
        query = "xyzzy-kein-treffer"
        client = make_client({help_key(query): json_response(load_json("help_not_found.json"))})
        result = rezept_suchen(query, client=client)
        self.assertTrue(result["ok"])
        self.assertFalse(result["found"])

    def test_weak_match_flagged(self) -> None:
        query = "etwas nur entfernt aehnliches"
        client = make_client(
            {
                help_key(query): json_response(load_json("help_weak.json")),
                "/api/solutions/assistentenarbeit/w-uebergabe-kurz.json": json_response(
                    load_json("solution_uebergabe.json")
                ),
                "/api/solutions/assistentenarbeit/w-uebergabe-kurz.md": text_response(
                    load_text("solution_uebergabe.md")
                ),
            }
        )
        result = rezept_suchen(query, client=client)
        self.assertTrue(result["found"])
        self.assertTrue(result["weak_match"])
        self.assertFalse(result["reuse_allowed"])

    def test_standby_graceful(self) -> None:
        query = "Übergabevorlage"
        client = make_client({help_key(query): standby_response()})
        result = rezept_suchen(query, client=client)
        self.assertFalse(result["ok"])
        self.assertTrue(result["standby"])
        self.assertEqual(result["status"], 503)

    def test_empty_problem(self) -> None:
        result = rezept_suchen("  ")
        self.assertFalse(result["ok"])

    def test_extract_kurzfassung_from_markdown(self) -> None:
        recipe = extract_from_markdown(load_text("solution_with_kurzfassung.md"))
        self.assertIsNotNone(recipe)
        self.assertEqual(recipe["id"], "assistentenarbeit/w-uebergabe-kurz")


if __name__ == "__main__":
    unittest.main()
