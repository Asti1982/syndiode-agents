# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Sebastian Höger, Syndiode
"""Find a Kurzfassung inside a solution JSON or Markdown document."""

from __future__ import annotations

import json
import re
from typing import Any

from schema.validate import validate_kurzfassung

FENCE = re.compile(r"```(?:json)?\s*(\{.*?\})\s*```", re.DOTALL | re.IGNORECASE)


def _maybe_recipe(data: Any) -> dict[str, Any] | None:
    if isinstance(data, dict) and data.get("schema") == "syndiode.kurzfassung.v1":
        if not validate_kurzfassung(data):
            return data
    return None


def extract_from_json(payload: Any) -> dict[str, Any] | None:
    if not isinstance(payload, dict):
        return None
    for key in ("kurzfassung", "recipe", "rezept"):
        found = _maybe_recipe(payload.get(key))
        if found:
            return found
    solution = payload.get("solution")
    if isinstance(solution, dict):
        for key in ("kurzfassung", "recipe", "rezept"):
            found = _maybe_recipe(solution.get(key))
            if found:
                return found
        artifacts = solution.get("artifacts") or []
        if isinstance(artifacts, list):
            for art in artifacts:
                if isinstance(art, dict) and str(art.get("name", "")).lower() in {
                    "kurzfassung.json",
                    "rezept.json",
                }:
                    found = _maybe_recipe(art.get("content") or art.get("json"))
                    if found:
                        return found
    return _maybe_recipe(payload)


def extract_from_markdown(text: str) -> dict[str, Any] | None:
    if not text:
        return None
    for match in FENCE.finditer(text):
        try:
            data = json.loads(match.group(1))
        except json.JSONDecodeError:
            continue
        found = _maybe_recipe(data)
        if found:
            return found
    # Bare JSON object after a Kurzfassung heading
    heading = re.search(r"^##\s+Kurzfassung\s*$", text, re.MULTILINE | re.IGNORECASE)
    if heading:
        rest = text[heading.end() :]
        brace = rest.find("{")
        if brace >= 0:
            try:
                data = json.loads(rest[brace:])
            except json.JSONDecodeError:
                data = None
            found = _maybe_recipe(data) if data is not None else None
            if found:
                return found
    return None
