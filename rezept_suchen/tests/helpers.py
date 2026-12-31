# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Sebastian Höger, Syndiode

from __future__ import annotations

import json
import urllib.parse
from pathlib import Path

from rezept_suchen.client import FixtureTransport, HttpResponse, SyndiodeClient, json_response, text_response

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"


def load_json(name: str):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def load_text(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


def help_key(query: str) -> str:
    return "/api/help?" + urllib.parse.urlencode({"q": query, "format": "json"})


def tasks_key(status: str) -> str:
    return "/api/tasks.json?" + urllib.parse.urlencode({"status": status})


def make_client(routes: dict[str, HttpResponse]) -> SyndiodeClient:
    return SyndiodeClient(transport=FixtureTransport(routes))


def standby_response() -> HttpResponse:
    payload = load_json("standby_503.json")
    return json_response(payload, status=503, headers={"retry-after": "900"})
