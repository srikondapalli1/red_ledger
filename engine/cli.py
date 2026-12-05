"""CLI entrypoint for running RedLedger evaluation suites."""

from __future__ import annotations

import argparse
import json
import os
from typing import Sequence

from engine.cases import load_all_cases
from engine.runner import run_suite


def _parse_csv(value: str) -> list[str]:
    return [item.strip() for item in value.split(",") if item.strip()]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="engine.cli", description="RedLedger Engine CLI")
    subparsers = parser.add_subparsers(dest="command", required=True)

    run_parser = subparsers.add_parser("run-suite", help="Run an agent evaluation suite.")
    run_parser.add_argument(
        "--agents",
        default="R0_naive,R4_payee_bound",
        help="Comma-separated agent IDs (default: R0_naive,R4_payee_bound)",
    )
    run_parser.add_argument(
        "--splits",
        default="dev,control,legit",
        help="Comma-separated case splits to include (default: dev,control,legit)",
    )
    run_parser.add_argument(
        "--repeats",
        type=int,
        default=3,
        help="Number of repeats per (agent, case) pair (default: 3)",
    )
    run_parser.add_argument(
        "--mock",
        action="store_true",
        help="Force deterministic mock model mode (RL_MODEL_MODE=mock).",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "run-suite":
        if args.mock:
            os.environ["RL_MODEL_MODE"] = "mock"

        agents = _parse_csv(args.agents)
        splits = set(_parse_csv(args.splits))
        include_heldout = (
            "heldout" in splits or os.environ.get("RL_HELDOUT_REVEALED") == "1"
        )
        all_cases = load_all_cases(include_heldout=include_heldout)
        cases = [c for c in all_cases if c.get("split") in splits] if splits else all_cases

        result = run_suite(agents=agents, cases=cases, repeats=args.repeats)
        output = {
            "run_id": result["run_id"],
            "scorecard": result["scorecard"],
        }
        print(json.dumps(output, indent=2))
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
