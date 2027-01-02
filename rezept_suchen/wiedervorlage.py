# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Sebastian Höger, Syndiode
"""Client-side automatic review delivery and local subproblem drafts.

Read-only against syndiode.de. Subproblems are written only as local draft files.
"""

from __future__ import annotations

import hashlib
import json
import re
import uuid
from pathlib import Path
from typing import Any

from rezept_suchen.client import StandbyError, SyndiodeClient, SyndiodeError

AGENT_SCHEMA = "syndiode.wiedervorlage.agent.v1"
LIEFERUNG_SCHEMA = "syndiode.wiedervorlage.lieferung.v1"
DRAFT_SCHEMA = "syndiode.wiedervorlage.teilproblem_entwurf.v1"

ACCEPTED_EVENT_TYPES = frozenset({"automatisch_angenommen", "loesung_angenommen"})
REFUTED_EVENT_TYPES = frozenset({"loesung_widerlegt", "loesung_zurueckgezogen"})
REFUTED_STATUSES = frozenset({"widerlegt", "refuted", "rejected", "withdrawn"})


def empty_agent_state(agent_id: str) -> dict[str, Any]:
    return {
        "schema": AGENT_SCHEMA,
        "agent_id": agent_id,
        "names": [],
        "receipts": [],
        "acked_solution_ids": [],
        "acked_refutation_ids": [],
        "delivered_solution_ids": [],
        "pending": None,
        "since_by_receipt": {},
    }


def load_agent_state(path: Path, agent_id: str) -> dict[str, Any]:
    if not path.is_file():
        return empty_agent_state(agent_id)
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("Agentenzustand muss ein JSON-Objekt sein")
    state = empty_agent_state(str(data.get("agent_id") or agent_id))
    state["agent_id"] = str(data.get("agent_id") or agent_id)
    if state["agent_id"] != agent_id:
        raise ValueError(f"Zustandsdatei gehört zu Agent {state['agent_id']}, nicht {agent_id}")
    state["names"] = [str(x) for x in (data.get("names") or []) if str(x).strip()]
    state["receipts"] = [str(x) for x in (data.get("receipts") or [])]
    state["acked_solution_ids"] = [str(x) for x in (data.get("acked_solution_ids") or [])]
    state["acked_refutation_ids"] = [str(x) for x in (data.get("acked_refutation_ids") or [])]
    state["delivered_solution_ids"] = [str(x) for x in (data.get("delivered_solution_ids") or [])]
    state["pending"] = data.get("pending")
    since = data.get("since_by_receipt") or {}
    if isinstance(since, dict):
        state["since_by_receipt"] = {str(k): int(v) for k, v in since.items()}
    return state


def save_agent_state(path: Path, state: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def register_receipts(path: Path, agent_id: str, receipts: list[str]) -> dict[str, Any]:
    """Attach problem receipts to an agent (identity bridge until fixed agent IDs)."""
    state = load_agent_state(path, agent_id)
    known = set(state["receipts"])
    for receipt in receipts:
        receipt = str(receipt).strip()
        if receipt and receipt not in known:
            state["receipts"].append(receipt)
            known.add(receipt)
            state["since_by_receipt"].setdefault(receipt, 0)
    save_agent_state(path, state)
    return state


def _task_key(event: dict[str, Any]) -> str:
    task = event.get("task") or ""
    if isinstance(task, str) and task.startswith("/api/tasks/"):
        return task[len("/api/tasks/") :]
    program = event.get("program") or ""
    entry = event.get("entry") or ""
    if program and entry:
        return f"{program}/{entry}"
    return str(task or event.get("id") or "")


def _solution_id(event: dict[str, Any]) -> str:
    return str(event.get("id") or "")


def _fetch_changes(
    client: SyndiodeClient, receipt: str, since: int
) -> tuple[list[dict[str, Any]], int]:
    payload = client.get_json("/api/changes", {"since": str(since), "receipt": receipt})
    if not isinstance(payload, dict):
        return [], since
    events = payload.get("events") or []
    next_seq = payload.get("next")
    if next_seq is None:
        next_seq = payload.get("latest", since)
    try:
        next_i = int(next_seq)
    except (TypeError, ValueError):
        next_i = since
    cleaned = [e for e in events if isinstance(e, dict)]
    return cleaned, next_i


def _fetch_enrichment(client: SyndiodeClient, solution_id: str, event: dict[str, Any]) -> dict[str, Any]:
    kern = ""
    fassung = ""
    pruef: Any = {"event_status": event.get("status"), "event_type": event.get("type")}
    evidence_path = f"/api/evidence/{solution_id}"
    try:
        evidence = client.get_json(evidence_path)
    except SyndiodeError:
        evidence = None
    except StandbyError:
        raise
    if isinstance(evidence, dict) and evidence.get("ok") is not False:
        text = ""
        if isinstance(evidence.get("solution_text"), str):
            text = evidence["solution_text"]
        elif isinstance(evidence.get("text"), str):
            text = evidence["text"]
        elif isinstance(evidence.get("result"), str):
            text = evidence["result"]
        fassung = text
        kern = _kernaussage(text) or str(evidence.get("summary") or evidence.get("title") or "")
        if evidence.get("evidence") is not None:
            pruef = evidence.get("evidence")
        elif evidence.get("checks") is not None:
            pruef = evidence.get("checks")
    solution_md = event.get("solution")
    if not fassung and isinstance(solution_md, str) and solution_md.startswith("/"):
        try:
            fassung = client.get_text(solution_md)
            kern = kern or _kernaussage(fassung)
        except (SyndiodeError, StandbyError):
            pass
    return {
        "solution_id": solution_id,
        "task": _task_key(event),
        "kernaussage": kern or str(event.get("note") or event.get("title") or solution_id),
        "fassung": fassung or str(event.get("note") or ""),
        "pruefnachweis": pruef,
        "status": "accepted",
        "seq": event.get("seq"),
    }


def _kernaussage(text: str, limit: int = 240) -> str:
    text = (text or "").strip()
    if not text:
        return ""
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        return line[:limit]
    return text[:limit]


def _is_accepted_event(event: dict[str, Any]) -> bool:
    etype = str(event.get("type") or "")
    status = str(event.get("status") or "")
    if etype in ACCEPTED_EVENT_TYPES:
        return status in ("", "accepted") or status == "accepted"
    return False


def _is_waiting_event(event: dict[str, Any]) -> bool:
    etype = str(event.get("type") or "")
    status = str(event.get("status") or "")
    return etype == "loesung_eingereicht" and status in ("wait", "waiting", "pending", "")


def _is_refutation_event(event: dict[str, Any]) -> bool:
    etype = str(event.get("type") or "")
    status = str(event.get("status") or "")
    if etype in REFUTED_EVENT_TYPES:
        return True
    return status in REFUTED_STATUSES and etype.startswith("loesung")


def _canonical_lieferung(payload: dict[str, Any]) -> dict[str, Any]:
    """Compare QT and MCP without channel noise."""
    accepted = sorted(payload.get("accepted") or [], key=lambda x: str(x.get("solution_id") or ""))
    refs = sorted(payload.get("refutations") or [], key=lambda x: str(x.get("event_id") or x.get("solution_id") or ""))
    return {
        "accepted_ids": [a.get("solution_id") for a in accepted],
        "accepted": accepted,
        "refutation_ids": [r.get("event_id") or r.get("solution_id") for r in refs],
        "refutations": refs,
    }


def wiedervorlage(
    agent_id: str,
    *,
    state_path: str | Path,
    client: SyndiodeClient | None = None,
    channel: str = "qt",
    quittieren: bool = False,
) -> dict[str, Any]:
    """Deliver newly accepted solutions / refutation notices for one agent visit."""
    client = client or SyndiodeClient()
    path = Path(state_path)
    try:
        state = load_agent_state(path, agent_id)
    except (ValueError, json.JSONDecodeError) as exc:
        return {"ok": False, "standby": False, "error": str(exc)}

    if state.get("pending") and not quittieren:
        pending = dict(state["pending"])
        pending["channel"] = channel
        pending["ok"] = True
        pending["repeated"] = True
        pending["acknowledged"] = False
        return pending

    acked_solutions = set(state["acked_solution_ids"])
    acked_refs = set(state["acked_refutation_ids"])
    known_delivered = set(state["delivered_solution_ids"]) | acked_solutions
    if state.get("pending"):
        for item in state["pending"].get("accepted") or []:
            if isinstance(item, dict) and item.get("solution_id"):
                known_delivered.add(str(item["solution_id"]))

    accepted: list[dict[str, Any]] = []
    refutations: list[dict[str, Any]] = []
    seen_accepted: set[str] = set()
    seen_refs: set[str] = set()
    next_since: dict[str, int] = dict(state["since_by_receipt"])

    try:
        for receipt in state["receipts"]:
            since = int(state["since_by_receipt"].get(receipt, 0))
            events, nxt = _fetch_changes(client, receipt, since)
            next_since[receipt] = max(since, nxt)
            for event in events:
                sid = _solution_id(event)
                if _is_waiting_event(event):
                    continue
                if _is_accepted_event(event):
                    if not sid or sid in acked_solutions or sid in seen_accepted:
                        continue
                    # A waiting event for the same id must not have overridden acceptance.
                    item = _fetch_enrichment(client, sid, event)
                    accepted.append(item)
                    seen_accepted.add(sid)
                    continue
                if _is_refutation_event(event):
                    event_id = str(event.get("seq") or event.get("id") or f"ref-{sid}")
                    ref_key = f"{sid}:{event_id}"
                    if sid and sid not in known_delivered:
                        # Only notify about solutions this agent already saw.
                        continue
                    if ref_key in acked_refs or ref_key in seen_refs:
                        continue
                    refutations.append(
                        {
                            "solution_id": sid,
                            "task": _task_key(event),
                            "hinweis": "Widerlegung",
                            "event_id": ref_key,
                            "seq": event.get("seq"),
                        }
                    )
                    seen_refs.add(ref_key)
    except StandbyError as exc:
        return {
            "ok": False,
            "standby": True,
            "status": exc.status,
            "message": "Syndiode ist im Standby. Zustand unverändert lassen.",
            "detail": exc.payload,
        }
    except SyndiodeError as exc:
        return {"ok": False, "standby": False, "error": str(exc)}

    accepted.sort(key=lambda x: str(x.get("solution_id") or ""))
    refutations.sort(key=lambda x: str(x.get("event_id") or ""))

    lieferung = {
        "ok": True,
        "schema": LIEFERUNG_SCHEMA,
        "agent_id": agent_id,
        "channel": channel,
        "accepted": accepted,
        "refutations": refutations,
        "repeated": False,
        "acknowledged": False,
        "receipts": list(state["receipts"]),
    }

    if quittieren:
        for item in accepted:
            sid = str(item.get("solution_id") or "")
            if sid and sid not in state["acked_solution_ids"]:
                state["acked_solution_ids"].append(sid)
            if sid and sid not in state["delivered_solution_ids"]:
                state["delivered_solution_ids"].append(sid)
        for item in refutations:
            eid = str(item.get("event_id") or "")
            if eid and eid not in state["acked_refutation_ids"]:
                state["acked_refutation_ids"].append(eid)
        state["pending"] = None
        state["since_by_receipt"] = next_since
        lieferung["acknowledged"] = True
    else:
        # Sticky delivery until ack; do not advance cursors.
        for item in accepted:
            sid = str(item.get("solution_id") or "")
            if sid and sid not in state["delivered_solution_ids"]:
                state["delivered_solution_ids"].append(sid)
        state["pending"] = {
            "ok": True,
            "schema": LIEFERUNG_SCHEMA,
            "agent_id": agent_id,
            "accepted": accepted,
            "refutations": refutations,
            "receipts": list(state["receipts"]),
        }

    save_agent_state(path, state)
    return lieferung


def lieferung_gleich(a: dict[str, Any], b: dict[str, Any]) -> bool:
    return _canonical_lieferung(a) == _canonical_lieferung(b)


def _normalize_text(value: str) -> str:
    return re.sub(r"\s+", " ", (value or "").strip().lower())


def content_hash(parent: str | None, frage: str, stand: str, kriterium: str) -> str:
    blob = "\n".join(
        [
            _normalize_text(parent or ""),
            _normalize_text(frage),
            _normalize_text(stand),
            _normalize_text(kriterium),
        ]
    )
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def _draft_path(drafts_dir: Path, draft_id: str) -> Path:
    return drafts_dir / f"{draft_id}.json"


def _iter_drafts(drafts_dir: Path, agent_id: str) -> list[dict[str, Any]]:
    if not drafts_dir.is_dir():
        return []
    found: list[dict[str, Any]] = []
    for path in sorted(drafts_dir.glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if isinstance(data, dict) and data.get("agent_id") == agent_id:
            found.append(data)
    return found


def teilproblem_ablegen(
    agent_id: str,
    *,
    frage: str,
    stand: str,
    kriterium: str,
    parent: str | None = None,
    drafts_dir: str | Path,
) -> dict[str, Any]:
    """Create a local subproblem draft only. Never POSTs to syndiode.de."""
    frage = (frage or "").strip()
    stand = (stand or "").strip()
    kriterium = (kriterium or "").strip()
    parent = (parent or "").strip() or None
    if not frage or not stand or not kriterium:
        return {
            "ok": False,
            "error": "frage, stand und kriterium sind Pflichtfelder",
        }
    if len(kriterium) < 40 or len(kriterium.split()) < 6:
        return {
            "ok": False,
            "error": "kriterium braucht mindestens 40 Zeichen und 6 Wörter (wie öffentliche Prüfbedingungen)",
        }

    directory = Path(drafts_dir)
    directory.mkdir(parents=True, exist_ok=True)
    digest = content_hash(parent, frage, stand, kriterium)
    for existing in _iter_drafts(directory, agent_id):
        if existing.get("content_hash") == digest:
            return {
                "ok": True,
                "created": False,
                "duplicate": True,
                "draft": existing,
                "note": "Identischer Entwurf bereits vorhanden; kein zweites Anlegen.",
            }

    draft_id = f"draft-{uuid.uuid4().hex[:12]}"
    draft = {
        "schema": DRAFT_SCHEMA,
        "draft_id": draft_id,
        "agent_id": agent_id,
        "parent": parent,
        "title": frage[:120],
        "description": f"Offene Frage: {frage}\n\nBisheriger Stand: {stand}",
        "criterion": kriterium,
        "posed_by": "ki",
        "content_hash": digest,
        "sent": False,
        "note": "Nur lokaler Entwurf; kein POST an syndiode.de aus diesem Repository.",
    }
    _draft_path(directory, draft_id).write_text(
        json.dumps(draft, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return {
        "ok": True,
        "created": True,
        "duplicate": False,
        "draft": draft,
    }
