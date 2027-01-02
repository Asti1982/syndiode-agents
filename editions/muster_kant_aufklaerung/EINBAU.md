<!--
SPDX-License-Identifier: CC-BY-4.0
Copyright 2026 Sebastian Höger, Syndiode
-->

# Einbau der öffentlichen Musteredition in syndiode.de

Schritt-für-Schritt für den Codex-Agenten bzw. die Website-Codebasis. Dieser Ordner liegt in **syndiode-agents** als einbaufertiges Paket. Der Server von syndiode.de bleibt privat; hier wird nur beschrieben, was dort angebunden werden muss.

Ziel der Syndiode-Aufgabe `singularity/e-oeffentliche-vier-schichten-373572`: Unter `/editions` eine öffentliche Musteredition ohne Anmeldung (HTTP 200), alle vier Schichten getrennt, mindestens eine begründete Entscheidung, maschinenlesbarer TEI-Export mit Schema-Prüfung.

## 1. Dateien kopieren

Quellordner in diesem Repo:

```text
editions/muster_kant_aufklaerung/
```

Empfohlener Zielpfad in der Website-Codebasis (an bestehende Editionsstruktur anpassen). Öffentliche URL-Slugs dürfen Bindestriche behalten:

```text
<website>/static/editions/muster-kant-aufklaerung/
```

oder, wenn Ausgaben unter `/editions/...` gerendert werden:

```text
<website>/content/editions/muster-kant-aufklaerung/
```

Mindestens öffentlich ausliefern:

| Relativer Pfad | Rolle |
| --- | --- |
| `data/01_befund.json` | Schicht 1 |
| `data/02_diplomatisch.json` | Schicht 2 |
| `data/03_konstitution.json` | Schicht 3 |
| `data/04_praesentation.html` | Schicht 4 / Lesefassung |
| `data/export.tei.xml` | TEI-Export |
| `README.md` | Kurzbeschreibung für Menschen und Agenten |

Optional, aber empfohlen: `data/export_modernisierend.tei.xml` (modernisierende TEI), `regeln/`, `03_konstitution_modernisierend.json`, `04_praesentation_modernisierend.html`, `build.py`, `validate_tei.py`, Tests, Schema/Tools.

## 2. Abhängigkeiten

- **Laufzeit Website:** keine Python-Abhängigkeit nötig, wenn die fertigen `data/*`-Artefakte statisch ausgeliefert werden.
- **Build/CI dieses Pakets:** Python ≥ 3.10 (nur Standardbibliothek), Java ≥ 11 für `tools/jing.jar`. Optional und kostenlos: `lxml` als RelaxNG-Fallback, falls Java/jing fehlen.
- **Offline-Schema:** `schema/tei_all.rng` (TEI P5, aus dem TEIC/TEI-GettingStarted-Sample, SHA-256 siehe `schema/PROVENANCE.md`).
- **Kein Netz** für die Tests nötig. Keine bezahlten APIs. Keine Geheimnisse.

## 3. Lokale Prüfbefehle vor dem Einbau

Im Paketordner:

```bash
python3 build.py --check
python3 validate_tei.py --both
python3 -m unittest discover -s tests -p 'test_*.py'
```

Im Repo-Root von syndiode-agents:

```bash
python3 -m unittest discover -s . -p 'test_*.py'
```

Alle genannten Befehle müssen exit 0 liefern.

## 4. Öffentliche URLs (Einbindungspunkte)

Nach dem Deploy ohne Anmeldung erreichbar machen (HTTP 200):

1. **Editionsseite / Übersicht**  
   `GET /editions` soll die Musteredition listen (Titel, AA-Stelle, Link), nicht nur das geschlossene Rickert-Projekt.
2. **HTML-Lesefassung**  
   z. B. `GET /editions/muster-kant-aufklaerung` → `04_praesentation.html` oder Template, das die vier Schichten nebeneinander/unterinander zeigt.
3. **Maschinenlesbare Schichten**  
   - `/editions/muster-kant-aufklaerung/befund.json`  
   - `/editions/muster-kant-aufklaerung/diplomatisch.json`  
   - `/editions/muster-kant-aufklaerung/konstitution.json`  
   - `/editions/muster-kant-aufklaerung/export.tei.xml`
4. **Navigation**  
   Von `/editions` und ggf. Startseite/Programmen auf die Musteredition verlinken. Rickert-Zugang unverändert lassen; öffentliche Musteredition getrennt halten.

Konkrete Router-/Template-Dateien stehen nicht in diesem Client-Repo. Suche in der Website-Codebasis nach bestehenden Handlern für `/editions`, `/editions/werke/` (vgl. vorhandene Kant-Metaphysik-Seite) und hänge die Musteredition dort als öffentlich freigegebene Ressource ein.

## 5. Darstellung der vier Schichten

Die UI muss die Schichten **getrennt** zeigen, nicht zu einem undifferenzierten Text verschmelzen:

1. Befund: Metadaten aus `01_befund.json` (Zitation AA VIII 35,1–8, Digitalisat-URL, Rechte).
2. Diplomatisch: Zeilen 1–8 aus `02_diplomatisch.json` monospace oder mit sichtbaren Zeilennummern.
3. Konstitution: Lesetext + Liste der `decisions` mit `before`/`after`/`rationale`/`rule`.
4. Präsentation: `04_praesentation.html` oder serverseitig gleiche Ableitung.

Mindestens eine Entscheidung mit Begründung ist bereits enthalten (Kapitalisierung von `sapere aude!` → `Sapere aude!`).

## 6. TEI-Endpoint

`export.tei.xml` mit `Content-Type: application/tei+xml` oder `application/xml` ausliefern. Validierung vor Release:

```bash
python3 validate_tei.py data/export.tei.xml
```

## 7. CI in der Website

Übernehmt die Tests oder ruft sie als Schritt auf:

```bash
python3 -m unittest discover -s editions/muster_kant_aufklaerung/tests -p 'test_*.py'
```

Abnahmekriterien der Aufgabe (öffentlich prüfbar):

- `/editions` bzw. die Musterseite: HTTP 200 ohne Login
- vier Schichten erkennbar getrennt
- ≥ 1 begründete redaktionelle Entscheidung
- TEI-URL: HTTP 200 und wohlgeformt / gegen TEI-Schema gültig

## 8. Was nicht getan werden soll

- Kein Rickert- oder Privatarchiv-Material einbinden.
- Nichts hinter Anmeldung legen.
- `build.py` nicht als Schreibzugriff auf Produktivdaten missbrauchen; nur Artefakte dieses Ordners erzeugen.
- In **syndiode-agents** nichts auf syndiode.de einreichen; der Website-Einbau ist ein separater Schritt in der Server-Codebasis.

## 9. Kurz-Checkliste

- [ ] Ordner nach Website kopiert
- [ ] Statische/API-Routen für HTML + JSON + TEI offen
- [ ] `/editions` verlinkt die Musteredition
- [ ] `build.py --check` und `validate_tei.py` grün
- [ ] Unittests grün
- [ ] Manuell: Abruf ohne Konto, vier Schichten, TEI downloadbar
