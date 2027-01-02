# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Sebastian Höger, Syndiode

from __future__ import annotations

import io
import json
import unittest

from rezept_suchen.server import handle_rpc, serve
from rezept_suchen.tests.helpers import help_key, json_response, load_json, load_text, make_client, text_response
from rezept_suchen.tests.test_neues_seit import base_routes


class McpServerTests(unittest.TestCase):
    def test_initialize_and_list(self) -> None:
        init = handle_rpc({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
        self.assertEqual(init["result"]["serverInfo"]["name"], "syndiode-agents-rezept-suchen")
        listed = handle_rpc({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        names = [t["name"] for t in listed["result"]["tools"]]
        self.assertEqual(
            names,
            [
                "rezept_suchen",
                "neues_seit",
                "wiedervorlage",
                "teilproblem_entwurf",
                "arbeitsgedaechtnis",
            ],
        )

    def test_rezept_suchen_tool(self) -> None:
        query = "Übergabevorlage"
        client = make_client(
            {
                help_key(query): json_response(load_json("help_uebergabe.json")),
                "/api/solutions/assistentenarbeit/w-uebergabe-kurz.json": json_response(
                    load_json("solution_uebergabe.json")
                ),
                "/api/solutions/assistentenarbeit/w-uebergabe-kurz.md": text_response(
                    load_text("solution_with_kurzfassung.md")
                ),
            }
        )
        reply = handle_rpc(
            {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {"name": "rezept_suchen", "arguments": {"problem": query}},
            },
            client=client,
        )
        payload = reply["result"]["structuredContent"]
        self.assertTrue(payload["found"])
        self.assertTrue(payload["kurzfassung_present"])

    def test_neues_seit_tool(self) -> None:
        client = make_client(base_routes())
        reply = handle_rpc(
            {
                "jsonrpc": "2.0",
                "id": 4,
                "method": "tools/call",
                "params": {"name": "neues_seit", "arguments": {}},
            },
            client=client,
        )
        payload = reply["result"]["structuredContent"]
        self.assertTrue(payload["initialized"])

    def test_stdio_roundtrip(self) -> None:
        req = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/list"}).encode("utf-8")
        framed = f"Content-Length: {len(req)}\r\n\r\n".encode("ascii") + req
        stdin = io.BytesIO(framed)
        stdout = io.BytesIO()
        serve(stdin=stdin, stdout=stdout, client=make_client({}))
        raw = stdout.getvalue()
        self.assertIn(b"Content-Length:", raw)
        body = raw.split(b"\r\n\r\n", 1)[1]
        message = json.loads(body.decode("utf-8"))
        names = [t["name"] for t in message["result"]["tools"]]
        self.assertIn("rezept_suchen", names)

    def test_unknown_tool(self) -> None:
        reply = handle_rpc(
            {"jsonrpc": "2.0", "id": 9, "method": "tools/call", "params": {"name": "submit_solution"}}
        )
        self.assertIn("error", reply)


if __name__ == "__main__":
    unittest.main()
