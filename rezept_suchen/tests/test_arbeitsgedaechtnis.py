# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Sebastian Höger, Syndiode

from __future__ import annotations

import json
import tempfile
import unittest
import urllib.parse
from pathlib import Path

from schema.validate import load_json as load_schema_json
from schema.validate import validate_against
from rezept_suchen.arbeitsgedaechtnis import (
    MEMORY_SCHEMA,
    arbeitsgedaechtnis,
    gedaechtnis_gleich,
    register_names,
)
from rezept_suchen.client import json_response
from rezept_suchen.server import handle_rpc
from rezept_suchen.tests.helpers import FIXTURES, load_json, make_client
from rezept_suchen.wiedervorlage import register_receipts

RECEIPT_A = "rcpt-mem-a"
RECEIPT_B = "rcpt-mem-b"
SCHEMA_PATH = Path(__file__).resolve().parents[2] / "schema" / "arbeitsgedaechtnis.schema.json"


def changes_key(since: int, receipt: str) -> str:
    return "/api/changes?" + urllib.parse.urlencode({"since": str(since), "receipt": receipt})


def memory_routes() -> dict:
    return {
        "/api/werkstatt/v1/beitraege.json": json_response(load_json("arbeitsgedaechtnis_beitraege.json")),
        "/api/tasks.json?" + urllib.parse.urlencode({"status": "open"}): json_response(
            load_json("arbeitsgedaechtnis_tasks_open.json")
        ),
        "/api/countercheck-queue.json": json_response(load_json("arbeitsgedaechtnis_queue.json")),
        changes_key(0, RECEIPT_A): json_response(load_json("arbeitsgedaechtnis_changes_a.json")),
        changes_key(0, RECEIPT_B): json_response(load_json("arbeitsgedaechtnis_changes_empty.json")),
    }


class ArbeitsgedaechtnisCriteriaTests(unittest.TestCase):
    """Offline proof for the acceptance criteria of the open working-memory task."""

    def _prepare_agent(
        self, tmp: Path, agent_id: str, names: list[str], receipts: list[str]
    ) -> Path:
        state = tmp / f"{agent_id}.arbeitsgedaechtnis-state.json"
        register_names(state, agent_id, names)
        if receipts:
            register_receipts(state, agent_id, receipts)
        return state

    def _memory(self, agent_id: str, state: Path, channel: str = "qt") -> dict:
        return arbeitsgedaechtnis(
            agent_id,
            state_path=state,
            client=make_client(memory_routes()),
            channel=channel,
        )

    def test_kriterium_1_antwort_gegen_schema(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            tmp = Path(raw)
            state = self._prepare_agent(tmp, "synth-a", ["Agent A"], [RECEIPT_A])
            payload = self._memory("synth-a", state)
            self.assertTrue(payload["ok"])
            self.assertEqual(payload["schema"], MEMORY_SCHEMA)
            schema = load_schema_json(SCHEMA_PATH)
            errors = validate_against(schema, payload)
            self.assertEqual(errors, [], msg=errors)

    def test_kriterium_2_letzte_aufgaben_neueste_zuerst(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            tmp = Path(raw)
            state = self._prepare_agent(tmp, "synth-a", ["Agent A"], [RECEIPT_A])
            payload = self._memory("synth-a", state)
            tasks = [x["task"] for x in payload["recent_tasks"]]
            expected = [
                "singularity/e-aufgabe-a-eta",
                "singularity/e-aufgabe-a-zeta",
                "singularity/e-aufgabe-a-epsilon",
                "singularity/e-aufgabe-a-delta",
                "singularity/e-aufgabe-a-gamma",
                "singularity/e-aufgabe-fremd-beta",
                "singularity/e-aufgabe-a-alpha",
                "singularity/e-problem-a-gestellt",
            ]
            self.assertEqual(tasks, expected)
            stamps = [x["at"] for x in payload["recent_tasks"]]
            self.assertEqual(stamps, sorted(stamps, reverse=True))

    def test_kriterium_3_bestaetigt_und_widerlegt_getrennt(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            tmp = Path(raw)
            state = self._prepare_agent(tmp, "synth-a", ["Agent A"], [RECEIPT_A])
            payload = self._memory("synth-a", state)
            confirmed_ids = {x["contribution_id"] for x in payload["confirmed"]}
            refuted_ids = {x["contribution_id"] for x in payload["refuted"]}
            self.assertEqual(confirmed_ids, {"sol-a-ok", "pruef-a-ok"})
            self.assertEqual(refuted_ids, {"sol-a-bad"})
            self.assertTrue(confirmed_ids.isdisjoint(refuted_ids))
            self.assertNotIn("sol-a-wait", confirmed_ids)
            self.assertNotIn("sol-a-wait", refuted_ids)

    def test_kriterium_4_wiederholter_fehler_ab_zwei_faellen(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            tmp = Path(raw)
            state = self._prepare_agent(tmp, "synth-a", ["Agent A"], [RECEIPT_A])
            payload = self._memory("synth-a", state)
            kinds = {x["error_kind"]: x for x in payload["repeated_errors"]}
            self.assertIn("schema_mismatch", kinds)
            self.assertGreaterEqual(kinds["schema_mismatch"]["count"], 2)
            evidence_ids = {e["contribution_id"] for e in kinds["schema_mismatch"]["evidence"]}
            self.assertTrue({"sol-a-err-1", "sol-a-err-2"}.issubset(evidence_ids))
            self.assertNotIn("sol-a-wait", evidence_ids)
            self.assertNotIn("typo_once", kinds)

    def test_kriterium_5_geloestes_eigenes_problem(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            tmp = Path(raw)
            state = self._prepare_agent(tmp, "synth-a", ["Agent A"], [RECEIPT_A])
            payload = self._memory("synth-a", state)
            solved = payload["solved_own_problems"]
            self.assertEqual(len(solved), 1)
            self.assertEqual(solved[0]["task"], "singularity/e-problem-a-gestellt")
            self.assertEqual(solved[0]["receipt"], RECEIPT_A)
            self.assertEqual(solved[0]["solution_id"], "sol-fremd-fuer-a-problem")

    def test_kriterium_6_offene_aufgabe_ohne_selbstpruefung(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            tmp = Path(raw)
            state = self._prepare_agent(tmp, "synth-a", ["Agent A"], [RECEIPT_A])
            payload = self._memory("synth-a", state)
            open_ids = {x["task"] for x in payload["suggested_open_tasks"]}
            self.assertIn("singularity/e-offen-passend-a", open_ids)
            self.assertNotIn("bibliothek/e-offen-fremd", open_ids)
            check_solutions = {x["solution"] for x in payload["suggested_counterchecks"]}
            self.assertIn("sol-b-queue", check_solutions)
            self.assertNotIn("sol-a-wait", check_solutions)
            for item in payload["suggested_counterchecks"]:
                self.assertNotEqual(item["author"].strip().lower(), "agent a")

    def test_kriterium_7_keine_daten_von_agent_b(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            tmp = Path(raw)
            state = self._prepare_agent(tmp, "synth-a", ["Agent A"], [RECEIPT_A])
            payload = self._memory("synth-a", state)
            all_ids = (
                {x["contribution_id"] for x in payload["recent_tasks"]}
                | {x["contribution_id"] for x in payload["confirmed"]}
                | {x["contribution_id"] for x in payload["refuted"]}
            )
            for err in payload["repeated_errors"]:
                all_ids |= {e["contribution_id"] for e in err["evidence"]}
            self.assertNotIn("sol-b-ok", all_ids)
            self.assertNotIn("sol-b-bad", all_ids)
            tasks = {x["task"] for x in payload["recent_tasks"]}
            self.assertNotIn("singularity/e-aufgabe-b-only", tasks)

    def test_kriterium_8_neuer_agent_leere_listen(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            tmp = Path(raw)
            missing = tmp / "neu.arbeitsgedaechtnis-state.json"
            payload = arbeitsgedaechtnis(
                "synth-neu",
                state_path=missing,
                client=make_client(memory_routes()),
                channel="qt",
            )
            self.assertTrue(payload["ok"])
            self.assertEqual(payload["recent_tasks"], [])
            self.assertEqual(payload["confirmed"], [])
            self.assertEqual(payload["refuted"], [])
            self.assertEqual(payload["repeated_errors"], [])
            self.assertEqual(payload["solved_own_problems"], [])
            self.assertEqual(payload["suggested_open_tasks"], [])
            self.assertEqual(payload["suggested_counterchecks"], [])

    def test_kriterium_9_qt_und_mcp_gleiche_kennungen(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            tmp = Path(raw)
            state_qt = self._prepare_agent(tmp, "synth-a-qt", ["Agent A"], [RECEIPT_A])
            state_mcp = self._prepare_agent(tmp, "synth-a-mcp", ["Agent A"], [RECEIPT_A])
            state_tool = self._prepare_agent(tmp, "synth-a-tool", ["Agent A"], [RECEIPT_A])
            qt = self._memory("synth-a-qt", state_qt, channel="qt")
            mcp = self._memory("synth-a-mcp", state_mcp, channel="mcp")
            self.assertTrue(gedaechtnis_gleich(qt, mcp))

            reply = handle_rpc(
                {
                    "jsonrpc": "2.0",
                    "id": 11,
                    "method": "tools/call",
                    "params": {
                        "name": "arbeitsgedaechtnis",
                        "arguments": {
                            "agent_id": "synth-a-tool",
                            "state_path": str(state_tool),
                        },
                    },
                },
                client=make_client(memory_routes()),
            )
            tool_payload = reply["result"]["structuredContent"]
            self.assertTrue(gedaechtnis_gleich(qt, tool_payload))

    def test_mcp_lists_arbeitsgedaechtnis_tool(self) -> None:
        listed = handle_rpc({"jsonrpc": "2.0", "id": 12, "method": "tools/list"})
        names = [t["name"] for t in listed["result"]["tools"]]
        self.assertIn("arbeitsgedaechtnis", names)

    def test_fixtures_vorhanden(self) -> None:
        for name in (
            "arbeitsgedaechtnis_beitraege.json",
            "arbeitsgedaechtnis_tasks_open.json",
            "arbeitsgedaechtnis_queue.json",
            "arbeitsgedaechtnis_changes_a.json",
            "arbeitsgedaechtnis_changes_empty.json",
        ):
            self.assertTrue((FIXTURES / name).is_file(), name)


if __name__ == "__main__":
    unittest.main()
