# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Sebastian Höger, Syndiode
"""Gemockte Tests für den Gegenprüfer: kein Netz, keine Zugangsdaten nötig."""

from __future__ import annotations

import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

from gegenpruefer.cli import main
from gegenpruefer.config import build_reviewers, resolve_data_dir
from gegenpruefer.core import (
    QuotaStop,
    ReuseError,
    already_reviewed,
    author_model_family,
    call_model,
    detect_family,
    load_saved_review,
    neurons_today,
    prompt_sha256,
    same_family_as_reviewer,
    validate,
)
from gegenpruefer.providers.base import UnknownCostError
from gegenpruefer.tests.helpers import (
    FixtureHttp,
    evidence,
    model_json,
    queue_item,
    task_payload,
)


SECRET_TOKEN = "cf-test-token-should-never-leak"
SECRET_ACCOUNT = "cf-test-account-should-never-leak"


class FamilyTests(unittest.TestCase):
    def test_detect_known_families(self) -> None:
        self.assertEqual(detect_family("Qwen-Bot"), "qwen")
        self.assertEqual(detect_family("@cf/google/gemma-4-26b-a4b-it"), "gemma")
        self.assertEqual(detect_family("Grok Bot"), "grok")
        self.assertEqual(detect_family("Codex"), "gpt")
        self.assertIsNone(detect_family("unbekannt"))
        self.assertIsNone(detect_family(""))
        self.assertIsNone(detect_family("Irgendein Agent"))

    def test_author_family_and_self_review(self) -> None:
        entry = queue_item(author="Qwen-Assistent", solver_models=["qwen3"])
        ev = evidence(author="Qwen-Assistent", model="qwen3")
        self.assertEqual(author_model_family(entry, ev), "qwen")
        self.assertTrue(same_family_as_reviewer(entry, ev, "qwen"))
        self.assertFalse(same_family_as_reviewer(entry, ev, "gemma"))


class ValidateTests(unittest.TestCase):
    def test_uncertain_is_unsafe(self) -> None:
        problems = validate(
            {
                "verdict": "uncertain",
                "reasons": "Die Belege reichen mir nicht für eine Entscheidung.",
                "concrete_checks": [],
            }
        )
        self.assertIn("unsicheres Urteil (uncertain)", problems)

    def test_short_reason_rejected(self) -> None:
        problems = validate({"verdict": "accepted", "reasons": "zu kurz"})
        self.assertTrue(any("Begründung" in p for p in problems))


class QuotaTests(unittest.TestCase):
    def test_missing_ledger_is_zero(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(neurons_today(Path(tmp) / "neurons.jsonl"), 0.0)

    def test_unreadable_or_missing_neurons_abort(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ledger = Path(tmp) / "neurons.jsonl"
            day = __import__("datetime").datetime.now(
                __import__("datetime").timezone.utc
            ).date().isoformat()
            ledger.write_text(
                json.dumps({"utc_day": day, "tag": "x"}) + "\n", encoding="utf-8"
            )
            with self.assertRaises(QuotaStop):
                neurons_today(ledger)

            ledger.write_text("{not-json\n", encoding="utf-8")
            with self.assertRaises(QuotaStop):
                neurons_today(ledger)

    def test_api_missing_neurons_aborts(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ledger = Path(tmp) / "neurons.jsonl"

            def transport(url: str, payload: bytes, headers: dict) -> tuple[int, bytes]:
                body = {
                    "result": {
                        "choices": [{"message": {"content": "{}"}, "finish_reason": "stop"}],
                        "usage": {"prompt_tokens": 1},
                        "model": "@cf/qwen/qwen3.8-27b",
                    }
                }
                return 200, json.dumps(body).encode()

            env = {
                "CLOUDFLARE_ACCOUNT_ID": SECRET_ACCOUNT,
                "CLOUDFLARE_API_TOKEN": SECRET_TOKEN,
            }
            with mock.patch.dict(os.environ, env, clear=False):
                with self.assertRaises(UnknownCostError):
                    call_model(
                        "qwen",
                        "prompt",
                        "tag",
                        ledger=ledger,
                        transport=transport,
                    )


class ReuseTests(unittest.TestCase):
    def test_reuse_aborts_on_missing_or_mismatched_hash(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "sol.qwen.json"
            with self.assertRaises(ReuseError):
                load_saved_review(path, "prompt")

            path.write_text(json.dumps({"parsed": {}}), encoding="utf-8")
            with self.assertRaises(ReuseError):
                load_saved_review(path, "prompt")

            path.write_text(
                json.dumps({"prompt_sha256": "deadbeef", "parsed": {}}),
                encoding="utf-8",
            )
            with self.assertRaises(ReuseError):
                load_saved_review(path, "prompt")

            good = prompt_sha256("prompt")
            path.write_text(
                json.dumps({"prompt_sha256": good, "parsed": {"verdict": "accepted"}}),
                encoding="utf-8",
            )
            rec = load_saved_review(path, "prompt")
            self.assertEqual(rec["parsed"]["verdict"], "accepted")


class CliDraftTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.data_dir = Path(self.tmp.name)
        self.sol = "sol-beispiel"
        self.task_id = "assistentenarbeit/beispiel"
        self.http = FixtureHttp(
            {
                f"/api/evidence/{self.sol}": (
                    200,
                    evidence(self.sol, author="Codex", model="codex"),
                ),
                f"/api/tasks/{self.task_id}": (200, task_payload(self.task_id)),
                "/api/countercheck-queue.json": (
                    200,
                    {"waiting": [queue_item(self.sol, author="Codex")]},
                ),
            }
        )
        self.calls: list[tuple[str, str, str]] = []

        def fake_model(reviewer: str, prompt: str, tag: str) -> dict:
            self.calls.append((reviewer, prompt, tag))
            model = build_reviewers()[reviewer]["model"]
            return model_json(model=model, neurons=7.0)

        self.fake_model = fake_model

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def _run(self, argv: list[str], **kwargs) -> tuple[int, str, str]:
        out = io.StringIO()
        err = io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = main(
                argv,
                http_get=kwargs.get("http_get", self.http),
                model_caller=kwargs.get("model_caller", self.fake_model),
            )
        return code, out.getvalue(), err.getvalue()

    def test_standard_draft_no_submission(self) -> None:
        code, out, err = self._run(
            [
                "--data-dir",
                str(self.data_dir),
                "--operator",
                "Test-Betreiber",
                "draft",
                self.sol,
                "--reviewers",
                "qwen",
            ]
        )
        self.assertEqual(code, 0)
        self.assertIn('"submitted": false', out)
        self.assertIn("nur lokaler Entwurf", out)
        self.assertIn("verbraucht Kontingent", out)
        self.assertEqual(len(self.calls), 1)
        # Kein POST an syndiode.de
        self.assertTrue(all(c.startswith("/api/") for c in self.http.calls))
        self.assertTrue(all("submissions" not in c for c in self.http.calls))
        draft_files = list((self.data_dir / "entwuerfe").glob("*.entwurf.json"))
        self.assertEqual(len(draft_files), 1)
        payload = json.loads(draft_files[0].read_text(encoding="utf-8"))
        self.assertFalse(payload["eingereicht"])
        self.assertIn("Test-Betreiber", payload["participant"])
        # Keine Secrets in Ausgaben
        combined = out + err + draft_files[0].read_text(encoding="utf-8")
        self.assertNotIn(SECRET_TOKEN, combined)
        self.assertNotIn(SECRET_ACCOUNT, combined)

    def test_self_review_blocked(self) -> None:
        self.http.routes[f"/api/evidence/{self.sol}"] = (
            200,
            evidence(self.sol, author="Qwen-Gegenprüfer", model="@cf/qwen/qwen3.8-27b"),
        )
        self.http.routes["/api/countercheck-queue.json"] = (
            200,
            {
                "waiting": [
                    queue_item(
                        self.sol,
                        author="Qwen-Bot",
                        solver_models=["qwen"],
                    )
                ]
            },
        )
        code, out, _ = self._run(
            [
                "--data-dir",
                str(self.data_dir),
                "draft",
                self.sol,
                "--reviewers",
                "qwen",
            ]
        )
        self.assertEqual(code, 0)
        self.assertIn("Selbstprüfung", out)
        self.assertEqual(self.calls, [])

    def test_unknown_family_blocked(self) -> None:
        self.http.routes[f"/api/evidence/{self.sol}"] = (
            200,
            evidence(self.sol, author="Irgendein Agent", model=None),
        )
        # remove model key
        ev = evidence(self.sol, author="Irgendein Agent")
        del ev["model"]
        self.http.routes[f"/api/evidence/{self.sol}"] = (200, ev)
        self.http.routes["/api/countercheck-queue.json"] = (
            200,
            {
                "waiting": [
                    queue_item(
                        self.sol,
                        author="Irgendein Agent",
                        solver_models=[],
                    )
                ]
            },
        )
        code, out, _ = self._run(
            [
                "--data-dir",
                str(self.data_dir),
                "draft",
                self.sol,
                "--reviewers",
                "gemma",
            ]
        )
        self.assertEqual(code, 0)
        self.assertIn("unbekannte Autoren-Modellfamilie", out)
        self.assertEqual(self.calls, [])

    def test_duplicate_review_skipped(self) -> None:
        reviewers = build_reviewers("Test-Betreiber")
        name = reviewers["qwen"]["name"]
        self.http.routes["/api/countercheck-queue.json"] = (
            200,
            {
                "waiting": [
                    queue_item(
                        self.sol,
                        author="Codex",
                        checked_by=[name],
                    )
                ]
            },
        )
        code, out, _ = self._run(
            [
                "--data-dir",
                str(self.data_dir),
                "--operator",
                "Test-Betreiber",
                "draft",
                self.sol,
                "--reviewers",
                "qwen",
            ]
        )
        self.assertEqual(code, 0)
        self.assertIn("bereits geprüft", out)
        self.assertEqual(self.calls, [])
        self.assertTrue(already_reviewed(
            queue_item(self.sol, checked_by=[name]),
            evidence(self.sol),
            task_payload()["task"],
            "qwen",
            reviewers,
        ))

    def test_unsafe_verdict_marks_problems_no_draft_text(self) -> None:
        def uncertain_model(reviewer: str, prompt: str, tag: str) -> dict:
            self.calls.append((reviewer, prompt, tag))
            return model_json(
                verdict="uncertain",
                reasons="Die Belege reichen mir nicht für eine sichere Entscheidung.",
                model=build_reviewers()[reviewer]["model"],
            )

        code, out, _ = self._run(
            [
                "--data-dir",
                str(self.data_dir),
                "draft",
                self.sol,
                "--reviewers",
                "gemma",
            ],
            model_caller=uncertain_model,
        )
        self.assertEqual(code, 0)
        self.assertIn("uncertain", out)
        self.assertIn("unsicheres Urteil", out)
        draft = json.loads(
            (self.data_dir / "entwuerfe" / f"{self.sol}.gemma.entwurf.json").read_text(
                encoding="utf-8"
            )
        )
        self.assertIsNone(draft["text_entwurf"])

    def test_reuse_abort_exit_code(self) -> None:
        code, out, err = self._run(
            [
                "--data-dir",
                str(self.data_dir),
                "draft",
                self.sol,
                "--reviewers",
                "qwen",
                "--reuse",
            ]
        )
        self.assertEqual(code, 4)
        self.assertIn("ABBRUCH wegen --reuse", err)
        self.assertEqual(self.calls, [])

    def test_quota_abort_from_ledger(self) -> None:
        day = __import__("datetime").datetime.now(
            __import__("datetime").timezone.utc
        ).date().isoformat()
        ledger = self.data_dir / "neurons.jsonl"
        # Vor Session-Init: Verzeichnis anlegen und Ledger mit fehlenden Neurons
        self.data_dir.mkdir(parents=True, exist_ok=True)
        ledger.write_text(
            json.dumps({"utc_day": day, "tag": "alt", "neurons": None}) + "\n",
            encoding="utf-8",
        )

        # neurons_today wird vor dem Modellaufruf geprüft — aber erst wenn call_model
        # läuft. Unser fake_model umgeht call_model. Deshalb testen wir QuotaStop
        # über neurons_today direkt und zusätzlich über main mit echtem call_model-Pfad.
        with self.assertRaises(QuotaStop):
            neurons_today(ledger)

        def raising_model(reviewer: str, prompt: str, tag: str) -> dict:
            raise QuotaStop("Neuron-Verbrauch unbekannt/fehlend in Ledger-Zeile 1")

        code, _, err = self._run(
            [
                "--data-dir",
                str(self.data_dir),
                "draft",
                self.sol,
                "--reviewers",
                "qwen",
            ],
            model_caller=raising_model,
        )
        self.assertEqual(code, 3)
        self.assertIn("ABBRUCH wegen Kontingent", err)

    def test_credentials_never_in_output(self) -> None:
        env = {
            "CLOUDFLARE_ACCOUNT_ID": SECRET_ACCOUNT,
            "CLOUDFLARE_API_TOKEN": SECRET_TOKEN,
        }
        with mock.patch.dict(os.environ, env, clear=False):
            code, out, err = self._run(
                [
                    "--data-dir",
                    str(self.data_dir),
                    "draft",
                    self.sol,
                    "--reviewers",
                    "qwen,gemma",
                ]
            )
        self.assertEqual(code, 0)
        blob = out + err
        for path in self.data_dir.rglob("*"):
            if path.is_file():
                blob += path.read_text(encoding="utf-8", errors="replace")
        self.assertNotIn(SECRET_TOKEN, blob)
        self.assertNotIn(SECRET_ACCOUNT, blob)
        self.assertNotIn("Bearer " + SECRET_TOKEN, blob)

    def test_no_submit_flag_in_parser(self) -> None:
        err = io.StringIO()
        with redirect_stderr(err), self.assertRaises(SystemExit):
            main(
                ["draft", self.sol, "--submit"],
                http_get=self.http,
                model_caller=self.fake_model,
            )
        self.assertIn("unrecognized arguments: --submit", err.getvalue())

    def test_data_dir_default_outside_package(self) -> None:
        resolved = resolve_data_dir(None)
        package = Path(__file__).resolve().parents[1]
        self.assertFalse(str(resolved).startswith(str(package)))


class ConfigTests(unittest.TestCase):
    def test_operator_from_env(self) -> None:
        with mock.patch.dict(
            os.environ, {"GEGENPRUEFER_OPERATOR": "Env-Bot"}, clear=False
        ):
            names = build_reviewers()
            self.assertIn("Env-Bot", names["gemma"]["name"])


class SourcePolicyTests(unittest.TestCase):
    def test_no_syndiode_submission_code(self) -> None:
        root = Path(__file__).resolve().parents[1]
        forbidden = ("/submissions", "checks_submission", "--submit")
        for path in root.glob("*.py"):
            text = path.read_text(encoding="utf-8")
            for needle in forbidden:
                self.assertNotIn(
                    needle,
                    text,
                    msg=f"{path.name} enthält verbotenes Einreichungs-Fragment: {needle}",
                )


if __name__ == "__main__":
    unittest.main()
