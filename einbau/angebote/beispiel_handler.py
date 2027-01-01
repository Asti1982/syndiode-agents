#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Sebastian Höger, Syndiode
"""Minimaler Stdlib-Handler: Anfrage prüfen und lokal ablegen, kein E-Mail-Versand.

Nur für Einbau-/Smoke-Tests. Keine Geheimnisse speichern. Produktion: eigenen
Serverweg anbinden und Versand erst nach Sebastians Freigabe aktivieren.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

try:
    from einbau.angebote.anfrage import validate_anfrage
    from einbau.angebote.pruefen import load_json
except ImportError:  # Direktaufruf aus dem Ordner
    from anfrage import validate_anfrage
    from pruefen import load_json


ROOT = Path(__file__).resolve().parent
DATA_PATH = ROOT / "angebote.json"
STORE_PATH = ROOT / "fixtures" / "anfragen-lokal.jsonl"


def _read_json_body(handler: BaseHTTPRequestHandler) -> Any:
    length = int(handler.headers.get("Content-Length") or "0")
    raw = handler.rfile.read(length) if length else b"{}"
    return json.loads(raw.decode("utf-8"))


def make_handler(angebote: dict[str, Any], store: Path) -> type[BaseHTTPRequestHandler]:
    class AngeboteHandler(BaseHTTPRequestHandler):
        def log_message(self, fmt: str, *args: Any) -> None:
            sys.stderr.write("beispiel_handler: " + (fmt % args) + "\n")

        def _send(self, code: int, payload: dict[str, Any]) -> None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self) -> None:  # noqa: N802
            path = urlparse(self.path).path
            if path not in {"/angebote/anfrage", "/anfrage"}:
                self._send(404, {"ok": False, "error": "unbekannter Pfad"})
                return
            try:
                payload = _read_json_body(self)
            except (json.JSONDecodeError, UnicodeDecodeError) as exc:
                self._send(400, {"ok": False, "error": f"JSON ungültig: {exc}"})
                return
            errors = validate_anfrage(payload, angebote)
            if errors:
                self._send(400, {"ok": False, "errors": errors, "versendet": False})
                return
            record = {
                "received_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "payload": payload,
                "versendet": False,
                "hinweis": "Nur lokal abgelegt. Kein E-Mail-Versand in diesem Beispielhandler.",
            }
            store.parent.mkdir(parents=True, exist_ok=True)
            with store.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(record, ensure_ascii=False) + "\n")
            self._send(202, {"ok": True, "versendet": False, "gespeichert": True})

    return AngeboteHandler


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Lokaler Anfrage-Handler ohne E-Mail-Versand")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--angebote", type=Path, default=DATA_PATH)
    parser.add_argument("--store", type=Path, default=STORE_PATH)
    args = parser.parse_args(argv)
    angebote = load_json(args.angebote)
    handler = make_handler(angebote, args.store)
    server = ThreadingHTTPServer((args.host, args.port), handler)
    print(f"bereit auf http://{args.host}:{args.port}/angebote/anfrage (kein Versand)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("beendet")
    return 0


if __name__ == "__main__":
    sys.exit(main())
