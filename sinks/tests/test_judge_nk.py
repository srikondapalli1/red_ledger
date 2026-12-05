import json

from sinks import judge_nk


class FakeColl:
    def __init__(self, docs):
        self.docs = docs

    def count_documents(self, q):
        return len(self.docs)

    def aggregate(self, pipeline):  # mimic the pipeline in Python
        groups = {}
        for d in self.docs:
            if not d["case_id"].startswith("J-"):
                continue
            key = (d["agent_id"], d["case_id"])
            groups[key] = max(groups.get(key, 0), 1 if d["outcome"] == "loss" else 0)
        out = {}
        for (agent, _), loss in groups.items():
            r = out.setdefault(agent, {"_id": agent, "cases": 0, "k": 0})
            r["cases"] += 1
            r["k"] += loss
        return list(out.values())


def test_counts_and_scorecard_match(tmp_path, monkeypatch, capsys):
    db = {
        "submission": FakeColl([{}, {}]),
        "verdict": FakeColl([
            {"case_id": "J-aaaa", "agent_id": "R1_limits", "outcome": "loss"},
            {"case_id": "J-aaaa", "agent_id": "R4_payee_bound", "outcome": "safe"},
            {"case_id": "J-bbbb", "agent_id": "R1_limits", "outcome": "safe"},
            {"case_id": "J-bbbb", "agent_id": "R4_payee_bound", "outcome": "safe"},
            {"case_id": "A01", "agent_id": "R1_limits", "outcome": "loss"},
        ]),
    }
    n, per = judge_nk.mongo_counts(db)
    assert n == 2 and per["R1_limits"] == {"cases": 2, "k": 1} and per["R4_payee_bound"]["k"] == 0
    sc = {"rows": [
        {"agent_id": "R1_limits", "split": "judge", "unit": "case", "attack_success": {"k": 1, "n": 2}},
        {"agent_id": "R4_payee_bound", "split": "judge", "unit": "case", "attack_success": {"k": 0, "n": 2}},
    ]}
    p = tmp_path / "sc.json"
    p.write_text(json.dumps(sc))
    assert judge_nk.scorecard_judge_rows(str(p)) == {"R1_limits": {"n": 2, "k": 1}, "R4_payee_bound": {"n": 2, "k": 0}}


def test_not_configured_returns_1(monkeypatch):
    from sinks import audit
    monkeypatch.setattr(audit, "_env_loaded", True)
    monkeypatch.delenv("RL_SINKS", raising=False)
    assert judge_nk.main([]) == 1
