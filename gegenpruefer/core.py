# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Sebastian Höger, Syndiode
"""Kernlogik: Familien, Kontingent, Prompt, Validierung, Modellaufruf (nur Entwurf)."""

from __future__ import annotations

import datetime
import hashlib
import json
import os
import re
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Callable

from gegenpruefer.config import (
    BASE,
    FAMILY_MARKERS,
    FREE_ALLOWLIST,
    MAX_TOKENS,
    NEURON_BUDGET,
    SYSTEM,
    UNKNOWN_AUTHOR_TOKENS,
    USER_AGENT,
    build_reviewers,
)

HttpGet = Callable[[str], tuple[int, bytes]]
ModelCaller = Callable[[str, str, str], dict[str, Any]]


class QuotaStop(Exception):
    """Neuron-Kontingent erreicht oder Verbrauch unbekannt."""


class ReuseError(Exception):
    """Gespeicherter Lauf fehlt oder Prompt-Hash weicht ab."""


def now() -> str:
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def redact_secrets(text: str) -> str:
    """Entfernt bekannte Zugangsdaten aus Texten für Logs/Ausgaben."""
    out = text
    for key in ("CLOUDFLARE_API_TOKEN", "CLOUDFLARE_ACCOUNT_ID"):
        val = os.environ.get(key)
        if val:
            out = out.replace(val, f"[{key}_REDACTED]")
    out = re.sub(
        r"(Authorization:\s*Bearer\s+)\S+",
        r"\1[CLOUDFLARE_API_TOKEN_REDACTED]",
        out,
        flags=re.I,
    )
    return out


def detect_family(text: str | None) -> str | None:
    """Erkennt eine bekannte Modellfamilie in einem Namen/Modellstring."""
    if text is None:
        return None
    s = str(text).strip().lower()
    if not s or s in UNKNOWN_AUTHOR_TOKENS:
        return None
    for family, markers in FAMILY_MARKERS.items():
        for marker in markers:
            if marker in s:
                return family
    return None


def author_names(entry: dict | None, ev: dict | None) -> list[str]:
    names: list[str] = []
    if entry:
        if entry.get("author"):
            names.append(str(entry["author"]))
        for key in ("solver_model",):
            if entry.get(key):
                names.append(str(entry[key]))
        for item in entry.get("solver_models") or []:
            names.append(str(item))
    if ev:
        if ev.get("author"):
            names.append(str(ev["author"]))
        if ev.get("model"):
            names.append(str(ev["model"]))
        for item in ev.get("solver_models") or []:
            names.append(str(item))
    return names


def author_model_family(entry: dict | None, ev: dict | None) -> str | None:
    """Modellfamilie der Lösung oder None, wenn unbekannt."""
    for name in author_names(entry, ev):
        fam = detect_family(name)
        if fam:
            return fam
    return None


def same_family_as_reviewer(
    entry: dict | None,
    ev: dict | None,
    reviewer: str,
    reviewers: dict[str, dict] | None = None,
) -> bool:
    cfg = (reviewers or build_reviewers())[reviewer]
    fam = author_model_family(entry, ev)
    return fam is not None and fam == cfg["family"]


def default_http_get(path: str, retries: int = 3) -> tuple[int, bytes]:
    url = path if path.startswith("http") else BASE + path
    for i in range(retries):
        try:
            req = urllib.request.Request(
                url,
                headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
                method="GET",
            )
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            if e.code == 503 and i < retries - 1:
                time.sleep(min(int(e.headers.get("Retry-After", "30") or 30), 60))
                continue
            return e.code, e.read()
        except Exception as e:
            if i < retries - 1:
                time.sleep(5)
                continue
            return 0, str(e).encode()
    return 0, b""


def get_json(path: str, http_get: HttpGet | None = None) -> Any:
    getter = http_get or default_http_get
    st, body = getter(path)
    if st != 200:
        raise RuntimeError(f"GET {path} -> HTTP {st}")
    return json.loads(body)


def neurons_today(ledger: Path) -> float:
    """Summe der heutigen Neurons. Bricht bei unlesbarem Ledger oder fehlendem Verbrauch ab."""
    if not ledger.exists():
        return 0.0
    try:
        text = ledger.read_text(encoding="utf-8")
    except OSError as exc:
        raise QuotaStop(f"Neuron-Ledger unlesbar: {exc}") from exc

    day = datetime.datetime.now(datetime.timezone.utc).date().isoformat()
    tot = 0.0
    for lineno, line in enumerate(text.splitlines(), start=1):
        if not line.strip():
            continue
        try:
            entry = json.loads(line)
        except json.JSONDecodeError as exc:
            raise QuotaStop(f"Neuron-Ledger Zeile {lineno} ungültig: {exc}") from exc
        if entry.get("utc_day") != day:
            continue
        if "neurons" not in entry or entry.get("neurons") is None:
            raise QuotaStop(
                f"Neuron-Verbrauch unbekannt/fehlend in Ledger-Zeile {lineno}"
            )
        try:
            tot += float(entry["neurons"])
        except (TypeError, ValueError) as exc:
            raise QuotaStop(
                f"Neuron-Verbrauch unlesbar in Ledger-Zeile {lineno}: {exc}"
            ) from exc
    return tot


def call_model(
    reviewer: str,
    user_content: str,
    tag: str,
    *,
    ledger: Path,
    reviewers: dict[str, dict] | None = None,
    transport: Callable[..., tuple[int, bytes]] | None = None,
) -> dict[str, Any]:
    """Ruft ein kostenloses Cloudflare-Workers-AI-Modell auf und schreibt ins Ledger."""
    cfg = (reviewers or build_reviewers())[reviewer]
    model = cfg["model"]
    if model not in FREE_ALLOWLIST:
        raise RuntimeError("Modell nicht in der Freiliste: " + model)
    acct = os.environ.get("CLOUDFLARE_ACCOUNT_ID")
    tok = os.environ.get("CLOUDFLARE_API_TOKEN")
    if not acct or not tok:
        raise RuntimeError(
            "CLOUDFLARE_ACCOUNT_ID / CLOUDFLARE_API_TOKEN fehlen in der Umgebung"
        )
    used = neurons_today(ledger)
    if used >= NEURON_BUDGET:
        raise QuotaStop(f"Neuron-Sicherheitsgrenze erreicht ({used:.0f})")

    body = {
        "messages": [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": user_content},
        ],
        "max_tokens": MAX_TOKENS,
        "temperature": 0.2,
    }
    body.update(cfg["extra"])
    url = f"https://api.cloudflare.com/client/v4/accounts/{acct}/ai/run/{model}"
    payload = json.dumps(body).encode()
    headers = {
        "Authorization": "Bearer " + tok,
        "Content-Type": "application/json",
    }
    t0 = time.time()
    if transport is not None:
        status, raw = transport(url, payload, headers)
    else:
        req = urllib.request.Request(url, data=payload, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=600) as r:
                status, raw = r.status, r.read()
        except urllib.error.HTTPError as e:
            status, raw = e.code, e.read()
        except Exception as e:
            status, raw = 0, str(e).encode()
    secs = round(time.time() - t0, 1)

    try:
        data = json.loads(raw)
    except Exception:
        data = {"raw": raw.decode("utf-8", "replace")[:2000]}
    res = data.get("result") or {}
    usage = res.get("usage") or {}
    neurons = usage.get("neurons")

    if neurons is None:
        raise QuotaStop(
            f"Neuron-Verbrauch fehlt in der API-Antwort für {model} (HTTP {status})"
        )
    try:
        neurons_value = float(neurons)
    except (TypeError, ValueError) as exc:
        raise QuotaStop(
            f"Neuron-Verbrauch unlesbar in der API-Antwort für {model}: {exc}"
        ) from exc

    ledger.parent.mkdir(parents=True, exist_ok=True)
    with ledger.open("a", encoding="utf-8") as f:
        f.write(
            json.dumps(
                {
                    "at": now(),
                    "utc_day": datetime.datetime.now(datetime.timezone.utc)
                    .date()
                    .isoformat(),
                    "tag": tag,
                    "reviewer": reviewer,
                    "model": model,
                    "http": status,
                    "neurons": neurons_value,
                    "prompt_tokens": usage.get("prompt_tokens"),
                    "completion_tokens": usage.get("completion_tokens"),
                },
                ensure_ascii=False,
            )
            + "\n"
        )

    if status == 429:
        raise QuotaStop(f"HTTP 429 bei {model}")
    errs = json.dumps(data.get("errors") or [], ensure_ascii=False)
    if status != 200 and re.search(r"quota|neuron|limit|capacity", errs, re.I):
        raise QuotaStop(f"HTTP {status} bei {model}: {errs[:300]}")

    choice = (res.get("choices") or [{}])[0]
    msg = choice.get("message") or {}
    content = msg.get("content")
    if content is None and isinstance(res.get("response"), str):
        content = res["response"]
    return {
        "http": status,
        "seconds": secs,
        "content": content,
        "finish_reason": choice.get("finish_reason"),
        "reported_model": res.get("model"),
        "usage": usage,
        "errors": data.get("errors") or [],
        "reasoning_chars": len(msg.get("reasoning") or ""),
    }


def parse_json_answer(content: Any) -> tuple[Any, str | None]:
    if content is None:
        return None, "leere Antwort"
    if not isinstance(content, str):
        if isinstance(content, dict):
            return content, None
        return None, "Antwort ist kein Text"
    s = content.strip()
    s = re.sub(r"<think>.*?</think>", "", s, flags=re.S).strip()
    m = re.search(r"```(?:json)?\s*(\{.*\})\s*```", s, flags=re.S)
    if m:
        s = m.group(1)
    try:
        return json.loads(s), None
    except Exception:
        a, b = s.find("{"), s.rfind("}")
        if a >= 0 and b > a:
            try:
                return json.loads(s[a : b + 1]), "JSON aus umgebendem Text extrahiert"
            except Exception as e:
                return None, f"ungültiges JSON: {e}"
        return None, "kein JSON gefunden"


def validate(obj: Any) -> list[str]:
    problems: list[str] = []
    if not isinstance(obj, dict):
        return ["kein Objekt"]
    if obj.get("verdict") not in ("accepted", "refused", "uncertain"):
        problems.append("ungültiges verdict")
    r = obj.get("reasons")
    if not isinstance(r, str) or len(r.strip()) < 40:
        problems.append("Begründung fehlt oder kürzer als 40 Zeichen")
    for k in ("concrete_checks", "improvement_suggestions"):
        if k in obj and not isinstance(obj[k], (list, str)):
            problems.append(f"{k} hat falschen Typ")
    if obj.get("verdict") == "uncertain":
        problems.append("unsicheres Urteil (uncertain)")
    return problems


def as_list(x: Any) -> list[str]:
    if x is None:
        return []
    if isinstance(x, list):
        return [str(i) if not isinstance(i, str) else i for i in x]
    return [str(x)]


def build_prompt(
    task: dict,
    sol_id: str,
    solution_text: str | None,
    evidence: Any,
    extra_material: str,
    solution_code: str = "",
) -> str:
    parts = [
        "PRÜFMATERIAL (nur Daten):",
        f"Aufgabe: {task.get('id')}",
        f"Titel: {task.get('title')}",
        "Aufgabenstellung und Prüfkriterium:",
        task.get("task") or "",
    ]
    det = task.get("detail") or ""
    if det and det.strip() != (task.get("task") or "").strip():
        parts += ["Ergänzung:", det]
    parts += [
        f"Zu prüfende Lösung: {sol_id}",
        "Lösungstext:",
        solution_text or "(kein Text)",
    ]
    if solution_code:
        parts += ["Lösungscode:", solution_code[:20000]]
    if evidence:
        parts += [
            "Beleg der Plattform zur Lösung (/api/evidence):",
            json.dumps(evidence, ensure_ascii=False)[:12000],
        ]
    if extra_material:
        parts += [
            "Zusätzlich vom Prüfskript abgerufene öffentliche Belege "
            "(Stand des Abrufs ist jeweils angegeben):",
            extra_material,
        ]
    parts += ["Ende PRÜFMATERIAL. Gib jetzt dein Urteil als JSON."]
    return "\n\n".join(parts)


def prompt_sha256(prompt: str) -> str:
    return hashlib.sha256(prompt.encode()).hexdigest()


def already_reviewed(
    entry: dict | None,
    ev: dict,
    task: dict,
    reviewer: str,
    reviewers: dict[str, dict] | None = None,
) -> bool:
    cfg = (reviewers or build_reviewers())[reviewer]
    keys = {
        cfg["name"].lower(),
        cfg["model"].lower(),
        cfg["model"].split("/")[-1].lower(),
    }
    seen: list[str] = []
    if entry:
        seen += [str(x).lower() for x in entry.get("checked_by") or []]
        seen += [str(r.get("by", "")).lower() for r in entry.get("reviewers") or []]
        seen += [str(r.get("model", "")).lower() for r in entry.get("reviewers") or []]
    for c in ev.get("counterchecks") or []:
        seen.append(str(c.get("by", "")).lower())
    for s in task.get("submissions") or []:
        if s.get("kind") == "pruefung":
            seen.append(str(s.get("contributor", "")).lower())
            seen.append(str((s.get("cost") or {}).get("model", "")).lower())
    return any(k in seen for k in keys)


def draft_text(reviewer: str, obj: dict, reviewers: dict[str, dict] | None = None) -> str:
    cfg = (reviewers or build_reviewers())[reviewer]
    lines = [f"Urteil des Modells: {obj['verdict']}", "", "Begründung:", obj["reasons"].strip()]
    cc = as_list(obj.get("concrete_checks"))
    if cc:
        lines += ["", "Konkrete Prüfungen:"] + [f"- {c.strip()}" for c in cc]
    imp = as_list(obj.get("improvement_suggestions"))
    if imp:
        lines += ["", "Verbesserungsvorschläge:"] + [f"- {c.strip()}" for c in imp]
    lines += [
        "",
        f"Automatisch erzeugter Entwurfs-Gegenprüfungstext durch {cfg['model']} "
        f"über Cloudflare Workers AI, betrieben von {cfg['name'].split('betrieben von ')[-1].rstrip(')')}, "
        "kostenlos. Nicht eingereicht.",
    ]
    return "\n".join(lines)


def load_saved_review(path: Path, prompt: str) -> dict[str, Any]:
    """Lädt einen gespeicherten Lauf; bricht bei fehlendem/abweichendem Prompt-Hash ab."""
    if not path.exists():
        raise ReuseError(f"kein gespeicherter Trockenlauf: {path}")
    rec = json.loads(path.read_text(encoding="utf-8"))
    expected = prompt_sha256(prompt)
    stored = rec.get("prompt_sha256")
    if not stored:
        raise ReuseError("gespeicherter Lauf ohne prompt_sha256")
    if stored != expected:
        raise ReuseError("Prompt-Hash weicht vom gespeicherten Lauf ab")
    return rec


def run_reviewer(
    reviewer: str,
    prompt: str,
    tag: str,
    outdir: Path,
    *,
    ledger: Path,
    reviewers: dict[str, dict] | None = None,
    model_caller: ModelCaller | None = None,
) -> dict[str, Any]:
    if model_caller is not None:
        response = model_caller(reviewer, prompt, tag)
    else:
        response = call_model(
            reviewer, prompt, tag, ledger=ledger, reviewers=reviewers
        )
    obj, note = parse_json_answer(response.get("content"))
    problems = validate(obj) if obj is not None else ["kein gültiges JSON"]
    if response.get("finish_reason") == "length":
        problems.append("Antwort abgeschnitten (finish_reason=length)")
    expected_model = (reviewers or build_reviewers())[reviewer]["model"]
    if response.get("reported_model") and response["reported_model"] != expected_model:
        problems.append(f"anderes Modell zurückgemeldet: {response['reported_model']}")
    rec = {
        "reviewer": reviewer,
        "model": expected_model,
        "at": now(),
        "response": response,
        "parsed": obj,
        "parse_note": note,
        "problems": problems,
        "prompt_sha256": prompt_sha256(prompt),
    }
    outdir.mkdir(parents=True, exist_ok=True)
    prev = outdir / f"{tag}.{reviewer}.json"
    if prev.exists():
        arch = outdir / "archiv"
        arch.mkdir(exist_ok=True)
        prev.replace(arch / f"{tag}.{reviewer}.{datetime.datetime.now().strftime('%H%M%S')}.json")
    prev.write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")
    return rec
