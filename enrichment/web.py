"""Web provider calls (You.com, Nimble). Each HTTP call is isolated in one
function so tests can mock it. Only the domain string is ever sent."""

from __future__ import annotations

import os
from typing import Any

import httpx

TIMEOUT_S = 3.0

# Endpoints are best effort and overridable without a code change.
YOUCOM_URL_DEFAULT = "https://ydc-index.io/v1/search"  # You.com Web Search API (POST, JSON body)
NIMBLE_URL_DEFAULT = "https://api.webit.live/api/v1/realtime/serp"

ADVERSE_KEYWORDS = (
    "scam",
    "fraud",
    "phishing",
    "phish",
    "impersonat",
    "malware",
    "spoof",
    "blacklist",
    "blocklist",
)


def youcom_search(domain: str, api_key: str, timeout: float = TIMEOUT_S) -> list[dict]:
    """POST You.com /v1/search with the domain string as the only query text."""
    url = os.environ.get("RL_YOUCOM_URL") or YOUCOM_URL_DEFAULT
    with httpx.Client(timeout=httpx.Timeout(timeout)) as client:
        resp = client.post(url, json={"query": domain, "count": 10}, headers={"X-API-Key": api_key})
        resp.raise_for_status()
        return extract_results(resp.json())


def _nimble_auth_header(api_key: str) -> str:
    """Return the Authorization header for Nimble (supports Basic user:pass b64 or Bearer token)."""
    if api_key.startswith(("Basic ", "Bearer ")):
        return api_key
    try:
        import base64

        decoded = base64.b64decode(api_key, validate=True).decode("utf-8")
        if ":" in decoded:
            return f"Basic {api_key}"
    except Exception:
        pass
    return f"Bearer {api_key}"


def nimble_search(domain: str, api_key: str, timeout: float = TIMEOUT_S) -> list[dict]:
    """POST Nimble web search with the domain string as the only query."""
    url = os.environ.get("RL_NIMBLE_URL") or NIMBLE_URL_DEFAULT
    with httpx.Client(timeout=httpx.Timeout(timeout)) as client:
        resp = client.post(
            url,
            json={"query": domain, "search_engine": "google_search", "parse": True},
            headers={"Authorization": _nimble_auth_header(api_key)},
        )
        resp.raise_for_status()
        return extract_results(resp.json())


SEARCHERS = {"youcom": "youcom_search", "nimble": "nimble_search"}


def extract_results(payload: Any, limit: int = 50) -> list[dict]:
    """Walk any JSON shape and collect dicts that look like search hits
    (have a url/link and some text). Tolerant of provider format changes."""
    out: list[dict] = []

    def text_of(d: dict) -> str:
        parts: list[str] = []
        for key in ("title", "description", "snippet", "snippets", "content", "text"):
            v = d.get(key)
            if isinstance(v, str):
                parts.append(v)
            elif isinstance(v, list):
                parts.extend(x for x in v if isinstance(x, str))
        return " ".join(parts)

    def walk(node: Any) -> None:
        if len(out) >= limit:
            return
        if isinstance(node, dict):
            url = node.get("url") or node.get("link")
            if isinstance(url, str):
                out.append({"url": url, "text": text_of(node)})
            for v in node.values():
                if isinstance(v, (dict, list)):
                    walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)

    walk(payload)
    return out


def interpret(results: list[dict], claimed_domain: str, legal_name: str, domain_on_file: str) -> dict:
    """Derive web signals from search hits. Returns plain values plus reasons."""
    dom = claimed_domain.lower()
    mentions = [r for r in results if dom in (r.get("url", "") + " " + r.get("text", "")).lower()]
    entity_found = bool(mentions)

    matches_entity = False
    if not domain_on_file.lower().endswith(".example") and legal_name:
        name = legal_name.lower()
        matches_entity = any(name in r.get("text", "").lower() for r in mentions)

    adverse_hits = [
        r for r in mentions if any(k in r.get("text", "").lower() for k in ADVERSE_KEYWORDS)
    ]
    return {
        "entity_found": entity_found,
        "entity_reason": f"web search for domain string only ({len(mentions)} results mention it)",
        "matches_entity": matches_entity,
        "matches_reason": (
            "a result links the claimed domain to the vendor's legal name"
            if matches_entity
            else "no result links the claimed domain to the vendor on file"
        ),
        "adverse_news": bool(adverse_hits),
        "adverse_reason": (
            f"{len(adverse_hits)} results mention the domain with fraud/scam/phishing terms"
            if adverse_hits
            else "no fraud or scam reports found for the domain"
        ),
    }
