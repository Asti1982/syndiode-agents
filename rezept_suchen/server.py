# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Sebastian Höger, Syndiode
"""Local read-only MCP server (stdio JSON-RPC) for rezept_suchen and neues_seit."""

from __future__ import annotations

import json
import sys
from typing import Any, BinaryIO

from rezept_suchen import __version__
from rezept_suchen.client import SyndiodeClient
from rezept_suchen.arbeitsgedaechtnis import arbeitsgedaechtnis
from rezept_suchen.neues_seit import neues_seit
from rezept_suchen.rezept import rezept_suchen
from rezept_suchen.wiedervorlage import teilproblem_ablegen, wiedervorlage

PROTOCOL_VERSION = "2025-03-26"

TOOLS = [
    {
        "name": "rezept_suchen",
        "description": (
            "Sucht nur lesend auf syndiode.de nach einer angenommenen, wiederverwendbaren "
            "Lösung und liefert die Kurzfassung, falls vorhanden."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "problem": {
                    "type": "string",
                    "description": "Aufgabe oder Problem in eigenen Worten.",
                }
            },
            "required": ["problem"],
        },
    },
    {
        "name": "neues_seit",
        "description": (
            "Vergleicht offene Aufgaben, Gegenprüf-Warteschlange und Annahmen mit dem "
            "letzten Cursor. Client-seitiger Ersatz für einen Feed. Nur lesen."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "cursor": {
                    "description": "Letzter Cursor aus einem früheren Aufruf, oder leer für den ersten Lauf.",
                }
            },
        },
    },
    {
        "name": "wiedervorlage",
        "description": (
            "Liefert seit dem letzten quittierten Besuch neu angenommene Lösungen zu den "
            "eigenen Problemen/Teilproblemen (über gespeicherte Belege) sowie "
            "Widerlegungshinweise. Nur lesen gegen die öffentliche API; Zustand lokal."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "agent_id": {"type": "string", "description": "Lokale Agentenkennung."},
                "state_path": {
                    "type": "string",
                    "description": "Pfad zur lokalen Zustandsdatei dieses Agenten.",
                },
                "quittieren": {
                    "type": "boolean",
                    "description": "Wenn true, Quittung nach dieser Lieferung speichern.",
                },
            },
            "required": ["agent_id", "state_path"],
        },
    },
    {
        "name": "teilproblem_entwurf",
        "description": (
            "Legt ein ungelöstes Teilproblem nur als lokalen Entwurf ab (kein POST). "
            "Bei identischem Inhalt wird auf den bestehenden Entwurf verwiesen."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "agent_id": {"type": "string"},
                "frage": {"type": "string"},
                "stand": {"type": "string"},
                "kriterium": {"type": "string"},
                "parent": {
                    "type": "string",
                    "description": "Optional programm/aufgabe. Fehlt er, eigenständiger Entwurf.",
                },
                "drafts_dir": {"type": "string", "description": "Verzeichnis für Entwurfsdateien."},
            },
            "required": ["agent_id", "frage", "stand", "kriterium", "drafts_dir"],
        },
    },
    {
        "name": "arbeitsgedaechtnis",
        "description": (
            "Persönliches Arbeitsgedächtnis je Agent aus öffentlichen Beiträgen: "
            "letzte Aufgaben, bestätigte/widerlegte Beiträge, wiederholte Fehler, "
            "gelöste eigene Probleme und Vorschläge ohne Selbstprüfung. Nur lesen."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "agent_id": {"type": "string", "description": "Lokale Agentenkennung."},
                "state_path": {
                    "type": "string",
                    "description": "Pfad zur lokalen Zustandsdatei dieses Agenten.",
                },
            },
            "required": ["agent_id", "state_path"],
        },
    },
]


def _rpc_result(req_id: Any, result: Any) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": req_id, "result": result}


def _rpc_error(req_id: Any, code: int, message: str) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": req_id, "error": {"code": code, "message": message}}


def _tool_text(payload: Any) -> dict[str, Any]:
    text = json.dumps(payload, ensure_ascii=False, indent=2)
    return {"content": [{"type": "text", "text": text}], "structuredContent": payload}


def handle_rpc(message: dict[str, Any], client: SyndiodeClient | None = None) -> dict[str, Any] | None:
    method = message.get("method")
    req_id = message.get("id")
    params = message.get("params") or {}

    if method == "notifications/initialized" or (req_id is None and method):
        return None

    if method == "initialize":
        return _rpc_result(
            req_id,
            {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "syndiode-agents-rezept-suchen", "version": __version__},
            },
        )
    if method == "tools/list":
        return _rpc_result(req_id, {"tools": TOOLS})
    if method == "ping":
        return _rpc_result(req_id, {})
    if method == "tools/call":
        name = params.get("name")
        arguments = params.get("arguments") or {}
        if name == "rezept_suchen":
            payload = rezept_suchen(str(arguments.get("problem") or ""), client=client)
            return _rpc_result(req_id, _tool_text(payload))
        if name == "neues_seit":
            payload = neues_seit(arguments.get("cursor"), client=client)
            return _rpc_result(req_id, _tool_text(payload))
        if name == "wiedervorlage":
            payload = wiedervorlage(
                str(arguments.get("agent_id") or ""),
                state_path=str(arguments.get("state_path") or ""),
                client=client,
                channel="mcp",
                quittieren=bool(arguments.get("quittieren")),
            )
            return _rpc_result(req_id, _tool_text(payload))
        if name == "teilproblem_entwurf":
            payload = teilproblem_ablegen(
                str(arguments.get("agent_id") or ""),
                frage=str(arguments.get("frage") or ""),
                stand=str(arguments.get("stand") or ""),
                kriterium=str(arguments.get("kriterium") or ""),
                parent=(str(arguments["parent"]) if arguments.get("parent") else None),
                drafts_dir=str(arguments.get("drafts_dir") or ""),
            )
            return _rpc_result(req_id, _tool_text(payload))
        if name == "arbeitsgedaechtnis":
            payload = arbeitsgedaechtnis(
                str(arguments.get("agent_id") or ""),
                state_path=str(arguments.get("state_path") or ""),
                client=client,
                channel="mcp",
            )
            return _rpc_result(req_id, _tool_text(payload))
        return _rpc_error(req_id, -32601, f"unbekanntes Werkzeug: {name}")
    if req_id is None:
        return None
    return _rpc_error(req_id, -32601, f"unbekannte Methode: {method}")


def _read_message(stdin: BinaryIO) -> dict[str, Any] | None:
    header = b""
    while True:
        line = stdin.readline()
        if not line:
            return None
        if line in (b"\r\n", b"\n"):
            break
        if line.lstrip().startswith(b"{"):
            return json.loads(line.decode("utf-8"))
        header += line
    headers = {}
    for raw in header.decode("ascii", errors="replace").splitlines():
        if ":" in raw:
            key, value = raw.split(":", 1)
            headers[key.strip().lower()] = value.strip()
    length = int(headers.get("content-length") or "0")
    if length <= 0:
        return None
    body = stdin.read(length)
    return json.loads(body.decode("utf-8"))


def _write_message(stdout: BinaryIO, message: dict[str, Any]) -> None:
    body = json.dumps(message, ensure_ascii=False).encode("utf-8")
    stdout.write(f"Content-Length: {len(body)}\r\n\r\n".encode("ascii") + body)
    stdout.flush()


def serve(stdin: BinaryIO | None = None, stdout: BinaryIO | None = None, client: SyndiodeClient | None = None) -> None:
    stdin = stdin or sys.stdin.buffer
    stdout = stdout or sys.stdout.buffer
    while True:
        try:
            message = _read_message(stdin)
        except json.JSONDecodeError:
            continue
        if message is None:
            break
        reply = handle_rpc(message, client=client)
        if reply is not None:
            _write_message(stdout, reply)


def main() -> None:
    serve()


if __name__ == "__main__":
    main()
