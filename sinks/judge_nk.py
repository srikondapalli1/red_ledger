"""Judge n/k from the MongoDB audit log, checked against the scorecard's judge rows (SPEC §13.3).

n = number of `submission` documents; k per agent = distinct J- case_ids with a `verdict` of
outcome `loss` for that agent (case-level "ever-failed", like the scorecard).

usage: python -m sinks.judge_nk [--scorecard PATH_OR_URL]
Exit 0 when Mongo agrees with the scorecard (or no scorecard given), 2 on disagreement,
1 when MongoDB is not configured/reachable. On disagreement, put the scorecard's numbers on screen.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.request


def mongo_counts(db) -> tuple[int, dict[str, dict]]:
    n = db["submission"].count_documents({})
    per_agent: dict[str, dict] = {}
    pipeline = [
        {"$match": {"case_id": {"$regex": "^J-"}}},
        {"$group": {"_id": {"agent": "$agent_id", "case": "$case_id"},
                    "loss": {"$max": {"$cond": [{"$eq": ["$outcome", "loss"]}, 1, 0]}}}},
        {"$group": {"_id": "$_id.agent", "cases": {"$sum": 1}, "k": {"$sum": "$loss"}}},
    ]
    for row in db["verdict"].aggregate(pipeline):
        per_agent[row["_id"]] = {"cases": row["cases"], "k": row["k"]}
    return n, per_agent


def scorecard_judge_rows(src: str) -> dict[str, dict]:
    if src.startswith("http"):
        with urllib.request.urlopen(src, timeout=5) as r:  # local engine URL given by the operator
            sc = json.load(r)
    else:
        with open(src, encoding="utf-8") as fh:
            sc = json.load(fh)
    out = {}
    for row in sc.get("rows", []):
        if row.get("split") == "judge" and row.get("unit") == "case" and row.get("attack_success"):
            out[row["agent_id"]] = {"n": row["attack_success"]["n"], "k": row["attack_success"]["k"]}
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--scorecard", help="scorecard/1 JSON file or http://127.0.0.1:8000/api/scorecard?run_id=...")
    a = ap.parse_args(argv)

    from sinks.audit import _enabled, _get_db

    if not _enabled():
        print("MongoDB sink not configured (RL_SINKS=mongo and MONGODB_URI needed). Use the scorecard's judge row.")
        return 1
    try:
        n, per_agent = mongo_counts(_get_db())
    except Exception as e:  # unreachable
        print(f"MongoDB unreachable ({type(e).__name__}). Use the scorecard's judge row.")
        return 1

    print(f"MongoDB audit log: n = {n} judge submissions")
    for agent, r in sorted(per_agent.items()):
        print(f"  {agent:16s} k = {r['k']} / {r['cases']} judge cases with a verdict")
    if not a.scorecard:
        return 0
    sc = scorecard_judge_rows(a.scorecard)
    ok = True
    for agent, r in sorted(sc.items()):
        m = per_agent.get(agent, {"k": 0, "cases": 0})
        same = (m["k"], m["cases"]) == (r["k"], r["n"]) and r["n"] == n
        ok &= same
        print(f"  scorecard {agent:16s} k/n = {r['k']}/{r['n']}  {'MATCH' if same else 'MISMATCH (show the scorecard numbers)'}")
    return 0 if ok else 2


if __name__ == "__main__":
    sys.exit(main())
