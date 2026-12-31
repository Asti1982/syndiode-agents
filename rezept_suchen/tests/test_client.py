# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Sebastian Höger, Syndiode

from __future__ import annotations

import unittest

from rezept_suchen.client import StandbyError, SyndiodeError, json_response
from rezept_suchen.tests.helpers import make_client, standby_response


class ClientTests(unittest.TestCase):
    def test_get_json(self) -> None:
        client = make_client({"/api/programs.json": json_response({"ok": True, "programs": []})})
        data = client.get_json("/api/programs.json")
        self.assertTrue(data["ok"])

    def test_standby_raises(self) -> None:
        client = make_client({"/api/prueffaelle/format.json": standby_response()})
        with self.assertRaises(StandbyError) as ctx:
            client.get_json("/api/prueffaelle/format.json")
        self.assertEqual(ctx.exception.status, 503)

    def test_http_error(self) -> None:
        client = make_client({"/fehlt": json_response({"ok": False}, status=404)})
        with self.assertRaises(SyndiodeError):
            client.get_json("/fehlt")

    def test_no_post_method_on_client(self) -> None:
        client = make_client({})
        self.assertFalse(hasattr(client, "post"))


if __name__ == "__main__":
    unittest.main()
