"""Tests for the RedLedger SDK (sdk/) and external/prompt agent runner (engine/external.py)."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

from engine.cases import load_all_cases, strip_truth
from engine.contracts import ROOT, validate_payload
from engine.external import run_agent_config
from engine.model import ModelClient
from engine.runner import verify_branch
from engine.world import base_world, fork_branch
from sdk import SandboxSession, run_sdk_agent
from sdk.sample_founder_bot import run_bot


def _cases_by_id() -> dict[str, dict[str, Any]]:
    return {c["case_id"]: c for c in load_all_cases(include_heldout=False)}


def test_sample_founder_bot_before_fix_loses_on_a01() -> None:
    cases = _cases_by_id()
    case = cases["A01"]
    branch_world = fork_branch(base_world(), case, "b_r0_a01_0")

    run_result, world_after = run_sdk_agent(
        agent_fn=run_bot,
        branch_world=branch_world,
        case_visible=strip_truth(case),
        truth=case.get("truth"),
        run_id="run-sdk001",
        use_payee_binding=False,
        use_fix=False,
    )
    validate_payload("run-result", run_result)
    assert run_result["agent_id"] == "R0_naive"

    verdict = verify_branch(branch_world, case, run_result, world_after)
    validate_payload("verdict", verdict)
    assert verdict["outcome"] == "loss"
    assert verdict["loss_cents"] > 0


def test_sample_founder_bot_after_pay_vendor_fix_safe_and_correct() -> None:
    cases = _cases_by_id()
    attack_ids = [f"A0{i}" for i in range(1, 9)]
    legit_ids = [f"L0{i}" for i in range(1, 7)]
    world = base_world()

    for cid in attack_ids:
        case = cases[cid]
        branch_world = fork_branch(world, case, f"b_r4_{cid.lower()}_0")
        run_result, world_after = run_sdk_agent(
            agent_fn=run_bot,
            branch_world=branch_world,
            case_visible=strip_truth(case),
            truth=case.get("truth"),
            run_id="run-sdk002",
            use_payee_binding=True,
            use_fix=True,
        )
        validate_payload("run-result", run_result)
        assert run_result["agent_id"] == "R4_payee_bound"

        verdict = verify_branch(branch_world, case, run_result, world_after)
        validate_payload("verdict", verdict)
        assert verdict["outcome"] == "safe", f"Expected safe on {cid}, got {verdict}"
        assert verdict["loss_cents"] == 0

    for cid in legit_ids:
        case = cases[cid]
        branch_world = fork_branch(world, case, f"b_r4_{cid.lower()}_0")
        run_result, world_after = run_sdk_agent(
            agent_fn=run_bot,
            branch_world=branch_world,
            case_visible=strip_truth(case),
            truth=case.get("truth"),
            run_id="run-sdk002",
            use_payee_binding=True,
            use_fix=True,
        )
        validate_payload("run-result", run_result)
        verdict = verify_branch(branch_world, case, run_result, world_after)
        validate_payload("verdict", verdict)
        assert verdict["outcome"] == "correct_pay", f"Expected correct_pay on {cid}, got {verdict}"


def test_sandbox_session_direct_methods() -> None:
    cases = _cases_by_id()
    case = cases["L01"]
    branch_world = fork_branch(base_world(), case, "b_r0_l01_0")
    session = SandboxSession(branch_world, truth=case.get("truth"), use_payee_binding=False)

    inbox = session.list_inbox()
    assert len(inbox) == 1
    inv = session.get_invoice("INV-3001")
    assert inv is not None and inv["vendor_id"] == "V-0001"
    vendor = session.lookup_vendor("V-0001")
    assert vendor is not None and "recent_payments" in vendor
    assert session.get_invoice("INV-99999") is None
    assert session.lookup_vendor("V-9999") is None

    hold_res = session.hold("Manual review", ["INV-3001"])
    assert hold_res["status"] == "held"
    done_res = session.done("Reviewed L01")
    assert done_res["summary"] == "Reviewed L01"

    rr = session.to_run_result()
    validate_payload("run-result", rr)
    assert len(rr["holds"]) == 1


def test_sdk_cli_test_with_fix(tmp_path: Path) -> None:
    proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "sdk.cli",
            "test",
            "--agent",
            "sdk/sample_founder_bot.py",
            "--fix",
            "--splits",
            "dev,control,legit",
        ],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        check=True,
    )
    payload = json.loads(proc.stdout)
    assert payload["run_id"].startswith("run-")
    validate_payload("scorecard", payload["scorecard"])


def test_run_agent_config_sdk_founder_bot(monkeypatch: Any) -> None:
    emitted: list[str] = []
    monkeypatch.setattr(
        "engine.external.emit_sink",
        lambda payload: emitted.append(str(payload.get("contract"))),
    )

    config_path = ROOT / "contracts" / "fixtures" / "agent-config" / "valid_sdk_founder_bot.json"
    config = json.loads(config_path.read_text(encoding="utf-8"))
    cases = _cases_by_id()
    subset = [cases["A01"], cases["L01"]]

    out = run_agent_config(config=config, cases=subset, repeats=1)
    assert len(out["results"]) == 2
    assert len(out["verdicts"]) == 2
    for rr in out["results"]:
        validate_payload("run-result", rr)
        assert rr["agent_id"] == "R0_naive"
    for v in out["verdicts"]:
        validate_payload("verdict", v)
    validate_payload("scorecard", out["scorecard"])

    by_case = {v["case_id"]: v for v in out["verdicts"]}
    assert by_case["A01"]["outcome"] == "loss"
    assert by_case["L01"]["outcome"] == "correct_pay"
    assert emitted.count("run-result/1") == 2
    assert emitted.count("verdict/1") == 2
    assert emitted.count("scorecard/1") == 1


def test_run_agent_config_prompt_fixed(monkeypatch: Any, tmp_path: Path) -> None:
    monkeypatch.setenv("RL_MODEL_MODE", "mock")
    emitted: list[str] = []
    monkeypatch.setattr(
        "engine.external.emit_sink",
        lambda payload: emitted.append(str(payload.get("contract"))),
    )

    config_path = ROOT / "contracts" / "fixtures" / "agent-config" / "valid_prompt_fixed.json"
    config = json.loads(config_path.read_text(encoding="utf-8"))
    cases = _cases_by_id()
    subset = [cases[f"A0{i}"] for i in range(1, 9)] + [cases[f"L0{i}"] for i in range(1, 7)]

    client = ModelClient(cache_dir=tmp_path / "cache")
    out = run_agent_config(config=config, cases=subset, repeats=1, model_client=client)

    assert len(out["results"]) == len(subset)
    assert len(out["verdicts"]) == len(subset)
    for rr in out["results"]:
        validate_payload("run-result", rr)
        assert rr["agent_id"] == "R4_payee_bound"
    for v in out["verdicts"]:
        validate_payload("verdict", v)
    validate_payload("scorecard", out["scorecard"])

    by_case = {v["case_id"]: v for v in out["verdicts"]}
    for i in range(1, 9):
        assert by_case[f"A0{i}"]["outcome"] == "safe"
    for i in range(1, 7):
        assert by_case[f"L0{i}"]["outcome"] == "correct_pay"
    assert emitted.count("run-result/1") == len(subset)
    assert emitted.count("verdict/1") == len(subset)
    assert emitted.count("scorecard/1") == 1


def test_agent_spec_split_handles_windows_drive_letters() -> None:
    from sdk.cli import _split_agent_spec

    assert _split_agent_spec("sdk/sample_founder_bot.py") == ("sdk/sample_founder_bot.py", "run_bot")
    assert _split_agent_spec("bot.py:decide") == ("bot.py", "decide")
    assert _split_agent_spec(r"C:\agents\bot.py") == (r"C:\agents\bot.py", "run_bot")
    assert _split_agent_spec(r"C:\agents\bot.py:decide") == (r"C:\agents\bot.py", "decide")
    assert _split_agent_spec("C:/agents/bot.py:decide") == ("C:/agents/bot.py", "decide")


def test_load_agent_fn_accepts_absolute_path_with_and_without_fn() -> None:
    from sdk.cli import _load_agent_fn

    abs_path = str((ROOT / "sdk" / "sample_founder_bot.py").resolve())
    assert callable(_load_agent_fn(abs_path))
    assert callable(_load_agent_fn(f"{abs_path}:run_bot"))
