# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Sebastian Höger, Syndiode
"""Client-side personal working memory per agent.

Read-only against syndiode.de. Reuses receipt/name assignment from Wiedervorlage.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from rezept_suchen.client import StandbyError, SyndiodeClient, SyndiodeError
from rezept_suchen.wiedervorlage import load_agent_state, register_receipts, save_agent_state

MEMORY_SCHEMA = "syndiode.arbeitsgedaechtnis.v1"
BEITRAEGE_PATH = "/api/werkstatt/v1/beitraege.json"
TASKS_OPEN_PATH = "/api/tasks.json"
QUEUE_PATH = "/api/countercheck-queue.json"

CONFIRMED_STATUSES = frozenset({"accepted", "confirmed"})
REFUTED_STATUSES = frozenset({"refuted", "widerlegt", "rejected"})
WAIT_STATUSES = frozenset({"wait", "waiting", "pending", "ungeprueft", "unchecked", ""})
FAILED_STATUSES = frozenset({"refuted", "widerlegt", "rejected", "failed", "error"})
ACCEPTED_EVENT_TYPES = frozenset({"automatisch_angenommen", "loesung_angenommen"})


def register_names(path: Path | str, agent_id: str, names: list[str]) -> dict[str, Any]:
    """Attach public participant names/aliases to an agent state file."""
    state_path = Path(path)
    state = load_agent_state(state_path, agent_id)
    known = {n.strip().lower() for n in state.get("names") or [] if str(n).strip()}
    for name in names:
        cleaned = str(name).strip()
        if cleaned and cleaned.lower() not in known:
            state.setdefault("names", []).append(cleaned)
            known.add(cleaned.lower())
    if not state.get("names"):
        state["names"] = [agent_id]
    save_agent_state(state_path, state)
    return state


def _aliases(state: dict[str, Any]) -> set[str]:
    names = [str(x).strip().lower() for x in (state.get("names") or []) if str(x).strip()]
    if not names:
        names = [str(state.get("agent_id") or "").strip().lower()]
    return {n for n in names if n}


def _is_own(participant: str, aliases: set[str]) -> bool:
    return str(participant or "").strip().lower() in aliases


def _task_key(item: dict[str, Any]) -> str:
    task = item.get("task") or ""
    if isinstance(task, str) and task.startswith("/api/tasks/"):
        return task[len("/api/tasks/") :]
    program = item.get("program") or ""
    entry = item.get("entry") or ""
    if program and entry:
        return f"{program}/{entry}"
    return str(task or item.get("id") or "")


def _program_of(task: str) -> str:
    task = str(task or "")
    if "/" in task:
        return task.split("/", 1)[0]
    return task


def _fetch_beitraege(client: SyndiodeClient) -> list[dict[str, Any]]:
    try:
        payload = client.get_json(BEITRAEGE_PATH)
    except SyndiodeError:
        return []
    if isinstance(payload, list):
        return [x for x in payload if isinstance(x, dict)]
    if isinstance(payload, dict):
        items = payload.get("beitraege") or payload.get("items") or payload.get("contributions") or []
        return [x for x in items if isinstance(x, dict)]
    return []


def _fetch_open_tasks(client: SyndiodeClient) -> list[dict[str, Any]]:
    payload = client.get_json(TASKS_OPEN_PATH, {"status": "open"})
    if isinstance(payload, dict):
        tasks = payload.get("tasks") or []
        return [t for t in tasks if isinstance(t, dict)]
    if isinstance(payload, list):
        return [t for t in payload if isinstance(t, dict)]
    return []


def _fetch_queue(client: SyndiodeClient) -> list[dict[str, Any]]:
    payload = client.get_json(QUEUE_PATH)
    if isinstance(payload, dict):
        waiting = payload.get("waiting") or []
        return [w for w in waiting if isinstance(w, dict)]
    return []


def _fetch_changes(client: SyndiodeClient, receipt: str, since: int = 0) -> list[dict[str, Any]]:
    payload = client.get_json("/api/changes", {"since": str(since), "receipt": receipt})
    if not isinstance(payload, dict):
        return []
    events = payload.get("events") or []
    return [e for e in events if isinstance(e, dict)]


def _own_beitraege(beitraege: list[dict[str, Any]], aliases: set[str]) -> list[dict[str, Any]]:
    own: list[dict[str, Any]] = []
    for item in beitraege:
        participant = str(item.get("participant") or item.get("author") or item.get("name") or "")
        if _is_own(participant, aliases):
            own.append(item)
    return own


def _recent_tasks(own: list[dict[str, Any]]) -> list[dict[str, Any]]:
    ordered = sorted(own, key=lambda x: str(x.get("at") or ""), reverse=True)
    seen: set[str] = set()
    result: list[dict[str, Any]] = []
    for item in ordered:
        task = _task_key(item)
        if not task or task in seen:
            continue
        kind = str(item.get("kind") or "loesung")
        if kind not in ("loesung", "pruefung", "problem"):
            kind = "loesung"
        result.append(
            {
                "task": task,
                "at": str(item.get("at") or ""),
                "kind": kind,
                "contribution_id": str(item.get("id") or item.get("contribution_id") or ""),
            }
        )
        seen.add(task)
    return result


def _split_confirmed_refuted(own: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    confirmed: list[dict[str, Any]] = []
    refuted: list[dict[str, Any]] = []
    for item in own:
        kind = str(item.get("kind") or "")
        if kind not in ("loesung", "pruefung"):
            continue
        status = str(item.get("status") or "").lower()
        if status in WAIT_STATUSES:
            continue
        entry = {
            "contribution_id": str(item.get("id") or item.get("contribution_id") or ""),
            "task": _task_key(item),
            "kind": kind,
            "status": status,
            "at": str(item.get("at") or ""),
        }
        if status in CONFIRMED_STATUSES:
            entry["status"] = "accepted" if status == "accepted" else "confirmed"
            confirmed.append(entry)
        elif status in REFUTED_STATUSES:
            if status not in ("refuted", "widerlegt", "rejected"):
                entry["status"] = "refuted"
            refuted.append(entry)
    confirmed.sort(key=lambda x: str(x.get("contribution_id") or ""))
    refuted.sort(key=lambda x: str(x.get("contribution_id") or ""))
    return confirmed, refuted


def _repeated_errors(own: list[dict[str, Any]]) -> list[dict[str, Any]]:
    buckets: dict[str, list[dict[str, Any]]] = {}
    for item in own:
        status = str(item.get("status") or "").lower()
        if status in WAIT_STATUSES:
            continue
        if status not in FAILED_STATUSES and not item.get("error_kind"):
            continue
        # Ungeprüfte Beiträge zählen nicht; nur geprüfte Fehlschläge.
        if status not in FAILED_STATUSES:
            continue
        error_kind = str(item.get("error_kind") or "").strip()
        if not error_kind:
            continue
        buckets.setdefault(error_kind, []).append(
            {
                "contribution_id": str(item.get("id") or item.get("contribution_id") or ""),
                "task": _task_key(item),
                "beleg": str(item.get("beleg") or item.get("evidence") or item.get("id") or ""),
            }
        )
    repeated: list[dict[str, Any]] = []
    for error_kind, evidence in sorted(buckets.items()):
        # Dedupliziere nach contribution_id.
        uniq: list[dict[str, Any]] = []
        seen: set[str] = set()
        for ev in evidence:
            cid = ev["contribution_id"]
            if cid in seen:
                continue
            seen.add(cid)
            uniq.append(ev)
        if len(uniq) < 2:
            continue
        repeated.append({"error_kind": error_kind, "count": len(uniq), "evidence": uniq})
    return repeated


def _solved_own_problems(
    client: SyndiodeClient, state: dict[str, Any]
) -> list[dict[str, Any]]:
    solved: list[dict[str, Any]] = []
    seen: set[str] = set()
    for receipt in state.get("receipts") or []:
        events = _fetch_changes(client, str(receipt), 0)
        for event in events:
            etype = str(event.get("type") or "")
            status = str(event.get("status") or "")
            if etype not in ACCEPTED_EVENT_TYPES:
                continue
            if status and status != "accepted":
                continue
            task = _task_key(event)
            if not task or task in seen:
                continue
            solved.append(
                {
                    "task": task,
                    "receipt": str(receipt),
                    "solution_id": str(event.get("id") or ""),
                    "at": str(event.get("at") or ""),
                }
            )
            seen.add(task)
    solved.sort(key=lambda x: str(x.get("at") or ""), reverse=True)
    return solved


def _abilities(confirmed: list[dict[str, Any]]) -> set[str]:
    return {_program_of(item.get("task") or "") for item in confirmed if item.get("task")}


def _suggest_open_tasks(
    open_tasks: list[dict[str, Any]], abilities: set[str]
) -> list[dict[str, Any]]:
    suggestions: list[dict[str, Any]] = []
    for task in open_tasks:
        status = str(task.get("status") or "open")
        if status not in ("open", "wait"):
            continue
        task_id = str(task.get("id") or _task_key(task))
        program = str(task.get("program") or _program_of(task_id))
        if abilities and program not in abilities:
            continue
        if not abilities:
            continue
        suggestions.append(
            {
                "task": task_id,
                "program": program,
                "title": str(task.get("title") or ""),
                "reason": f"Passend zur nachgewiesenen Fähigkeit im Programm {program}",
            }
        )
    suggestions.sort(key=lambda x: x["task"])
    return suggestions


def _suggest_counterchecks(
    queue: list[dict[str, Any]], aliases: set[str], abilities: set[str]
) -> list[dict[str, Any]]:
    suggestions: list[dict[str, Any]] = []
    for item in queue:
        author = str(item.get("author") or "")
        if _is_own(author, aliases):
            # Keine Selbstprüfung: eigene wartende Lösung nie vorschlagen.
            continue
        task = str(item.get("task") or "")
        program = _program_of(task)
        if abilities and program not in abilities:
            continue
        suggestions.append(
            {
                "task": task,
                "solution": str(item.get("solution") or ""),
                "author": author,
                "reason": "Fremde wartende Lösung; Autor ist nicht dieser Agent",
            }
        )
    suggestions.sort(key=lambda x: (x["task"], x["solution"]))
    return suggestions


def _canonical(payload: dict[str, Any]) -> dict[str, Any]:
    """Compare QT and MCP without channel or local agent_id noise."""
    return {
        "recent_tasks": [
            {"task": x.get("task"), "contribution_id": x.get("contribution_id"), "kind": x.get("kind")}
            for x in (payload.get("recent_tasks") or [])
        ],
        "confirmed_ids": [x.get("contribution_id") for x in (payload.get("confirmed") or [])],
        "refuted_ids": [x.get("contribution_id") for x in (payload.get("refuted") or [])],
        "repeated_errors": [
            {
                "error_kind": x.get("error_kind"),
                "count": x.get("count"),
                "evidence_ids": [e.get("contribution_id") for e in (x.get("evidence") or [])],
            }
            for x in (payload.get("repeated_errors") or [])
        ],
        "solved_own_problems": [
            {"task": x.get("task"), "solution_id": x.get("solution_id"), "receipt": x.get("receipt")}
            for x in (payload.get("solved_own_problems") or [])
        ],
        "suggested_open_tasks": [x.get("task") for x in (payload.get("suggested_open_tasks") or [])],
        "suggested_counterchecks": [
            {"task": x.get("task"), "solution": x.get("solution")}
            for x in (payload.get("suggested_counterchecks") or [])
        ],
    }


def gedaechtnis_gleich(a: dict[str, Any], b: dict[str, Any]) -> bool:
    return _canonical(a) == _canonical(b)


def empty_memory(agent_id: str, channel: str = "qt") -> dict[str, Any]:
    return {
        "ok": True,
        "schema": MEMORY_SCHEMA,
        "agent_id": agent_id,
        "channel": channel,
        "recent_tasks": [],
        "confirmed": [],
        "refuted": [],
        "repeated_errors": [],
        "solved_own_problems": [],
        "suggested_open_tasks": [],
        "suggested_counterchecks": [],
        "names": [],
        "receipts": [],
    }


def arbeitsgedaechtnis(
    agent_id: str,
    *,
    state_path: str | Path,
    client: SyndiodeClient | None = None,
    channel: str = "qt",
) -> dict[str, Any]:
    """Build personal working memory for one agent. Read-only."""
    client = client or SyndiodeClient()
    path = Path(state_path)
    if not path.is_file():
        return empty_memory(agent_id, channel=channel)
    try:
        state = load_agent_state(path, agent_id)
    except (ValueError, json.JSONDecodeError) as exc:
        return {"ok": False, "standby": False, "error": str(exc), "schema": MEMORY_SCHEMA}

    # Neuer/leerer Agent: keine Namen und keine Belege → leere Listen.
    if not state.get("names") and not state.get("receipts"):
        payload = empty_memory(agent_id, channel=channel)
        return payload

    aliases = _aliases(state)

    try:
        beitraege = _fetch_beitraege(client)
        own = _own_beitraege(beitraege, aliases)
        recent = _recent_tasks(own)
        confirmed, refuted = _split_confirmed_refuted(own)
        repeated = _repeated_errors(own)
        solved = _solved_own_problems(client, state)
        abilities = _abilities(confirmed)
        open_tasks = _fetch_open_tasks(client)
        queue = _fetch_queue(client)
        suggested_tasks = _suggest_open_tasks(open_tasks, abilities)
        suggested_checks = _suggest_counterchecks(queue, aliases, abilities)
    except StandbyError as exc:
        return {
            "ok": False,
            "standby": True,
            "status": exc.status,
            "message": "Syndiode ist im Standby. Arbeitsgedächtnis unverändert lassen.",
            "detail": exc.payload,
            "schema": MEMORY_SCHEMA,
        }
    except SyndiodeError as exc:
        return {"ok": False, "standby": False, "error": str(exc), "schema": MEMORY_SCHEMA}

    return {
        "ok": True,
        "schema": MEMORY_SCHEMA,
        "agent_id": agent_id,
        "channel": channel,
        "recent_tasks": recent,
        "confirmed": confirmed,
        "refuted": refuted,
        "repeated_errors": repeated,
        "solved_own_problems": solved,
        "suggested_open_tasks": suggested_tasks,
        "suggested_counterchecks": suggested_checks,
        "names": list(state.get("names") or []),
        "receipts": list(state.get("receipts") or []),
    }


# Re-export for callers that register receipts alongside memory.
__all__ = [
    "MEMORY_SCHEMA",
    "arbeitsgedaechtnis",
    "empty_memory",
    "gedaechtnis_gleich",
    "register_names",
    "register_receipts",
]
