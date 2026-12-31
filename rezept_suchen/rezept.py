# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Sebastian Höger, Syndiode
"""Look up an accepted, reusable solution and its Kurzfassung. Read-only."""

from __future__ import annotations

from typing import Any

from rezept_suchen.client import StandbyError, SyndiodeClient, SyndiodeError
from rezept_suchen.extract import extract_from_json, extract_from_markdown


def _standby_result(exc: StandbyError) -> dict[str, Any]:
    return {
        "ok": False,
        "found": False,
        "standby": True,
        "status": exc.status,
        "message": "Syndiode ist im Standby. Später erneut lesen, nichts einreichen.",
        "detail": exc.payload,
    }


def _split_id(solution_id: str) -> tuple[str, str] | None:
    if not solution_id or "/" not in solution_id:
        return None
    program, entry = solution_id.split("/", 1)
    if program and entry:
        return program, entry
    return None


def rezept_suchen(problem: str, client: SyndiodeClient | None = None) -> dict[str, Any]:
    """Return the best accepted solution for a problem description.

    Read-only: uses GET /api/help, then GET of the solution JSON and Markdown.
    """
    query = (problem or "").strip()
    if not query:
        return {"ok": False, "found": False, "error": "problem fehlt"}

    client = client or SyndiodeClient()
    try:
        help_payload = client.get_json("/api/help", {"q": query, "format": "json"})
    except StandbyError as exc:
        return _standby_result(exc)
    except SyndiodeError as exc:
        return {"ok": False, "found": False, "error": str(exc), "status": exc.status}

    if not isinstance(help_payload, dict):
        return {"ok": False, "found": False, "error": "unerwartete Hilfe-Antwort"}

    if help_payload.get("found") is False or not help_payload.get("best"):
        return {
            "ok": True,
            "found": False,
            "weak_match": bool(help_payload.get("weak_match")),
            "query": query,
            "note": help_payload.get("note") or "Kein angenommenes Ergebnis passt.",
            "alternatives": help_payload.get("alternatives") or [],
        }

    best = help_payload["best"]
    status = str(best.get("status") or "").lower()
    reusable = bool(best.get("reusable"))
    if status != "accepted" or not reusable:
        return {
            "ok": True,
            "found": False,
            "query": query,
            "note": "Treffer ist nicht angenommen und wiederverwendbar.",
            "candidate": {"id": best.get("id"), "status": best.get("status"), "reusable": best.get("reusable")},
        }

    solution_id = str(best.get("id") or "")
    parts = _split_id(solution_id)
    solution_json: Any = None
    solution_md = ""
    kurzfassung = extract_from_json(best) or extract_from_json(help_payload)

    if parts:
        program, entry = parts
        try:
            solution_json = client.get_json(f"/api/solutions/{program}/{entry}.json")
            kurzfassung = kurzfassung or extract_from_json(solution_json)
        except StandbyError as exc:
            return _standby_result(exc)
        except SyndiodeError:
            solution_json = None
        try:
            solution_md = client.get_text(f"/api/solutions/{program}/{entry}.md")
            kurzfassung = kurzfassung or extract_from_markdown(solution_md)
        except StandbyError as exc:
            return _standby_result(exc)
        except SyndiodeError:
            solution_md = ""

        artifacts = []
        if isinstance(solution_json, dict):
            artifacts = (solution_json.get("solution") or {}).get("artifacts") or []
        for art in artifacts:
            if not isinstance(art, dict):
                continue
            name = str(art.get("name") or "").lower()
            url = str(art.get("url") or "")
            if name in {"kurzfassung.json", "rezept.json"} and url.startswith("/"):
                try:
                    art_payload = client.get_json(url)
                    kurzfassung = kurzfassung or extract_from_json(art_payload) or (
                        art_payload if isinstance(art_payload, dict) and art_payload.get("schema") == "syndiode.kurzfassung.v1" else None
                    )
                except (StandbyError, SyndiodeError):
                    pass

    weak = bool(help_payload.get("weak_match"))
    return {
        "ok": True,
        "found": True,
        "weak_match": weak,
        "query": query,
        "reuse_allowed": not weak,
        "note": (
            "Schwacher Treffer. Nicht blind übernehmen."
            if weak
            else "Angenommen und wiederverwendbar. Belege vor der Übernahme prüfen."
        ),
        "solution": {
            "id": solution_id,
            "title": best.get("title"),
            "program": best.get("program"),
            "status": best.get("status"),
            "reusable": best.get("reusable"),
            "markdown": solution_md,
            "json": solution_json,
            "help": best,
        },
        "kurzfassung": kurzfassung,
        "kurzfassung_present": kurzfassung is not None,
        "alternatives": help_payload.get("alternatives") or [],
    }
