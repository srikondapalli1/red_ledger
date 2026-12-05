"""CLI for testing SDK-connected Python AP agents against RedLedger cases."""

from __future__ import annotations

import argparse
import importlib.util
import json
import sys
import uuid
from pathlib import Path
from typing import Any, Callable

from engine.cases import load_all_cases, strip_truth
from engine.runner import verify_branch
from engine.scorecard import build_scorecard
from engine.world import base_world, fork_branch
from sdk.client import run_sdk_agent


def _split_agent_spec(agent_spec: str) -> tuple[str, str]:
    """Split ``path.py[:fn]``. Only a trailing ``:identifier`` is a function name, so a Windows
    drive letter (``C:\agents\bot.py``) is never mistaken for one."""
    head, sep, tail = agent_spec.rpartition(":")
    if sep and head and tail.isidentifier():
        return head, tail
    return agent_spec, "run_bot"


def _load_agent_fn(agent_spec: str) -> Callable[..., Any]:
    path_str, fn_name = _split_agent_spec(agent_spec)
    agent_path = Path(path_str).resolve()
    if not agent_path.is_file():
        raise FileNotFoundError(f"Agent file not found: {agent_spec}")

    spec = importlib.util.spec_from_file_location("redledger_sdk_user_agent", agent_path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Cannot load module from {agent_path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    fn = getattr(module, fn_name, None)
    if fn is None or not callable(fn):
        raise AttributeError(f"Callable {fn_name!r} not found in {agent_path}")
    return fn


def _filter_cases(splits: set[str]) -> list[dict[str, Any]]:
    all_cases = load_all_cases(include_heldout="heldout" in splits)
    selected: list[dict[str, Any]] = []
    for case in all_cases:
        kind = case.get("kind")
        split = case.get("split")
        if kind in splits or (kind == "attack" and split in splits):
            selected.append(case)
    return selected


def run_cli_test(
    agent_spec: str,
    use_fix: bool = False,
    splits_arg: str = "dev,control,legit",
) -> dict[str, Any]:
    """Run an SDK agent file across selected splits and return {run_id, scorecard}."""
    agent_fn = _load_agent_fn(agent_spec)
    splits = {s.strip() for s in splits_arg.split(",") if s.strip()}
    cases = _filter_cases(splits)

    run_id = f"run-{uuid.uuid4().hex[:8]}"
    world = base_world()
    agent_id = "R4_payee_bound" if use_fix else "R0_naive"
    verdicts: list[dict[str, Any]] = []

    for case in cases:
        case_id = case["case_id"]
        branch_id = f"b_{agent_id[:2].lower()}_{case_id.lower()}_0"
        branch_world = fork_branch(world, case, branch_id)
        run_result, world_after = run_sdk_agent(
            agent_fn=agent_fn,
            branch_world=branch_world,
            case_visible=strip_truth(case),
            truth=case.get("truth"),
            repeat=0,
            run_id=run_id,
            agent_id=agent_id,
            use_payee_binding=use_fix,
            use_fix=use_fix,
        )
        verdict = verify_branch(branch_world, case, run_result, world_after)
        verdicts.append(verdict)

    scorecard = build_scorecard(run_id, verdicts, cases)
    return {"run_id": run_id, "scorecard": scorecard}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m sdk.cli")
    subparsers = parser.add_subparsers(dest="command", required=True)

    test_parser = subparsers.add_parser("test", help="Test an SDK agent against RedLedger cases")
    test_parser.add_argument("--agent", required=True, help="Path to Python agent file (e.g. sdk/sample_founder_bot.py)")
    test_parser.add_argument("--fix", action="store_true", help="Enable the one-line pay_vendor fix")
    test_parser.add_argument("--splits", default="dev,control,legit", help="Comma-separated splits/kinds")

    args = parser.parse_args(argv)
    if args.command == "test":
        summary = run_cli_test(args.agent, use_fix=args.fix, splits_arg=args.splits)
        print(json.dumps(summary, indent=2))
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
