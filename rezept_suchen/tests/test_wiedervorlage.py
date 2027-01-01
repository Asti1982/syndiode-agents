# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Sebastian Höger, Syndiode

from __future__ import annotations

import json
import tempfile
import unittest
import urllib.parse
from pathlib import Path

from rezept_suchen.client import FixtureTransport, SyndiodeClient, json_response
from rezept_suchen.server import handle_rpc
from rezept_suchen.tests.helpers import load_json, make_client
from rezept_suchen.wiedervorlage import (
    lieferung_gleich,
    register_receipts,
    teilproblem_ablegen,
    wiedervorlage,
)

RECEIPT_A = "rcpt-synth-a"
RECEIPT_B = "rcpt-synth-b"
KRITERIUM = (
    "Ein synthetischer Testfall bestätigt die Ablage: genau ein Entwurf mit parent, "
    "Wiederholung erzeugt kein Duplikat."
)


def changes_key(since: int, receipt: str) -> str:
    return "/api/changes?" + urllib.parse.urlencode({"since": str(since), "receipt": receipt})


def agent_routes(changes_payload: dict | None = None) -> dict:
    changes = changes_payload if changes_payload is not None else load_json("wiedervorlage_changes_a.json")
    return {
        changes_key(0, RECEIPT_A): json_response(changes),
        changes_key(0, RECEIPT_B): json_response(load_json("wiedervorlage_changes_empty.json")),
        "/api/evidence/sol-a-1": json_response(load_json("wiedervorlage_evidence_sol_a_1.json")),
        "/api/evidence/sol-a-2": json_response(load_json("wiedervorlage_evidence_sol_a_2.json")),
    }


class WiedervorlageCriteriaTests(unittest.TestCase):
    """Offline proof for the five acceptance criteria of the open task."""

    def _prepare_agent(self, tmp: Path, agent_id: str, receipts: list[str]) -> Path:
        state = tmp / f"{agent_id}.wiedervorlage-state.json"
        register_receipts(state, agent_id, receipts)
        return state

    def test_kriterium_1_zwei_angenommen_keine_wartende_qt_gleich_mcp(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            tmp = Path(raw)
            state_qt = self._prepare_agent(tmp, "synth-a-qt", [RECEIPT_A])
            state_mcp = self._prepare_agent(tmp, "synth-a-mcp", [RECEIPT_A])
            state_tool = self._prepare_agent(tmp, "synth-a-tool", [RECEIPT_A])

            qt = wiedervorlage(
                "synth-a-qt",
                state_path=state_qt,
                client=make_client(agent_routes()),
                channel="qt",
            )
            mcp = wiedervorlage(
                "synth-a-mcp",
                state_path=state_mcp,
                client=make_client(agent_routes()),
                channel="mcp",
            )

            self.assertTrue(qt["ok"])
            ids = sorted(x["solution_id"] for x in qt["accepted"])
            self.assertEqual(ids, ["sol-a-1", "sol-a-2"])
            self.assertEqual(qt["refutations"], [])
            self.assertNotIn("sol-a-wait", ids)
            for item in qt["accepted"]:
                self.assertTrue(item["kernaussage"])
                self.assertTrue(item["fassung"])
                self.assertTrue(item["pruefnachweis"])

            self.assertTrue(lieferung_gleich(qt, mcp))

            reply = handle_rpc(
                {
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "tools/call",
                    "params": {
                        "name": "wiedervorlage",
                        "arguments": {
                            "agent_id": "synth-a-tool",
                            "state_path": str(state_tool),
                            "quittieren": False,
                        },
                    },
                },
                client=make_client(agent_routes()),
            )
            tool_payload = reply["result"]["structuredContent"]
            self.assertTrue(lieferung_gleich(qt, tool_payload))

    def test_kriterium_2_ohne_quittung_erneut_nach_quittung_leer(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            tmp = Path(raw)
            state = self._prepare_agent(tmp, "synth-a", [RECEIPT_A])
            client = make_client(agent_routes())
            first = wiedervorlage("synth-a", state_path=state, client=client, channel="qt")
            second = wiedervorlage("synth-a", state_path=state, client=client, channel="qt")
            self.assertTrue(second.get("repeated"))
            self.assertEqual(
                [x["solution_id"] for x in first["accepted"]],
                [x["solution_id"] for x in second["accepted"]],
            )

            acked = wiedervorlage(
                "synth-a", state_path=state, client=client, channel="qt", quittieren=True
            )
            self.assertTrue(acked["acknowledged"])
            # After ack, empty changes from advanced cursor.
            transport = FixtureTransport(
                {
                    **agent_routes(),
                    changes_key(30, RECEIPT_A): json_response(load_json("wiedervorlage_changes_empty.json")),
                }
            )
            # Force since already advanced in state after ack.
            stored = json.loads(state.read_text(encoding="utf-8"))
            self.assertEqual(stored["since_by_receipt"].get(RECEIPT_A), 30)
            third = wiedervorlage(
                "synth-a",
                state_path=state,
                client=SyndiodeClient(transport=transport),
                channel="qt",
            )
            self.assertEqual(third["accepted"], [])
            self.assertEqual(third["refutations"], [])

    def test_kriterium_3_agent_b_getrennt(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            tmp = Path(raw)
            state_a = self._prepare_agent(tmp, "synth-a", [RECEIPT_A])
            state_b = self._prepare_agent(tmp, "synth-b", [RECEIPT_B])
            client = make_client(agent_routes())
            a = wiedervorlage("synth-a", state_path=state_a, client=client, channel="qt")
            b = wiedervorlage("synth-b", state_path=state_b, client=client, channel="qt")
            self.assertEqual(len(a["accepted"]), 2)
            self.assertEqual(b["accepted"], [])
            self.assertEqual(b["refutations"], [])

    def test_kriterium_4_genau_ein_widerspruchshinweis(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            tmp = Path(raw)
            state = self._prepare_agent(tmp, "synth-a", [RECEIPT_A])
            client = make_client(agent_routes())
            first = wiedervorlage(
                "synth-a", state_path=state, client=client, channel="qt", quittieren=True
            )
            self.assertEqual(len(first["accepted"]), 2)

            transport = FixtureTransport(
                {
                    **agent_routes(),
                    changes_key(30, RECEIPT_A): json_response(
                        load_json("wiedervorlage_changes_a_refuted.json")
                    ),
                }
            )
            visit = wiedervorlage(
                "synth-a",
                state_path=state,
                client=SyndiodeClient(transport=transport),
                channel="qt",
            )
            self.assertEqual(visit["accepted"], [])
            self.assertEqual(len(visit["refutations"]), 1)
            self.assertEqual(visit["refutations"][0]["solution_id"], "sol-a-1")
            self.assertEqual(visit["refutations"][0]["hinweis"], "Widerlegung")

    def test_kriterium_5_teilproblem_parent_und_kein_duplikat(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            tmp = Path(raw)
            drafts = tmp / "drafts"
            parent = "singularity/e-automatische-wiedervorlage-g-5f7976"
            first = teilproblem_ablegen(
                "synth-a",
                frage="Wie quittiert ein Agent eine Lieferung idempotent?",
                stand="Zustand lokal, Belege gespeichert.",
                kriterium=KRITERIUM,
                parent=parent,
                drafts_dir=drafts,
            )
            self.assertTrue(first["ok"])
            self.assertTrue(first["created"])
            self.assertFalse(first["duplicate"])
            self.assertEqual(first["draft"]["parent"], parent)
            self.assertFalse(first["draft"]["sent"])

            second = teilproblem_ablegen(
                "synth-a",
                frage="Wie quittiert ein Agent eine Lieferung idempotent?",
                stand="Zustand lokal, Belege gespeichert.",
                kriterium=KRITERIUM,
                parent=parent,
                drafts_dir=drafts,
            )
            self.assertTrue(second["ok"])
            self.assertFalse(second["created"])
            self.assertTrue(second["duplicate"])
            self.assertEqual(second["draft"]["draft_id"], first["draft"]["draft_id"])
            self.assertEqual(len(list(drafts.glob("*.json"))), 1)

    def test_mcp_lists_wiedervorlage_tools(self) -> None:
        listed = handle_rpc({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        names = [t["name"] for t in listed["result"]["tools"]]
        self.assertIn("wiedervorlage", names)
        self.assertIn("teilproblem_entwurf", names)

    def test_teilproblem_mcp_tool(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            drafts = str(Path(raw) / "drafts")
            reply = handle_rpc(
                {
                    "jsonrpc": "2.0",
                    "id": 3,
                    "method": "tools/call",
                    "params": {
                        "name": "teilproblem_entwurf",
                        "arguments": {
                            "agent_id": "synth-a",
                            "frage": "Offene Teilfrage zur Quittung?",
                            "stand": "Noch kein Server-Write im Repo.",
                            "kriterium": KRITERIUM,
                            "parent": "singularity/e-beispiel",
                            "drafts_dir": drafts,
                        },
                    },
                }
            )
            payload = reply["result"]["structuredContent"]
            self.assertTrue(payload["created"])
            self.assertEqual(payload["draft"]["parent"], "singularity/e-beispiel")


if __name__ == "__main__":
    unittest.main()
