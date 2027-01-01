# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Sebastian Höger, Syndiode
"""Kernlogik: Familien, Kontingent, Prompt, Validierung, Multi-Provider-Aufruf."""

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
    PROVIDER_BUDGETS,
    SECRET_ENV_KEYS,
    SYSTEM,
    UNKNOWN_AUTHOR_TOKENS,
    USER_AGENT,
    build_reviewers,
    paths_for,
)
from gegenpruefer.providers.base import (
    ChatResult,
    PaidModelError,
    ProviderError,
    Transport,
    UnknownCostError,
)
from gegenpruefer.providers.registry import build_providers, provider_order_from_env

HttpGet = Callable[[str], tuple[int, bytes]]
ModelCaller = Callable[[str, str, str], dict[str, Any]]


class QuotaStop(Exception):
    """Kontingent erreicht oder Verbrauch unbekannt."""


class ReuseError(Exception):
    """Gespeicherter Lauf fehlt oder Prompt-Hash weicht ab."""


class FamilyPolicyError(Exception):
    """Verletzung der Modellfamilien-Regel (Selbstprüfung / zwei Zustimmungen)."""


def now() -> str:
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def redact_secrets(text: str) -> str:
    """Entfernt bekannte Zugangsdaten aus Texten für Logs/Ausgaben."""
    out = text
    for key in SECRET_ENV_KEYS:
        val = os.environ.get(key)
        if val:
            out = out.replace(val, f"[{key}_REDACTED]")
    out = re.sub(
        r"(Authorization:\s*Bearer\s+)\S+",
        r"\1[API_KEY_REDACTED]",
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


def assert_reviewers_distinct_families(
    reviewer_ids: list[str],
    reviewers: dict[str, dict] | None = None,
) -> None:
    """Zwei Zustimmungen müssen aus verschiedenen Modellfamilien stammen."""
    cfg = reviewers or build_reviewers()
    families: list[str] = []
    for rid in reviewer_ids:
        if rid not in cfg:
            raise FamilyPolicyError(f"unbekannter Prüfer: {rid}")
        fam = cfg[rid]["family"]
        if fam in families:
            raise FamilyPolicyError(
                f"zwei Prüfer derselben Modellfamilie '{fam}' sind unzulässig "
                f"(Zustimmungen müssen aus verschiedenen Familien stammen)"
            )
        families.append(fam)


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


def ledger_file(ledger_root: Path, provider: str) -> Path:
    """Pfad zum Anbieter-Ledger. ledger_root darf Datei (alt) oder Ordner sein."""
    if ledger_root.suffix == ".jsonl":
        # Abwärtskompatibel: einzelne Datei = Cloudflare
        if provider == "cloudflare":
            return ledger_root
        return ledger_root.parent / f"{provider}.jsonl"
    return ledger_root / f"{provider}.jsonl"


def units_today(ledger: Path) -> float:
    """Summe der heutigen Verbrauchseinheiten. Bricht bei unlesbarem Ledger ab."""
    if not ledger.exists():
        return 0.0
    try:
        text = ledger.read_text(encoding="utf-8")
    except OSError as exc:
        raise QuotaStop(f"Kontingent-Ledger unlesbar ({ledger.name}): {exc}") from exc

    day = datetime.datetime.now(datetime.timezone.utc).date().isoformat()
    tot = 0.0
    for lineno, line in enumerate(text.splitlines(), start=1):
        if not line.strip():
            continue
        try:
            entry = json.loads(line)
        except json.JSONDecodeError as exc:
            raise QuotaStop(
                f"Kontingent-Ledger {ledger.name} Zeile {lineno} ungültig: {exc}"
            ) from exc
        if entry.get("utc_day") != day:
            continue
        units = entry.get("units", entry.get("neurons"))
        if units is None:
            raise QuotaStop(
                f"Verbrauch unbekannt/fehlend in {ledger.name} Zeile {lineno}"
            )
        try:
            tot += float(units)
        except (TypeError, ValueError) as exc:
            raise QuotaStop(
                f"Verbrauch unlesbar in {ledger.name} Zeile {lineno}: {exc}"
            ) from exc
    return tot


def neurons_today(ledger: Path) -> float:
    """Alias für Cloudflare-Neurons (Abwärtskompatibilität)."""
    return units_today(ledger)


def append_ledger(
    ledger: Path,
    *,
    provider: str,
    tag: str,
    reviewer: str,
    model: str,
    http: int,
    units: float,
    usage: dict[str, Any],
    reason: str | None = None,
) -> None:
    ledger.parent.mkdir(parents=True, exist_ok=True)
    record = {
        "at": now(),
        "utc_day": datetime.datetime.now(datetime.timezone.utc).date().isoformat(),
        "provider": provider,
        "tag": tag,
        "reviewer": reviewer,
        "model": model,
        "http": http,
        "units": units,
        "neurons": units if provider == "cloudflare" else None,
        "prompt_tokens": usage.get("prompt_tokens"),
        "completion_tokens": usage.get("completion_tokens"),
        "total_tokens": usage.get("total_tokens"),
    }
    if reason:
        record["reason"] = reason
    with ledger.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")


def _compat_transport(
    transport: Callable[..., tuple[int, bytes]] | None,
) -> Transport | None:
    """Passt 3-Argument-Transport (alt) an 4-Argument-Transport an."""
    if transport is None:
        return None

    def wrapped(
        url: str, payload: bytes, headers: dict[str, str], timeout: float
    ) -> tuple[int, bytes]:
        try:
            return transport(url, payload, headers, timeout)  # type: ignore[misc]
        except TypeError:
            return transport(url, payload, headers)  # type: ignore[misc]

    return wrapped


def call_with_fallback(
    reviewer: str,
    user_content: str,
    tag: str,
    *,
    ledger_root: Path,
    reviewers: dict[str, dict] | None = None,
    provider_order: list[str] | None = None,
    providers: dict[str, Any] | None = None,
    transport: Callable[..., tuple[int, bytes]] | None = None,
    timeout: float = 120.0,
) -> dict[str, Any]:
    """Ruft Anbieter in Reihenfolge auf; Fallback bei 429/5xx/Kontingent/Timeout."""
    cfg = (reviewers or build_reviewers())[reviewer]
    order = provider_order or provider_order_from_env()
    prov_map = providers or build_providers(order)
    xport = _compat_transport(transport)
    messages = [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": user_content},
    ]
    attempts: list[dict[str, Any]] = []
    last_fatal: Exception | None = None

    for pname in order:
        pcfg = cfg.get("providers") or {}
        if pname not in pcfg:
            attempts.append(
                {
                    "provider": pname,
                    "skipped": "kein Modell für diesen Prüfer",
                }
            )
            continue
        model = pcfg[pname]["model"]
        extra = pcfg[pname].get("extra") or {}
        provider = prov_map.get(pname)
        if provider is None:
            attempts.append({"provider": pname, "skipped": "Anbieter unbekannt"})
            continue

        # Hartes Sperren vor dem Aufruf (kostenpflichtig / unbekannt)
        try:
            provider.assert_model_allowed(model)
        except (PaidModelError, UnknownCostError) as exc:
            attempts.append(
                {
                    "provider": pname,
                    "model": model,
                    "reason": exc.reason,
                    "error": str(exc),
                }
            )
            raise

        if not provider.configured():
            attempts.append(
                {
                    "provider": pname,
                    "model": model,
                    "skipped": "Zugangsdaten fehlen",
                }
            )
            continue

        ledger = ledger_file(ledger_root, pname)
        budget = PROVIDER_BUDGETS.get(pname, 0.0)
        try:
            used = units_today(ledger)
        except QuotaStop as exc:
            attempts.append(
                {
                    "provider": pname,
                    "model": model,
                    "reason": "quota_ledger",
                    "error": str(exc),
                }
            )
            raise
        if used >= budget:
            attempts.append(
                {
                    "provider": pname,
                    "model": model,
                    "reason": "quota",
                    "error": f"Kontingent erschöpft ({used:.0f}/{budget:.0f})",
                }
            )
            continue

        try:
            result: ChatResult = provider.chat(
                model,
                messages,
                max_tokens=MAX_TOKENS,
                temperature=0.2,
                extra=extra,
                transport=xport,
                timeout=timeout,
            )
        except (PaidModelError, UnknownCostError) as exc:
            attempts.append(
                {
                    "provider": pname,
                    "model": model,
                    "reason": exc.reason,
                    "error": str(exc),
                    "status": exc.status,
                }
            )
            raise
        except ProviderError as exc:
            attempts.append(
                {
                    "provider": pname,
                    "model": model,
                    "reason": exc.reason,
                    "error": str(exc),
                    "status": exc.status,
                }
            )
            if not exc.retryable:
                last_fatal = exc
                break
            continue
        except Exception as exc:  # noqa: BLE001 — Fallback bei unerwarteten Fehlern
            attempts.append(
                {
                    "provider": pname,
                    "model": model,
                    "reason": "error",
                    "error": str(exc),
                }
            )
            continue

        append_ledger(
            ledger,
            provider=pname,
            tag=tag,
            reviewer=reviewer,
            model=model,
            http=result.http,
            units=result.quota_units,
            usage=result.usage,
        )
        attempts.append(
            {
                "provider": pname,
                "model": model,
                "reason": "ok",
                "status": result.http,
                "units": result.quota_units,
            }
        )
        return {
            "http": result.http,
            "seconds": result.seconds,
            "content": result.content,
            "finish_reason": result.finish_reason,
            "reported_model": result.reported_model,
            "usage": {
                **result.usage,
                "neurons": result.quota_units if pname == "cloudflare" else None,
                "units": result.quota_units,
                "provider": pname,
            },
            "errors": result.errors,
            "reasoning_chars": result.reasoning_chars,
            "provider": pname,
            "model": model,
            "attempts": attempts,
        }

    if last_fatal is not None:
        raise QuotaStop(redact_secrets(str(last_fatal))) from last_fatal

    summary = "; ".join(
        f"{a.get('provider')}:{a.get('reason') or a.get('skipped')}" for a in attempts
    ) or "keine Anbieter"
    raise QuotaStop(
        redact_secrets(f"alle Anbieter fehlgeschlagen oder übersprungen ({summary})")
    )


def call_model(
    reviewer: str,
    user_content: str,
    tag: str,
    *,
    ledger: Path,
    reviewers: dict[str, dict] | None = None,
    transport: Callable[..., tuple[int, bytes]] | None = None,
) -> dict[str, Any]:
    """Abwärtskompatibler Einstieg: Multi-Provider mit Fallback.

    ``ledger`` ist die Cloudflare-Ledger-Datei oder der Ledger-Ordner.
    """
    root = ledger.parent if ledger.suffix == ".jsonl" else ledger
    # Wenn die übergebene Datei neurons.jsonl (alt) heißt, als cloudflare nutzen
    if ledger.name == "neurons.jsonl":
        # Legacy-Einzeldatei weiterhin beschreiben
        root = ledger
    return call_with_fallback(
        reviewer,
        user_content,
        tag,
        ledger_root=root,
        reviewers=reviewers,
        transport=transport,
    )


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
        str(cfg.get("model") or "").lower(),
        str(cfg.get("model") or "").split("/")[-1].lower(),
        cfg["family"].lower(),
    }
    for pcfg in (cfg.get("providers") or {}).values():
        keys.add(str(pcfg.get("model") or "").lower())
        keys.add(str(pcfg.get("model") or "").split("/")[-1].lower())
    seen: list[str] = []
    if entry:
        seen += [str(x).lower() for x in entry.get("checked_by") or []]
        seen += [str(r.get("by", "")).lower() for r in entry.get("reviewers") or []]
        seen += [str(r.get("model", "")).lower() for r in entry.get("reviewers") or []]
    for c in ev.get("counterchecks") or []:
        seen.append(str(c.get("by", "")).lower())
        seen.append(str(c.get("model", "")).lower())
    for s in task.get("submissions") or []:
        if s.get("kind") == "pruefung":
            seen.append(str(s.get("contributor", "")).lower())
            seen.append(str((s.get("cost") or {}).get("model", "")).lower())
    return any(k and k in seen for k in keys)


def draft_text(reviewer: str, obj: dict, reviewers: dict[str, dict] | None = None) -> str:
    cfg = (reviewers or build_reviewers())[reviewer]
    model = cfg.get("model") or next(iter((cfg.get("providers") or {}).values()))["model"]
    lines = [f"Urteil des Modells: {obj['verdict']}", "", "Begründung:", obj["reasons"].strip()]
    cc = as_list(obj.get("concrete_checks"))
    if cc:
        lines += ["", "Konkrete Prüfungen:"] + [f"- {c.strip()}" for c in cc]
    imp = as_list(obj.get("improvement_suggestions"))
    if imp:
        lines += ["", "Verbesserungsvorschläge:"] + [f"- {c.strip()}" for c in imp]
    lines += [
        "",
        f"Automatisch erzeugter Entwurfs-Gegenprüfungstext durch {model} "
        f"({cfg['family']}), betrieben von {cfg['name'].split('betrieben von ')[-1].rstrip(')')}, "
        "kostenlos über Multi-Provider-Fallback. Nicht eingereicht.",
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
    provider_order: list[str] | None = None,
    transport: Callable[..., tuple[int, bytes]] | None = None,
) -> dict[str, Any]:
    if model_caller is not None:
        response = model_caller(reviewer, prompt, tag)
    else:
        response = call_with_fallback(
            reviewer,
            prompt,
            tag,
            ledger_root=ledger,
            reviewers=reviewers,
            provider_order=provider_order,
            transport=transport,
        )
    obj, note = parse_json_answer(response.get("content"))
    problems = validate(obj) if obj is not None else ["kein gültiges JSON"]
    if response.get("finish_reason") == "length":
        problems.append("Antwort abgeschnitten (finish_reason=length)")
    expected_model = response.get("model") or (reviewers or build_reviewers())[reviewer][
        "model"
    ]
    if response.get("reported_model") and response["reported_model"] != expected_model:
        # OpenRouter/Groq melden oft kanonische IDs — nur warnen wenn Familie abweicht
        if detect_family(response["reported_model"]) != detect_family(expected_model):
            problems.append(
                f"anderes Modell zurückgemeldet: {response['reported_model']}"
            )
    rec = {
        "reviewer": reviewer,
        "model": expected_model,
        "provider": response.get("provider"),
        "at": now(),
        "response": response,
        "parsed": obj,
        "parse_note": note,
        "problems": problems,
        "prompt_sha256": prompt_sha256(prompt),
        "attempts": response.get("attempts") or [],
    }
    outdir.mkdir(parents=True, exist_ok=True)
    prev = outdir / f"{tag}.{reviewer}.json"
    if prev.exists():
        arch = outdir / "archiv"
        arch.mkdir(exist_ok=True)
        prev.replace(
            arch / f"{tag}.{reviewer}.{datetime.datetime.now().strftime('%H%M%S')}.json"
        )
    prev.write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")
    return rec


# Re-export für Tests
__all__ = [
    "FREE_ALLOWLIST",
    "FamilyPolicyError",
    "QuotaStop",
    "ReuseError",
    "already_reviewed",
    "assert_reviewers_distinct_families",
    "author_model_family",
    "build_prompt",
    "call_model",
    "call_with_fallback",
    "detect_family",
    "draft_text",
    "get_json",
    "load_saved_review",
    "neurons_today",
    "paths_for",
    "prompt_sha256",
    "redact_secrets",
    "run_reviewer",
    "same_family_as_reviewer",
    "units_today",
    "validate",
]
