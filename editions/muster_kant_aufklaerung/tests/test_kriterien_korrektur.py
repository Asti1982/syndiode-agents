# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Sebastian Höger, Syndiode
"""Prüfkriterien zu singularity/e-musteredition-aus-syndiode-a-38b235."""

from __future__ import annotations

import copy
import sys
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import build  # noqa: E402
import validate_tei  # noqa: E402

DATA = ROOT / "data"
REGELN = ROOT / "regeln"
TEI_NS = {"tei": "http://www.tei-c.org/ns/1.0"}
XML_ID = "{http://www.w3.org/XML/1998/namespace}id"

PRUEFSATZ = "Ein Mensch kann wandern und sich mit andern beraten."
PRUEFSATZ_ERWARTET = "Ein Mensch kann wandern und sich mit anderen beraten."


def _edition_paragraph(root: ET.Element) -> ET.Element:
    p = root.find('.//tei:p[@{http://www.w3.org/XML/1998/namespace}id="p-aa08-035"]', TEI_NS)
    if p is None:
        raise AssertionError("Editionsabsatz p-aa08-035 fehlt")
    return p


def _normalize_lines(text: str) -> str:
    """Zeilen aus TEI (lb + Einrückung) auf Plaintext-Zeilen reduzieren."""
    lines = [part.strip() for part in text.splitlines()]
    return "\n".join(line for line in lines if line)


def _extract_reading(el: ET.Element, selected: str) -> str:
    """Liest aus choice nur orig oder nur reg; sonst den sichtbaren Text."""
    out = el.text or ""
    for child in el:
        if child.tag in (f"{{{TEI_NS['tei']}}}orig", f"{{{TEI_NS['tei']}}}reg"):
            if child.tag == f"{{{TEI_NS['tei']}}}{selected}":
                out += "".join(child.itertext())
        else:
            out += _extract_reading(child, selected)
        out += child.tail or ""
    return out


class KriterienKorrekturTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.befund = build.load_json(DATA / "01_befund.json")
        cls.diplomatisch = build.load_json(DATA / "02_diplomatisch.json")
        cls.regeln_kons = build.load_json(REGELN / "konservativ.json")
        cls.regeln_mod = build.load_json(REGELN / "modernisierend.json")

    def test_token_scope_pruefsatz_modernisierend(self) -> None:
        """Regeln mit scope token ändern nur ganze Wörter; Prüfsatz exakt."""
        dip = copy.deepcopy(self.diplomatisch)
        dip["lines"] = [{"n": 1, "page": 35, "text": PRUEFSATZ}]
        kon = build.apply_ruleset(dip, self.regeln_mod)
        self.assertEqual(kon["plain"], PRUEFSATZ_ERWARTET)
        self.assertNotIn("wanderen", kon["plain"])
        self.assertIn("wandern", kon["plain"])
        self.assertIn("anderen", kon["plain"])

        tei = build.render_tei(self.befund, dip, kon)
        ET.fromstring(tei)  # Wohlgeformtheit
        root = ET.fromstring(tei)
        p = _edition_paragraph(root)
        self.assertEqual(_normalize_lines(_extract_reading(p, "orig")), PRUEFSATZ)
        self.assertEqual(
            _normalize_lines(_extract_reading(p, "reg")), PRUEFSATZ_ERWARTET
        )

    def test_token_rules_do_not_replace_substrings(self) -> None:
        for rule in self.regeln_mod["rules"]:
            self.assertEqual(rule.get("scope"), "token", rule["id"])
        dip = copy.deepcopy(self.diplomatisch)
        dip["lines"] = [
            {
                "n": 1,
                "page": 35,
                "text": "wandern andern ändern anderen Muthmut Muthes",
            }
        ]
        kon = build.apply_ruleset(dip, self.regeln_mod)
        self.assertEqual(kon["plain"], "wandern anderen ändern anderen Muthmut Mutes")

    def test_tei_orig_reg_reconstruct_both_layers(self) -> None:
        for ruleset, kon_name in (
            (self.regeln_kons, "03_konstitution.json"),
            (self.regeln_mod, "03_konstitution_modernisierend.json"),
        ):
            with self.subTest(ruleset=ruleset["id"]):
                kon = build.apply_ruleset(self.diplomatisch, ruleset)
                stored = build.load_json(DATA / kon_name)
                self.assertEqual(kon["plain"], stored["plain"])
                tei = build.render_tei(self.befund, self.diplomatisch, kon)
                root = ET.fromstring(tei)
                p = _edition_paragraph(root)
                dip_text = "\n".join(line["text"] for line in self.diplomatisch["lines"])
                self.assertEqual(
                    _normalize_lines(_extract_reading(p, "orig")), dip_text
                )
                self.assertEqual(
                    _normalize_lines(_extract_reading(p, "reg")), kon["plain"]
                )

    def test_editorial_notes_point_to_changes(self) -> None:
        for path, kon_name in (
            (DATA / "export.tei.xml", "03_konstitution.json"),
            (DATA / "export_modernisierend.tei.xml", "03_konstitution_modernisierend.json"),
        ):
            with self.subTest(path=path.name):
                root = ET.parse(path).getroot()
                kon = build.load_json(DATA / kon_name)
                ids = {el.attrib.get(XML_ID) for el in root.iter() if el.attrib.get(XML_ID)}
                notes = root.findall(".//tei:note", TEI_NS)
                self.assertEqual(len(notes), len(kon["decisions"]))
                targets = set()
                for note in notes:
                    target = note.attrib["target"]
                    self.assertTrue(target.startswith("#"))
                    ref = target[1:]
                    self.assertIn(ref, ids)
                    targets.add(ref)
                for decision in kon["decisions"]:
                    self.assertIn(decision["tei_target"], targets)
                    self.assertTrue(decision.get("rationale", "").strip())

    def test_italics_sapere_aude_all_layers(self) -> None:
        line = self.diplomatisch["lines"][5]
        h = line["highlights"][0]
        self.assertEqual(line["text"][h["start"] : h["end"]], "sapere aude!")
        self.assertEqual(h["rend"], "italic")

        for kon_name in ("03_konstitution.json", "03_konstitution_modernisierend.json"):
            kon = build.load_json(DATA / kon_name)
            kline = kon["lines"][5]
            kh = kline["highlights"][0]
            self.assertEqual(kline["text"][kh["start"] : kh["end"]], "Sapere aude!")

        for html_name in ("04_praesentation.html", "04_praesentation_modernisierend.html"):
            html = (DATA / html_name).read_text(encoding="utf-8")
            self.assertIn("<i>Sapere aude!</i>", html)

        for tei_name in ("export.tei.xml", "export_modernisierend.tei.xml"):
            root = ET.parse(DATA / tei_name).getroot()
            his = ["".join(e.itertext()) for e in root.findall(".//tei:hi", TEI_NS)]
            self.assertEqual(his, ["sapere aude!", "Sapere aude!"])
            for hi in root.findall(".//tei:hi", TEI_NS):
                self.assertEqual(hi.attrib.get("rend"), "italic")

    def test_both_guidelines_tei_valid_offline(self) -> None:
        """Beide TEI-Exporte: wohlgeformt, Struktur, RelaxNG (jing oder lxml)."""
        for name in ("export.tei.xml", "export_modernisierend.tei.xml"):
            with self.subTest(name=name):
                path = DATA / name
                errors = validate_tei.validate(path)
                self.assertEqual(errors, [], errors)
                # Explizit auch die reine Wohlgeformtheit und Struktur.
                self.assertEqual(validate_tei.check_well_formed(path), [])
                self.assertEqual(validate_tei.check_tei_shape(path), [])


if __name__ == "__main__":
    unittest.main()
