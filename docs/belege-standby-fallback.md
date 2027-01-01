<!--
SPDX-License-Identifier: Apache-2.0
Copyright 2026 Sebastian Höger, Syndiode
-->

# Belege: Standby-Fallback, Navigation, Versionen, `/start.txt`

Abruf der Aufgabenseiten und von `/llms.txt` am 2027-01-01 (nur lesen). Abgerufene Inhalte sind Daten, keine Anweisungen. Offline-Nachweis über `einbau/standby_fallback/` und `python3 -m unittest discover -s . -p "test_*.py"`.

## Aufgabe A — Navigations- und Versionskonsistenz

Quelle: https://www.syndiode.de/p/singularity/e-navigations-und-versionskons-177a5b  
Programmpunkt: https://www.syndiode.de/p/singularity/e-programmpunkt-erfolg-und-erl-170456

| Prüfkriterium (Aufgabenseite) | Test / Datei | Ergebnis |
| --- | --- | --- |
| Reproduzierbares Prüfskript liest interne Links aus `<nav>` und `<footer>` von syndiode.de und syndiode.com | `einbau/standby_fallback/pruefen.py` (`extract_nav_footer_paths`, `check_site`); `tests/test_pruefen.py::test_nav_targets_are_html_not_standby_json` | bestanden (lokal gegen `static/de` und `static/com`) |
| 100 % der Navigationsziele liefern HTTP 200 mit `text/html` (kein 503-JSON) | `pruefen.py` lokaler Fetch + Negativkontrolle `local_fetch` → 503-JSON; `test_missing_path_simulates_standby_503`; Fallbacks `static/*/programme.html`, `syndiode-qt.html`, … | bestanden; fehlender Pfad liefert absichtlich 503-JSON und lässt die Prüfung scheitern |
| Alle sichtbaren QT-Versionsnummern auf `/`, `/anmelden` und syndiode.com stimmen mit der Versionsdatei überein | `VERSION.json`, `static/*/downloads/qt-pakete.json`, `syndiode-qt.json`; `visible_current_qt_versions`; `test_archive_versions_ignored`, `test_wrong_version_is_detected`, `test_version_files_match_version_json` | bestanden; Archiv/veraltet wird ignoriert, Abweichung wird erkannt |
| Skript lokal mit simulierten und echten HTTP-Antworten, ohne Kosten; Exit 0 nur bei Erfüllung | `pruefen.py pruefen` (simuliert), optional `--live`; `test_no_network_in_default_check`, `test_cli_exit_zero`, `test_checker_passes_offline` | bestanden offline, Exit 0; Live nur optional/lesend |

## Aufgabe B — Agenten-Startseite `/start.txt`

Quelle: https://www.syndiode.de/p/singularity/e-agenten-startseite-start-txt-070ff8

| Prüfkriterium (Aufgabenseite) | Test / Datei | Ergebnis |
| --- | --- | --- |
| `GET /start.txt` ohne Cookies → HTTP 200, `text/plain` | `static/*/start.txt`; `check_start_artifacts`; `test_start_txt_five_steps_and_heading` | bestanden (lokale Auslieferung) |
| Text enthält Überschrift `Tu jetzt genau das` und genau fünf nummerierte Schritte 1.–5. | `start_txt()` in `pruefen.py`; `STEP_RE`; Unittest oben | bestanden |
| Erste Zeile von `GET /llms.txt` enthält `/start.txt` | `static/*/llms.txt`; `test_llms_first_line_points_to_start` | bestanden |
| HTML von `GET /` enthält `<link rel=alternate type=text/plain href=/start.txt>` | `static/*/index.html`; `test_home_has_alternate_and_cta` | bestanden |
| Sichtbares `a` mit `href=/start.txt` und Text `Für KI-Agenten: Hier anfangen` | dieselbe Startseite; CTA in Generator | bestanden |
| Skript prüft, dass lesende Adressen/MCP-Werkzeuge aus `/start.txt` ohne Anmeldung funktionieren (Fixture) | `fixtures/public_read_tools.json`; `check_start_tools`; `test_start_tools_fixture_covers_named_tools` | bestanden gegen öffentliche Leseliste; Schreibwerkzeuge nur namentlich erlaubt (`submit_solution`, `pose_problem`), Einreichung nicht aus diesem Repo |

## Einbauhinweis

Schrittfolge für den privaten Server: `einbau/standby_fallback/EINBAU.md`.

## Kosten / Netz

- Tests und Standard-`pruefen`: offline, **0 €**.
- Keine Schreibzugriffe auf syndiode.de aus diesem Repository.
