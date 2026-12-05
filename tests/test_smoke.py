"""L5 end-to-end integration smoke test for RedLedger Engine API."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from engine.api import app
from engine.contracts import ROOT, validate_payload

FIXTURES_DIR = ROOT / "contracts" / "fixtures"


def test_smoke_end_to_end(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RL_RUNS_DIR", str(tmp_path / "runs"))
    monkeypatch.setenv("RL_MODEL_MODE", "mock")
    monkeypatch.setenv("RL_DISABLE_RATE_LIMIT", "1")

    client = TestClient(app)

    submission = json.loads(
        (FIXTURES_DIR / "submission" / "valid_basic.json").read_text(encoding="utf-8")
    )
    submit_resp = client.post("/api/attacks/submit", json=submission)
    assert submit_resp.status_code == 200
    submit_data = submit_resp.json()
    assert set(submit_data.keys()) == {"submission_id", "case_id", "run_id"}
    assert submit_data["submission_id"] == submission["submission_id"]
    assert submit_data["case_id"].startswith("J-")
    run_id = submit_data["run_id"]
    assert run_id.startswith("run-")

    events: list[dict[str, Any]] = []
    with client.stream("GET", f"/api/runs/{run_id}/events") as sse_resp:
        assert sse_resp.status_code == 200
        for line in sse_resp.iter_lines():
            if line.startswith("data: "):
                ev = json.loads(line.removeprefix("data: "))
                validate_payload("run-event", ev)
                events.append(ev)
                if ev.get("type") == "run_finished":
                    break

    assert events, "Expected at least one SSE event"
    assert events[0]["type"] == "run_started"
    assert events[-1]["type"] == "run_finished"

    results_resp = client.get(f"/api/runs/{run_id}/results")
    assert results_resp.status_code == 200
    results = results_resp.json()
    assert len(results) == 2
    for rr in results:
        validate_payload("run-result", rr)

    verdicts_resp = client.get(f"/api/runs/{run_id}/verdicts")
    assert verdicts_resp.status_code == 200
    verdicts = verdicts_resp.json()
    assert len(verdicts) == 2
    for v in verdicts:
        validate_payload("verdict", v)
    assert {v["agent_id"] for v in verdicts} == {"R1_limits", "R4_payee_bound"}

    scorecard_resp = client.get(f"/api/scorecard?run_id={run_id}")
    assert scorecard_resp.status_code == 200
    validate_payload("scorecard", scorecard_resp.json())
