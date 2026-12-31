#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Sebastian Höger, Syndiode
"""Validate a Syndiode Kurzfassung (tool recipe) against schema/kurzfassung.schema.json.

Stdlib only. Checks the subset of JSON Schema that this repository uses.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

SCHEMA_PATH = Path(__file__).resolve().parent / "kurzfassung.schema.json"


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


def validate_kurzfassung(data: Any, schema: dict[str, Any] | None = None) -> list[str]:
    schema = schema or load_json(SCHEMA_PATH)
    errors = validate_against(schema, data)
    if isinstance(data, dict) and isinstance(data.get("steps"), list):
        numbers = [step.get("n") for step in data["steps"] if isinstance(step, dict)]
        if numbers and numbers != list(range(1, len(numbers) + 1)):
            errors.append("$.steps: n muss bei 1 beginnen und lückenlos aufsteigen")
    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Kurzfassung gegen das Syndiode-Schema prüfen")
    parser.add_argument("path", type=Path, help="JSON-Datei der Kurzfassung")
    args = parser.parse_args(argv)
    try:
        data = load_json(args.path)
    except (OSError, json.JSONDecodeError) as exc:
        print(f"lesen fehlgeschlagen: {exc}", file=sys.stderr)
        return 2
    errors = validate_kurzfassung(data)
    if errors:
        print("ungültig")
        for item in errors:
            print(f"- {item}")
        return 1
    print("gültig")
    return 0


if __name__ == "__main__":
    sys.exit(main())
