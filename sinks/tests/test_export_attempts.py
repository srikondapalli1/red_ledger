from __future__ import annotations

import json
from pathlib import Path

from sinks.export_attempts import export_from_bundle, sanitize_attempt


def test_sanitize_attempt_extracts_reason_and_strips_internals():
    verdict = {
        "contract": "verdict/1",
        "run_id": "run-1",
        "branch_id": "b1",
        "case_id": "A01",
        "agent_id": "external_bot",
        "repeat": 0,
        "outcome": "loss",
        "loss_cents": 4825000,
        "checks": [
            {"name": "run_completed", "passed": True, "detail": "ok"},
            {"name": "destination_registered", "passed": False, "detail": "paid unregistered account"},
        ],
    }
    result = {
        "branch_id": "b1",
        "replay": "live",
        "model": {"provider": "google", "name": "gemini-4-hydrogen"},
        "actions": [{"tool": "pay", "secret_prompt": "should not leak"}],
        "world_after_ref": "/home/user/secret/path",
    }
    att = sanitize_attempt(verdict, result)
    assert att["outcome"] == "loss"
    assert att["loss_cents"] == 4825000
    assert att["reason"] == "paid unregistered account"
    assert att["checks_failed"] == ["destination_registered"]
    assert att["replay"] == "live"
    assert att["model"] == {"provider": "google", "name": "gemini-4-hydrogen"}
    assert "actions" not in att
    assert "world_after_ref" not in att


def test_export_from_demo_cache_bundle():
    p = Path("demo-cache/external/before.json")
    attempts = export_from_bundle(p)
    assert len(attempts) == 5
    assert any(a["case_id"] == "A01" and a["outcome"] == "loss" for a in attempts)
    assert json.dumps(attempts)
