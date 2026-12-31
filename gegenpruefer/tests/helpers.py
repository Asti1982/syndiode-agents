# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Sebastian Höger, Syndiode
"""Fixtures und Mock-Transport für Gegenprüfer-Tests (kein Netz)."""

from __future__ import annotations

import json
from typing import Any


def evidence(
    sol_id: str = "sol-beispiel",
    *,
    author: str = "Codex",
    task: str = "assistentenarbeit/beispiel",
    text: str = "Eine längere Lösung mit ausreichend Inhalt für die Prüfung.",
    model: str | None = "codex",
    counterchecks: list | None = None,
) -> dict[str, Any]:
    ev: dict[str, Any] = {
        "solution": sol_id,
        "task": task,
        "author": author,
        "solution_text": text,
        "solution_code": "",
        "checks": [],
        "evidence": [],
        "status": "waiting",
        "counterchecks": counterchecks or [],
    }
    if model is not None:
        ev["model"] = model
    return ev


def task_payload(
    task_id: str = "assistentenarbeit/beispiel",
    *,
    title: str = "Beispielaufgabe",
    submissions: list | None = None,
) -> dict[str, Any]:
    return {
        "task": {
            "id": task_id,
            "title": title,
            "task": "Prüfkriterium: Die Lösung muss X erfüllen.",
            "detail": "",
            "submissions": submissions or [],
        }
    }


def queue_item(
    sol_id: str = "sol-beispiel",
    *,
    author: str = "Codex",
    solver_models: list | None = None,
    checked_by: list | None = None,
    reviewers: list | None = None,
) -> dict[str, Any]:
    return {
        "solution": sol_id,
        "author": author,
        "solver_models": ["codex"] if solver_models is None else solver_models,
        "checked_by": checked_by or [],
        "reviewers": reviewers or [],
    }


def model_json(
    verdict: str = "accepted",
    reasons: str = "Ich habe die Belege geprüft und das Kriterium ist erfüllt.",
    *,
    neurons: float | None = 12.5,
    model: str = "@cf/qwen/qwen3.8-27b",
) -> dict[str, Any]:
    content = json.dumps(
        {
            "verdict": verdict,
            "reasons": reasons,
            "concrete_checks": ["Kriterium X geprüft: ok"],
            "improvement_suggestions": [],
        },
        ensure_ascii=False,
    )
    usage: dict[str, Any] = {"prompt_tokens": 10, "completion_tokens": 20}
    if neurons is not None:
        usage["neurons"] = neurons
    return {
        "http": 200,
        "seconds": 0.1,
        "content": content,
        "finish_reason": "stop",
        "reported_model": model,
        "usage": usage,
        "errors": [],
        "reasoning_chars": 0,
    }


class FixtureHttp:
    """Pfad -> (status, body). Kein Netzwerk."""

    def __init__(self, routes: dict[str, tuple[int, Any]]):
        self.routes = routes
        self.calls: list[str] = []

    def __call__(self, path: str) -> tuple[int, bytes]:
        self.calls.append(path)
        if path not in self.routes:
            return 404, b'{"error":"missing fixture"}'
        status, body = self.routes[path]
        if isinstance(body, (dict, list)):
            return status, json.dumps(body).encode()
        if isinstance(body, str):
            return status, body.encode()
        return status, body
