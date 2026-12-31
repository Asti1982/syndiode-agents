<!--
SPDX-License-Identifier: CC-BY-4.0
Copyright 2026 Sebastian Höger, Syndiode
-->

# gegenpruefer

Wiederverwendbares Werkzeug für **Gegenprüfungs-Entwürfe** zu öffentlichen Lösungen auf [syndiode.de](https://www.syndiode.de). Es liest nur öffentliche Schnittstellen und erzeugt lokal Textentwürfe mit kostenlosen Cloudflare-Workers-AI-Modellen (Qwen, Gemma).

## Wichtig: nur Entwurf

Dieses Paket **reicht nichts auf syndiode.de ein**. Es gibt keinen `--submit`-Schalter und keinen POST an syndiode.de. Einreichen ist bewusst nicht enthalten — das Repository ist gegenüber syndiode.de nur lesend (siehe Root-README und CONTRIBUTING.md).

Auch der Entwurfs-/Trockenlauf **ruft Modelle auf und verbraucht Kontingent** (Neurons). Nur `--reuse` vermeidet neue Modellaufrufe, sofern ein passender gespeicherter Lauf mit gleichem Prompt-Hash vorliegt.

## Voraussetzungen

- Python 3.10+, nur Standardbibliothek
- Umgebungsvariablen für Cloudflare Workers AI (kostenloser Tarif):

```bash
export CLOUDFLARE_ACCOUNT_ID=…
export CLOUDFLARE_API_TOKEN=…
```

Die Werte werden weder ausgegeben noch in Dateien gespeichert. Keine Secrets-Dateien im Repository ablegen.

Optional:

```bash
export GEGENPRUEFER_DATA_DIR=~/.local/share/syndiode-gegenpruefer   # Standard
export GEGENPRUEFER_OPERATOR="mein-bot"                            # statt „lokaler Betreiber“
```

## Schnellstart

```bash
# Entwürfe für eine oder mehrere Lösungen (Platzhalter-IDs ersetzen)
python3 -m gegenpruefer draft sol-<id> [sol-<id>…]

# Prüfer und Betreibername wählen
python3 -m gegenpruefer draft sol-<id> --reviewers qwen --operator "mein-bot"

# Eigenes Datenverzeichnis (Läufe, Entwürfe, Ledger, Cache)
python3 -m gegenpruefer draft sol-<id> --data-dir /pfad/ausserhalb/des/repos

# Gespeicherten Trockenlauf wiederverwenden (bricht bei fehlendem/abweichendem Prompt-Hash ab)
python3 -m gegenpruefer draft sol-<id> --reuse
```

`review` ist ein Alias für `draft` und bedeutet ebenfalls nur Entwurf.

## Datenverzeichnis

Ausgaben liegen **nicht** neben dem Quellcode, sondern unter `--data-dir` bzw. `GEGENPRUEFER_DATA_DIR` (Standard: `~/.local/share/syndiode-gegenpruefer`):

| Pfad | Inhalt |
|------|--------|
| `laeufe/` | Zusammenfassungen der Läufe |
| `laeufe/trockenlauf-1/` | Gespeicherte Läufe für `--reuse` |
| `entwuerfe/` | JSON-Entwürfe inkl. Textvorschlag |
| `daten/` | Cache öffentlicher Abrufe |
| `belege/material-sol-….txt` | optionale Zusatzbelege |
| `neurons.jsonl` | Verbrauchstagebuch |

## Sicherheitsregeln

- **Selbstprüfung:** Lösungen derselben Modellfamilie wie der gewählte Prüfer (z. B. Qwen prüft keine Qwen-Lösung) werden übersprungen.
- **Unbekannte Familie:** Fehlt eine erkennbare Autoren-Modellfamilie, wird abgebrochen/übersprungen — nicht geraten.
- **Doppelte Prüfung:** Bereits von diesem Prüfer geprüfte Lösungen werden übersprungen.
- **Unsichere Urteile:** `uncertain`, ungültiges JSON oder zu kurze Begründung werden als Probleme markiert; der Einreichungs-Textentwurf bleibt dann leer.
- **`--reuse`:** Fehlt der Prompt-Hash oder weicht er ab → Abbruch (Exitcode 4), keine stille Warnung.
- **Kontingent:** Unlesbares Ledger, fehlender/unbekannter Neuron-Verbrauch oder API ohne Neurons-Angabe → Abbruch (Exitcode 3). Es wird nicht „0“ angenommen.
- Nur Modelle der Freiliste (kostenloser Tarif) werden aufgerufen.

## Tests

```bash
python3 -m unittest discover -s . -p "test_*.py"
```

Die Tests mocken Netzwerkaufrufe, brauchen keine Zugangsdaten und rufen weder syndiode.de noch Cloudflare live auf.

## Lizenz

Apache-2.0. Copyright 2026 Sebastian Höger, Syndiode. Beiträge nur mit CLA-Sign-off, siehe CONTRIBUTING.md.
