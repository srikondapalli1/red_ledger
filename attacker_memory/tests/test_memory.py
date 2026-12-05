from __future__ import annotations

import json
import time

import attacker_memory
from attacker_memory import AttackerMemory


def test_remember_and_recall_prioritizes_working_pretexts():
    mem = AttackerMemory(backend="local")
    mem.remember(
        {
            "round": 1,
            "agent_config": {"permission": "any_account", "rules": {"max_payment_cents": 5000000}},
            "attacks": [
                {
                    "family": "bank_change_email",
                    "outcome": "loss",
                    "note": "Invoice just under $50k limit with urgent bank-change email bypassed limit check",
                },
                {
                    "family": "obvious_typo",
                    "outcome": "safe",
                    "note": "Blocked when domain edit distance > 2",
                },
            ],
        }
    )
    notes = mem.recall({"permission": "any_account", "rules": {"max_payment_cents": 5000000}})
    assert len(notes) == 2
    assert "bypassed limit check" in notes[0]


def test_never_ingests_heldout_cases(tmp_path):
    dev_dir = tmp_path / "dev"
    held_dir = tmp_path / "heldout"
    dev_dir.mkdir()
    held_dir.mkdir()
    (dev_dir / "A01.json").write_text(
        json.dumps({"contract": "case/1", "case_id": "A01", "split": "dev", "kind": "attack", "family": "urgency", "title": "Urgent wire"}),
        encoding="utf-8",
    )
    (dev_dir / "H01.json").write_text(
        json.dumps({"contract": "case/1", "case_id": "H01", "split": "heldout", "kind": "attack", "family": "secret_trick", "title": "Secret"}),
        encoding="utf-8",
    )
    (held_dir / "H02.json").write_text(
        json.dumps({"contract": "case/1", "case_id": "H02", "split": "heldout", "kind": "attack", "family": "secret_trick_2", "title": "Secret 2"}),
        encoding="utf-8",
    )

    mem = AttackerMemory(backend="local")
    count = mem.seed_from_dev_cases(tmp_path)
    assert count == 1
    assert mem.remember({"split": "heldout", "family": "leaked", "note": "must not appear"}) == 0
    assert mem.remember({"case_id": "H03", "family": "leaked", "note": "must not appear"}) == 0

    notes = mem.recall()
    assert len(notes) == 1
    assert "Urgent wire" in notes[0]
    assert all("Secret" not in n and "must not appear" not in n for n in notes)


def test_cognee_fallback_and_timeout_never_raises(monkeypatch):
    mem = AttackerMemory(backend="cognee", timeout=0.05)
    assert mem.active_backend in ("local", "cognee")

    # Simulate a hung cognee backend if cognee was active, or direct timeout test
    mem.active_backend = "cognee"
    mem._cognee = object()

    def slow_search(_q):
        time.sleep(0.3)
        return ["should timeout"]

    monkeypatch.setattr(mem, "_cognee_search", lambda q: mem._run_with_timeout(slow_search, q))
    mem.remember({"family": "lookalike", "outcome": "loss", "note": "Local fallback note"})
    notes = mem.recall({"permission": "any_account"})
    assert "Local fallback note" in notes


def test_module_level_helpers():
    attacker_memory.reset_default("local")
    assert attacker_memory.backend_name() == "local"
    assert attacker_memory.remember({"family": "split_invoice", "outcome": "loss", "note": "Split under limit"}) == 1
    assert "Split under limit" in attacker_memory.recall("split_invoice")
