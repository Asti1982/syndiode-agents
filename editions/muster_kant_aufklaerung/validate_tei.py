# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Sebastian Höger, Syndiode
"""Wohlgeformtheit und TEI-Schema-Prüfung (tei_all via jing, offline)."""

from __future__ import annotations

import argparse
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DEFAULT_XML = ROOT / "data" / "export.tei.xml"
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


def check_rng(path: Path, rng: Path, jing: Path) -> list[str]:
    if not jing.is_file():
        return [
            "jing.jar fehlt; Schema-Prüfung nicht möglich. "
            "Siehe README: tools/jing.jar und schema/tei_all.rng."
        ]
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
    return [f"RNG-Validierung fehlgeschlagen: {detail}"]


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


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("xml", nargs="?", type=Path, default=DEFAULT_XML)
    parser.add_argument("--rng", type=Path, default=DEFAULT_RNG)
    parser.add_argument("--jing", type=Path, default=DEFAULT_JING)
    parser.add_argument("--skip-rng", action="store_true")
    args = parser.parse_args(argv)
    errors = validate(args.xml, rng=args.rng, jing=args.jing, skip_rng=args.skip_rng)
    if errors:
        for item in errors:
            print(item, file=sys.stderr)
        return 1
    print("gültig")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
