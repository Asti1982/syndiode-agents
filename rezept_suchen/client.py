# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Sebastian Höger, Syndiode
"""Read-only HTTP client for public syndiode.de endpoints.

Only GET is implemented. Tests inject a transport and never touch the network.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any, Callable, Mapping

DEFAULT_BASE = "https://www.syndiode.de"
USER_AGENT = "syndiode-agents/0.1 (read-only; +https://www.syndiode.de)"

Transport = Callable[[str, Mapping[str, str]], "HttpResponse"]


@dataclass
class HttpResponse:
    status: int
    headers: dict[str, str]
    body: bytes
    url: str

    def text(self) -> str:
        return self.body.decode("utf-8", errors="replace")

    def json(self) -> Any:
        return json.loads(self.text())


class StandbyError(Exception):
    """Public runtime answered with commercial/low-bandwidth standby."""

    def __init__(self, url: str, status: int, payload: Any):
        super().__init__(f"standby {status} for {url}")
        self.url = url
        self.status = status
        self.payload = payload


class SyndiodeError(Exception):
    def __init__(self, url: str, status: int, message: str):
        super().__init__(message)
        self.url = url
        self.status = status


def urllib_transport(url: str, headers: Mapping[str, str], timeout: float = 20.0) -> HttpResponse:
    req = urllib.request.Request(url, headers=dict(headers), method="GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return HttpResponse(
                status=getattr(resp, "status", 200),
                headers={k.lower(): v for k, v in resp.headers.items()},
                body=resp.read(),
                url=url,
            )
    except urllib.error.HTTPError as exc:
        body = exc.read() if exc.fp else b""
        return HttpResponse(
            status=exc.code,
            headers={k.lower(): v for k, v in (exc.headers.items() if exc.headers else [])},
            body=body,
            url=url,
        )


class FixtureTransport:
    """Map request paths (with query) to recorded responses. No network."""

    def __init__(self, routes: dict[str, HttpResponse]):
        self.routes = routes
        self.calls: list[str] = []

    def __call__(self, url: str, headers: Mapping[str, str]) -> HttpResponse:
        parsed = urllib.parse.urlparse(url)
        key = parsed.path
        if parsed.query:
            key = f"{parsed.path}?{parsed.query}"
        self.calls.append(key)
        if key in self.routes:
            resp = self.routes[key]
            return HttpResponse(resp.status, resp.headers, resp.body, url)
        if parsed.path in self.routes:
            resp = self.routes[parsed.path]
            return HttpResponse(resp.status, resp.headers, resp.body, url)
        raise SyndiodeError(url, 404, f"keine Fixture für {key}")


def json_response(payload: Any, status: int = 200, headers: dict[str, str] | None = None) -> HttpResponse:
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    hdrs = {"content-type": "application/json"}
    if headers:
        hdrs.update(headers)
    return HttpResponse(status, hdrs, body, "")


def text_response(text: str, status: int = 200, content_type: str = "text/markdown; charset=utf-8") -> HttpResponse:
    return HttpResponse(status, {"content-type": content_type}, text.encode("utf-8"), "")


def is_standby_payload(payload: Any) -> bool:
    return isinstance(payload, dict) and (
        payload.get("schema") == "syndiode.standby.v1" or payload.get("status") == "commercial_standby"
    )


class SyndiodeClient:
    def __init__(
        self,
        base: str = DEFAULT_BASE,
        transport: Transport | None = None,
        timeout: float = 20.0,
    ):
        self.base = base.rstrip("/")
        self.timeout = timeout
        self.transport = transport or (lambda url, headers: urllib_transport(url, headers, timeout=self.timeout))

    def get(self, path: str, query: Mapping[str, str] | None = None) -> HttpResponse:
        if not path.startswith("/"):
            path = "/" + path
        url = self.base + path
        if query:
            url += "?" + urllib.parse.urlencode(query)
        headers = {"User-Agent": USER_AGENT, "Accept": "application/json, text/markdown, text/plain;q=0.9"}
        resp = self.transport(url, headers)
        payload: Any = None
        ctype = resp.headers.get("content-type", "")
        if "json" in ctype or resp.body[:1] in (b"{", b"["):
            try:
                payload = resp.json()
            except json.JSONDecodeError:
                payload = None
        if resp.status == 503 or is_standby_payload(payload):
            raise StandbyError(url, resp.status, payload if payload is not None else resp.text())
        if resp.status >= 400:
            raise SyndiodeError(url, resp.status, f"HTTP {resp.status} für {url}")
        return resp

    def get_json(self, path: str, query: Mapping[str, str] | None = None) -> Any:
        return self.get(path, query).json()

    def get_text(self, path: str, query: Mapping[str, str] | None = None) -> str:
        return self.get(path, query).text()
