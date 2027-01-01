# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Sebastian Höger, Syndiode
"""CLI für Gegenprüfungs-Entwürfe (kein Einreichen auf syndiode.de)."""

from __future__ import annotations

import argparse
import datetime
import json
import sys
from pathlib import Path
from typing import Any, Callable

from gegenpruefer.config import (
    build_reviewers,
    paths_for,
    resolve_data_dir,
)
from gegenpruefer.core import (
    FamilyPolicyError,
    QuotaStop,
    ReuseError,
    already_reviewed,
    assert_reviewers_distinct_families,
    author_model_family,
    build_prompt,
    draft_text,
    get_json,
    load_saved_review,
    redact_secrets,
    run_reviewer,
    same_family_as_reviewer,
    units_today,
)
from gegenpruefer.providers.registry import provider_order_from_env

HttpGet = Callable[[str], tuple[int, bytes]]
ModelCaller = Callable[[str, str, str], dict[str, Any]]


class Session:
    def __init__(
        self,
        data_dir: Path,
        *,
        operator: str | None = None,
        offline_cache: bool = False,
        http_get: HttpGet | None = None,
        model_caller: ModelCaller | None = None,
        provider_order: list[str] | None = None,
    ):
        self.data_dir = data_dir
        self.paths = paths_for(data_dir)
        self.reviewers = build_reviewers(operator)
        self.offline_cache = offline_cache
        self.http_get = http_get
        self.model_caller = model_caller
        self.provider_order = provider_order or provider_order_from_env()
        for key in ("runs", "drafts", "cache", "evidence", "saved", "ledgers"):
            self.paths[key].mkdir(parents=True, exist_ok=True)

    def _get_json(self, path: str) -> Any:
        return get_json(path, http_get=self.http_get)

    def load_solution(self, sol_id: str) -> tuple[dict, dict]:
        cache = self.paths["cache"]
        try:
            ev = self._get_json(f"/api/evidence/{sol_id}")
            task = self._get_json("/api/tasks/" + ev["task"])["task"]
            (cache / f"ev-{sol_id}.json").write_text(
                json.dumps(ev, ensure_ascii=False, indent=1), encoding="utf-8"
            )
            (cache / f"task-{sol_id}.json").write_text(
                json.dumps(task, ensure_ascii=False, indent=1), encoding="utf-8"
            )
            return ev, task
        except RuntimeError:
            if self.offline_cache and (cache / f"ev-{sol_id}.json").exists():
                return (
                    json.loads((cache / f"ev-{sol_id}.json").read_text(encoding="utf-8")),
                    json.loads(
                        (cache / f"task-{sol_id}.json").read_text(encoding="utf-8")
                    ),
                )
            raise

    def load_queue(self) -> dict:
        cache = self.paths["cache"]
        try:
            q = self._get_json("/api/countercheck-queue.json")
            (cache / "queue-latest.json").write_text(
                json.dumps(q, ensure_ascii=False, indent=1), encoding="utf-8"
            )
            return q
        except RuntimeError:
            if self.offline_cache:
                return json.loads(
                    (cache / "queue-latest.json").read_text(encoding="utf-8")
                )
            raise

    def queue_entry(self, sol_id: str) -> dict | None:
        q = self.load_queue()
        for it in q.get("waiting", []):
            if it.get("solution") == sol_id:
                return it
        return None


def _emit(info: dict) -> None:
    print(redact_secrets(json.dumps(info, ensure_ascii=False)))


def cmd_draft(args: argparse.Namespace, session: Session) -> int:
    """Erzeugt lokale Gegenprüfungs-Entwürfe. Ruft Modelle auf (Kontingent)."""
    summary: list[dict] = []
    reviewers = [r.strip() for r in args.reviewers.split(",") if r.strip()]
    for unknown in reviewers:
        if unknown not in session.reviewers:
            raise SystemExit(f"unbekannter Prüfer: {unknown}")
    try:
        assert_reviewers_distinct_families(reviewers, session.reviewers)
    except FamilyPolicyError as exc:
        print(redact_secrets(f"ABBRUCH wegen Familienregel: {exc}"), file=sys.stderr)
        return 5

    for sol in args.solutions:
        entry = session.queue_entry(sol)
        ev, task = session.load_solution(sol)
        family = author_model_family(entry, ev)
        extra = ""
        mf = session.paths["evidence"] / f"material-{sol}.txt"
        if mf.exists():
            extra = mf.read_text(encoding="utf-8")
        prompt = build_prompt(
            task,
            sol,
            ev.get("solution_text"),
            {k: ev.get(k) for k in ("checks", "evidence", "status")},
            extra,
            ev.get("solution_code") or "",
        )

        for rv in reviewers:
            info: dict[str, Any] = {
                "solution": sol,
                "task": ev["task"],
                "reviewer": rv,
                "reviewer_family": session.reviewers[rv]["family"],
                "author": ev.get("author"),
                "author_family": family,
                "in_queue": entry is not None,
                "submitted": False,
                "mode": "draft",
                "provider_order": session.provider_order,
            }
            if family is None:
                info["skip"] = "unbekannte Autoren-Modellfamilie"
                summary.append(info)
                _emit(info)
                continue
            if same_family_as_reviewer(entry, ev, rv, session.reviewers):
                info["skip"] = "Selbstprüfung: gleiche Modellfamilie wie Prüfer"
                summary.append(info)
                _emit(info)
                continue
            if already_reviewed(entry, ev, task, rv, session.reviewers):
                info["skip"] = "von diesem Prüfer bereits geprüft"
                summary.append(info)
                _emit(info)
                continue

            outdir = session.paths["drafts"]
            try:
                if args.reuse:
                    saved = session.paths["saved"] / f"{sol}.{rv}.json"
                    rec = load_saved_review(saved, prompt)
                else:
                    rec = run_reviewer(
                        rv,
                        prompt,
                        sol,
                        outdir,
                        ledger=session.paths["ledgers"],
                        reviewers=session.reviewers,
                        model_caller=session.model_caller,
                        provider_order=session.provider_order,
                    )
            except ReuseError as exc:
                print(redact_secrets(f"ABBRUCH wegen --reuse: {exc}"), file=sys.stderr)
                return 4

            obj = rec.get("parsed") or {}
            info.update(
                {
                    "verdict": obj.get("verdict"),
                    "problems": rec.get("problems"),
                    "provider": rec.get("provider")
                    or ((rec.get("response") or {}).get("provider")),
                    "model": rec.get("model"),
                    "units": ((rec.get("response") or {}).get("usage") or {}).get(
                        "units"
                    ),
                    "neurons": ((rec.get("response") or {}).get("usage") or {}).get(
                        "neurons"
                    ),
                    "seconds": (rec.get("response") or {}).get("seconds"),
                    "http_model": (rec.get("response") or {}).get("http"),
                    "attempts": rec.get("attempts")
                    or ((rec.get("response") or {}).get("attempts")),
                    "note": (
                        "nur lokaler Entwurf; Einreichen ist in diesem Werkzeug "
                        "bewusst nicht enthalten"
                    ),
                }
            )
            draft = {
                "solution": sol,
                "task": ev["task"],
                "reviewer": rv,
                "model": rec.get("model") or session.reviewers[rv]["model"],
                "provider": info.get("provider"),
                "participant": session.reviewers[rv]["name"],
                "family": session.reviewers[rv]["family"],
                "eingereicht": False,
                "urteil": obj,
                "text_entwurf": (
                    draft_text(rv, obj, session.reviewers)
                    if obj and not rec.get("problems")
                    else None
                ),
            }
            (session.paths["drafts"] / f"{sol}.{rv}.entwurf.json").write_text(
                json.dumps(draft, ensure_ascii=False, indent=1), encoding="utf-8"
            )
            summary.append(info)
            _emit(info)

    stamp = datetime.datetime.now().strftime("%H%M%S")
    (session.paths["runs"] / f"draft-{stamp}.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    for pname in session.provider_order:
        ledger = session.paths["ledgers"] / f"{pname}.jsonl"
        used = units_today(ledger) if ledger.exists() else 0.0
        print(redact_secrets(f"Kontingent {pname} heute (UTC): {round(used, 1)}"))
    # Abwärtskompatible Zeile
    cf = session.paths["ledger"]
    print(
        redact_secrets(
            f"Neurons heute (UTC, Cloudflare): {round(units_today(cf) if cf.exists() else 0.0, 1)}"
        )
    )
    print(
        redact_secrets(
            "Hinweis: Auch der Entwurfs-/Trockenlauf ruft Modelle auf und verbraucht "
            "Kontingent (außer bei --reuse)."
        )
    )
    return 0


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        description=(
            "Gegenprüfungs-Entwürfe mit ausfallsicherem Multi-Provider-Fallback "
            "(Cloudflare Workers AI, Groq, OpenRouter :free). "
            "Reicht nichts auf syndiode.de ein."
        )
    )
    ap.add_argument(
        "--data-dir",
        help=(
            "Datenverzeichnis außerhalb des Repos "
            "(sonst GEGENPRUEFER_DATA_DIR oder ~/.local/share/syndiode-gegenpruefer)"
        ),
    )
    ap.add_argument(
        "--operator",
        help=(
            "Anzeigename des Betreibers in Prüfernamen "
            "(sonst GEGENPRUEFER_OPERATOR, Standard: lokaler Betreiber)"
        ),
    )
    ap.add_argument(
        "--provider-order",
        help=(
            "Kommagetrennte Anbieter-Reihenfolge für Fallback "
            "(sonst GEGENPRUEFER_PROVIDER_ORDER, Standard: cloudflare,groq,openrouter)"
        ),
    )
    sub = ap.add_subparsers(dest="cmd", required=True)

    d = sub.add_parser(
        "draft",
        help="Lokale Entwürfe erzeugen (ruft Modelle auf, kein Einreichen)",
    )
    d.add_argument(
        "solutions",
        nargs="+",
        help="Lösungs-IDs, z. B. sol-<id>",
    )
    d.add_argument("--reviewers", default="qwen,gemma")
    d.add_argument(
        "--offline-cache",
        action="store_true",
        help="gespeicherte Abbilder nutzen, wenn syndiode.de nicht antwortet",
    )
    d.add_argument(
        "--reuse",
        action="store_true",
        help=(
            "gespeicherte Trockenläufe aus <data-dir>/laeufe/trockenlauf-1 verwenden; "
            "bricht bei fehlendem oder abweichendem Prompt-Hash ab"
        ),
    )

    r = sub.add_parser(
        "review",
        help="Alias für draft (nur Entwurf, kein Einreichen)",
    )
    r.add_argument("solutions", nargs="+", help="Lösungs-IDs, z. B. sol-<id>")
    r.add_argument("--reviewers", default="qwen,gemma")
    r.add_argument("--offline-cache", action="store_true")
    r.add_argument("--reuse", action="store_true")
    return ap


def main(
    argv: list[str] | None = None,
    *,
    http_get: HttpGet | None = None,
    model_caller: ModelCaller | None = None,
) -> int:
    ap = build_parser()
    args = ap.parse_args(argv)
    data_dir = resolve_data_dir(args.data_dir)
    try:
        order = provider_order_from_env(getattr(args, "provider_order", None))
    except ValueError as exc:
        print(redact_secrets(str(exc)), file=sys.stderr)
        return 2
    session = Session(
        data_dir,
        operator=args.operator,
        offline_cache=bool(getattr(args, "offline_cache", False)),
        http_get=http_get,
        model_caller=model_caller,
        provider_order=order,
    )
    try:
        if args.cmd in ("draft", "review"):
            return cmd_draft(args, session)
        raise SystemExit(f"unbekannter Befehl: {args.cmd}")
    except QuotaStop as exc:
        print(redact_secrets(f"ABBRUCH wegen Kontingent: {exc}"), file=sys.stderr)
        return 3
    except (FamilyPolicyError,) as exc:
        print(redact_secrets(f"ABBRUCH wegen Familienregel: {exc}"), file=sys.stderr)
        return 5


if __name__ == "__main__":
    sys.exit(main())
