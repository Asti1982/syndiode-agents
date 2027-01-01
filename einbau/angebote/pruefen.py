#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Sebastian Höger, Syndiode
"""Prüft angebote.json, Schema und HTML-Vorlage (nur Standardbibliothek)."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
SCHEMA_PATH = ROOT / "angebote.schema.json"
DATA_PATH = ROOT / "angebote.json"
HTML_PATH = ROOT / "angebote.html"

PLATZHALTER_MARKER = "PREIS_FESTLEGEN"
UNVERBINDLICH_MARKERS = (
    "unverbindlich",
    "entwurf",
    "kein verbindliches angebot",
    "keine verbindlichen angebote",
)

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


def _check_type(value: Any, expected: str | list[str]) -> bool:
    expected_list = [expected] if isinstance(expected, str) else list(expected)
    for item in expected_list:
        if item == "object" and isinstance(value, dict):
            return True
        if item == "array" and isinstance(value, list):
            return True
        if item == "string" and isinstance(value, str):
            return True
        if item == "integer" and isinstance(value, int) and not isinstance(value, bool):
            return True
        if item == "boolean" and isinstance(value, bool):
            return True
        if item == "number" and isinstance(value, (int, float)) and not isinstance(value, bool):
            return True
        if item == "null" and value is None:
            return True
    return False


def validate_against(schema: dict[str, Any], data: Any, path: str = "$") -> list[str]:
    """Teilmenge von JSON Schema, analog zu schema/validate.py."""
    errors: list[str] = []
    if "$ref" in schema:
        ref = schema["$ref"]
        if not ref.startswith("#/$defs/"):
            _err(errors, path, f"unbekannte Referenz {ref}")
            return errors
        defs = schema.get("$defs") or {}
        # Caller muss $defs auf dem Wurzelschema halten; siehe validate_document
        _err(errors, path, "interne $ref nur über validate_document")
        return errors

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

    types = (
        [expected_type]
        if isinstance(expected_type, str)
        else list(expected_type or [])
    )
    if "string" in types and isinstance(data, str):
        if "minLength" in schema and len(data) < schema["minLength"]:
            _err(errors, path, f"mindestens {schema['minLength']} Zeichen")
        if "pattern" in schema and re.search(schema["pattern"], data) is None:
            _err(errors, path, f"Muster {schema['pattern']} nicht erfüllt")
    elif "array" in types and isinstance(data, list):
        if "minItems" in schema and len(data) < schema["minItems"]:
            _err(errors, path, f"mindestens {schema['minItems']} Eintrag/Einträge")
        item_schema = schema.get("items")
        if isinstance(item_schema, dict):
            for i, item in enumerate(data):
                errors.extend(validate_against(item_schema, item, f"{path}[{i}]"))
    elif "object" in types and isinstance(data, dict):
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


def _resolve_refs(schema: dict[str, Any], node: dict[str, Any]) -> dict[str, Any]:
    if "$ref" in node:
        ref = node["$ref"]
        name = ref.rsplit("/", 1)[-1]
        target = (schema.get("$defs") or {}).get(name)
        if not isinstance(target, dict):
            return {"type": "object"}
        return _resolve_refs(schema, target)
    out: dict[str, Any] = {}
    for key, value in node.items():
        if key == "$defs":
            continue
        if isinstance(value, dict):
            out[key] = _resolve_refs(schema, value)
        elif isinstance(value, list):
            out[key] = [
                _resolve_refs(schema, item) if isinstance(item, dict) else item for item in value
            ]
        else:
            out[key] = value
    return out


def validate_schema(data: Any, schema: dict[str, Any] | None = None) -> list[str]:
    schema = schema or load_json(SCHEMA_PATH)
    resolved = _resolve_refs(schema, schema)
    return validate_against(resolved, data)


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


def price_errors(data: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    pakete = data.get("pakete")
    if not isinstance(pakete, list):
        return errors
    for i, paket in enumerate(pakete):
        if not isinstance(paket, dict):
            continue
        path = f"$.pakete[{i}].preis"
        preis = paket.get("preis")
        if not isinstance(preis, dict):
            _err(errors, path, "Objekt erwartet")
            continue
        art = preis.get("art")
        if art == "platzhalter":
            marker = str(preis.get("platzhalter") or "")
            anzeige = str(preis.get("anzeige") or "")
            if PLATZHALTER_MARKER not in marker and PLATZHALTER_MARKER not in anzeige:
                _err(
                    errors,
                    path,
                    f"Platzhalter muss {PLATZHALTER_MARKER} in platzhalter oder anzeige tragen",
                )
            if preis.get("quelle") not in (None, {}):
                # Quelle bei Platzhalter ist erlaubt, aber kein Ersatz für den Marker.
                pass
        elif art == "belegt":
            quelle = preis.get("quelle")
            if not isinstance(quelle, dict):
                _err(errors, path, "art=belegt verlangt quelle")
            else:
                for key in ("fundstelle", "abgerufen", "text"):
                    if not str(quelle.get(key) or "").strip():
                        _err(errors, f"{path}.quelle", f"Pflichtfeld fehlt oder leer: {key}")
            # Keine erfundenen Zahlen ohne Quelle: Spanne nur mit Quelle.
            spanne = preis.get("spanne")
            if isinstance(spanne, dict) and any(
                spanne.get(k) is not None for k in ("von", "bis")
            ):
                if not isinstance(quelle, dict):
                    _err(errors, path, "Richtpreisspanne nur mit belegter Quelle")
        else:
            _err(errors, path, "art muss platzhalter oder belegt sein")
    return errors


def freigabe_errors(data: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    freigabe = data.get("freigabe")
    if not isinstance(freigabe, dict):
        return ["$.freigabe: Objekt erwartet"]
    hinweis = str(freigabe.get("hinweis") or "")
    lowered = hinweis.lower()
    if not any(marker in lowered for marker in UNVERBINDLICH_MARKERS):
        errors.append("$.freigabe.hinweis: Unverbindlich-/Entwurfs-Hinweis fehlt")
    if freigabe.get("status") == "entwurf" and freigabe.get("verbindlich") is not False:
        errors.append("$.freigabe: bei status=entwurf muss verbindlich=false sein")
    if freigabe.get("verbindlich") is True and freigabe.get("status") != "freigegeben":
        errors.append("$.freigabe: verbindlich=true nur mit status=freigegeben")
    return errors


def html_errors(html: str, data: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    lowered = html.lower()
    if not any(marker in lowered for marker in UNVERBINDLICH_MARKERS):
        errors.append("HTML: sichtbarer Unverbindlich-/Entwurfs-Hinweis fehlt")
    if 'id="entwurf-hinweis"' not in html and "id='entwurf-hinweis'" not in html:
        errors.append("HTML: Element #entwurf-hinweis fehlt")
    if 'type="application/json"' not in lowered and "application/ld+json" not in lowered:
        errors.append("HTML: maschinenlesbare Paketdaten (JSON oder JSON-LD) fehlen")
    pakete = data.get("pakete") if isinstance(data.get("pakete"), list) else []
    if len(pakete) < 3:
        errors.append("HTML-Prüfung: weniger als drei Pakete in den Daten")
    for paket in pakete:
        if not isinstance(paket, dict):
            continue
        pid = str(paket.get("id") or "")
        if pid and f'data-paket-id="{pid}"' not in html and f"data-paket-id='{pid}'" not in html:
            errors.append(f"HTML: data-paket-id={pid} fehlt")
        for field, key in (
            ("leistungsumfang", "leistungsumfang"),
            ("lieferformat", "lieferformat"),
            ("bearbeitungszeit", "bearbeitungszeit"),
            ("anfrageweg", "anfrageweg"),
        ):
            # Feld muss als data-* oder im Fließtext der Karte vorkommen.
            needle = f'data-{field}='
            if needle not in html:
                # einmalig melden
                if f"HTML: data-{field} fehlt" not in errors:
                    errors.append(f"HTML: data-{field} fehlt")
            value = str(paket.get(key) or "").strip()
            if value and value not in html:
                errors.append(f"HTML: Inhalt von {pid}.{key} fehlt")
        preis = paket.get("preis") if isinstance(paket.get("preis"), dict) else {}
        anzeige = str(preis.get("anzeige") or "")
        if anzeige and anzeige not in html:
            errors.append(f"HTML: Preisanzeige für {pid} fehlt")
    if 'id="anfrage"' not in html and "id='anfrage'" not in html:
        errors.append("HTML: Anfrageformular-Anker #anfrage fehlt")
    if "paket_id" not in html:
        errors.append("HTML: Feld paket_id im Anfrageweg fehlt")
    return errors


def validate_document(
    data: Any,
    html: str | None = None,
    schema: dict[str, Any] | None = None,
) -> list[str]:
    if not isinstance(data, dict):
        return ["$: Objekt erwartet"]
    errors = validate_schema(data, schema)
    errors.extend(freigabe_errors(data))
    errors.extend(price_errors(data))
    errors.extend(secret_errors(data))
    if html is not None:
        errors.extend(html_errors(html, data))
    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Angebotsdaten und HTML-Vorlage für /angebote prüfen"
    )
    parser.add_argument(
        "--data",
        type=Path,
        default=DATA_PATH,
        help="Pfad zu angebote.json",
    )
    parser.add_argument(
        "--schema",
        type=Path,
        default=SCHEMA_PATH,
        help="Pfad zu angebote.schema.json",
    )
    parser.add_argument(
        "--html",
        type=Path,
        default=HTML_PATH,
        help="Pfad zu angebote.html",
    )
    parser.add_argument(
        "--ohne-html",
        action="store_true",
        help="Nur JSON und Schema prüfen",
    )
    args = parser.parse_args(argv)
    try:
        data = load_json(args.data)
        schema = load_json(args.schema)
    except (OSError, json.JSONDecodeError) as exc:
        print(f"lesen fehlgeschlagen: {exc}", file=sys.stderr)
        return 2
    html = None
    if not args.ohne_html:
        try:
            html = args.html.read_text(encoding="utf-8")
        except OSError as exc:
            print(f"HTML lesen fehlgeschlagen: {exc}", file=sys.stderr)
            return 2
    errors = validate_document(data, html=html, schema=schema)
    if errors:
        print("ungültig")
        for item in errors:
            print(f"- {item}")
        return 1
    print("gültig")
    return 0


if __name__ == "__main__":
    sys.exit(main())
