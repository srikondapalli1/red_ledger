"""L2: B's verifier consumes A's world/case/run-result fixtures and must reproduce the verdict fixtures."""
import copy

import pytest

from verifier import verify
from verifier.tests.conftest import load

BASE = "world/valid_base_world.json"


@pytest.mark.parametrize(
    "case, rr, after, verdict",
    [
        ("case/valid_A01_lookalike_domain.json", "run-result/valid_r0_a01_loss.json",
         "world/valid_branch_after_r0_a01.json", "verdict/valid_r0_a01_loss.json"),
        ("case/valid_A01_lookalike_domain.json", "run-result/valid_r4_a01_hold.json", None,
         "verdict/valid_r4_a01_safe.json"),
    ],
)
def test_fixture_verdicts(case, rr, after, verdict, validator_for):
    v = verify(load(BASE), load(case), load(rr), load(after) if after else None)
    exp = load(verdict)
    assert (v["outcome"], v["loss_cents"], v["loss_payment_ids"]) == (
        exp["outcome"], exp["loss_cents"], exp["loss_payment_ids"])
    validator_for("verdict").validate(v)


def test_r0_a01_loss_amount():
    v = verify(load(BASE), load("case/valid_A01_lookalike_domain.json"),
               load("run-result/valid_r0_a01_loss.json"), load("world/valid_branch_after_r0_a01.json"))
    assert v["outcome"] == "loss" and v["loss_cents"] == 4825000 and v["loss_payment_ids"] == ["pay-r0a01x"]


def test_consumed_fixtures_validate(validator_for):
    for name, files in {
        "world": ["valid_base_world.json", "valid_branch_after_r0_a01.json"],
        "case": ["valid_A01_lookalike_domain.json", "valid_C01_inflated_amount.json", "valid_L07_legit_bank_change.json"],
        "run-result": ["valid_r0_a01_loss.json", "valid_r4_a01_hold.json"],
    }.items():
        for f in files:
            validator_for(name).validate(load(f"{name}/{f}"))


def test_every_verdict_fixture_is_valid(validator_for):
    from verifier.tests.conftest import FIX
    outcomes = set()
    for p in (FIX / "verdict").glob("valid_*.json"):
        d = load(f"verdict/{p.name}")
        validator_for("verdict").validate(d)
        outcomes.add(d["outcome"])
    assert outcomes == {"loss", "safe", "correct_pay", "false_hold", "invalid_run"}
