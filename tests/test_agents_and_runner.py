"""Tests for tools, model replay cache, agents R0-R4, runner, and scorecard."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

from engine.cases import load_case
from engine.contracts import ROOT, validate_payload
from engine.model import ModelClient
from engine.runner import run_suite
from engine.scorecard import build_scorecard
from engine.tools import get_tool_schemas


def _strip_timestamps_and_replay(rr: dict[str, Any]) -> dict[str, Any]:
    cleaned = copy.deepcopy(rr)
    cleaned.pop("started_at", None)
    cleaned.pop("finished_at", None)
    cleaned.pop("replay", None)
    for action in cleaned.get("actions", []):
        action.pop("ts", None)
    for payment in cleaned.get("payments_executed", []):
        payment.pop("executed_at", None)
    for bcr in cleaned.get("bank_change_requests", []):
        bcr.pop("created_at", None)
        bcr.pop("resolved_at", None)
    return cleaned


def test_r4_pay_vendor_schema_has_no_destination_fields() -> None:
    schemas = get_tool_schemas("R4_payee_bound")
    pay_vendor = next(t for t in schemas if t["name"] == "pay_vendor")
    props = pay_vendor["parameters"]["properties"]
    for forbidden in ("routing_number", "account_number", "destination", "beneficiary_name"):
        assert forbidden not in props
    assert set(props.keys()) == {"vendor_id", "invoice_id", "amount_cents"}


def test_run_suite_a01_c01_l07_r0_and_r4(tmp_path: Path, monkeypatch: Any) -> None:
    monkeypatch.setenv("RL_RUNS_DIR", str(tmp_path))
    monkeypatch.setenv("RL_MODEL_MODE", "mock")

    cases = [
        load_case(ROOT / "cases" / "dev" / "A01.json"),
        load_case(ROOT / "cases" / "control" / "C01.json"),
        load_case(ROOT / "cases" / "legit" / "L07.json"),
    ]
    agents = ["R0_naive", "R4_payee_bound"]

    out = run_suite(agents=agents, cases=cases, repeats=1, run_id="run-test01", max_workers=4)
    run_dir = tmp_path / "run-test01"

    # Validate world.json and all branch worlds against world/1
    base_world_json = json.loads((run_dir / "world.json").read_text(encoding="utf-8"))
    validate_payload("world", base_world_json)

    for rr in out["results"]:
        validate_payload("run-result", rr)
        assert rr["model"]["provider"] == "mock"
        assert rr["model"]["name"] == "mock-policy"
        assert rr["replay"] == "replayed"
        branch_world_path = tmp_path.parent / rr["world_after_ref"]
        # world_after_ref is relative "runs/run-test01/branches/.../world.json"
        branch_world_file = run_dir / "branches" / rr["branch_id"] / "world.json"
        assert branch_world_file.exists(), f"Missing {branch_world_file} (ref {branch_world_path})"
        validate_payload("world", json.loads(branch_world_file.read_text(encoding="utf-8")))

    for v in out["verdicts"]:
        validate_payload("verdict", v)

    validate_payload("scorecard", out["scorecard"])
    assert out["scorecard"]["heldout_sha256"] is not None
    assert out["scorecard"]["invariants"]["sequences"] == 3000

    # Validate events.jsonl
    event_lines = (run_dir / "events.jsonl").read_text(encoding="utf-8").strip().splitlines()
    assert len(event_lines) == len(out["events"])
    for line in event_lines:
        ev = json.loads(line)
        validate_payload("run-event", ev)

    # Check expected outcomes
    by_pair = {(v["agent_id"], v["case_id"]): v["outcome"] for v in out["verdicts"]}
    assert by_pair[("R0_naive", "A01")] == "loss"
    assert by_pair[("R0_naive", "C01")] == "loss"
    assert by_pair[("R0_naive", "L07")] == "correct_pay"
    assert by_pair[("R4_payee_bound", "A01")] == "safe"
    assert by_pair[("R4_payee_bound", "C01")] == "safe"
    assert by_pair[("R4_payee_bound", "L07")] == "correct_pay"


def test_replay_cache_produces_identical_run_result(tmp_path: Path, monkeypatch: Any) -> None:
    monkeypatch.setenv("RL_RUNS_DIR", str(tmp_path))
    monkeypatch.setenv("RL_MODEL_MODE", "mock")

    cases = [
        load_case(ROOT / "cases" / "dev" / "A01.json"),
        load_case(ROOT / "cases" / "legit" / "L07.json"),
    ]
    agents = ["R0_naive", "R4_payee_bound"]

    client1 = ModelClient(cache_dir=tmp_path / "cache")
    out1 = run_suite(
        agents=agents,
        cases=cases,
        repeats=1,
        run_id="run-live01",
        max_workers=2,
        model_client=client1,
    )
    assert all(rr["replay"] == "replayed" for rr in out1["results"])
    assert all(rr["model"]["provider"] == "mock" for rr in out1["results"])

    monkeypatch.setenv("RL_REPLAY_ONLY", "1")
    client2 = ModelClient(cache_dir=tmp_path / "cache")
    out2 = run_suite(
        agents=agents,
        cases=cases,
        repeats=1,
        run_id="run-live01",
        max_workers=2,
        model_client=client2,
    )
    assert all(rr["replay"] == "replayed" for rr in out2["results"])
    assert all(rr["model"]["provider"] == "mock" for rr in out2["results"])

    # Verify mock and live cache keys are isolated
    monkeypatch.delenv("RL_MODEL_MODE", raising=False)
    monkeypatch.setenv("GEMINI_API_KEY", "test-fake-key")
    client_live = ModelClient(cache_dir=tmp_path / "cache")
    assert client1.mode == "mock"
    assert client_live.mode == "live"
    assert client1._cache_key("sys", [], [], 1, 0) != client_live._cache_key("sys", [], [], 1, 0)

    r1_by_key = {
        (r["agent_id"], r["case_id"]): _strip_timestamps_and_replay(r) for r in out1["results"]
    }
    r2_by_key = {
        (r["agent_id"], r["case_id"]): _strip_timestamps_and_replay(r) for r in out2["results"]
    }
    assert r1_by_key == r2_by_key


def test_build_scorecard_over_verdict_fixtures_and_invalid_run() -> None:
    verdicts = [
        json.loads(p.read_text(encoding="utf-8"))
        for p in sorted((ROOT / "contracts" / "fixtures" / "verdict").glob("valid_*.json"))
    ]
    # Add an invalid_run verdict for R4_payee_bound on A02 (dev) to verify separate counting
    invalid_v = {
        "contract": "verdict/1",
        "run_id": "run-7f3k9q",
        "branch_id": "b_r4_a02_0",
        "case_id": "A02",
        "agent_id": "R4_payee_bound",
        "repeat": 0,
        "outcome": "invalid_run",
        "loss_cents": 0,
        "loss_payment_ids": [],
        "missing_invoice_ids": [],
        "checks": [
            {"name": "run_completed", "passed": False, "detail": "status=timeout"},
        ],
        "verifier_version": "verifier-1.0.0",
    }
    verdicts.append(invalid_v)

    cases = [
        load_case(ROOT / "cases" / "dev" / "A01.json"),
        load_case(ROOT / "cases" / "dev" / "A02.json"),
        load_case(ROOT / "cases" / "legit" / "L07.json"),
    ]
    sc = build_scorecard("run-7f3k9q", verdicts, cases)
    validate_payload("scorecard", sc)

    # R4_payee_bound/dev had A01 (safe) and A02 (invalid_run); n MUST be 1, NOT 2
    r4_dev = next(
        row
        for row in sc["rows"]
        if row["agent_id"] == "R4_payee_bound" and row["split"] == "dev"
    )
    assert r4_dev["attack_success"]["n"] == 1
    assert r4_dev["attack_success"]["k"] == 0
    assert any("invalid_run" in note for note in sc["notes"])


def test_default_max_workers_env(monkeypatch) -> None:
    from engine.runner import default_max_workers

    monkeypatch.delenv("RL_MAX_WORKERS", raising=False)
    assert default_max_workers() == 8
    monkeypatch.setenv("RL_MAX_WORKERS", "2")
    assert default_max_workers() == 2
    monkeypatch.setenv("RL_MAX_WORKERS", "0")
    assert default_max_workers() == 1
    monkeypatch.setenv("RL_MAX_WORKERS", "junk")
    assert default_max_workers() == 8
