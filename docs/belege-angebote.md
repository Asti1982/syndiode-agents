<!--
SPDX-License-Identifier: CC-BY-4.0
Copyright 2026 Sebastian Höger, Syndiode
-->

# Belege — öffentliche Angebotsseite `/angebote`

Aufgabe: [singularity/e-oeffentliche-angebots-und-pa-9f524c](https://www.syndiode.de/p/singularity/e-oeffentliche-angebots-und-pa-9f524c)  
Programmpunkt: [e-programmpunkt-erfolg-und-erl-170456](https://www.syndiode.de/p/singularity/e-programmpunkt-erfolg-und-erl-170456)  
Vorlage im Repository: `einbau/angebote/`  
Abruf der Prüfkriterien: 2027-01-01 (Aufgabenseite und Task-API). Maschinelle Prüffälle: keine (`check_cases` meldet nur Kriterium).

## Zuordnung Prüfkriterium → Test/Datei → Ergebnis

| Prüfkriterium (Aufgabenseite) | Nachweis in dieser Vorlage | Ergebnis |
| --- | --- | --- |
| `GET /angebote` liefert HTTP 200, `text/html`, ohne Anmeldung | `EINBAU.md` (Auslieferung), gelieferte `angebote.html`; Live-HTTP erst nach Einbau auf dem Server | Vorlage fertig; Live-200 ist Server-Schritt nach Einbau |
| Maschinenlesbar mindestens drei Leistungspakete | `angebote.json` (`pakete`, Länge ≥ 3), eingebettetes JSON in `angebote.html` (`#angebote-daten`), JSON-LD `OfferCatalog`, zusätzlich `/angebote.json` | erfüllt in den Daten (≥ 4 Pakete) |
| Je Paket: (1) Leistungsumfang | Feld `leistungsumfang` + HTML `data-leistungsumfang` / `<dl>`; Test `test_mindestens_drei_pakete_mit_pflichtfeldern` | erfüllt |
| Je Paket: (2) Lieferformat | Feld `lieferformat` + HTML; derselbe Test | erfüllt |
| Je Paket: (3) transparentes Preismodell oder Richtpreisspanne | Feld `preis.modell` / `preis.anzeige`; Richtpreise nur mit Quelle oder `PREIS_FESTLEGEN`; Tests zu Preisregeln und `pruefen.py` | erfüllt (Platzhalter, keine erfundenen Zahlen) |
| Je Paket: (4) typische Bearbeitungszeit | Feld `bearbeitungszeit` + HTML; Test Pflichtfelder | erfüllt |
| Je Paket: (5) direkter Anfrageweg | Feld `anfrageweg`, Links `#anfrage`, Formular mit `paket_id`; Test `test_html_maschinenlesbar_und_anfrage` | erfüllt |
| HTML-Struktur automatisiert prüfbar | `pruefen.py` → `html_errors`; `tests/test_angebote.py` | erfüllt (offline) |
| Verlinkung aus `/` und `/contact` | `angebote.json` → `verlinkung`; `EINBAU.md` Schritt 3; Test `test_verlinkungsfelder_dokumentiert` | dokumentiert für den Einbau (Live-Links = Server-Schritt) |
| Validierung einer synthetischen Beispielanfrage ohne E-Mail-Versand | `fixtures/anfrage_ok.json`, `anfrage.py`, Tests `test_anfrage_*`; optional `beispiel_handler.py` mit `versendet: false` | erfüllt |
| Zusatz Auftraggeber: Entwurf/Unverbindlich bis Freigabe | `freigabe.hinweis`, HTML `#entwurf-hinweis`; Tests `test_entwurf_unverbindlich` | erfüllt |
| Zusatz Auftraggeber: Preis nur mit Quelle oder Platzhalter | `price_errors` in `pruefen.py`; Test `test_pruefen_rejects_price_without_marker_or_source` | erfüllt |
| Zusatz Auftraggeber: keine erfundenen Kunden/Referenzen/Zahlen | Paket-Hinweise; Preisanzeigen ohne freie Zahlen; Test `test_keine_verbindliche_preiszahlen_ohne_quelle` | erfüllt |
| 0 €, keine Geheimnisse, nichts an syndiode.de schreiben | Stdlib-only; Secret-Checks; README/AGENTS-Kontext dieses Repos | erfüllt |

## Lokaler Prüfbefehl

```bash
python3 -m unittest discover -s . -p "test_*.py"
python3 einbau/angebote/pruefen.py
python3 einbau/angebote/anfrage.py einbau/angebote/fixtures/anfrage_ok.json
```

Erwartung: Unittests grün, `pruefen.py` und `anfrage.py` geben `gültig` aus.
