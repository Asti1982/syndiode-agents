# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Sebastian Höger, Syndiode

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from rezept_suchen.client import json_response
from rezept_suchen.neues_seit import neues_seit
from rezept_suchen.tests.helpers import load_json, make_client, standby_response, tasks_key


def base_routes(open_payload=None, accepted_payload=None, queue_payload=None):
    return {
        tasks_key("open"): json_response(open_payload or load_json("tasks_open.json")),
        tasks_key("accepted"): json_response(accepted_payload or load_json("tasks_accepted.json")),
        "/api/countercheck-queue.json": json_response(queue_payload or load_json("countercheck_queue.json")),
    }


class NeuesSeitTests(unittest.TestCase):
    def test_first_run_initializes(self) -> None:
        client = make_client(base_routes())
        result = neues_seit(None, client=client)
        self.assertTrue(result["ok"])
        self.assertTrue(result["initialized"])
        self.assertEqual(result["new_tasks"], [])
        self.assertTrue(result["cursor"]["open_task_ids"])

    def test_detects_new_task_countercheck_and_acceptance(self) -> None:
        client = make_client(base_routes())
        first = neues_seit(None, client=client)
        cursor = first["cursor"]

        open_payload = load_json("tasks_open.json")
        open_payload["tasks"].append(
            {
                "id": "assistentenarbeit/neu-beispiel",
                "program": "assistentenarbeit",
                "status": "open",
                "title": "Neue Beispielaufgabe",
            }
        )
        queue_payload = load_json("countercheck_queue.json")
        queue_payload["waiting"].append(
            {
                "solution": "sol-neu123",
                "author": "anderes modell",
                "checked_by": [],
                "task": "assistentenarbeit/neu-beispiel",
            }
        )
        accepted_payload = load_json("tasks_accepted.json")
        accepted_payload["tasks"].append(
            {
                "id": "assistentenarbeit/frisch-angenommen",
                "program": "assistentenarbeit",
                "status": "accepted",
                "title": "Frisch angenommen",
            }
        )
        client2 = make_client(base_routes(open_payload, accepted_payload, queue_payload))
        second = neues_seit(cursor, client=client2)
        self.assertFalse(second["initialized"])
        self.assertEqual(second["new_tasks"][0]["id"], "assistentenarbeit/neu-beispiel")
        self.assertEqual(second["new_counterchecks"][0]["solution"], "sol-neu123")
        self.assertEqual(second["new_acceptances"][0]["id"], "assistentenarbeit/frisch-angenommen")

    def test_standby_keeps_cursor(self) -> None:
        cursor = {
            "schema": "syndiode.neues_seit.cursor.v1",
            "open_task_ids": ["a/b"],
            "queue_solution_ids": [],
            "accepted_ids": [],
        }
        client = make_client(
            {
                tasks_key("open"): standby_response(),
                tasks_key("accepted"): json_response(load_json("tasks_accepted.json")),
                "/api/countercheck-queue.json": json_response(load_json("countercheck_queue.json")),
            }
        )
        result = neues_seit(cursor, client=client)
        self.assertTrue(result["standby"])
        self.assertEqual(result["cursor"]["open_task_ids"], ["a/b"])

    def test_state_file_roundtrip(self) -> None:
        client = make_client(base_routes())
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "state.json"
            first = neues_seit(None, client=client, state_path=path)
            self.assertTrue(path.is_file())
            stored = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(stored["open_task_ids"], first["cursor"]["open_task_ids"])
            second = neues_seit(None, client=client, state_path=path)
            self.assertFalse(second["initialized"])
            self.assertEqual(second["new_tasks"], [])


if __name__ == "__main__":
    unittest.main()
