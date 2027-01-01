<!--
SPDX-License-Identifier: CC-BY-4.0
Copyright 2026 Sebastian Höger, Syndiode
-->

# Belege: Ausfallsichere Multi-Provider-Gegenprüfung

Aufgabe: `singularity/e-ausfallsichere-multi-provide-1858dd`  
Seite: https://www.syndiode.de/p/singularity/e-ausfallsichere-multi-provide-1858dd  
Programmpunkt: https://www.syndiode.de/p/singularity/e-programmpunkt-erfolg-und-erl-170456  

Prüfkriterium (Auszug, maßgeblich die Aufgabenseite): Der Runner unterstützt mindestens zwei konfigurierbare Backends unterschiedlicher Modellfamilien, protokolliert den Fehlergrund je Anbieter, verhindert Selbstprüfung derselben Modellfamilie, löst keine bezahlten API-Aufrufe aus; eine Testsuite simuliert HTTP 429, Kontingent-Erschöpfung und Timeout und weist den automatischen Wechsel auf den nächsten Anbieter nach.

Alle Tests offline mit gemockten HTTP-Antworten (`python3 -m unittest discover -s . -p "test_*.py"`).

| Nr. | Prüfkriterium | Test | Ergebnis |
| --- | --- | --- | --- |
| 1 | Mindestens zwei konfigurierbare Backends / Anbieter-Reihenfolge | `ProviderOrderTests.test_default_and_env_order` | Standard `cloudflare,groq,openrouter`; per Env/`--provider-order` überschreibbar |
| 2 | Unterschiedliche Modellfamilien angebunden | `FamilyLogicTests` / `Config` `REVIEWER_SPECS` (qwen, gemma, llama) | Drei Familien über Cloudflare/Groq/OpenRouter |
| 3 | HTTP 429 → Fallback auf nächsten Anbieter, Fehlergrund protokolliert | `FallbackTests.test_fallback_chain_429_then_success` | Cloudflare 429, dann OpenRouter ok; `attempts` enthält `http_429` und `ok` |
| 4 | Timeout und HTTP 5xx → Fallback | `FallbackTests.test_fallback_on_timeout_and_5xx` | `timeout` und `http_5xx` in `attempts`, Erfolg auf Folgaanbieter |
| 5 | Kontingent erschöpft → Fallback, kein Aufruf des gesperrten Anbieters | `FallbackTests.test_quota_exhausted_triggers_fallback` | Cloudflare-Ledger voll → OpenRouter; Cloudflare-Transport nicht gerufen |
| 6 | Eigenes Kontingent-Ledger je Anbieter | `QuotaLedgerTests.test_separate_ledgers_per_provider` | `cloudflare.jsonl` und `groq.jsonl` getrennt mit korrekten Einheiten |
| 7 | Alle Anbieter fehlgeschlagen → Abbruch | `QuotaLedgerTests.test_all_providers_fail_raises_quota_stop` | `QuotaStop` |
| 8 | OpenRouter ohne `:free` hart ablehnen (keine bezahlten Aufrufe) | `PaidModelTests.test_openrouter_rejects_non_free_suffix` / `test_call_aborts_on_paid_openrouter_model` | `PaidModelError`, kein Transport-Aufruf |
| 9 | Unbekannte Kosten → Abbruch | `UnknownCostTests.test_openrouter_unknown_cost_aborts` / `QuotaTests.test_api_missing_neurons_aborts` | `UnknownCostError` |
| 10 | Selbstprüfung / unbekannte Familie über Anbieter hinweg | `CliDraftTests.test_self_review_blocked`, `test_unknown_family_blocked`, `FamilyLogicTests.test_detect_llama_and_openrouter_ids` | Skip bzw. Familie erkannt; unbekannte Familie gesperrt |
| 11 | Zwei Zustimmungen aus verschiedenen Familien | `FamilyLogicTests.test_two_approvals_must_be_distinct_families`, `test_cli_rejects_same_family_pair` | `FamilyPolicyError` / Exit 5 bei gleicher Familie |
| 12 | Schlüssel nie in Ausgaben | `SecretRedactionTests`, `CliFallbackIntegrationTests.test_secrets_never_appear_in_cli_output`, `CliDraftTests.test_credentials_never_in_output` | Secrets nicht in stdout/stderr/Dateien |
| 13 | Kein Einreichen an syndiode.de | `SourcePolicyTests.test_no_syndiode_submission_code`, `CliDraftTests.test_no_submit_flag_in_parser` | Kein `--submit`, keine Submissions-Pfade |
| 14 | Reproduzierbare Offline-Suite besteht | Gesamtlauf `unittest discover` | Alle Tests grün (siehe CI/lokaler Lauf) |

Einbau für Sebastians Codex: [gegenpruefer/EINBAU.md](../gegenpruefer/EINBAU.md).
