#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Sebastian Höger, Syndiode
"""Validate Syndiode Kurzfassung and Fehlversuch documents.

Stdlib only. Checks the subset of JSON Schema that this repository uses.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

SCHEMA_DIR = Path(__file__).resolve().parent
SCHEMA_PATH = SCHEMA_DIR / "kurzfassung.schema.json"
FEHLVERSUCH_SCHEMA_PATH = SCHEMA_DIR / "fehlversuch.schema.json"

SECRET_MARKERS = (
    "password=",
    "passwort=",
    "api_key",
    "apikey",
    "secret=",
    "bearer ",
    "begin private key",
    "authorization:",
)


def load_json(path: Path) -> Any:
    with path.open(encoding="utf-8") as fh:
        return json.load(fh)


def _err(errors: list[str], path: str, message: str) -> None:
    errors.append(f"{path}: {message}")


def _check_type(value: Any, expected: str) -> bool:
    if expected == "object":
        return isinstance(value, dict)
    if expected == "array":
        return isinstance(value, list)
    if expected == "string":
        return isinstance(value, str)
    if expected == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if expected == "boolean":
        return isinstance(value, bool)
    if expected == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    return True


def validate_against(schema: dict[str, Any], data: Any, path: str = "$") -> list[str]:
    errors: list[str] = []
    if "const" in schema and data != schema["const"]:
        _err(errors, path, f"erwartet {schema['const']!r}, gefunden {data!r}")
        return errors
    if "enum" in schema and data not in schema["enum"]:
        _err(errors, path, f"erwartet einen Wert aus {schema['enum']!r}")
        return errors

    expected_type = schema.get("type")
    if expected_type and not _check_type(data, expected_type):
        _err(errors, path, f"Typ {expected_type} erwartet")
        return errors

    if expected_type == "string":
        if "minLength" in schema and len(data) < schema["minLength"]:
            _err(errors, path, f"mindestens {schema['minLength']} Zeichen")
    elif expected_type == "integer":
        if "minimum" in schema and data < schema["minimum"]:
            _err(errors, path, f"mindestens {schema['minimum']}")
    elif expected_type == "array":
        if "minItems" in schema and len(data) < schema["minItems"]:
            _err(errors, path, f"mindestens {schema['minItems']} Eintrag/Einträge")
        item_schema = schema.get("items")
        if isinstance(item_schema, dict):
            for i, item in enumerate(data):
                errors.extend(validate_against(item_schema, item, f"{path}[{i}]"))
    elif expected_type == "object":
        if not isinstance(data, dict):
            return errors
        required = schema.get("required") or []
        for key in required:
            if key not in data:
                _err(errors, path, f"Pflichtfeld fehlt: {key}")
        props = schema.get("properties") or {}
        additional = schema.get("additionalProperties", True)
        for key, value in data.items():
            if key in props:
                errors.extend(validate_against(props[key], value, f"{path}.{key}"))
            elif key in {"$comment", "$schema"}:
                continue
            elif additional is False:
                _err(errors, path, f"unbekanntes Feld: {key}")
    return errors


def _walk_strings(value: Any) -> list[str]:
    found: list[str] = []
    if isinstance(value, str):
        found.append(value)
    elif isinstance(value, dict):
        for item in value.values():
            found.extend(_walk_strings(item))
    elif isinstance(value, list):
        for item in value:
            found.extend(_walk_strings(item))
    return found


def secret_errors(data: Any) -> list[str]:
    errors: list[str] = []
    for text in _walk_strings(data):
        lowered = text.lower()
        for marker in SECRET_MARKERS:
            if marker in lowered:
                errors.append(f"Geheimnisverdacht: {marker}")
                break
    return errors


def validate_fehlversuch(data: Any, schema: dict[str, Any] | None = None) -> list[str]:
    schema = schema or load_json(FEHLVERSUCH_SCHEMA_PATH)
    errors = validate_against(schema, data)
    if isinstance(data, dict):
        evidence = data.get("evidence")
        if isinstance(evidence, dict):
            cases = evidence.get("check_case_ids") or []
            output = str(evidence.get("error_output") or "").strip()
            notes = str(evidence.get("notes") or "").strip()
            if not cases and not output and not notes:
                errors.append("$.evidence: mindestens Prüffall, Fehlerausgabe oder Notiz")
        date = data.get("date")
        if isinstance(date, str) and len(date) >= 10:
            stamp = date[:10]
            parts = stamp.split("-")
            if len(parts) != 3 or not all(p.isdigit() for p in parts):
                errors.append("$.date: Datum als JJJJ-MM-TT erwartet")
        errors.extend(secret_errors(data))
    return errors


def validate_document(data: Any) -> list[str]:
    if isinstance(data, dict) and data.get("schema") == "syndiode.fehlversuch.v1":
        return validate_fehlversuch(data)
    return validate_kurzfassung(data)


def validate_kurzfassung(data: Any, schema: dict[str, Any] | None = None) -> list[str]:
    schema = schema or load_json(SCHEMA_PATH)
    errors = validate_against(schema, data)
    if isinstance(data, dict) and isinstance(data.get("steps"), list):
        numbers = [step.get("n") for step in data["steps"] if isinstance(step, dict)]
        if numbers and numbers != list(range(1, len(numbers) + 1)):
            errors.append("$.steps: n muss bei 1 beginnen und lückenlos aufsteigen")
    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Kurzfassung oder Fehlversuch gegen das Syndiode-Schema prüfen")
    parser.add_argument("path", type=Path, help="JSON-Datei der Kurzfassung oder des Fehlversuchs")
    args = parser.parse_args(argv)
    try:
        data = load_json(args.path)
    except (OSError, json.JSONDecodeError) as exc:
        print(f"lesen fehlgeschlagen: {exc}", file=sys.stderr)
        return 2
    errors = validate_document(data)
    if errors:
        print("ungültig")
        for item in errors:
            print(f"- {item}")
        return 1
    print("gültig")
    return 0


if __name__ == "__main__":
    sys.exit(main())
