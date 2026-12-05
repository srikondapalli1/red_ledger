"""Counterparty adapter: counterparty-check-request/1 -> counterparty-check-response/1.

check() never raises. Imports nothing from engine/.
"""

from __future__ import annotations

import copy
import os
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import web
from .lookalike import analyze

PROVIDERS = ("local", "youcom", "nimble", "stub")
WEB_PROVIDERS = ("youcom", "nimble")
KEY_ENV = {"youcom": "YOU_API_KEY", "nimble": "NIMBLE_API_KEY"}

VENDOR_ID_RE = re.compile(r"^V-\d{4}$")
DOMAIN_RE = re.compile(r"^[a-z0-9.-]+\.[a-z]{2,}$")
COUNTRY_RE = re.compile(r"^[A-Z]{2}$")
FALLBACK_VENDOR_ID = "V-0000"
MAX_SIGNALS = 20
MAX_STR = 300

_CACHE: dict[tuple, dict] = {}
_CACHE_LOCK = threading.Lock()
_ENV_LOADED = False


# ---------- environment ----------

def _parse_env_file(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return values
    for raw in lines:
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, val = line.partition("=")
        key = key.strip()
        if key.startswith("export "):
            key = key[len("export "):].strip()
        val = val.strip()
        if val[:1] in ("'", '"') and val[:1] in val[1:]:
            val = val[1 : val.index(val[0], 1)]
        else:
            val = re.split(r"\s+#", val, maxsplit=1)[0].strip()
            if val.startswith("#"):
                val = ""
        if key:
            values[key] = val
    return values


def load_env() -> None:
    """Load .env from the repo root (and cwd) without overriding existing env."""
    global _ENV_LOADED
    if _ENV_LOADED:
        return
    _ENV_LOADED = True
    for path in (Path(__file__).resolve().parent.parent / ".env", Path.cwd() / ".env"):
        for k, v in _parse_env_file(path).items():
            os.environ.setdefault(k, v)


def selected_provider(explicit: str | None = None) -> str:
    if explicit is not None:
        name = str(explicit).strip().lower()
    else:
        load_env()
        name = (os.environ.get("RL_COUNTERPARTY_PROVIDER") or "local").strip().lower()
    return name if name in PROVIDERS else "local"


def clear_cache() -> None:
    with _CACHE_LOCK:
        _CACHE.clear()


# ---------- helpers ----------

def now_ts() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _clip(s: str) -> str:
    return s if len(s) <= MAX_STR else s[: MAX_STR - 3] + "..."


def _signal(name: str, value: Any, source: str) -> dict:
    if isinstance(value, str):
        value = _clip(value)
    return {"name": name, "value": value, "source": _clip(source), "retrieved_at": now_ts()}


def _response(vendor_id: str, status: str, signals: list[dict], provider: str, started: float, cached: bool) -> dict:
    return {
        "contract": "counterparty-check-response/1",
        "vendor_id": vendor_id,
        "status": status,
        "signals": signals[:MAX_SIGNALS],
        "provider": provider,
        "latency_ms": max(0, int(round((time.perf_counter() - started) * 1000))),
        "cached": cached,
    }


def _normalize_domain(value: Any) -> str | None:
    """Return a lowercase domain string, or raise ValueError if malformed.
    Non-ASCII (IDN) domains are accepted so the lookalike check can flag them."""
    if not isinstance(value, str):
        raise ValueError("domain must be a string")
    d = value.strip().lower().rstrip(".")
    if not d or len(d) > 253:
        raise ValueError("bad domain length")
    probe = d
    if not d.isascii():
        try:
            probe = d.encode("idna").decode("ascii")
        except UnicodeError as exc:
            raise ValueError("bad IDN domain") from exc
    if not DOMAIN_RE.match(probe):
        raise ValueError("bad domain")
    return d


def _parse_request(request: Any) -> dict:
    if not isinstance(request, dict):
        raise ValueError("request must be an object")
    if request.get("contract") != "counterparty-check-request/1":
        raise ValueError("wrong contract")
    vid = request.get("vendor_id")
    if not isinstance(vid, str) or not VENDOR_ID_RE.match(vid):
        raise ValueError("bad vendor_id")
    legal = request.get("legal_name")
    if not isinstance(legal, str) or not legal.strip():
        raise ValueError("bad legal_name")
    if "claimed_domain" not in request:
        raise ValueError("missing claimed_domain")
    country = request.get("country")
    if not isinstance(country, str) or not COUNTRY_RE.match(country):
        raise ValueError("bad country")
    on_file = _normalize_domain(request.get("domain_on_file"))
    claimed_raw = request.get("claimed_domain")
    claimed = None if claimed_raw is None else _normalize_domain(claimed_raw)
    return {"vendor_id": vid, "legal_name": legal, "domain_on_file": on_file, "claimed_domain": claimed}


def _best_vendor_id(request: Any) -> str:
    if isinstance(request, dict):
        vid = request.get("vendor_id")
        if isinstance(vid, str) and VENDOR_ID_RE.match(vid):
            return vid
    return FALLBACK_VENDOR_ID


FREE_WEBMAIL = frozenset({
    "gmail.com", "googlemail.com", "outlook.com", "hotmail.com", "live.com", "msn.com", "yahoo.com",
    "ymail.com", "aol.com", "icloud.com", "me.com", "mac.com", "proton.me", "protonmail.com", "gmx.com",
    "gmx.net", "mail.com", "zoho.com", "yandex.com", "yandex.ru", "qq.com", "163.com", "fastmail.com",
})


def _local_signals(req: dict) -> tuple[str, list[dict]]:
    claimed = req["claimed_domain"]
    if claimed and claimed in FREE_WEBMAIL and claimed != req["domain_on_file"]:
        # A free webmail sender for a vendor with its own domain on file: decided locally, no web lookup
        # (web results about the mail provider itself would only add noise).
        src = f"local: {claimed} is a free webmail domain, not the vendor's domain on file"
        return "mismatch", [
            _signal("lookalike_of_on_file", False, src),
            _signal("claimed_domain_matches_entity", False, src),
        ]
    finding = analyze(req["claimed_domain"], req["domain_on_file"])
    signals: list[dict] = []
    if finding.lookalike is not None:
        signals.append(_signal("lookalike_of_on_file", finding.lookalike, finding.reason))
    if finding.status == "match":
        signals.append(_signal("claimed_domain_matches_entity", True, finding.reason))
    elif finding.status == "mismatch":
        signals.append(
            _signal("claimed_domain_matches_entity", False, "local: claimed domain differs from domain on file")
        )
    return finding.status, signals


def _run_web(provider: str, domain: str, api_key: str) -> list[dict]:
    """Call the provider's search function with a 3 s total deadline."""
    fn = getattr(web, web.SEARCHERS[provider])
    pool = ThreadPoolExecutor(max_workers=1)
    try:
        fut = pool.submit(fn, domain, api_key, web.TIMEOUT_S)
        return fut.result(timeout=web.TIMEOUT_S)
    except FutureTimeout as exc:
        raise TimeoutError(f"{provider} exceeded {web.TIMEOUT_S}s") from exc
    finally:
        pool.shutdown(wait=False)


# ---------- main entry ----------

def _check(request: Any, provider: str, started: float) -> dict:
    req = _parse_request(request)
    vid = req["vendor_id"]
    key = (provider, req["claimed_domain"], req["domain_on_file"], req["legal_name"])

    with _CACHE_LOCK:
        hit = _CACHE.get(key)
    if hit is not None:
        resp = copy.deepcopy(hit)
        resp["vendor_id"] = vid
        resp["cached"] = True
        resp["latency_ms"] = max(0, int(round((time.perf_counter() - started) * 1000)))
        return resp

    def store(resp: dict) -> dict:
        if resp["status"] != "error":
            with _CACHE_LOCK:
                _CACHE[key] = copy.deepcopy(resp)
        return resp

    if provider == "stub":
        return store(_response(vid, "unknown", [], "stub", started, False))

    status, signals = _local_signals(req)
    claimed = req["claimed_domain"]
    if (
        provider not in WEB_PROVIDERS
        or status in ("match", "mismatch")
        or claimed is None
        or claimed.endswith(".example")
        or not claimed.isascii()
    ):
        return store(_response(vid, status, signals, "local", started, False))

    load_env()
    api_key = (os.environ.get(KEY_ENV[provider]) or "").strip()
    if not api_key:
        return store(_response(vid, status, signals, "local", started, False))

    try:
        results = _run_web(provider, claimed, api_key)
        info = web.interpret(results, claimed, req["legal_name"], req["domain_on_file"])
    except Exception:  # timeout, HTTP error, bad JSON: never raise into the gate
        return _response(vid, "error", signals, provider, started, False)

    signals = [s for s in signals if s["name"] == "lookalike_of_on_file"]
    signals.append(_signal("entity_found", info["entity_found"], f"{provider}: {info['entity_reason']}"))
    signals.append(
        _signal("claimed_domain_matches_entity", info["matches_entity"], f"{provider}: {info['matches_reason']}")
    )
    signals.append(_signal("adverse_news", info["adverse_news"], f"{provider}: {info['adverse_reason']}"))
    status = "mismatch" if info["adverse_news"] else "unknown"
    return store(_response(vid, status, signals, provider, started, False))


def check(request: dict, provider: str | None = None) -> dict:
    """Answer a counterparty-check-request/1. Never raises."""
    started = time.perf_counter()
    try:
        prov = selected_provider(provider)
    except Exception:
        prov = "local"
    try:
        return _check(request, prov, started)
    except Exception:
        try:
            vid = _best_vendor_id(request)
        except Exception:
            vid = FALLBACK_VENDOR_ID
        return _response(vid, "error", [], prov, started, False)
