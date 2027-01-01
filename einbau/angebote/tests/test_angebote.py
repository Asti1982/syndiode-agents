# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Sebastian Höger, Syndiode

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from einbau.angebote.anfrage import validate_anfrage
from einbau.angebote.pruefen import (
    PLATZHALTER_MARKER,
    load_json,
    main as pruefen_main,
    validate_document,
)
from einbau.angebote.render import main as render_main, render_html

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "angebote.json"
SCHEMA = ROOT / "angebote.schema.json"
HTML = ROOT / "angebote.html"
FIXTURES = ROOT / "fixtures"


class AngeboteVorlageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        # HTML aus den Daten erzeugen, damit Tests offline und deterministisch bleiben.
        assert render_main(["--data", str(DATA), "--out", str(HTML)]) == 0

    def test_json_schema_and_rules(self) -> None:
        data = load_json(DATA)
        html = HTML.read_text(encoding="utf-8")
        self.assertEqual(validate_document(data, html=html, schema=load_json(SCHEMA)), [])

    def test_mindestens_drei_pakete_mit_pflichtfeldern(self) -> None:
        data = load_json(DATA)
        pakete = data["pakete"]
        self.assertGreaterEqual(len(pakete), 3)
        required = (
            "leistungsumfang",
            "lieferformat",
            "preis",
            "bearbeitungszeit",
            "anfrageweg",
        )
        for paket in pakete:
            for key in required:
                self.assertIn(key, paket)
            self.assertTrue(str(paket["leistungsumfang"]).strip())
            self.assertTrue(str(paket["lieferformat"]).strip())
            self.assertTrue(str(paket["bearbeitungszeit"]).strip())
            self.assertTrue(str(paket["anfrageweg"]).strip())
            preis = paket["preis"]
            if preis["art"] == "platzhalter":
                self.assertIn(PLATZHALTER_MARKER, preis.get("platzhalter", "") + preis.get("anzeige", ""))
            else:
                self.assertIsInstance(preis.get("quelle"), dict)
                self.assertTrue(preis["quelle"]["fundstelle"])

    def test_entwurf_unverbindlich(self) -> None:
        data = load_json(DATA)
        self.assertEqual(data["freigabe"]["status"], "entwurf")
        self.assertIs(data["freigabe"]["verbindlich"], False)
        self.assertIn("unverbindlich", data["freigabe"]["hinweis"].lower())
        html = HTML.read_text(encoding="utf-8")
        self.assertIn("entwurf-hinweis", html)
        self.assertIn("unverbindlich", html.lower())

    def test_keine_verbindliche_preiszahlen_ohne_quelle(self) -> None:
        data = load_json(DATA)
        for paket in data["pakete"]:
            preis = paket["preis"]
            self.assertNotRegex(str(preis.get("anzeige")), r"^\s*\d")
            if preis["art"] == "platzhalter":
                self.assertIsNone(preis.get("spanne"))

    def test_html_maschinenlesbar_und_anfrage(self) -> None:
        html = HTML.read_text(encoding="utf-8")
        self.assertIn('id="angebote-daten"', html)
        self.assertIn("application/ld+json", html)
        self.assertIn('id="anfrage"', html)
        self.assertIn('name="paket_id"', html)
        data = load_json(DATA)
        for paket in data["pakete"]:
            self.assertIn(f'data-paket-id="{paket["id"]}"', html)

    def test_render_roundtrip_title(self) -> None:
        data = load_json(DATA)
        html = render_html(data)
        self.assertIn(data["title"], html)
        self.assertIn(PLATZHALTER_MARKER, html)

    def test_pruefen_cli_ok(self) -> None:
        self.assertEqual(
            pruefen_main(["--data", str(DATA), "--schema", str(SCHEMA), "--html", str(HTML)]),
            0,
        )

    def test_pruefen_rejects_price_without_marker_or_source(self) -> None:
        data = load_json(DATA)
        data["pakete"][0]["preis"] = {
            "art": "platzhalter",
            "anzeige": "auf Anfrage",
            "modell": "ohne Marker und ohne Quelle",
            "platzhalter": "offen",
            "quelle": None,
        }
        errors = validate_document(data, html=None, schema=load_json(SCHEMA))
        self.assertTrue(any(PLATZHALTER_MARKER in item for item in errors))

    def test_pruefen_rejects_missing_draft_notice(self) -> None:
        data = load_json(DATA)
        data["freigabe"]["hinweis"] = "Nur ein kurzer Text ohne das nötige Signal."
        errors = validate_document(data, html=None, schema=load_json(SCHEMA))
        self.assertTrue(any("Unverbindlich" in item or "Entwurf" in item for item in errors))

    def test_anfrage_ok(self) -> None:
        payload = load_json(FIXTURES / "anfrage_ok.json")
        self.assertEqual(validate_anfrage(payload, load_json(DATA)), [])

    def test_anfrage_ungueltig(self) -> None:
        payload = load_json(FIXTURES / "anfrage_ungueltig.json")
        errors = validate_anfrage(payload, load_json(DATA))
        self.assertTrue(errors)
        self.assertTrue(any("paket_id" in item for item in errors))

    def test_anfrage_geheimnis_abgelehnt(self) -> None:
        payload = load_json(FIXTURES / "anfrage_ok.json")
        payload = dict(payload)
        payload["beschreibung"] = "Bitte mit api_key=secret-demo und Originalbeleg arbeiten."
        errors = validate_anfrage(payload, load_json(DATA))
        self.assertTrue(any("Geheimnisverdacht" in item for item in errors))

    def test_verlinkungsfelder_dokumentiert(self) -> None:
        data = load_json(DATA)
        self.assertEqual(data["verlinkung"]["startseite"], "/angebote")
        self.assertEqual(data["verlinkung"]["kontakt"], "/angebote")
        self.assertEqual(data["verlinkung"]["investor_brief"], "/angebote")

    def test_html_ohne_datei_wird_von_cli_gemeldet(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            missing = Path(tmp) / "fehlt.html"
            code = pruefen_main(
                ["--data", str(DATA), "--schema", str(SCHEMA), "--html", str(missing)]
            )
            self.assertEqual(code, 2)


class AngeboteModulImportTests(unittest.TestCase):
    def test_package_importable(self) -> None:
        import einbau.angebote as paket

        self.assertTrue(hasattr(paket, "__doc__"))


if __name__ == "__main__":
    unittest.main()
