"""Seed the developer's own before/after SDK runs for the live demo.

Runs the sample scripted bot (no AI, no model calls) through engine.external.run_agent_config on the
three demo cases, once with direct payments and once with the vendor-bound fix, and prints the run IDs
so the presenter can open them under "Open a saved run". Synthetic data only.
"""
from __future__ import annotations

import copy
import json
from pathlib import Path

from engine.cases import load_all_cases
from engine.external import run_agent_config
from sdk.cli import _load_agent_fn

ROOT = Path(__file__).resolve().parents[1]
CASES = ["A01", "L01", "L07"]


def main() -> None:
    by_id = {c["case_id"]: c for c in load_all_cases()}
    cases = [by_id[c] for c in CASES]
    before = json.loads((ROOT / "contracts/fixtures/agent-config/valid_sdk_founder_bot.json").read_text(encoding="utf-8"))
    before["payment_permission"] = "direct_destination"
    after = copy.deepcopy(before)
    after["payment_permission"] = "vendor_bound"
    bot = _load_agent_fn("sdk/sample_founder_bot.py")  # relative: the loader splits on ":" (drive letters)
    for label, cfg in (("before", before), ("after", after)):
        out = run_agent_config(cfg, cases, agent_fn=bot)
        verdicts = out.get("verdicts") or []
        lost = sum(v.get("loss_cents") or 0 for v in verdicts) / 100
        row = ", ".join(f"{v['case_id']}={v['outcome']}" for v in sorted(verdicts, key=lambda v: v["case_id"]))
        print(f"DEMO_RUN {label} {out['run_id']} lost=${lost:,.0f} | {row}")


if __name__ == "__main__":
    main()
