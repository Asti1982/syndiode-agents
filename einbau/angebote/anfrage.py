#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Sebastian Höger, Syndiode
"""Validiert strukturierte Angebotsanfragen ohne Versand."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
DATA_PATH = ROOT / "angebote.json"

SECRET_MARKERS = (
    "password=",
    "passwort=",
    "api_key",
    "apikey",
    "secret=",
    "bearer ",
    "begin private key",
    "authorization:",
    "einmalcode",
)

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def load_json(path: Path) -> Any:
    with path.open(encoding="utf-8") as fh:
        return json.load(fh)


def paket_ids(data: dict[str, Any]) -> set[str]:
    ids: set[str] = set()
    for paket in data.get("pakete") or []:
        if isinstance(paket, dict) and paket.get("id"):
            ids.add(str(paket["id"]))
    return ids


def _secret_hits(text: str) -> list[str]:
    lowered = text.lower()
    return [marker for marker in SECRET_MARKERS if marker in lowered]


def validate_anfrage(
    payload: Any,
    angebote: dict[str, Any] | None = None,
) -> list[str]:
    """Prüft eine synthetische oder echte Erstbeschreibung. Kein Versand."""
    errors: list[str] = []
    if not isinstance(payload, dict):
        return ["Anfrage muss ein JSON-Objekt sein"]

    angebote = angebote or load_json(DATA_PATH)
    allowed = paket_ids(angebote)

    paket_id = str(payload.get("paket_id") or "").strip()
    if not paket_id:
        errors.append("paket_id fehlt")
    elif paket_id not in allowed:
        errors.append(f"unbekanntes paket_id: {paket_id}")

    thema = str(payload.get("thema") or "").strip()
    if len(thema) < 3:
        errors.append("thema: mindestens 3 Zeichen")

    beschreibung = str(payload.get("beschreibung") or "").strip()
    if len(beschreibung) < 20:
        errors.append("beschreibung: mindestens 20 Zeichen")
    if len(beschreibung) > 4000:
        errors.append("beschreibung: höchstens 4000 Zeichen")

    umfang = payload.get("umfang_termin")
    if umfang is not None:
        umfang_s = str(umfang).strip()
        if len(umfang_s) > 300:
            errors.append("umfang_termin: höchstens 300 Zeichen")

    kontakt = payload.get("kontakt_email")
    if kontakt is not None and str(kontakt).strip():
        email = str(kontakt).strip()
        if not EMAIL_RE.match(email):
            errors.append("kontakt_email: ungültiges Format")
        # Öffentliche Beispiele: example.test / example.com erlaubt.

    # Keine Originalbelege / Pfade mit Geheimnisverdacht in Freitexten.
    for field in ("thema", "beschreibung", "umfang_termin"):
        value = payload.get(field)
        if value is None:
            continue
        hits = _secret_hits(str(value))
        for hit in hits:
            errors.append(f"{field}: Geheimnisverdacht ({hit})")

    # Harte Ablehnung verdächtiger Anhänge-Felder.
    for banned in ("datei", "attachment", "passwort", "token", "cookie"):
        if banned in {k.lower() for k in payload}:
            errors.append(f"Feld nicht erlaubt: {banned}")

    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Strukturierte Angebotsanfrage prüfen (ohne E-Mail-Versand)"
    )
    parser.add_argument("path", type=Path, help="JSON-Datei der Anfrage")
    parser.add_argument(
        "--angebote",
        type=Path,
        default=DATA_PATH,
        help="Pfad zu angebote.json",
    )
    args = parser.parse_args(argv)
    try:
        payload = load_json(args.path)
        angebote = load_json(args.angebote)
    except (OSError, json.JSONDecodeError) as exc:
        print(f"lesen fehlgeschlagen: {exc}", file=sys.stderr)
        return 2
    errors = validate_anfrage(payload, angebote)
    if errors:
        print("ungültig")
        for item in errors:
            print(f"- {item}")
        return 1
    print("gültig")
    return 0


if __name__ == "__main__":
    sys.exit(main())
