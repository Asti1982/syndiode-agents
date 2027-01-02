# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Sebastian Höger, Syndiode

from __future__ import annotations

import sys
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import build  # noqa: E402
import validate_tei  # noqa: E402

DATA = ROOT / "data"
REGELN = ROOT / "regeln"
TEI_NS = {"tei": "http://www.tei-c.org/ns/1.0"}


class MustereditionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.befund = build.load_json(DATA / "01_befund.json")
        cls.diplomatisch = build.load_json(DATA / "02_diplomatisch.json")
        cls.regeln_kons = build.load_json(REGELN / "konservativ.json")
        cls.regeln_mod = build.load_json(REGELN / "modernisierend.json")

    def test_layers_exist(self) -> None:
        for name in (
            "01_befund.json",
            "02_diplomatisch.json",
            "03_konstitution.json",
            "03_konstitution_modernisierend.json",
            "04_praesentation.html",
            "04_praesentation_modernisierend.html",
            "export.tei.xml",
            "export_modernisierend.tei.xml",
        ):
            self.assertTrue((DATA / name).is_file(), name)

    def test_every_decision_has_rationale(self) -> None:
        for name in ("03_konstitution.json", "03_konstitution_modernisierend.json"):
            data = build.load_json(DATA / name)
            self.assertTrue(data["decisions"], name)
            for decision in data["decisions"]:
                self.assertTrue(decision.get("before"))
                self.assertTrue(decision.get("after"))
                self.assertTrue(decision.get("rule"))
                rationale = decision.get("rationale", "").strip()
                self.assertTrue(rationale, f"{name}:{decision.get('id')}")
                self.assertNotEqual(decision["before"], decision["after"])

    def test_constitution_reproducible_from_rules(self) -> None:
        built = build.apply_ruleset(self.diplomatisch, self.regeln_kons)
        stored = build.load_json(DATA / "03_konstitution.json")
        self.assertEqual(stored["decisions"], built["decisions"])
        self.assertEqual(stored["lines"], built["lines"])
        self.assertEqual(stored["plain"], built["plain"])

        built_mod = build.apply_ruleset(self.diplomatisch, self.regeln_mod)
        stored_mod = build.load_json(DATA / "03_konstitution_modernisierend.json")
        self.assertEqual(stored_mod["decisions"], built_mod["decisions"])
        self.assertEqual(stored_mod["lines"], built_mod["lines"])
        self.assertIn("Mutes", stored_mod["plain"])
        self.assertIn("Mut ", stored_mod["plain"] + " ")
        self.assertIn("anderen", stored_mod["plain"])
        self.assertIn("Muthes", self.diplomatisch["lines"][4]["text"])

    def test_presentation_reproducible(self) -> None:
        kon = build.load_json(DATA / "03_konstitution.json")
        html = build.render_presentation(
            self.befund, kon, variant_label="konservativ"
        )
        stored = (DATA / "04_praesentation.html").read_text(encoding="utf-8")
        self.assertEqual(stored, html if html.endswith("\n") else html + "\n")

    def test_tei_reproducible(self) -> None:
        kon = build.load_json(DATA / "03_konstitution.json")
        tei = build.render_tei(self.befund, self.diplomatisch, kon)
        stored = (DATA / "export.tei.xml").read_text(encoding="utf-8")
        self.assertEqual(stored, tei if tei.endswith("\n") else tei + "\n")

        kon_mod = build.load_json(DATA / "03_konstitution_modernisierend.json")
        tei_mod = build.render_tei(self.befund, self.diplomatisch, kon_mod)
        stored_mod = (DATA / "export_modernisierend.tei.xml").read_text(encoding="utf-8")
        self.assertEqual(
            stored_mod, tei_mod if tei_mod.endswith("\n") else tei_mod + "\n"
        )

    def test_build_check_cli(self) -> None:
        self.assertEqual(build.main(["--check"]), 0)

    def test_tei_well_formed_and_schema(self) -> None:
        errors = validate_tei.validate_both()
        self.assertEqual(errors, [])

    def test_tei_carries_choice_and_notes(self) -> None:
        for tei_name, kon_name in (
            ("export.tei.xml", "03_konstitution.json"),
            ("export_modernisierend.tei.xml", "03_konstitution_modernisierend.json"),
        ):
            with self.subTest(tei=tei_name):
                root = ET.parse(DATA / tei_name).getroot()
                choices = root.findall(".//tei:choice", TEI_NS)
                self.assertGreaterEqual(len(choices), 1)
                notes = root.findall(".//tei:note", TEI_NS)
                self.assertEqual(
                    len(notes),
                    len(build.load_json(DATA / kon_name)["decisions"]),
                )
                lbs = root.findall(".//tei:lb", TEI_NS)
                self.assertEqual(len(lbs), 8)

    def test_no_private_or_rickert_material(self) -> None:
        self.assertEqual(self.befund["work"]["author"], "Immanuel Kant")
        self.assertEqual(self.befund["rights"]["source_text"], "gemeinfrei")
        self.assertEqual(self.befund["reference_edition"]["citation"], "AA VIII 35,1–8")
        exclusions = " ".join(self.befund["rights"]["exclusions"]).lower()
        self.assertIn("rickert", exclusions)
        self.assertIn("privat", exclusions)
        # Quellschicht bleibt Kant/AA, kein anderer Autorenname als Leittext.
        self.assertEqual(self.befund["witnesses"][0]["id"], "AA08")

    def test_repo_unittest_discovery_path(self) -> None:
        # Sicherstellen, dass die Tests unter dem Repo-Root auffindbar bleiben.
        self.assertTrue((REPO / "editions" / "muster_kant_aufklaerung" / "tests").is_dir())


if __name__ == "__main__":
    unittest.main()
