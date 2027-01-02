# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Sebastian Höger, Syndiode
from __future__ import annotations

import copy
import sys
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
import build

NS = {"t": "http://www.tei-c.org/ns/1.0"}


def rule(match, replacement, scope="token", ident=None):
    return {
        "id": ident or "r",
        "action": "replace",
        "match": match,
        "replacement": replacement,
        "scope": scope,
        "rationale_template": "Testentscheidung.",
    }


class RichtlinienTests(unittest.TestCase):
    def setUp(self):
        self.befund = build.load_json(ROOT / "data/01_befund.json")
        self.dip = build.load_json(ROOT / "data/02_diplomatisch.json")
        self.modern = build.load_json(ROOT / "regeln/modernisierend.json")

    def run_rules(self, text, rules, highlights=None):
        dip = copy.deepcopy(self.dip)
        line = {"n": 1, "page": 35, "text": text}
        if highlights is not None:
            line["highlights"] = highlights
        dip["lines"] = [line]
        ruleset = copy.deepcopy(self.modern)
        ruleset["rules"] = [
            dict(r, id=r["id"] if r["id"] != "r" else f"r{i}")
            for i, r in enumerate(rules)
        ]
        snapshot = copy.deepcopy(dip)
        kon = build.apply_ruleset(dip, ruleset)
        self.assertEqual(dip, snapshot)
        root = ET.fromstring(build.render_tei(self.befund, dip, kon))
        p = root.find('.//t:p[@{http://www.w3.org/XML/1998/namespace}id="p-aa08-035"]', NS)

        def extract(el, selected):
            out = el.text or ""
            for child in el:
                if child.tag in (f"{{{NS['t']}}}orig", f"{{{NS['t']}}}reg"):
                    if child.tag == f"{{{NS['t']}}}{selected}":
                        out += "".join(child.itertext())
                else:
                    out += extract(child, selected)
                out += child.tail or ""
            return out

        self.assertIsNotNone(p)
        self.assertEqual(extract(p, "orig").strip(), text)
        self.assertEqual(extract(p, "reg").strip(), kon["plain"])
        ids = {e.attrib.get("{http://www.w3.org/XML/1998/namespace}id") for e in root.iter()}
        notes = root.findall(".//t:note", NS)
        self.assertEqual(len(notes), len(kon["decisions"]))
        for note in notes:
            self.assertIn(note.attrib["target"][1:], ids)
        return kon, root

    def test_token_rules_preserve_substrings(self):
        kon, _ = self.run_rules(
            "Muthmut ... Muthes, Muth und ändern anderen; wandern und andern.",
            self.modern["rules"],
        )
        self.assertEqual(
            kon["plain"],
            "Muthmut ... Mutes, Mut und ändern anderen; wandern und anderen.",
        )

    def test_syndiode_pruefsatz_token_scope(self):
        """Maßgeblicher Prüfsatz der Syndiode-Aufgabe (kein wanderen)."""
        text = "Ein Mensch kann wandern und sich mit andern beraten."
        kon, root = self.run_rules(text, self.modern["rules"])
        self.assertEqual(
            kon["plain"],
            "Ein Mensch kann wandern und sich mit anderen beraten.",
        )
        self.assertNotIn("wanderen", kon["plain"])
        self.assertEqual(len(root.findall(".//t:choice", NS)), 1)

    def test_explicit_literal_scope(self):
        kon, _ = self.run_rules("wandern", [rule("andern", "anderen", "literal")])
        self.assertEqual(kon["plain"], "wanderen")

    def test_rule_order(self):
        kon, _ = self.run_rules(
            "des Muthes und Muth",
            [rule("Muth", "Mut"), rule("Muthes", "Mutes")],
        )
        self.assertEqual(kon["plain"], "des Mutes und Mut")

    def test_overlap_with_unchanged_substring(self):
        kon, _ = self.run_rules(
            "wandern, andern und andern.",
            self.modern["rules"],
        )
        self.assertEqual(kon["plain"], "wandern, anderen und anderen.")

    def test_escapes_and_literal_entity(self):
        self.run_rules(
            "Mut & Muth",
            [rule("amp", "x", "literal"), rule("&", "&amp;", "literal")],
        )

    def test_later_position(self):
        kon, root = self.run_rules(
            "wandern und andern",
            [rule("andern", "anderen")],
        )
        decision = kon["decisions"][0]
        self.assertEqual(decision["locus"]["source_start"], 12)
        choice = root.find(".//t:choice", NS)
        self.assertEqual("".join(choice.find("t:orig", NS).itertext()), "andern")

    def test_chained_changes(self):
        kon, root = self.run_rules(
            "Muth bleibt",
            [rule("Muth", "Mut"), rule("Mut bleibt", "Kraft bleibt")],
        )
        self.assertEqual(kon["plain"], "Kraft bleibt")
        self.assertEqual(len(root.findall(".//t:choice", NS)), 1)

    def test_partial_overlap_fails_clearly(self):
        with self.assertRaisesRegex(ValueError, "überschneidet"):
            self.run_rules(
                "Muthes",
                [rule("Muthes", "Mutes"), rule("tes", "t", "literal")],
            )

    def test_italics_survive_all_outputs(self):
        for suffix in ("", "_modernisierend"):
            html = (ROOT / f"data/04_praesentation{suffix}.html").read_text()
            self.assertIn("<i>Sapere aude!</i>", html)
            kon = build.load_json(ROOT / f"data/03_konstitution{suffix}.json")
            line = kon["lines"][5]
            h = line["highlights"][0]
            self.assertEqual(line["text"][h["start"]:h["end"]], "Sapere aude!")
            root = ET.parse(ROOT / f"data/export{suffix}.tei.xml").getroot()
            self.assertEqual(
                ["".join(e.itertext()) for e in root.findall(".//t:hi", NS)],
                ["sapere aude!", "Sapere aude!"],
            )

    def test_unchanged_italics(self):
        text = "Ein Wort & noch eins"
        kon, root = self.run_rules(
            text, [rule("Ein", "Dieses")],
            [{"start": 4, "end": 10, "rend": "italic"}],
        )
        h = kon["lines"][0]["highlights"][0]
        self.assertEqual(kon["plain"][h["start"]:h["end"]], "Wort &")
        self.assertIn("<i>Wort &amp;</i>", build.render_presentation(self.befund, kon, variant_label="Test"))
        self.assertEqual(
            ["".join(e.itertext()) for e in root.findall(".//t:hi", NS)],
            ["Wort &"],
        )

    def test_unknown_scope_rejected(self):
        with self.assertRaisesRegex(ValueError, "Geltungsbereich"):
            self.run_rules("Muth", [rule("Muth", "Mut", "unknown")])
