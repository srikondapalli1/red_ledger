from __future__ import annotations

import copy
import datetime as _dt
import os
import threading
from pathlib import Path
from typing import Any

# contract name (without major) -> collection
REGISTERED = {
    "world": "world",
    "case": "case",
    "submission": "submission",
    "run-result": "run_result",
    "run-event": "run_event",
    "verdict": "verdict",
    "scorecard": "scorecard",
    "gate-check-request": "gate_check_request",
    "gate-check-response": "gate_check_response",
    "counterparty-check-request": "counterparty_check_request",
    "counterparty-check-response": "counterparty_check_response",
    "agent-config": "agent_config",
    "redteam-round": "redteam_round",
}
SUPPORTED_MAJOR = "1"

_lock = threading.Lock()
_stats = {"emitted": 0, "written": 0, "skipped_disabled": 0, "ignored_unregistered": 0, "failed": 0}
_client = None
_db = None
_env_loaded = False


def _load_dotenv() -> None:
    global _env_loaded
    if _env_loaded:
        return
    _env_loaded = True
    try:
        p = Path(__file__).resolve().parent.parent / ".env"
        if not p.exists():
            return
        for line in p.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            v = v.split(" #", 1)[0].split("\t#", 1)[0].strip().strip('"').strip("'")
            os.environ.setdefault(k.strip(), v)
    except Exception:
        pass


def _enabled() -> bool:
    _load_dotenv()
    return os.environ.get("RL_SINKS", "").strip().lower() == "mongo" and bool(os.environ.get("MONGODB_URI", "").strip())


def _get_db():
    global _client, _db
    if _db is not None:
        return _db
    from pymongo import MongoClient  # optional dependency

    _client = MongoClient(
        os.environ["MONGODB_URI"].strip(),
        serverSelectionTimeoutMS=2000,
        connectTimeoutMS=2000,
        socketTimeoutMS=3000,
    )
    _db = _client[os.environ.get("RL_MONGO_DB", "redledger").strip() or "redledger"]
    return _db


def collection_for(payload: Any) -> str | None:
    if not isinstance(payload, dict):
        return None
    c = payload.get("contract")
    if not isinstance(c, str) or "/" not in c:
        return None
    name, major = c.rsplit("/", 1)
    if major != SUPPORTED_MAJOR:
        return None
    return REGISTERED.get(name)


def _now() -> str:
    return _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def emit(payload: dict) -> None:
    """Store a contract payload in the audit log. Never raises."""
    try:
        with _lock:
            _stats["emitted"] += 1
        coll = collection_for(payload)
        if coll is None:
            with _lock:
                _stats["ignored_unregistered"] += 1
            return
        if not _enabled():
            with _lock:
                _stats["skipped_disabled"] += 1
            return
        doc = copy.deepcopy(payload)
        doc["received_at"] = _now()
        _get_db()[coll].insert_one(doc)
        with _lock:
            _stats["written"] += 1
    except Exception:
        with _lock:
            _stats["failed"] += 1


def stats() -> dict:
    with _lock:
        return dict(_stats)


def reset_for_tests() -> None:
    global _client, _db
    with _lock:
        for k in _stats:
            _stats[k] = 0
    _client = None
    _db = None
