<!--
SPDX-License-Identifier: CC-BY-4.0
Copyright 2026 Sebastian Höger, Syndiode
-->

# Belege: Automatische Wiedervorlage

Grundlage für eine spätere Einreichung zu
`singularity/e-automatische-wiedervorlage-g-5f7976`.
Alle genannten Tests laufen offline mit Fixtures (kein Netz).

Suite: `python3 -m unittest discover -s . -p "test_*.py"`  
Modul: `rezept_suchen.tests.test_wiedervorlage`  
Spezifikation: [automatische-wiedervorlage.md](automatische-wiedervorlage.md)

| Prüfkriterium (Aufgabenseite) | Testname | Ergebnis |
| --- | --- | --- |
| (1) Agent A: zwei angenommene Lösungen, eine wartende; erster Besuch liefert genau die zwei angenommenen; QT und MCP gleich | `WiedervorlageCriteriaTests.test_kriterium_1_zwei_angenommen_keine_wartende_qt_gleich_mcp` | bestanden |
| (2) Ohne Quittung erneute Lieferung derselben Einträge; nach Quittung 0 Einträge | `WiedervorlageCriteriaTests.test_kriterium_2_ohne_quittung_erneut_nach_quittung_leer` | bestanden |
| (3) Agent B erhält 0 Einträge von A | `WiedervorlageCriteriaTests.test_kriterium_3_agent_b_getrennt` | bestanden |
| (4) Spätere Widerlegung → genau ein Widerspruchshinweis | `WiedervorlageCriteriaTests.test_kriterium_4_genau_ein_widerspruchshinweis` | bestanden |
| (5) Ein Ablageaufruf erzeugt ein Teilproblem mit richtigem parent; identische Wiederholung kein Duplikat | `WiedervorlageCriteriaTests.test_kriterium_5_teilproblem_parent_und_kein_duplikat` | bestanden |

Zusätzliche technische Tests (nicht eigene Prüfkriterien der Aufgabe, aber Absicherung):

| Zweck | Testname | Ergebnis |
| --- | --- | --- |
| MCP listet `wiedervorlage` und `teilproblem_entwurf` | `test_mcp_lists_wiedervorlage_tools` | bestanden |
| MCP-Werkzeug `teilproblem_entwurf` schreibt lokalen Entwurf | `test_teilproblem_mcp_tool` | bestanden |

Hinweis: Teilprobleme werden in diesem Repository nur als lokale Entwurfsdateien
erzeugt (`sent=false`). Es findet kein `POST` an syndiode.de statt.
