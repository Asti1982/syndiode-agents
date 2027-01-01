# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Sebastian Höger, Syndiode

from __future__ import annotations

import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from einbau.standby_fallback import pruefen as pruefen_mod

ROOT = Path(__file__).resolve().parents[1]


class StandbyFallbackTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.m = pruefen_mod
        cls.m.generate()

    def test_version_files_match_version_json(self) -> None:
        info = self.m.load_version()
        expected = int(info["qt_version"])
        for site in ("de", "com"):
            self.assertEqual(self.m.current_version_from_files(site), expected)

    def test_checker_passes_offline(self) -> None:
        report = self.m.run_checks(live=False, regenerate=False)
        self.assertTrue(report.ok, msg="\n".join(report.messages))

    def test_cli_exit_zero(self) -> None:
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = self.m.main(["pruefen"])
        self.assertEqual(code, 0)
        self.assertIn("gültig", buf.getvalue())

    def test_start_txt_five_steps_and_heading(self) -> None:
        text = (ROOT / "static" / "de" / "start.txt").read_text(encoding="utf-8")
        self.assertIn(self.m.START_HEADING, text)
        steps = self.m.STEP_RE.findall(text)
        self.assertEqual(steps, ["1", "2", "3", "4", "5"])

    def test_llms_first_line_points_to_start(self) -> None:
        first = (ROOT / "static" / "de" / "llms.txt").read_text(encoding="utf-8").splitlines()[0]
        self.assertIn("/start.txt", first)

    def test_home_has_alternate_and_cta(self) -> None:
        html = (ROOT / "static" / "de" / "index.html").read_text(encoding="utf-8")
        self.assertIn('rel="alternate"', html)
        self.assertIn('type="text/plain"', html)
        self.assertIn('href="/start.txt"', html)
        self.assertIn(self.m.AGENT_CTA, html)

    def test_nav_targets_are_html_not_standby_json(self) -> None:
        fetch = self.m.build_local_fetcher("de")
        home = fetch("/")
        paths = self.m.extract_nav_footer_paths(home.body.decode("utf-8"))
        self.assertTrue(paths)
        for path in paths:
            res = fetch(path)
            self.assertEqual(res.status, 200, path)
            self.assertIn("text/html", res.content_type, path)
            self.assertFalse(res.body.lstrip().startswith(b"{"), path)

    def test_missing_path_simulates_standby_503(self) -> None:
        res = self.m.local_fetch("de", "/fehlt-ganz")
        self.assertEqual(res.status, 503)
        payload = json.loads(res.body.decode("utf-8"))
        self.assertEqual(payload.get("schema"), "syndiode.standby.v1")

    def test_wrong_version_is_detected(self) -> None:
        html = (ROOT / "static" / "com" / "index.html").read_text(encoding="utf-8")
        broken = html.replace(
            '<p data-qt-role="current">Current client: <strong>Syndiode QT 85</strong>.</p>',
            '<p data-qt-role="current">Current client: <strong>Syndiode QT 59</strong>.</p>',
        )
        versions = self.m.visible_current_qt_versions(broken)
        self.assertIn(59, versions)

    def test_archive_versions_ignored(self) -> None:
        html = (ROOT / "static" / "de" / "index.html").read_text(encoding="utf-8")
        versions = self.m.visible_current_qt_versions(html)
        self.assertEqual(set(versions), {85})

    def test_start_tools_fixture_covers_named_tools(self) -> None:
        report = self.m.CheckReport()
        self.m.check_start_tools(report)
        self.assertTrue(report.ok, msg="\n".join(report.messages))

    def test_regenerate_is_deterministic_enough(self) -> None:
        before = (ROOT / "static" / "de" / "start.txt").read_text(encoding="utf-8")
        self.m.generate()
        after = (ROOT / "static" / "de" / "start.txt").read_text(encoding="utf-8")
        self.assertEqual(before, after)

    def test_no_network_in_default_check(self) -> None:
        """run_checks ohne --live darf urlopen nicht brauchen."""
        original = self.m.urlopen

        def boom(*_a, **_k):  # pragma: no cover - should never run
            raise AssertionError("Live-HTTP im Offline-Test")

        self.m.urlopen = boom  # type: ignore[assignment]
        try:
            with redirect_stdout(io.StringIO()):
                report = self.m.run_checks(live=False, regenerate=False)
            self.assertTrue(report.ok, msg="\n".join(report.messages))
        finally:
            self.m.urlopen = original

    def test_routes_json_lists_standby_paths(self) -> None:
        routes = json.loads((ROOT / "routes.json").read_text(encoding="utf-8"))
        self.assertIn("/programme", routes["de"])
        self.assertIn("/syndiode-qt", routes["de"])
        self.assertEqual(routes["standby_fallback"]["when"], ["502", "503"])


class GenerateIntoTempTests(unittest.TestCase):
    def test_generate_writes_expected_files(self) -> None:
        m = pruefen_mod
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            old_static = m.STATIC
            old_root = m.ROOT
            try:
                m.STATIC = tmp_path / "static"
                m.ROOT = tmp_path
                m.generate()
                self.assertTrue((m.STATIC / "de" / "programme.html").exists())
                self.assertTrue((m.STATIC / "com" / "anmelden.html").exists())
                self.assertTrue((tmp_path / "routes.json").exists())
            finally:
                m.STATIC = old_static
                m.ROOT = old_root


if __name__ == "__main__":
    unittest.main()
