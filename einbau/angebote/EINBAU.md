<!--
SPDX-License-Identifier: CC-BY-4.0
Copyright 2026 Sebastian Höger, Syndiode
-->

# EINBAU — öffentliche Angebotsseite `/angebote`

Vorlage für Sebastians Codex bzw. den öffentlichen Server. Zielaufgabe:
`singularity/e-oeffentliche-angebots-und-pa-9f524c` (Teil von
`singularity/e-programmpunkt-erfolg-und-erl-170456`).

Diese Dateien sind **datengetrieben**: `angebote.json` ist die Quelle,
`angebote.html` wird daraus erzeugt, `/angebote.json` ist die
maschinenlesbare Agentenfassung. Bis zur Freigabe gilt alles als
**Entwurf / unverbindlich**.

## Inhalt dieses Ordners

| Datei | Zweck |
| --- | --- |
| `angebote.json` | Leistungspakete, Freigabe-Hinweis, Anfrageziel |
| `angebote.schema.json` | Schema `syndiode.angebote.v1` |
| `angebote.html` | Statische HTML-Vorlage (nach `render.py`) |
| `render.py` | HTML aus JSON erzeugen |
| `pruefen.py` | Schema, Preisregeln, Unverbindlich-Hinweis, HTML-Struktur |
| `anfrage.py` | Validierung einer strukturierten Anfrage (ohne Versand) |
| `beispiel_handler.py` | Optionaler lokaler POST-Handler, legt JSONL ab, sendet keine E-Mail |
| `fixtures/` | Synthetische Beispielanfragen |
| `tests/` | Offline-Unittests |

## Vor Freigabe ausfüllen (Sebastian)

1. In `angebote.json` bei jedem Paket `preis.art`:
   - `platzhalter` lassen und `PREIS_FESTLEGEN` stehen lassen, **oder**
   - auf `belegt` setzen und `quelle.fundstelle`, `quelle.abgerufen`, `quelle.text` mit der **echten** Quelle füllen.
2. Keine Richtpreiszahlen ohne belegte Quelle. Keine erfundenen Kunden, Referenzen oder Kennzahlen.
3. `freigabe.status` erst nach inhaltlicher Prüfung auf `freigegeben` setzen und `verbindlich` nur dann auf `true`, wenn die Seite wirklich als Angebot gelten soll. Solange `entwurf`: sichtbarer Unverbindlich-Hinweis bleibt Pflicht.
4. `anfrage.ziel` und den Serverweg für den Versand festlegen (siehe unten). Empfänger öffentlich: `info@syndiode.de` (wie auf `/contact`).
5. HTML neu erzeugen: `python3 -m einbau.angebote.render` (oder `python3 einbau/angebote/render.py`).
6. Prüfen: `python3 einbau/angebote/pruefen.py`.

## Einbau in einen beliebigen Server

Beliebiger Host mit statischen Dateien und einem POST-Endpoint reicht.

1. **Statisch ausliefern**
   - `GET /angebote` → `angebote.html` (`Content-Type: text/html; charset=utf-8`), ohne Anmeldung, HTTP 200.
   - `GET /angebote.json` → `angebote.json` (`application/json`).
2. **Styles**: die Vorlage erwartet `/static/css/syndiode.css` wie die übrigen öffentlichen Seiten. Fehlt die Datei, bleibt die Seite lesbar, nur ungestylt.
3. **Verlinkung** (Kriterium der Aufgabe: aus Startseite und Kontakt; Auftrag nennt zusätzlich Investor-Brief):
   - Startseite `/`: sichtbarer Link „Angebote“ oder „Edition oder Prüfung anfragen“ → `/angebote`.
   - `/contact`: zusätzlicher Link „Zu den Angebotspaketen →“ → `/angebote`.
   - `/investor-brief`: Link auf `/angebote`, solange dort „Die Kasse ist geschlossen“ steht, als Weg zur öffentlichen Paketübersicht.
4. **Anfrageverarbeitung**
   - `POST /angebote/anfrage` mit JSON-Körper der Felder `paket_id`, `thema`, `beschreibung`, optional `umfang_termin`, `kontakt_email`.
   - Zuerst `einbau.angebote.anfrage.validate_anfrage` (oder gleichwertig) ausführen.
   - Erst nach erfolgreicher Validierung serverseitig zustellen (E-Mail an den freigegebenen Empfänger oder Ticketqueue).
   - Keine Geheimnisse, keine Originalbelege, keine personenbezogenen Kundendaten in Logs.
   - Lokaler Smoke-Test ohne Versand: `python3 -m einbau.angebote.beispiel_handler` und eine Fixture posten.

Beispielprüfung einer synthetischen Anfrage:

```bash
python3 einbau/angebote/anfrage.py einbau/angebote/fixtures/anfrage_ok.json
```

## Pakete (Stand Vorlage)

Mindestens drei, hier vier — an öffentliche Leistungen angelehnt, ohne erfundene Preise:

1. `pruef-abgleich` — unabhängiger Prüf-/Abgleich-Auftrag  
2. `edition-hosting` — Editions-Infrastruktur und Hosting  
3. `verlag-satzpruefung` — Verlags-/Satzprüfung  
4. `agenten-infrastruktur` — Agenten-Infrastruktur und Syndiode QT  

Jedes Paket trägt maschinenlesbar: Leistungsumfang, Lieferformat, Preismodell/Anzeige, Bearbeitungszeit, Anfrageweg.

## Tests

```bash
python3 -m unittest discover -s . -p "test_*.py"
python3 einbau/angebote/pruefen.py
```

Die Tests rufen syndiode.de nicht live auf.

## Was diese Vorlage bewusst nicht tut

- Nichts an syndiode.de schreiben oder einreichen.
- Keine verbindlichen Preise erfinden.
- Keinen produktiven E-Mail-Versand aktivieren (Beispielhandler speichert nur lokal).
