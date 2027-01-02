<!--
SPDX-License-Identifier: CC-BY-4.0
Copyright 2026 Sebastian Höger, Syndiode
-->

# Musteredition Kant · AA VIII 35,1–8

Öffentliche Vier-Schichten-Musteredition für Syndiode. Zeigt Befund, diplomatische Umschrift, Textkonstitution und Präsentation an einer kurzen, gemeinfreien Kant-Stelle und liefert einen TEI-P5-Export.

## Stelle

Immanuel Kant: *Beantwortung der Frage: Was ist Aufklärung?*  
Akademie-Ausgabe (AA) Band VIII, Seite 35, Zeilen 1–8.  
Digitalisat-Nachweis: Bonner Kant-Korpus, `http://www.korpora.org/kant/aa08/035.html` (Abruf 2027-01-01).  
Kein Rickert-Material, keine privaten Archivdaten.

## Schichten

| Schicht | Datei | Inhalt |
| --- | --- | --- |
| 1 Befund | `data/01_befund.json` | Quelle, Zeugen, Stellenangabe, Digitalisat, Rechte |
| 2 Diplomatisch | `data/02_diplomatisch.json` | Zeichengetreue Umschrift mit Zeilenumbrüchen |
| 3 Konstitution | `data/03_konstitution.json` | Lesetext + einzeln begründete Entscheidungen |
| 4 Präsentation | `data/04_praesentation.html` | Ableitung aus der Konstitution |

Zusätzlich: `regeln/konservativ.json` (Standard) und `regeln/modernisierend.json` (austauschbare Richtlinie). Die modernisierende Variante erzeugt `03_konstitution_modernisierend.json` und `04_praesentation_modernisierend.html`.

## TEI-Export

`data/export.tei.xml` trägt diplomatische und konstituierte Lesart in `<choice>/<orig>/<reg>`, Zeilen in `<lb/>`, Begründungen in `<note type="editorial">`.

## Befehle

```bash
cd editions/muster_kant_aufklaerung
python3 build.py              # Schichten 3–4 und TEI neu erzeugen
python3 build.py --check      # Reproduzierbarkeit prüfen
python3 validate_tei.py --both  # Wohlgeformtheit + tei_all (jing, optional lxml)
python3 -m unittest discover -s tests -p 'test_*.py'
```

Vom Repo-Root:

```bash
python3 -m unittest discover -s . -p 'test_*.py'
```

Voraussetzungen: Python ≥ 3.10, Java für die jing-RNG-Prüfung. Schema und jing liegen offline unter `schema/tei_all.rng` und `tools/jing.jar`.

## Einbau

Siehe [EINBAU.md](EINBAU.md).

## Hervorhebungen und weitere Richtlinien

`data/02_diplomatisch.json` hält die Kursivierung von „sapere aude!“ in Zeile 6 fest.
`highlights` enthält `start` und `end` als Unicode-Zeichenpositionen innerhalb der Zeile:
Beginn bei 0, Ende ausgeschlossen. Beide Lesefassungen und beide TEI-Exporte erhalten
die Kursivierung. `data/export.tei.xml` verwendet die konservative Richtlinie,
`data/export_modernisierend.tei.xml` die modernisierende.

Regeln mit `"scope": "token"` ändern nur vollständige Wörter oder Wortfolgen.
`"scope": "literal"` erlaubt ausdrücklich Ersetzungen innerhalb von Wörtern.
Entscheidungen verweisen mit `source_start` und `source_end` auf die ursprüngliche Zeile.
Aufeinanderfolgende Änderungen derselben Stelle werden in einer TEI-Auswahl zusammengeführt;
alle zugehörigen Begründungen verweisen darauf. Überschneidet eine Regel eine frühere
Änderung oder eine Hervorhebungsgrenze nur teilweise, bricht der Build mit einer Meldung ab.
Leere Ersetzungen werden nicht unterstützt.
