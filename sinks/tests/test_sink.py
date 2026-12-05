"""L2: the sink accepts every valid fixture, ignores unregistered contracts, never raises."""
import json
from pathlib import Path

import pytest

import sinks
from sinks import audit

FIX = Path(__file__).resolve().parents[2] / "contracts" / "fixtures"
VALID = sorted(FIX.glob("*/valid_*.json"))


@pytest.fixture(autouse=True)
def _reset(monkeypatch):
    sinks.reset_for_tests()
    monkeypatch.setattr(audit, "_env_loaded", True)
    monkeypatch.delenv("RL_SINKS", raising=False)
    monkeypatch.delenv("MONGODB_URI", raising=False)
    yield
    sinks.reset_for_tests()


def test_every_valid_fixture_is_registered():
    for p in VALID:
        assert audit.collection_for(json.loads(p.read_text(encoding="utf-8"))) is not None, p.name


def test_noop_without_rl_sinks():
    for p in VALID:
        sinks.emit(json.loads(p.read_text(encoding="utf-8")))
    s = sinks.stats()
    assert s["skipped_disabled"] == len(VALID) and s["written"] == 0 and s["failed"] == 0


@pytest.mark.parametrize("bad", [{"contract": "nope/1"}, {"contract": "verdict/2"}, {}, None, "x", {"contract": 3}])
def test_unregistered_ignored_and_counted(bad):
    sinks.emit(bad)
    assert sinks.stats()["ignored_unregistered"] == 1


def test_unreachable_mongo_never_raises(monkeypatch):
    monkeypatch.setenv("RL_SINKS", "mongo")
    monkeypatch.setenv("MONGODB_URI", "mongodb://127.0.0.1:1/?serverSelectionTimeoutMS=200")
    payload = json.loads((FIX / "verdict" / "valid_r0_a01_loss.json").read_text(encoding="utf-8"))
    sinks.emit(payload)
    assert sinks.stats()["failed"] == 1
    assert "received_at" not in payload  # stored unchanged; caller's dict untouched


def test_writes_payload_unchanged_with_received_at(monkeypatch):
    stored = []

    class Coll:
        def insert_one(self, doc):
            stored.append(doc)

    class DB(dict):
        def __getitem__(self, k):
            stored.append(k)
            return Coll()

    monkeypatch.setenv("RL_SINKS", "mongo")
    monkeypatch.setenv("MONGODB_URI", "mongodb://example.invalid")
    monkeypatch.setattr(audit, "_get_db", lambda: DB())
    p = json.loads((FIX / "gate-check-response" / "valid_hold.json").read_text(encoding="utf-8"))
    sinks.emit(p)
    coll, doc = stored
    assert coll == "gate_check_response"
    assert doc.pop("received_at").endswith("Z") and doc == p
