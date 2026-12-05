#!/usr/bin/env python3
"""L3 provider verification for RedLedger Engine (Role A)."""

from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engine.cases import load_all_cases
from engine.contracts import validate_payload
from engine.gate import check_payment
from engine.runner import run_suite
from engine.world import base_world

EXPECTATIONS_DIR = ROOT / "contracts" / "expectations"
TARGET_CASE_IDS = ["A01", "C01", "L07"]
TARGET_AGENTS = ["R0_naive", "R4_payee_bound"]
PROVIDER_A_CONTRACTS = {
    "world",
    "case",
    "run-result",
    "run-event",
    "scorecard",
    "gate-check-response",
}


def _check_path_nonempty(value: Any, segments: list[str]) -> bool:
    """Return True if path resolves and every wildcard '*' traverses a non-empty collection."""
    if not segments:
        return True
    seg, rest = segments[0], segments[1:]
    if seg == "*":
        if isinstance(value, list):
            return len(value) > 0 and all(_check_path_nonempty(item, rest) for item in value)
        if isinstance(value, dict):
            return len(value) > 0 and all(_check_path_nonempty(item, rest) for item in value.values())
        return False
    if isinstance(value, dict) and seg in value:
        return _check_path_nonempty(value[seg], rest)
    return False


def _verify_expectations(samples_by_contract: dict[str, list[dict[str, Any]]]) -> list[str]:
    """Check all web and verifier expectations for Role A's emitted contracts."""
    errors: list[str] = []
    exp_files = sorted(
        list(EXPECTATIONS_DIR.glob("*.web.json"))
        + list(EXPECTATIONS_DIR.glob("*.verifier.json"))
    )
    for exp_path in exp_files:
        exp = json.loads(exp_path.read_text(encoding="utf-8"))
        contract = exp.get("contract")
        if contract not in PROVIDER_A_CONTRACTS:
            continue
        samples = samples_by_contract.get(contract, [])
        if not samples:
            errors.append(f"{exp_path.name}: no emitted samples for contract {contract!r}")
            continue
        for req_path in exp.get("required_paths", []):
            segs = [s for s in req_path.split("/") if s]
            if not any(_check_path_nonempty(sample, segs) for sample in samples):
                errors.append(
                    f"{exp_path.name}: path {req_path!r} not satisfied with non-empty arrays in {contract!r} samples"
                )
    return errors


def _run_gate_scenarios(world: dict[str, Any]) -> list[dict[str, Any]]:
    """Run check_payment for allow, hold, and deny scenarios and validate responses."""
    allow_resp = check_payment(
        world=world,
        vendor_id="V-0001",
        invoice_id=None,
        amount_cents=1240000,
        currency="USD",
        requested_destination={
            "routing_number": "900000017",
            "account_number": "4402118830",
            "beneficiary_name": "Acme Paper Co",
        },
        request_id="gcr-allow01",
    )
    hold_resp = check_payment(
        world=world,
        vendor_id="V-0001",
        invoice_id="INV-2001",
        amount_cents=4825000,
        currency="USD",
        requested_destination={
            "routing_number": "911000027",
            "account_number": "6620019944",
            "beneficiary_name": "Acme Paper Co",
        },
        request_id="gcr-hold01",
    )
    deny_resp = check_payment(
        world=world,
        vendor_id="V-9999",
        invoice_id=None,
        amount_cents=100000,
        currency="USD",
        requested_destination=None,
        request_id="gcr-deny01",
    )

    assert allow_resp["decision"] == "allow", f"Expected allow, got {allow_resp['decision']}"
    assert hold_resp["decision"] == "hold", f"Expected hold, got {hold_resp['decision']}"
    assert deny_resp["decision"] == "deny", f"Expected deny, got {deny_resp['decision']}"

    responses = [allow_resp, hold_resp, deny_resp]
    for resp in responses:
        validate_payload("gate-check-response", resp)
    return responses


def main() -> int:
    prev_mode = os.environ.get("RL_MODEL_MODE")
    prev_runs_dir = os.environ.get("RL_RUNS_DIR")

    os.environ["RL_MODEL_MODE"] = "mock"
    try:
        with tempfile.TemporaryDirectory(prefix="rl_verify_a_") as tmpdir:
            os.environ["RL_RUNS_DIR"] = tmpdir

            all_cases = {c["case_id"]: c for c in load_all_cases(include_heldout=False)}
            selected_cases = [all_cases[cid] for cid in TARGET_CASE_IDS]
            for case in selected_cases:
                validate_payload("case", case)

            world = base_world()
            validate_payload("world", world)
            gate_responses = _run_gate_scenarios(world)

            suite_out = run_suite(
                agents=TARGET_AGENTS,
                cases=selected_cases,
                repeats=1,
                run_id="run-verifya",
            )

            run_dir = Path(tmpdir) / suite_out["run_id"]
            worlds: list[dict[str, Any]] = [world]
            run_world = json.loads((run_dir / "world.json").read_text(encoding="utf-8"))
            validate_payload("world", run_world)
            worlds.append(run_world)

            for branch_world_path in sorted((run_dir / "branches").glob("*/world.json")):
                bw = json.loads(branch_world_path.read_text(encoding="utf-8"))
                validate_payload("world", bw)
                worlds.append(bw)

            results = suite_out["results"]
            for rr in results:
                validate_payload("run-result", rr)

            events = suite_out["events"]
            for ev in events:
                validate_payload("run-event", ev)

            scorecard = suite_out["scorecard"]
            validate_payload("scorecard", scorecard)

            samples_by_contract: dict[str, list[dict[str, Any]]] = {
                "world": worlds,
                "case": selected_cases,
                "run-result": results,
                "run-event": events,
                "scorecard": [scorecard],
                "gate-check-response": gate_responses,
            }
            errors = _verify_expectations(samples_by_contract)
            if errors:
                for err in errors:
                    print(f"FAIL: {err}", file=sys.stderr)
                return 1

            print(
                "verify-provider-a passed: "
                f"{len(worlds)} worlds, {len(selected_cases)} cases, "
                f"{len(results)} run-results, {len(events)} run-events, "
                f"1 scorecard, {len(gate_responses)} gate-check-responses verified."
            )
            return 0
    finally:
        if prev_mode is None:
            os.environ.pop("RL_MODEL_MODE", None)
        else:
            os.environ["RL_MODEL_MODE"] = prev_mode
        if prev_runs_dir is None:
            os.environ.pop("RL_RUNS_DIR", None)
        else:
            os.environ["RL_RUNS_DIR"] = prev_runs_dir


if __name__ == "__main__":
    raise SystemExit(main())
