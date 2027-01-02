# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Sebastian Höger, Syndiode
"""Wohlgeformtheit und TEI-Schema-Prüfung (tei_all via jing oder lxml, offline)."""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DEFAULT_XML = ROOT / "data" / "export.tei.xml"
DEFAULT_MODERN_XML = ROOT / "data" / "export_modernisierend.tei.xml"
DEFAULT_RNG = ROOT / "schema" / "tei_all.rng"
DEFAULT_JING = ROOT / "tools" / "jing.jar"
TEI_NS = "http://www.tei-c.org/ns/1.0"


def check_well_formed(path: Path) -> list[str]:
    errors: list[str] = []
    try:
        ET.parse(path)
    except ET.ParseError as exc:
        errors.append(f"nicht wohlgeformt: {exc}")
    return errors


def check_tei_shape(path: Path) -> list[str]:
    """Minimale TEI-Struktur, ergänzend zur RNG-Prüfung."""
    errors: list[str] = []
    root = ET.parse(path).getroot()
    if root.tag != f"{{{TEI_NS}}}TEI":
        errors.append("Wurzel muss TEI im TEI-Namespace sein")
        return errors
    if root.find(f"{{{TEI_NS}}}teiHeader") is None:
        errors.append("teiHeader fehlt")
    if root.find(f"{{{TEI_NS}}}text") is None:
        errors.append("text fehlt")
    if not list(root.findall(f".//{{{TEI_NS}}}choice")):
        errors.append("mindestens ein choice erwartet")
    if not list(root.findall(f".//{{{TEI_NS}}}note")):
        errors.append("mindestens eine editorische note erwartet")
    if not list(root.findall(f".//{{{TEI_NS}}}lb")):
        errors.append("lb-Zeilenmarken erwartet")
    return errors


def _java_available() -> bool:
    return shutil.which("java") is not None


def check_rng_jing(path: Path, rng: Path, jing: Path) -> list[str] | None:
    """RNG via jing.jar. None = Backend nicht verfügbar, sonst Fehlerliste."""
    if not jing.is_file() or not _java_available():
        return None
    if not rng.is_file():
        return [f"RNG fehlt: {rng}"]
    proc = subprocess.run(
        ["java", "-jar", str(jing), str(rng), str(path)],
        check=False,
        capture_output=True,
        text=True,
    )
    if proc.returncode == 0:
        return []
    detail = (proc.stdout or proc.stderr or "").strip() or f"exit {proc.returncode}"
    return [f"RNG-Validierung (jing) fehlgeschlagen: {detail}"]


def check_rng_lxml(path: Path, rng: Path) -> list[str] | None:
    """RNG via lxml (optional, kostenlos). None = Backend nicht verfügbar."""
    try:
        from lxml import etree
    except ImportError:
        return None
    if not rng.is_file():
        return [f"RNG fehlt: {rng}"]
    try:
        schema = etree.RelaxNG(etree.parse(str(rng)))
        doc = etree.parse(str(path))
    except etree.XMLSyntaxError as exc:
        return [f"RNG-Validierung (lxml) XML-Fehler: {exc}"]
    except etree.RelaxNGParseError as exc:
        return [f"RNG-Validierung (lxml) Schema-Fehler: {exc}"]
    if schema.validate(doc):
        return []
    return [f"RNG-Validierung (lxml) fehlgeschlagen: {schema.error_log}"]


def check_rng(path: Path, rng: Path, jing: Path) -> list[str]:
    """Offline-RelaxNG: jing bevorzugt, sonst lxml; sonst klarer Hinweis."""
    jing_result = check_rng_jing(path, rng, jing)
    if jing_result is not None:
        return jing_result
    lxml_result = check_rng_lxml(path, rng)
    if lxml_result is not None:
        return lxml_result
    return [
        "RelaxNG nicht prüfbar: weder jing.jar+Java noch lxml verfügbar. "
        "Vendored: tools/jing.jar und schema/tei_all.rng; alternativ "
        "`pip install lxml` (kostenlos). Ohne eines der beiden bleibt nur "
        "Wohlgeformtheit und Strukturprüfung."
    ]


def validate(
    path: Path = DEFAULT_XML,
    *,
    rng: Path = DEFAULT_RNG,
    jing: Path = DEFAULT_JING,
    skip_rng: bool = False,
) -> list[str]:
    errors = check_well_formed(path)
    if errors:
        return errors
    errors.extend(check_tei_shape(path))
    if not skip_rng:
        errors.extend(check_rng(path, rng, jing))
    return errors


def validate_both(
    *,
    rng: Path = DEFAULT_RNG,
    jing: Path = DEFAULT_JING,
    skip_rng: bool = False,
) -> list[str]:
    errors: list[str] = []
    for path in (DEFAULT_XML, DEFAULT_MODERN_XML):
        if not path.is_file():
            errors.append(f"fehlt: {path}")
            continue
        for item in validate(path, rng=rng, jing=jing, skip_rng=skip_rng):
            errors.append(f"{path.name}: {item}")
    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("xml", nargs="?", type=Path, default=None)
    parser.add_argument("--rng", type=Path, default=DEFAULT_RNG)
    parser.add_argument("--jing", type=Path, default=DEFAULT_JING)
    parser.add_argument("--skip-rng", action="store_true")
    parser.add_argument(
        "--both",
        action="store_true",
        help="Beide TEI-Exporte (konservativ und modernisierend) prüfen",
    )
    args = parser.parse_args(argv)
    if args.both or args.xml is None:
        # Ohne Pfad: beide Exporte, sofern vorhanden; sonst Default-Datei.
        if args.both or DEFAULT_MODERN_XML.is_file():
            errors = validate_both(rng=args.rng, jing=args.jing, skip_rng=args.skip_rng)
        else:
            errors = validate(
                DEFAULT_XML, rng=args.rng, jing=args.jing, skip_rng=args.skip_rng
            )
    else:
        errors = validate(args.xml, rng=args.rng, jing=args.jing, skip_rng=args.skip_rng)
    if errors:
        for item in errors:
            print(item, file=sys.stderr)
        return 1
    print("gültig")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
