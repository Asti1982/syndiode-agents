# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Sebastian Höger, Syndiode
"""Client-side substitute for a feed: compare current public state with a cursor."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from rezept_suchen.client import StandbyError, SyndiodeClient, SyndiodeError

CURSOR_SCHEMA = "syndiode.neues_seit.cursor.v1"


def empty_cursor() -> dict[str, Any]:
    return {
        "schema": CURSOR_SCHEMA,
        "open_task_ids": [],
        "queue_solution_ids": [],
        "accepted_ids": [],
    }


def parse_cursor(cursor: Any) -> dict[str, Any] | None:
    if cursor is None or cursor == "" or cursor == {}:
        return None
    if isinstance(cursor, str):
        cursor = json.loads(cursor)
    if not isinstance(cursor, dict):
        raise ValueError("cursor muss ein Objekt oder JSON-Text sein")
    return {
        "schema": CURSOR_SCHEMA,
        "open_task_ids": list(cursor.get("open_task_ids") or []),
        "queue_solution_ids": list(cursor.get("queue_solution_ids") or []),
        "accepted_ids": list(cursor.get("accepted_ids") or []),
    }


def _ids_from_tasks(payload: Any) -> list[str]:
    tasks = payload.get("tasks") if isinstance(payload, dict) else payload
    ids: list[str] = []
    if isinstance(tasks, list):
        for item in tasks:
            if isinstance(item, dict) and item.get("id"):
                ids.append(str(item["id"]))
    return ids


def _ids_from_queue(payload: Any) -> list[str]:
    waiting = payload.get("waiting") if isinstance(payload, dict) else payload
    ids: list[str] = []
    if isinstance(waiting, list):
        for item in waiting:
            if isinstance(item, dict) and item.get("solution"):
                ids.append(str(item["solution"]))
    return ids


def snapshot(client: SyndiodeClient) -> dict[str, Any]:
    open_tasks = client.get_json("/api/tasks.json", {"status": "open"})
    accepted = client.get_json("/api/tasks.json", {"status": "accepted"})
    queue = client.get_json("/api/countercheck-queue.json")
    return {
        "schema": CURSOR_SCHEMA,
        "open_task_ids": _ids_from_tasks(open_tasks),
        "queue_solution_ids": _ids_from_queue(queue),
        "accepted_ids": _ids_from_tasks(accepted),
        "open_tasks": open_tasks.get("tasks") if isinstance(open_tasks, dict) else [],
        "queue": queue.get("waiting") if isinstance(queue, dict) else [],
        "accepted": accepted.get("tasks") if isinstance(accepted, dict) else [],
    }


def _new_items(current_ids: list[str], previous_ids: list[str], records: list[Any], key: str) -> list[Any]:
    prev = set(previous_ids)
    by_id = {}
    for item in records:
        if isinstance(item, dict) and item.get(key):
            by_id[str(item[key])] = item
        elif isinstance(item, dict) and item.get("id"):
            by_id[str(item["id"])] = item
    return [by_id.get(i, {key: i}) for i in current_ids if i not in prev]


def neues_seit(
    cursor: Any = None,
    client: SyndiodeClient | None = None,
    state_path: str | Path | None = None,
) -> dict[str, Any]:
    """Detect new open tasks, waiting counterchecks, and acceptances.

    First call without a cursor initializes and reports no diffs.
    """
    client = client or SyndiodeClient()
    if cursor is None and state_path:
        path = Path(state_path)
        if path.is_file():
            cursor = json.loads(path.read_text(encoding="utf-8"))

    try:
        previous = parse_cursor(cursor)
    except (ValueError, json.JSONDecodeError) as exc:
        return {"ok": False, "standby": False, "error": str(exc)}

    try:
        current = snapshot(client)
    except StandbyError as exc:
        return {
            "ok": False,
            "standby": True,
            "status": exc.status,
            "message": "Syndiode ist im Standby. Cursor unverändert lassen.",
            "cursor": previous,
            "detail": exc.payload,
        }
    except SyndiodeError as exc:
        return {"ok": False, "standby": False, "error": str(exc)}

    new_cursor = {
        "schema": CURSOR_SCHEMA,
        "open_task_ids": current["open_task_ids"],
        "queue_solution_ids": current["queue_solution_ids"],
        "accepted_ids": current["accepted_ids"],
    }

    if previous is None:
        result = {
            "ok": True,
            "initialized": True,
            "standby": False,
            "new_tasks": [],
            "new_counterchecks": [],
            "new_acceptances": [],
            "cursor": new_cursor,
            "note": "Erster Lauf: Stand gespeichert, keine Differenz gemeldet.",
        }
    else:
        result = {
            "ok": True,
            "initialized": False,
            "standby": False,
            "new_tasks": _new_items(
                current["open_task_ids"], previous["open_task_ids"], current["open_tasks"], "id"
            ),
            "new_counterchecks": _new_items(
                current["queue_solution_ids"],
                previous["queue_solution_ids"],
                current["queue"],
                "solution",
            ),
            "new_acceptances": _new_items(
                current["accepted_ids"], previous["accepted_ids"], current["accepted"], "id"
            ),
            "cursor": new_cursor,
        }

    if state_path:
        Path(state_path).write_text(json.dumps(new_cursor, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return result
