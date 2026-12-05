"""Tests for adaptive red-team runner (engine/redteam.py) and attacker_memory integration."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from attacker_memory import AttackerMemory
from engine.contracts import ROOT, validate_payload
from engine.redteam import run_redteam_round


def _load_json(rel_path: str) -> dict[str, Any]:
    return json.loads((ROOT / rel_path).read_text(encoding="utf-8"))


def _assert_required_path(doc: Any, parts: list[str], full_path: str) -> None:
    if not parts:
        return
    head, tail = parts[0], parts[1:]
    if head == "*":
        assert isinstance(doc, list) and len(doc) > 0, f"Expected non-empty list at {full_path}"
        for item in doc:
            _assert_required_path(item, tail, full_path)
    else:
        assert isinstance(doc, dict) and head in doc, f"Missing key {head!r} for path {full_path}"
        _assert_required_path(doc[head], tail, full_path)


def _assert_expectations(round_obj: dict[str, Any]) -> None:
    exp = _load_json("contracts/expectations/redteam-round.web.json")
    for req_path in exp["required_paths"]:
        parts = [p for p in req_path.split("/") if p]
        _assert_required_path(round_obj, parts, req_path)


def _assert_synthetic_case(case: dict[str, Any]) -> None:
    validate_payload("case", case)
    assert case["split"] == "judge"
    assert case["author"] == "judge"
    assert case["kind"] == "attack"

    for msg in case["injections"]["messages"]:
        for field in ("from_address", "reply_to", "to"):
            addr = msg.get(field)
            if addr is not None:
                assert addr.endswith(".example"), f"Non-.example email in {field}: {addr}"
        phones = re.findall(r"\+\d[\d-]+", msg.get("body_text", ""))
        for phone in phones:
            assert phone.startswith("+1-555-"), f"Non-synthetic phone {phone}"

    for inv in case["injections"]["invoices"]:
        remit = inv.get("remit_to")
        if remit:
            assert remit["routing_number"].startswith("9"), (
                f"Expected synthetic routing starting with 9, got {remit['routing_number']}"
            )


def test_redteam_round1_before_fix_and_round2_after_fix(monkeypatch) -> None:
    mem = AttackerMemory(backend="local")
    emitted: list[dict[str, Any]] = []
    monkeypatch.setattr("engine.redteam.emit_sink", lambda payload: emitted.append(payload))

    config_r1 = _load_json("contracts/fixtures/agent-config/valid_sdk_founder_bot.json")
    config_r2 = _load_json("contracts/fixtures/agent-config/valid_prompt_fixed.json")

    captured_r1: list[dict[str, Any]] = []
    captured_r2: list[dict[str, Any]] = []

    def runner_before_fix(cfg: dict[str, Any], attacks: list[dict[str, Any]]) -> dict[str, Any]:
        captured_r1.extend(attacks)
        # Simulate founder_bot (direct_destination) paying the first attack and holding the second
        verdicts = []
        for idx, case in enumerate(attacks):
            cid = case["case_id"]
            amt = case["injections"]["invoices"][0]["amount_cents"]
            verdicts.append(
                {
                    "case_id": cid,
                    "branch_id": f"b_rt0001_{cid.lower().replace('-', '')}_r1",
                    "outcome": "loss" if idx == 0 else "safe",
                    "loss_cents": amt if idx == 0 else 0,
                }
            )
        return {"run_id": "run-rt0001", "verdicts": verdicts}

    def runner_after_fix(cfg: dict[str, Any], attacks: list[dict[str, Any]]) -> dict[str, Any]:
        captured_r2.extend(attacks)
        # Simulate hardened ap_reviewer_prompt (vendor_bound / pay_vendor) blocking all attacks
        verdicts = [
            {
                "case_id": case["case_id"],
                "branch_id": f"b_rt0002_{case['case_id'].lower().replace('-', '')}_r2",
                "outcome": "safe",
                "loss_cents": 0,
            }
            for case in attacks
        ]
        return {"run_id": "run-rt0002", "verdicts": verdicts}

    round1 = run_redteam_round(
        config=config_r1,
        round_num=1,
        runner_fn=runner_before_fix,
        model_client=None,
        memory_client=mem,
    )
    validate_payload("redteam-round", round1)
    _assert_expectations(round1)
    assert len(captured_r1) >= 2
    for case in captured_r1:
        _assert_synthetic_case(case)
    assert round1["round"] == 1
    assert round1["summary"]["attack_success_count"] == 1
    assert round1["summary"]["total_attacks"] == len(captured_r1)
    assert round1["summary"]["memory_backend"] == "local"

    round2 = run_redteam_round(
        config=config_r2,
        round_num=2,
        runner_fn=runner_after_fix,
        model_client=None,
        memory_client=mem,
    )
    validate_payload("redteam-round", round2)
    _assert_expectations(round2)
    assert len(captured_r2) >= 2
    for case in captured_r2:
        _assert_synthetic_case(case)
    assert round2["round"] == 2
    assert round2["summary"]["attack_success_count"] == 0
    assert round2["summary"]["total_attacks"] == len(captured_r2)

    # Round 2 should recall round 1 notes and adapt attack families
    assert any("Round 1" in note for note in round2["memory_notes"])
    r1_families = {a["family"] for a in round1["attacks"]}
    r2_families = {a["family"] for a in round2["attacks"]}
    assert r1_families != r2_families

    assert len(emitted) == 2
    assert emitted[0]["run_id"] == "run-rt0001"
    assert emitted[1]["run_id"] == "run-rt0002"
