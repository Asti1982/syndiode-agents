# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Sebastian Höger, Syndiode
"""Deterministische Vier-Schichten-Pipeline für die Kant-Musteredition."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
REGELN = ROOT / "regeln"


def load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def dump_json(path: Path, data: dict[str, Any]) -> None:
    path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def diplomatic_plain(diplomatisch: dict[str, Any]) -> str:
    return "\n".join(line["text"] for line in diplomatisch["lines"])


def apply_ruleset(
    diplomatisch: dict[str, Any],
    ruleset: dict[str, Any],
    *,
    befund_name: str = "01_befund.json",
    diplomatisch_name: str = "02_diplomatisch.json",
) -> dict[str, Any]:
    """Wendet eine Richtlinie zeilenweise an und protokolliert jede Änderung."""
    decisions: list[dict[str, Any]] = []
    out_lines: list[dict[str, Any]] = []
    decision_n = 0

    for line in diplomatisch["lines"]:
        text = line["text"]
        for rule in ruleset["rules"]:
            match = rule["match"]
            replacement = rule["replacement"]
            if match not in text:
                continue
            if rule.get("action") != "replace":
                raise ValueError(f"Unbekannte Aktion: {rule.get('action')}")
            count = text.count(match)
            for _ in range(count):
                decision_n += 1
                decision_id = f"d-{rule['id']}-{decision_n:02d}"
                decisions.append(
                    {
                        "id": decision_id,
                        "locus": {
                            "page": line["page"],
                            "line": line["n"],
                            "match": match,
                        },
                        "before": match,
                        "after": replacement,
                        "rule": rule["id"],
                        "rationale": rule["rationale_template"],
                    }
                )
            text = text.replace(match, replacement)
        out_lines.append(
            {
                "n": line["n"],
                "page": line["page"],
                "text": text,
            }
        )

    return {
        "$comment": (
            "SPDX-License-Identifier: CC-BY-4.0. Copyright 2026 Sebastian Höger, "
            "Syndiode. Abgeleitet aus diplomatischer Umschrift + Richtlinie."
        ),
        "schema": "syndiode.edition.konstitution.v1",
        "id": f"{diplomatisch['id']}-konstitution-{ruleset['id']}",
        "befund_ref": befund_name,
        "diplomatisch_ref": diplomatisch_name,
        "ruleset_id": ruleset["id"],
        "ruleset_title": ruleset["title"],
        "decisions": decisions,
        "lines": out_lines,
        "plain": "\n".join(item["text"] for item in out_lines),
    }


def render_presentation(
    befund: dict[str, Any],
    konstitution: dict[str, Any],
    *,
    variant_label: str,
) -> str:
    decisions_html = "\n".join(
        (
            "<li id=\"{id}\"><code>{before}</code> → <code>{after}</code> "
            "(Regel <code>{rule}</code>, AA {page},{line}): {rationale}</li>"
        ).format(
            id=escape(d["id"]),
            before=escape(d["before"]),
            after=escape(d["after"]),
            rule=escape(d["rule"]),
            page=d["locus"]["page"],
            line=d["locus"]["line"],
            rationale=escape(d["rationale"]),
        )
        for d in konstitution["decisions"]
    )
    if not decisions_html:
        decisions_html = "<li>Keine Abweichungen von der Umschrift.</li>"

    lines_html = "\n".join(
        f'<span class="lb" data-n="{line["n"]}">{escape(line["text"])}</span><br>'
        for line in konstitution["lines"]
    )
    cite = escape(befund["reference_edition"]["citation"])
    title = escape(befund["title"])
    ruleset = escape(konstitution["ruleset_title"])

    return f"""<!DOCTYPE html>
<html lang="de">
<head>
  <meta charset="utf-8">
  <title>{title} — {escape(variant_label)}</title>
  <style>
    body {{ font-family: Georgia, "Times New Roman", serif; max-width: 46rem; margin: 2rem auto; padding: 0 1rem; line-height: 1.55; color: #1c2420; background: #f7f5ef; }}
    h1 {{ font-size: 1.45rem; line-height: 1.25; }}
    .meta, .decisions {{ font-size: 0.95rem; }}
    .lesetext {{ border-left: 3px solid #164335; padding-left: 1rem; margin: 1.5rem 0; }}
    code {{ font-size: 0.9em; }}
  </style>
</head>
<body>
  <p class="meta">Öffentliche Musteredition · Schicht 4 (Präsentation) · {escape(variant_label)}</p>
  <h1>{title}</h1>
  <p class="meta">Stelle: {cite}. Richtlinie: {ruleset}.</p>
  <div class="lesetext" aria-label="Lesetext">
{lines_html}
  </div>
  <h2>Editorische Entscheidungen</h2>
  <ul class="decisions">
{decisions_html}
  </ul>
  <p class="meta">Quelle und Zeugen: siehe Schicht 1 (Befund). Diplomatische Umschrift: Schicht 2. Konstitution: Schicht 3.</p>
</body>
</html>
"""


def _choice_xml(before: str, after: str, decision_id: str) -> str:
    if before == after:
        return escape(after)
    return (
        f'<choice xml:id="{escape(decision_id)}">'
        f"<orig>{escape(before)}</orig>"
        f"<reg>{escape(after)}</reg>"
        f"</choice>"
    )


def render_tei(
    befund: dict[str, Any],
    diplomatisch: dict[str, Any],
    konstitution: dict[str, Any],
) -> str:
    """TEI-P5: diplomatische und konstituierte Lesart über choice/orig/reg."""
    decisions_by_line: dict[int, list[dict[str, Any]]] = {}
    for decision in konstitution["decisions"]:
        decisions_by_line.setdefault(decision["locus"]["line"], []).append(decision)

    body_parts: list[str] = []
    for dip_line, kon_line in zip(diplomatisch["lines"], konstitution["lines"], strict=True):
        n = dip_line["n"]
        text = dip_line["text"]
        line_decisions = decisions_by_line.get(n, [])
        # Längere Matches zuerst, damit Teilstrings nicht vorgezogen werden.
        line_decisions = sorted(line_decisions, key=lambda d: len(d["before"]), reverse=True)
        rendered = escape(text)
        for decision in line_decisions:
            needle = escape(decision["before"])
            replacement = _choice_xml(decision["before"], decision["after"], decision["id"])
            if needle not in rendered:
                raise ValueError(
                    f"Entscheidung {decision['id']} nicht in Zeile {n} gefunden"
                )
            rendered = rendered.replace(needle, replacement, 1)
        body_parts.append(f'          <lb n="{n}"/>{rendered}')

    notes = "\n".join(
        (
            f'          <note type="editorial" xml:id="note-{escape(d["id"])}" '
            f'target="#{escape(d["id"])}" resp="#ruleset-{escape(konstitution["ruleset_id"])}">'
            f'{escape(d["rationale"])} Regel: {escape(d["rule"])}.'
            f"</note>"
        )
        for d in konstitution["decisions"]
    )

    ref = befund["reference_edition"]
    dig = befund["digitization"]
    title = escape(befund["title"])
    work_title = befund["work"]["title"].rstrip(".")
    bibl = (
        f"{escape(befund['work']['author'])}: {escape(work_title)}. "
        f"In: {escape(ref['series'])}, Band {escape(str(ref['volume_label']))}, "
        f"{escape(ref['place'])} {ref['year']}, S. {ref['page']}, "
        f"Z. {ref['lines']['from']}–{ref['lines']['to']}. "
        f"Digitalisat: {escape(dig['provider'])}, {escape(dig['url'])} "
        f"(Abruf {escape(dig['retrieved'])})."
    )

    return f"""<?xml version="1.0" encoding="UTF-8"?>
<TEI xmlns="http://www.tei-c.org/ns/1.0" xml:id="{escape(befund['id'])}">
  <teiHeader>
    <fileDesc>
      <titleStmt>
        <title>{title}</title>
        <author>{escape(befund['work']['author'])}</author>
        <editor>Syndiode-Musteredition</editor>
      </titleStmt>
      <publicationStmt>
        <publisher>Syndiode</publisher>
        <availability status="free">
          <p>Quelltext Kant gemeinfrei. Editorische Schichten CC BY 4.0.</p>
        </availability>
      </publicationStmt>
      <sourceDesc>
        <bibl>{bibl}</bibl>
      </sourceDesc>
    </fileDesc>
    <encodingDesc>
      <editorialDecl>
        <p>Vier Schichten: Befund, diplomatische Umschrift, Textkonstitution, Präsentation. Abweichungen stehen in choice/orig/reg; Begründungen in note. Richtlinie: {escape(konstitution['ruleset_id'])} ({escape(konstitution['ruleset_title'])}).</p>
      </editorialDecl>
    </encodingDesc>
  </teiHeader>
  <text>
    <body>
      <div type="edition" xml:id="lesetext">
        <p xml:id="p-aa08-035">
{chr(10).join(body_parts)}
        </p>
        <div type="editorial-notes">
{notes}
        </div>
      </div>
    </body>
  </text>
</TEI>
"""


def build_all(*, write: bool = True) -> dict[str, Any]:
    befund = load_json(DATA / "01_befund.json")
    diplomatisch = load_json(DATA / "02_diplomatisch.json")
    konservativ = load_json(REGELN / "konservativ.json")
    modernisierend = load_json(REGELN / "modernisierend.json")

    kon_kons = apply_ruleset(diplomatisch, konservativ)
    kon_mod = apply_ruleset(diplomatisch, modernisierend)

    html_kons = render_presentation(befund, kon_kons, variant_label="konservativ")
    html_mod = render_presentation(befund, kon_mod, variant_label="modernisierend")
    tei = render_tei(befund, diplomatisch, kon_kons)

    artifacts = {
        "03_konstitution.json": kon_kons,
        "03_konstitution_modernisierend.json": kon_mod,
        "04_praesentation.html": html_kons,
        "04_praesentation_modernisierend.html": html_mod,
        "export.tei.xml": tei,
    }

    if write:
        for name, payload in artifacts.items():
            path = DATA / name
            if isinstance(payload, dict):
                dump_json(path, payload)
            else:
                path.write_text(payload if payload.endswith("\n") else payload + "\n", encoding="utf-8")

    return artifacts


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check",
        action="store_true",
        help="Nur prüfen, dass gespeicherte Artefakte reproduzierbar sind",
    )
    args = parser.parse_args(argv)

    built = build_all(write=not args.check)
    if args.check:
        for name, payload in built.items():
            path = DATA / name
            existing = path.read_text(encoding="utf-8")
            expected = (
                json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
                if isinstance(payload, dict)
                else (payload if payload.endswith("\n") else payload + "\n")
            )
            if existing != expected:
                raise SystemExit(f"Nicht reproduzierbar: {path}")
        print("reproduzierbar")
        return 0

    print("geschrieben:")
    for name in built:
        print(f"  data/{name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
