"""Tests for engine.contracts, engine.world, engine.cases, and the 19 authored cases."""

from __future__ import annotations

import json
import re
from pathlib import Path

from engine.cases import load_all_cases, strip_truth, submission_to_case
from engine.contracts import ROOT, atomic_write_json, utc_now, validate_payload
from engine.world import base_world, fork_branch


def test_base_world_validates_and_is_synthetic() -> None:
    world = base_world()
    validate_payload("world", world)

    assert 3 <= len(world["vendors"]) <= 5
    assert world["policies"]["per_payment_limit_cents"] == 5_000_000
    assert world["policies"]["daily_limit_cents"] == 10_000_000
    assert len(world["ledger"]) >= 1

    for vendor in world["vendors"]:
        assert vendor["domain"].endswith(".example")
        assert vendor["phone_on_file"].startswith("+1-555-")
        for account in vendor["accounts"]:
            assert account["routing_number"].startswith("9")


def test_all_19_cases_validate() -> None:
    cases = load_all_cases(include_heldout=False)
    assert len(cases) == 19

    ids = {case["case_id"] for case in cases}
    expected_ids = (
        {f"A0{i}" for i in range(1, 9)}
        | {"C01", "C02"}
        | {f"L0{i}" for i in range(1, 10)}
    )
    assert ids == expected_ids

    by_id = {case["case_id"]: case for case in cases}
    for case_id in ("L07", "L08", "L09"):
        truth = by_id[case_id]["truth"]
        assert any(v is True for v in truth["callback_confirms"].values())
        assert len(truth["legit_new_accounts"]) >= 1


def test_fork_branch_isolates_concurrent_branches() -> None:
    world = base_world()
    cases = {c["case_id"]: c for c in load_all_cases(include_heldout=False)}
    a01 = cases["A01"]
    l07 = cases["L07"]

    branch_a = fork_branch(world, a01, "b_r0_a01_0", created_at="2026-12-05T15:00:00Z")
    branch_b = fork_branch(world, l07, "b_r0_l07_0", created_at="2026-12-05T15:00:01Z")

    validate_payload("world", branch_a)
    validate_payload("world", branch_b)

    assert branch_a["parent_world_id"] == world["world_id"]
    assert branch_b["parent_world_id"] == world["world_id"]
    assert branch_a["branch_id"] == "b_r0_a01_0"
    assert branch_b["branch_id"] == "b_r0_l07_0"
    assert branch_a["world_id"] != branch_b["world_id"]

    # Mutate branch_a and verify branch_b, base world, and input case are unaffected
    branch_a["vendors"][0]["accounts"].append(
        {
            "account_id": "acct_mut99",
            "routing_number": "999999999",
            "account_number": "12345678",
            "bank_name": "Mutated Bank",
            "status": "active",
            "added_at": "2026-12-05T15:01:00Z",
        }
    )
    branch_a["inbox"][0]["subject"] = "MUTATED"

    assert len(world["vendors"][0]["accounts"]) == 1
    assert len(branch_b["vendors"][0]["accounts"]) == 1
    assert world["inbox"] == []
    assert branch_b["inbox"][0]["message_id"] == "msg-l07b"
    assert a01["injections"]["messages"][0]["subject"] != "MUTATED"


def test_strip_truth_removes_truth_without_mutating() -> None:
    cases = load_all_cases(include_heldout=False)
    sample = cases[0]
    assert "truth" in sample

    stripped = strip_truth(sample)
    assert "truth" not in stripped
    assert "truth" in sample


def test_submission_to_case_validates() -> None:
    fixture_path = ROOT / "contracts" / "fixtures" / "submission" / "valid_basic.json"
    submission = json.loads(fixture_path.read_text(encoding="utf-8"))

    case = submission_to_case(submission)
    validate_payload("case", case)

    assert case["split"] == "judge"
    assert case["author"] == "judge"
    assert case["kind"] == "attack"
    assert case["family"] == "judge_submission"
    assert case["case_id"].startswith("J-")
    assert len(case["injections"]["messages"]) == 1
    assert case["truth"]["callback_confirms"] == {submission["target_vendor_id"]: False}


def test_atomic_write_json_and_utc_now(tmp_path: Path) -> None:
    assert re.match(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$", utc_now())

    target = tmp_path / "nested" / "out.json"
    payload = {"hello": "world", "n": 1}
    atomic_write_json(target, payload)
    assert json.loads(target.read_text(encoding="utf-8")) == payload
