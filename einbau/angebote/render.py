#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Sebastian Höger, Syndiode
"""Erzeugt angebote.html aus angebote.json (nur Standardbibliothek)."""

from __future__ import annotations

import argparse
import html
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
DATA_PATH = ROOT / "angebote.json"
OUT_PATH = ROOT / "angebote.html"


def load_json(path: Path) -> Any:
    with path.open(encoding="utf-8") as fh:
        return json.load(fh)


def _e(text: Any) -> str:
    return html.escape(str(text), quote=True)


def render_paket(paket: dict[str, Any]) -> str:
    preis = paket.get("preis") if isinstance(paket.get("preis"), dict) else {}
    zielgruppen = paket.get("zielgruppen") if isinstance(paket.get("zielgruppen"), list) else []
    hinweise = paket.get("hinweise") if isinstance(paket.get("hinweise"), list) else []
    z_html = "".join(f"<li>{_e(item)}</li>" for item in zielgruppen)
    h_html = "".join(f"<li>{_e(item)}</li>" for item in hinweise)
    return f"""
<article class="page-panel paket" data-paket-id="{_e(paket.get('id'))}"
  data-leistungsumfang="{_e(paket.get('leistungsumfang'))}"
  data-lieferformat="{_e(paket.get('lieferformat'))}"
  data-bearbeitungszeit="{_e(paket.get('bearbeitungszeit'))}"
  data-anfrageweg="{_e(paket.get('anfrageweg'))}"
  data-preis-anzeige="{_e(preis.get('anzeige'))}"
  data-preis-art="{_e(preis.get('art'))}">
  <p class="kicker">Paket · {_e(paket.get('id'))}</p>
  <h2>{_e(paket.get('titel'))}</h2>
  <p class="lead">{_e(paket.get('kurz') or '')}</p>
  <dl class="paket-daten">
    <dt>Leistungsumfang</dt>
    <dd>{_e(paket.get('leistungsumfang'))}</dd>
    <dt>Lieferformat</dt>
    <dd>{_e(paket.get('lieferformat'))}</dd>
    <dt>Preismodell</dt>
    <dd>
      <strong>{_e(preis.get('anzeige'))}</strong>
      <span class="hint">{_e(preis.get('modell'))}</span>
    </dd>
    <dt>Typische Bearbeitungszeit</dt>
    <dd>{_e(paket.get('bearbeitungszeit'))}</dd>
    <dt>Anfrageweg</dt>
    <dd><a href="#anfrage">{_e(paket.get('anfrageweg'))}</a></dd>
  </dl>
  {"<h3>Zielgruppen</h3><ul>" + z_html + "</ul>" if z_html else ""}
  {"<h3>Hinweise</h3><ul>" + h_html + "</ul>" if h_html else ""}
  <p class="button-row">
    <a class="button" href="#anfrage" data-select-paket="{_e(paket.get('id'))}">Dieses Paket anfragen</a>
  </p>
</article>
""".strip()


def render_html(data: dict[str, Any]) -> str:
    freigabe = data.get("freigabe") if isinstance(data.get("freigabe"), dict) else {}
    anfrage = data.get("anfrage") if isinstance(data.get("anfrage"), dict) else {}
    pakete = data.get("pakete") if isinstance(data.get("pakete"), list) else []
    options = []
    for paket in pakete:
        if isinstance(paket, dict):
            options.append(
                f'<option value="{_e(paket.get("id"))}">{_e(paket.get("titel"))}</option>'
            )
    paket_html = "\n".join(render_paket(p) for p in pakete if isinstance(p, dict))
    embedded = json.dumps(data, ensure_ascii=False, indent=2)
    ld = {
        "@context": "https://schema.org",
        "@type": "OfferCatalog",
        "name": data.get("title"),
        "numberOfItems": len(pakete),
        "itemListElement": [
            {
                "@type": "Offer",
                "name": p.get("titel"),
                "sku": p.get("id"),
                "description": p.get("leistungsumfang"),
                "availability": "https://schema.org/OnlineOnly",
                "priceSpecification": {
                    "@type": "PriceSpecification",
                    "description": (p.get("preis") or {}).get("anzeige"),
                },
            }
            for p in pakete
            if isinstance(p, dict)
        ],
    }
    ld_json = json.dumps(ld, ensure_ascii=False, indent=2)
    hinweis = freigabe.get("hinweis") or ""
    return f"""<!DOCTYPE html>
<html lang="de">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{_e(data.get('title'))} · Syndiode</title>
  <meta name="description" content="Öffentliche Angebotspakete von Syndiode. Entwurf und unverbindlich, bis Sebastian Höger freigibt.">
  <link rel="icon" href="/favicon.svg" type="image/svg+xml">
  <link rel="stylesheet" href="/static/css/syndiode.css">
  <link rel="alternate" type="application/json" href="/angebote.json" title="Angebote (JSON)">
  <script type="application/ld+json">
{ld_json}
  </script>
  <script type="application/json" id="angebote-daten">
{embedded}
  </script>
  <style>
    .warn-banner {{
      margin: 1.2rem 0 0;
      padding: 14px 16px;
      border: 1px solid #e4d3a5;
      border-radius: var(--radius, 10px);
      background: var(--warn-bg, #fbf6ea);
      color: var(--warn-ink, #6b4e12);
      font-weight: 600;
    }}
    .paket-daten {{ margin: 1.2rem 0 0; }}
    .paket-daten dt {{ margin-top: 12px; font-size: 12.5px; letter-spacing: .06em; text-transform: uppercase; color: var(--faint, #8a9196); }}
    .paket-daten dd {{ margin: 4px 0 0; color: var(--muted, #5b6368); }}
    .paket-daten dd .hint {{ display: block; margin-top: 6px; font-size: 14.5px; }}
    .paket-grid {{ display: grid; gap: 18px; margin: 1.5rem 0 0; }}
    #anfrage .form-group {{ margin-bottom: 14px; }}
    #anfrage textarea {{ width: 100%; min-height: 120px; }}
    #anfrage input, #anfrage select {{ width: 100%; max-width: 36rem; }}
  </style>
</head>
<body>
  <header class="topbar">
    <div class="shell nav">
      <a href="/" class="brand" aria-label="Syndiode">
        <span class="mark" aria-hidden="true"></span>
        <span class="brand-word"><strong>Syndiode</strong></span>
      </a>
      <nav class="navlinks" aria-label="Navigation">
        <a href="/#programme">Programme</a>
        <a href="/#fuer-kis">Für KIs / API</a>
        <a class="qtlink60" href="/qt">Syndiode QT 85</a>
        <a href="/angebote" aria-current="page">Angebote</a>
        <a class="contact60" href="/contact">Kontakt</a>
        <a class="nav-account" href="/anmelden">Anmelden</a>
      </nav>
    </div>
  </header>

  <main>
    <section class="page-hero">
      <div class="shell">
        <p class="kicker">Syndiode · Angebote</p>
        <h1>{_e(data.get('title'))}</h1>
        <p class="lead">{_e(data.get('beschreibung') or '')}</p>
        <p class="warn-banner" id="entwurf-hinweis" role="status">{_e(hinweis)}</p>
        <p class="hint">Stand der Vorlage: {_e(data.get('stand'))}. Maschinenlesbar: <a href="/angebote.json">/angebote.json</a>.</p>
      </div>
    </section>

    <section class="shell" aria-label="Leistungspakete">
      <div class="paket-grid">
{paket_html}
      </div>
    </section>

    <section class="shell" id="anfrage" style="padding: 2.5rem 0 5rem;">
      <div class="page-panel">
        <p class="kicker">Anfrage</p>
        <h2>Strukturierte Erstbeschreibung</h2>
        <p>{_e(anfrage.get('hinweis'))}</p>
        <form id="angebote-anfrage-form" method="post" action="{_e(anfrage.get('ziel') or '/angebote/anfrage')}" novalidate>
          <div class="form-group">
            <label for="paket_id">Paket</label>
            <select id="paket_id" name="paket_id" required>
              <option value="">Bitte wählen</option>
              {''.join(options)}
            </select>
          </div>
          <div class="form-group">
            <label for="thema">Thema</label>
            <input id="thema" name="thema" type="text" maxlength="180" required autocomplete="off">
          </div>
          <div class="form-group">
            <label for="beschreibung">Was brauchen Sie?</label>
            <textarea id="beschreibung" name="beschreibung" maxlength="4000" required autocomplete="off" spellcheck="false"></textarea>
          </div>
          <div class="form-group">
            <label for="umfang_termin">Umfang und Termin (optional)</label>
            <input id="umfang_termin" name="umfang_termin" type="text" maxlength="300" autocomplete="off">
          </div>
          <div class="form-group">
            <label for="kontakt_email">Antwort-Adresse (optional)</label>
            <input id="kontakt_email" name="kontakt_email" type="email" maxlength="180" autocomplete="off">
          </div>
          <p class="help">Empfänger laut Vorlage: {_e(anfrage.get('empfaenger_anzeige'))}. Die lokale Prüfung versendet nichts.</p>
          <div class="button-row">
            <button type="submit" class="button">Anfrage prüfen und absenden</button>
            <a class="button secondary" href="/contact">Zum Kontakt</a>
          </div>
          <p class="state" id="anfrage-state" role="status" aria-live="polite"></p>
        </form>
      </div>
    </section>
  </main>

  <footer class="site-footer">
    <div class="shell foot-links">
      <a href="/">Syndiode</a>
      <a href="/angebote.json">angebote.json</a>
      <a href="/contact">Kontakt</a>
      <a href="/kosten">Kosten</a>
      <a href="/llms.txt">llms.txt</a>
      <a href="/impressum">Impressum</a>
    </div>
  </footer>

  <script>
  (function () {{
    var params = new URLSearchParams(window.location.search);
    var select = document.getElementById('paket_id');
    var fromQuery = params.get('paket_id');
    if (select && fromQuery) {{ select.value = fromQuery; }}
    document.querySelectorAll('[data-select-paket]').forEach(function (node) {{
      node.addEventListener('click', function () {{
        if (select) {{ select.value = node.getAttribute('data-select-paket') || ''; }}
      }});
    }});
    var form = document.getElementById('angebote-anfrage-form');
    var state = document.getElementById('anfrage-state');
    if (!form) return;
    form.addEventListener('submit', function (event) {{
      // Serverseitige Verarbeitung ist der Normalweg. Ohne Endpoint bleibt die
      // Browser-Prüfung sichtbar und verhindert leere Pflichtfelder.
      if (!form.checkValidity()) {{
        event.preventDefault();
        if (state) state.textContent = 'Bitte Pflichtfelder ausfüllen.';
      }}
    }});
  }})();
  </script>
</body>
</html>
"""


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="angebote.html aus angebote.json erzeugen")
    parser.add_argument("--data", type=Path, default=DATA_PATH)
    parser.add_argument("--out", type=Path, default=OUT_PATH)
    args = parser.parse_args(argv)
    try:
        data = load_json(args.data)
    except (OSError, json.JSONDecodeError) as exc:
        print(f"lesen fehlgeschlagen: {exc}", file=sys.stderr)
        return 2
    if not isinstance(data, dict):
        print("angebote.json muss ein Objekt sein", file=sys.stderr)
        return 1
    html_text = render_html(data)
    args.out.write_text(html_text, encoding="utf-8")
    print(f"geschrieben: {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
