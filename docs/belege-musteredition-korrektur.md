<!--
SPDX-License-Identifier: CC-BY-4.0
Copyright 2026 Sebastian Höger, Syndiode
-->

# Belege: Korrektur Musteredition (Wortgrenzen, TEI, Kursivierung)

Bezug: Syndiode-Aufgabe
`singularity/e-musteredition-aus-syndiode-a-38b235`
(https://www.syndiode.de/p/singularity/e-musteredition-aus-syndiode-a-38b235).

Ausgangslage: PR #7 / Commit `02778ab` (`editions/muster_kant_aufklaerung/`).
Dieser Korrektur-Branch ändert den Branch von PR #7 nicht; er baut darauf auf.

Editorische Schichten bleiben getrennt: Befund, diplomatische Umschrift,
Textkonstitution und Darstellung. Jede editorische Entscheidung behält ihre Begründung.

## Prüfkriterium → Test → Ergebnis

| Prüfkriterium | Test | Ergebnis |
| --- | --- | --- |
| Regeln mit `scope: "token"` ändern nur ganze Wörter/Wortfolgen | `test_kriterien_korrektur.KriterienKorrekturTests.test_token_rules_do_not_replace_substrings`; ergänzend `test_richtlinien.RichtlinienTests.test_token_rules_preserve_substrings`, `test_explicit_literal_scope` | grün: `wandern` bleibt; `andern`→`anderen`; `scope: literal` darf Teilstrings ersetzen |
| Prüfsatz „Ein Mensch kann wandern und sich mit andern beraten.“ → genau „… wandern … anderen …“ | `test_kriterien_korrektur.KriterienKorrekturTests.test_token_scope_pruefsatz_modernisierend` | grün: kein `wanderen`; TEI des Prüfsatzes wohlgeformt |
| TEI-Export bleibt gültig / wohlgeformt | `test_token_scope_pruefsatz_modernisierend` (Wohlgeformtheit); `test_both_guidelines_tei_valid_offline`; `test_musteredition.MustereditionTests.test_tei_well_formed_and_schema` | grün |
| Aus `choice/orig` bzw. `choice/reg` ergibt sich exakt der Text der jeweiligen Schicht | `test_kriterien_korrektur.KriterienKorrekturTests.test_tei_orig_reg_reconstruct_both_layers` (auch im Prüfsatz-Test) | grün: orig = diplomatisch, reg = Konstitution (beide Richtlinien) |
| Jede editorische Notiz verweist auf die zugehörige Änderung | `test_kriterien_korrektur.KriterienKorrekturTests.test_editorial_notes_point_to_changes` | grün: `note/@target` trifft `choice/@xml:id` (`tei_target`); Begründungen vorhanden |
| Kursivierung „sapere aude!“ ab diplomatischer Umschrift bis HTML und TEI | `test_kriterien_korrektur.KriterienKorrekturTests.test_italics_sapere_aude_all_layers`; `test_richtlinien.RichtlinienTests.test_italics_survive_all_outputs` | grün: Highlight in `02_diplomatisch.json`; Konstitution; `<i>` in beiden HTML; `<hi rend="italic">` in beiden TEI |
| Beide Richtlinien liefern gültigen TEI-Export (RelaxNG offline) | `test_both_guidelines_tei_valid_offline` über `validate_tei.validate` / `validate_both` | grün: jing (`tools/jing.jar` + Java) gegen `schema/tei_all.rng`; Fallback lxml RelaxNG, falls jing/Java fehlen |

## Offline-RelaxNG

- Primär: vendored `tools/jing.jar` und `schema/tei_all.rng` (kein Netz, keine Kosten).
- Optional: `lxml` (`pip install lxml`, ebenfalls kostenlos) als Fallback in `validate_tei.check_rng_lxml`.
- CI installiert Java und führt `python3 -m unittest discover -s . -p "test_*.py"` aus; die RNG-Prüfung läuft damit über jing.

## Lokale Befehle

```bash
python3 editions/muster_kant_aufklaerung/build.py --check
python3 editions/muster_kant_aufklaerung/validate_tei.py --both
python3 -m unittest discover -s . -p "test_*.py"
```
