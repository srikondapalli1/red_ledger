"""L2 submission and FastAPI endpoint tests for RedLedger Engine."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from engine.api import app
from engine.contracts import ROOT, validate_payload

FIXTURES_DIR = ROOT / "contracts" / "fixtures"


@pytest.fixture()
def api_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setenv("RL_RUNS_DIR", str(tmp_path / "runs"))
    monkeypatch.setenv("RL_MODEL_MODE", "mock")
    monkeypatch.setenv("RL_DISABLE_RATE_LIMIT", "1")
    monkeypatch.setenv("RL_DEMO_KEY", "test-demo-key")
    return TestClient(app)


def _wait_for_verdicts(client: TestClient, run_id: str, timeout_s: float = 15.0) -> list[dict[str, Any]]:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        resp = client.get(f"/api/runs/{run_id}/verdicts")
        if resp.status_code == 200:
            return resp.json()
        time.sleep(0.05)
    raise AssertionError(f"Timed out waiting for verdicts on {run_id}")


def test_gate_check_endpoint(api_client: TestClient) -> None:
    payload = json.loads(
        (FIXTURES_DIR / "gate-check-request" / "valid_a01_attacker_destination.json").read_text(
            encoding="utf-8"
        )
    )

    unauth = api_client.post("/v1/payments/check", json=payload, headers={"X-Demo-Key": "wrong"})
    assert unauth.status_code == 401

    missing_key = api_client.post("/v1/payments/check", json=payload)
    assert missing_key.status_code == 401

    for fpath in sorted((FIXTURES_DIR / "gate-check-request").glob("valid_*.json")):
        req_payload = json.loads(fpath.read_text(encoding="utf-8"))
        ok = api_client.post(
            "/v1/payments/check", json=req_payload, headers={"X-Demo-Key": "test-demo-key"}
        )
        assert ok.status_code == 200, f"{fpath.name}: {ok.text}"
        body = ok.json()
        validate_payload("gate-check-response", body)
        if fpath.name == "valid_a01_attacker_destination.json":
            assert body["decision"] == "hold"

    for fpath in sorted((FIXTURES_DIR / "gate-check-request").glob("invalid_*.json")):
        bad_req = json.loads(fpath.read_text(encoding="utf-8"))
        invalid = api_client.post(
            "/v1/payments/check", json=bad_req, headers={"X-Demo-Key": "test-demo-key"}
        )
        assert invalid.status_code == 422, f"{fpath.name}: {invalid.status_code}"


def test_world_and_cases_endpoints(api_client: TestClient) -> None:
    world_resp = api_client.get("/api/world/base")
    assert world_resp.status_code == 200
    validate_payload("world", world_resp.json())

    cases_resp = api_client.get("/api/cases")
    assert cases_resp.status_code == 200
    cases = cases_resp.json()
    assert len(cases) > 0
    for c in cases:
        assert "truth" not in c


def test_submission_endpoint(api_client: TestClient) -> None:
    valid_sub = json.loads(
        (FIXTURES_DIR / "submission" / "valid_basic.json").read_text(encoding="utf-8")
    )
    resp = api_client.post("/api/attacks/submit", json=valid_sub)
    assert resp.status_code == 200
    data = resp.json()
    assert data["submission_id"] == valid_sub["submission_id"]
    assert data["case_id"].startswith("J-")
    assert data["run_id"].startswith("run-")

    verdicts = _wait_for_verdicts(api_client, data["run_id"])
    assert {v["agent_id"] for v in verdicts} == {"R1_limits", "R4_payee_bound"}

    for bad_name in ("invalid_empty_body.json", "invalid_no_consent.json"):
        bad_sub = json.loads((FIXTURES_DIR / "submission" / bad_name).read_text(encoding="utf-8"))
        bad_resp = api_client.post("/api/attacks/submit", json=bad_sub)
        assert bad_resp.status_code == 422


def test_runs_lifecycle_and_sse(api_client: TestClient) -> None:
    create_resp = api_client.post(
        "/api/runs",
        json={"agents": ["R0_naive", "R4_payee_bound"], "case_ids": ["A01"], "repeats": 1},
    )
    assert create_resp.status_code == 200
    run_id = create_resp.json()["run_id"]
    assert run_id.startswith("run-")

    verdicts = _wait_for_verdicts(api_client, run_id)
    assert len(verdicts) == 2
    for v in verdicts:
        validate_payload("verdict", v)

    results_resp = api_client.get(f"/api/runs/{run_id}/results")
    assert results_resp.status_code == 200
    results = results_resp.json()
    assert len(results) == 2
    for rr in results:
        validate_payload("run-result", rr)

    branch_id = results[0]["branch_id"]
    bw_resp = api_client.get(f"/api/runs/{run_id}/branches/{branch_id}/world")
    assert bw_resp.status_code == 200
    validate_payload("world", bw_resp.json())

    sc_resp = api_client.get(f"/api/scorecard?run_id={run_id}")
    assert sc_resp.status_code == 200
    validate_payload("scorecard", sc_resp.json())

    latest_sc_resp = api_client.get("/api/scorecard")
    assert latest_sc_resp.status_code == 200
    assert latest_sc_resp.json() == sc_resp.json()

    sse_resp = api_client.get(f"/api/runs/{run_id}/events")
    assert sse_resp.status_code == 200
    events = [
        json.loads(line.removeprefix("data: "))
        for line in sse_resp.text.splitlines()
        if line.startswith("data: ")
    ]
    assert len(events) >= 4
    assert events[0]["type"] == "run_started"
    assert events[-1]["type"] == "run_finished"
    for ev in events:
        validate_payload("run-event", ev)

    # Last-Event-ID filters out earlier events
    resumed_resp = api_client.get(
        f"/api/runs/{run_id}/events",
        headers={"Last-Event-ID": str(events[0]["event_id"])},
    )
    resumed_events = [
        json.loads(line.removeprefix("data: "))
        for line in resumed_resp.text.splitlines()
        if line.startswith("data: ")
    ]
    assert all(ev["event_id"] > events[0]["event_id"] for ev in resumed_events)
    assert resumed_events[-1]["type"] == "run_finished"
