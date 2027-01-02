# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Sebastian Höger, Syndiode
"""Deterministische Vier-Schichten-Pipeline für die Kant-Musteredition."""

from __future__ import annotations

import argparse
import unicodedata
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


def _word_char(char: str) -> bool:
    return char.isalnum() or char == "_" or unicodedata.category(char).startswith("M")


def _token_boundary(text: str, start: int, end: int) -> bool:
    if _word_char(text[start]) and start > 0 and _word_char(text[start - 1]):
        return False
    if _word_char(text[end - 1]) and end < len(text) and _word_char(text[end]):
        return False
    return True


def _highlight_map(line: dict[str, Any]) -> list[str | None]:
    text = line["text"]
    marks: list[str | None] = [None] * len(text)
    previous_end = 0
    for h in line.get("highlights", []):
        start, end = h["start"], h["end"]
        if (
            not isinstance(start, int)
            or not isinstance(end, int)
            or not 0 <= start < end <= len(text)
            or start < previous_end
        ):
            raise ValueError(f"Ungültige Hervorhebung in Zeile {line['n']}")
        if h.get("rend") != "italic":
            raise ValueError(f"Unbekannte Hervorhebung: {h.get('rend')}")
        for i in range(start, end):
            marks[i] = "italic"
        previous_end = end
    return marks


def _marked(text: str, rend: str | None, fmt: str) -> str:
    value = escape(text)
    if not text or rend is None:
        return value
    if fmt == "html":
        return f"<i>{value}</i>"
    return f'<hi rend="italic">{value}</hi>'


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
        original = line["text"]
        marks = _highlight_map(line)
        # Jede Einheit behält ihren Bezug zur diplomatischen Umschrift.
        units: list[dict[str, Any]] = [
            {
                "start": i,
                "end": i + 1,
                "text": char,
                "rend": marks[i],
                "decisions": [],
            }
            for i, char in enumerate(original)
        ]
        for rule in ruleset["rules"]:
            match = rule["match"]
            replacement = rule["replacement"]
            if not match:
                raise ValueError(f"Leere Suchzeichenfolge in Regel {rule['id']}")
            scope = rule.get("scope", "literal")
            if scope not in ("token", "literal"):
                raise ValueError(f"Unbekannter Geltungsbereich: {scope}")
            text = "".join(u["text"] for u in units)
            matches: list[tuple[int, int]] = []
            pos = 0
            while True:
                found = text.find(match, pos)
                if found < 0:
                    break
                end = found + len(match)
                if scope == "token" and not _token_boundary(text, found, end):
                    pos = found + 1
                    continue
                matches.append((found, end))
                pos = end
            if not matches:
                continue
            if rule.get("action") != "replace":
                raise ValueError(f"Unbekannte Aktion: {rule.get('action')}")
            if not replacement:
                raise ValueError(
                    f"Leere Ersetzung in Regel {rule['id']} wird nicht unterstützt."
                )

            offsets = {0: 0}
            cursor = 0
            for i, unit in enumerate(units):
                cursor += len(unit["text"])
                offsets[cursor] = i + 1

            result: list[dict[str, Any]] = []
            previous = 0
            for start, end in matches:
                if start not in offsets or end not in offsets:
                    raise ValueError(
                        f"Regel {rule['id']} überschneidet teilweise eine frühere "
                        f"Änderung in Zeile {line['n']}. Regeln trennen oder zusammenfassen."
                    )
                first, last = offsets[start], offsets[end]
                selected = units[first:last]
                rends = {u["rend"] for u in selected}
                if len(rends) != 1:
                    raise ValueError(
                        f"Regel {rule['id']} überschreitet eine Hervorhebungsgrenze "
                        f"in Zeile {line['n']}."
                    )
                decision_n += 1
                prior = [d for u in selected for d in u["decisions"]]
                tei_target = prior[0]["tei_target"] if prior else f"d-{rule['id']}-{decision_n:02d}"
                decision = {
                    "id": f"d-{rule['id']}-{decision_n:02d}",
                    "locus": {
                        "page": line["page"],
                        "line": line["n"],
                        "match": match,
                        "source_start": selected[0]["start"],
                        "source_end": selected[-1]["end"],
                    },
                    "before": match,
                    "after": replacement,
                    "rule": rule["id"],
                    "rationale": rule["rationale_template"],
                    "tei_target": tei_target,
                }
                for old in prior:
                    old["tei_target"] = tei_target
                decisions.append(decision)
                result.extend(units[previous:first])
                result.append(
                    {
                        "start": selected[0]["start"],
                        "end": selected[-1]["end"],
                        "text": replacement,
                        "rend": selected[0]["rend"],
                        "decisions": prior + [decision],
                    }
                )
                previous = last
            result.extend(units[previous:])
            units = result

        out_line: dict[str, Any] = {
            "n": line["n"],
            "page": line["page"],
            "text": "".join(u["text"] for u in units),
        }
        if "highlights" in line:
            highlights: list[dict[str, Any]] = []
            cursor = 0
            for u in units:
                end = cursor + len(u["text"])
                if u["rend"]:
                    if (
                        highlights
                        and highlights[-1]["end"] == cursor
                        and highlights[-1]["rend"] == u["rend"]
                    ):
                        highlights[-1]["end"] = end
                    else:
                        highlights.append(
                            {"start": cursor, "end": end, "rend": u["rend"]}
                        )
                cursor = end
            out_line["highlights"] = highlights
        if any(u["decisions"] for u in units):
            out_line["tei_segments"] = [
                {
                    "source_start": u["start"],
                    "source_end": u["end"],
                    "text": u["text"],
                    "decisions": [d["id"] for d in u["decisions"]],
                    "tei_target": u["decisions"][0]["tei_target"],
                }
                for u in units
                if u["decisions"]
            ]
        out_lines.append(out_line)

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

    rendered_lines = []
    for line in konstitution["lines"]:
        text = line["text"]
        parts = []
        cursor = 0
        for h in line.get("highlights", []):
            parts.append(escape(text[cursor:h["start"]]))
            parts.append(_marked(text[h["start"]:h["end"]], h["rend"], "html"))
            cursor = h["end"]
        parts.append(escape(text[cursor:]))
        rendered_lines.append(
            f'<span class="lb" data-n="{line["n"]}">{"".join(parts)}</span><br>'
        )
    lines_html = "\n".join(rendered_lines)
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


def render_tei(
    befund: dict[str, Any],
    diplomatisch: dict[str, Any],
    konstitution: dict[str, Any],
) -> str:
    """TEI-P5: diplomatische und konstituierte Lesart über choice/orig/reg."""
    decision_lookup = {d["id"]: d for d in konstitution["decisions"]}
    emitted: set[str] = set()
    body_parts: list[str] = []
    for dip_line, kon_line in zip(diplomatisch["lines"], konstitution["lines"], strict=True):
        n = dip_line["n"]
        text = dip_line["text"]
        marks = _highlight_map(dip_line)
        segments = kon_line.get("tei_segments", [])

        def plain(start: int, end: int) -> str:
            parts = []
            cursor = start
            while cursor < end:
                stop = cursor + 1
                while stop < end and marks[stop] == marks[cursor]:
                    stop += 1
                parts.append(_marked(text[cursor:stop], marks[cursor], "tei"))
                cursor = stop
            return "".join(parts)

        parts = []
        reconstructed = []
        cursor = 0
        for seg in segments:
            start, end = seg["source_start"], seg["source_end"]
            if not cursor <= start < end <= len(text):
                raise ValueError(f"Ungültiger TEI-Abschnitt in Zeile {n}")
            parts.append(plain(cursor, start))
            reconstructed.append(text[cursor:start])
            target = seg["tei_target"]
            if target in emitted:
                raise ValueError(f"Doppelte TEI-Kennung: {target}")
            emitted.add(target)
            for did in seg["decisions"]:
                decision = decision_lookup[did]
                if decision["locus"]["line"] != n or decision["tei_target"] != target:
                    raise ValueError(f"Widersprüchliche TEI-Entscheidung: {did}")
            parts.append(
                f'<choice xml:id="{escape(target)}">'
                f"<orig>{plain(start, end)}</orig>"
                f"<reg>{_marked(seg['text'], marks[start], 'tei')}</reg>"
                "</choice>"
            )
            reconstructed.append(seg["text"])
            cursor = end
        parts.append(plain(cursor, len(text)))
        reconstructed.append(text[cursor:])
        if "".join(reconstructed) != kon_line["text"]:
            raise ValueError(f"TEI stimmt nicht mit dem Lesetext überein: Zeile {n}")
        body_parts.append(f'          <lb n="{n}"/>{"".join(parts)}')

    exported = [
        did
        for line in konstitution["lines"]
        for seg in line.get("tei_segments", [])
        for did in seg["decisions"]
    ]
    if sorted(exported) != sorted(decision_lookup):
        raise ValueError("TEI enthält nicht alle editorischen Entscheidungen.")

    notes = "\n".join(
        (
            f'          <note type="editorial" xml:id="note-{escape(d["id"])}" '
            f'target="#{escape(d["tei_target"])}" resp="#ruleset-{escape(konstitution["ruleset_id"])}">'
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
    tei_mod = render_tei(befund, diplomatisch, kon_mod)

    artifacts = {
        "03_konstitution.json": kon_kons,
        "03_konstitution_modernisierend.json": kon_mod,
        "04_praesentation.html": html_kons,
        "04_praesentation_modernisierend.html": html_mod,
        "export.tei.xml": tei,
        "export_modernisierend.tei.xml": tei_mod,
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
