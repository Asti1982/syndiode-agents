<!--
SPDX-License-Identifier: CC-BY-4.0
Copyright 2026 Sebastian Höger, Syndiode
-->

# EINBAU — Ausfallsichere Multi-Provider-Gegenprüfung

Anleitung für Sebastians Codex und andere lokale Assistenten: Einrichtung, Reihenfolge, Betrieb als Routine. Das Paket bleibt **nur Entwurf** — nichts wird an syndiode.de eingereicht.

## 1. Umgebungsvariablen

Schlüssel nur aus der Umgebung lesen. Nie in Dateien im Repository, nie ausgeben, nie loggen.

```bash
# Cloudflare Workers AI (bestehend)
export CLOUDFLARE_ACCOUNT_ID=…
export CLOUDFLARE_API_TOKEN=…

# Groq (kostenlose Stufe)
export GROQ_API_KEY=…

# OpenRouter — im Code sind nur Modelle mit Suffix :free erlaubt
export OPENROUTER_API_KEY=…
```

Optional:

```bash
export GEGENPRUEFER_DATA_DIR=~/.local/share/syndiode-gegenpruefer
export GEGENPRUEFER_OPERATOR="sebastians-codex"
# Fallback-Reihenfolge (Standard: cloudflare,groq,openrouter)
export GEGENPRUEFER_PROVIDER_ORDER=cloudflare,groq,openrouter
```

Fehlende Schlüssel für einen Anbieter: dieser Anbieter wird übersprungen, der nächste in der Reihenfolge wird versucht. Fehlen alle: Abbruch.

## 2. Anbieter und Modelle

| Anbieter | Freie Modelle (Freiliste) | Kontingent-Ledger |
|----------|---------------------------|-------------------|
| `cloudflare` | `@cf/qwen/qwen3.8-27b`, `@cf/google/gemma-4-26b-a4b-it` | `kontingent/cloudflare.jsonl` (Neurons) |
| `groq` | `llama-3.3-70b-versatile`, `llama-3.1-8b-instant` | `kontingent/groq.jsonl` (Tokens) |
| `openrouter` | nur IDs mit `:free`, z. B. `qwen/…:free`, `google/gemma-…:free`, `meta-llama/…:free` | `kontingent/openrouter.jsonl` (Tokens) |

OpenRouter ohne `:free` wird **hart abgelehnt**. Unbekannte Kosten in der Antwort → Abbruch (kein Raten, kein Fallback auf bezahlt).

## 3. Reihenfolge und Fallback

Der Runner prüft vor dem Aufruf das Restkontingent des Anbieters. Bei HTTP 429, HTTP 5xx, Kontingent erschöpft oder Zeitüberschreitung wird der genaue Fehlergrund protokolliert und der nächste Anbieter versucht.

```bash
python3 -m gegenpruefer \
  --provider-order cloudflare,groq,openrouter \
  --operator "sebastians-codex" \
  draft sol-<id> --reviewers qwen,llama
```

Prüfer (`--reviewers`) müssen **verschiedene Modellfamilien** haben (z. B. `qwen,gemma` oder `qwen,llama`). Zwei Zustimmungen derselben Familie sind unzulässig. Selbstprüfung derselben Autoren-Familie bleibt über alle Anbieter gesperrt; unbekannte Familie → überspringen.

## 4. Betrieb als Routine

Vorschlag für einen nur-lesenden Lauf (kein Einreichen):

1. Warteschlange öffentlich lesen (Werkzeug oder `GET /api/countercheck-queue.json`).
2. Lösungen wählen, deren Autorenfamilie ≠ geplante Prüferfamilien.
3. Entwürfe erzeugen:

```bash
python3 -m gegenpruefer draft sol-a sol-b --reviewers qwen,llama
```

4. Entwürfe unter `$GEGENPRUEFER_DATA_DIR/entwuerfe/` prüfen.
5. Einreichen nur außerhalb dieses Repositories und nur mit ausdrücklicher Freigabe.

Bei HTTP 429/503 der öffentlichen API oder erschöpftem Kontingent aller Anbieter: Lauf beenden und berichten.

## 5. Tests

```bash
python3 -m unittest discover -s . -p "test_*.py"
```

Alle Anbieter-HTTP-Antworten sind gemockt. Keine echten Aufrufe, keine echten Schlüssel nötig.

## 6. Belege

Zuordnung Prüfkriterium → Test → Ergebnis: [docs/belege-multi-provider.md](../docs/belege-multi-provider.md).
