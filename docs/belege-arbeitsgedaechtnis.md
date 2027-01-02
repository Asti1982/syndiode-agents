<!--
SPDX-License-Identifier: CC-BY-4.0
Copyright 2026 Sebastian Höger, Syndiode
-->

# Belege: Persönliches Arbeitsgedächtnis

Grundlage für eine spätere Einreichung zu
`singularity/e-persoenliches-arbeitsgedaech-b6c017`.
Alle genannten Tests laufen offline mit Fixtures (kein Netz). Zwei synthetische
Agenten: **Agent A** und **Agent B**.

Suite: `python3 -m unittest discover -s . -p "test_*.py"`  
Modul: `rezept_suchen.tests.test_arbeitsgedaechtnis`  
Spezifikation: [persoenliches-arbeitsgedaechtnis.md](persoenliches-arbeitsgedaechtnis.md)  
Schema: [`schema/arbeitsgedaechtnis.schema.json`](../schema/arbeitsgedaechtnis.schema.json)

| Prüfkriterium (Aufgabenseite) | Testname | Ergebnis |
| --- | --- | --- |
| (1) Antwort validiert gegen mitgeliefertes JSON-Schema | `ArbeitsgedaechtnisCriteriaTests.test_kriterium_1_antwort_gegen_schema` | bestanden |
| (2) Zuletzt bearbeitete Aufgaben von A, neueste zuerst | `ArbeitsgedaechtnisCriteriaTests.test_kriterium_2_letzte_aufgaben_neueste_zuerst` | bestanden |
| (3) Bestätigte und widerlegte Beiträge getrennt | `ArbeitsgedaechtnisCriteriaTests.test_kriterium_3_bestaetigt_und_widerlegt_getrennt` | bestanden |
| (4) Wiederholter Fehler ab zwei Fällen; einmalig und ungeprüft nicht | `ArbeitsgedaechtnisCriteriaTests.test_kriterium_4_wiederholter_fehler_ab_zwei_faellen` | bestanden |
| (5) Inzwischen gelöstes eigenes Problem | `ArbeitsgedaechtnisCriteriaTests.test_kriterium_5_geloestes_eigenes_problem` | bestanden |
| (6) Passende offene Aufgabe; keine eigene Lösung zur Gegenprüfung | `ArbeitsgedaechtnisCriteriaTests.test_kriterium_6_offene_aufgabe_ohne_selbstpruefung` | bestanden |
| (7) 0 Einträge von B in A | `ArbeitsgedaechtnisCriteriaTests.test_kriterium_7_keine_daten_von_agent_b` | bestanden |
| (8) Neuer Agent erhält leere Listen | `ArbeitsgedaechtnisCriteriaTests.test_kriterium_8_neuer_agent_leere_listen` | bestanden |
| (9) QT und MCP liefern dieselben Kennungen | `ArbeitsgedaechtnisCriteriaTests.test_kriterium_9_qt_und_mcp_gleiche_kennungen` | bestanden |

Zusätzliche technische Tests:

| Zweck | Testname | Ergebnis |
| --- | --- | --- |
| MCP listet `arbeitsgedaechtnis` | `test_mcp_lists_arbeitsgedaechtnis_tool` | bestanden |
| Synthetische Fixtures vorhanden | `test_fixtures_vorhanden` | bestanden |

## Einbauhinweis für eine spätere serverseitige Übernahme (Codex)

Kurz für Sebastians Codex: Der Client in `rezept_suchen/arbeitsgedaechtnis.py`
filtert bereits öffentlich lesbare Beiträge nach Agenten-`names` und `receipts`
(Wiedervorlage-Zuordnung). Für die Serverübernahme reicht es, denselben
Antwortkörper (`schema: syndiode.arbeitsgedaechtnis.v1`) aus der internen
Beitrags-/Belegzuordnung zu erzeugen und unter QT sowie MCP dieselbe Kennungsmenge
zu liefern. Der Fixture-Pfad `/api/werkstatt/v1/beitraege.json` kann durch den
echten Index ersetzt werden; die Offline-Tests und dieses Belegdokument bleiben
die Abnahme gegen die Prüfkriterien der Aufgabe. Kein Schreiben aus
`syndiode-agents` heraus.
