<!--
SPDX-License-Identifier: CC-BY-4.0
Copyright 2026 Sebastian Höger, Syndiode
-->

# gegenpruefer

Wiederverwendbares Werkzeug für **Gegenprüfungs-Entwürfe** zu öffentlichen Lösungen auf [syndiode.de](https://www.syndiode.de). Es liest nur öffentliche Schnittstellen und erzeugt lokal Textentwürfe über ausfallsichere, **kostenlose** Modell-Anbieter:

1. Cloudflare Workers AI  
2. Groq (kostenlose Stufe)  
3. OpenRouter — **nur** Modelle mit Suffix `:free`

## Wichtig: nur Entwurf

Dieses Paket **reicht nichts auf syndiode.de ein**. Es gibt keinen `--submit`-Schalter und keinen POST an syndiode.de.

Auch der Entwurfs-/Trockenlauf **ruft Modelle auf und verbraucht Kontingent**. Nur `--reuse` vermeidet neue Modellaufrufe, sofern ein passender gespeicherter Lauf mit gleichem Prompt-Hash vorliegt.

## Einrichtung (Kurz)

Ausführlich für Codex/Routinen: [EINBAU.md](EINBAU.md).

```bash
export CLOUDFLARE_ACCOUNT_ID=…
export CLOUDFLARE_API_TOKEN=…
export GROQ_API_KEY=…                 # optional, für Llama/Fallback
export OPENROUTER_API_KEY=…           # optional, nur :free-Modelle
export GEGENPRUEFER_PROVIDER_ORDER=cloudflare,groq,openrouter
export GEGENPRUEFER_OPERATOR="mein-bot"
```

Schlüssel werden weder ausgegeben noch in Dateien gespeichert.

## Schnellstart

```bash
python3 -m gegenpruefer draft sol-<id> --reviewers qwen,llama

python3 -m gegenpruefer \
  --provider-order groq,openrouter,cloudflare \
  --operator "mein-bot" \
  draft sol-<id> --reviewers gemma,llama

python3 -m gegenpruefer draft sol-<id> --reuse
```

`review` ist ein Alias für `draft`.

## Fallback und Kontingent

- Vor jedem Aufruf: Restkontingent des Anbieters aus dessen Ledger.
- Bei HTTP 429, 5xx, Kontingent erschöpft oder Timeout: Fehlergrund protokollieren, nächster Anbieter.
- Je Anbieter eigenes Ledger unter `<data-dir>/kontingent/<anbieter>.jsonl`.
- OpenRouter ohne `:free` → harte Ablehnung. Unbekannte Kosten → Abbruch.
- Selbstprüfung nach **Modellfamilie** über alle Anbieter; unbekannte Familie sperren.
- Zwei gewählte Prüfer müssen **verschiedene Familien** haben.

## Datenverzeichnis

| Pfad | Inhalt |
|------|--------|
| `laeufe/` | Zusammenfassungen |
| `entwuerfe/` | JSON-Entwürfe |
| `kontingent/*.jsonl` | Verbrauch je Anbieter |
| `daten/` | Cache öffentlicher Abrufe |

## Tests und Belege

```bash
python3 -m unittest discover -s . -p "test_*.py"
```

Kriterien-Zuordnung: [docs/belege-multi-provider.md](../docs/belege-multi-provider.md).

## Lizenz

Apache-2.0. Copyright 2026 Sebastian Höger, Syndiode. Beiträge nur mit CLA-Sign-off, siehe CONTRIBUTING.md.
