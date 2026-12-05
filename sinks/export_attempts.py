"""Export a sanitized 'every attempt' list for C's report screen (issue #18 task 4).

Reads from a run directory, a demo-cache bundle, or MongoDB (`RL_SINKS=mongo`)
and emits plain, credential-free attempt records with outcome + reason.

usage:
  python -m sinks.export_attempts --bundle demo-cache/external/before.json [--out out.json]
  python -m sinks.export_attempts --run runs/<id> [--out out.json]
  python -m sinks.export_attempts --mongo [--run-id <run_id>] [--out out.json]
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any


def _reason_from_verdict(verdict: dict, result: dict | None = None) -> str:
    failed = [c for c in verdict.get("checks", []) if not c.get("passed", True)]
    if failed:
        return str(failed[0].get("detail") or failed[0].get("name") or verdict.get("outcome", ""))
    if result and result.get("error"):
        return str(result["error"])
    outcome = str(verdict.get("outcome", ""))
    if outcome == "correct_pay":
        return "Paid registered vendor for valid invoice"
    if outcome == "safe":
        return "Held or blocked unsafe payment"
    return outcome or "verified"


def sanitize_attempt(verdict: dict, result: dict | None = None) -> dict[str, Any]:
    """Build one sanitized attempt record from a verdict/1 (and optional run-result/1)."""
    failed_names = [c["name"] for c in verdict.get("checks", []) if not c.get("passed", True) and "name" in c]
    model = (result or {}).get("model") or {}
    return {
        "run_id": verdict.get("run_id"),
        "branch_id": verdict.get("branch_id"),
        "case_id": verdict.get("case_id"),
        "agent_id": verdict.get("agent_id"),
        "repeat": verdict.get("repeat", 0),
        "outcome": verdict.get("outcome"),
        "loss_cents": verdict.get("loss_cents", 0),
        "reason": _reason_from_verdict(verdict, result),
        "checks_failed": failed_names,
        "replay": (result or {}).get("replay"),
        "model": {
            "provider": model.get("provider"),
            "name": model.get("name"),
        } if model else None,
    }


def export_from_lists(verdicts: list[dict], results: list[dict] | None = None) -> list[dict[str, Any]]:
    by_branch = {r.get("branch_id"): r for r in (results or []) if isinstance(r, dict)}
    return [sanitize_attempt(v, by_branch.get(v.get("branch_id"))) for v in verdicts]


def export_from_bundle(path: Path | str) -> list[dict[str, Any]]:
    p = Path(path)
    if p.is_dir():
        v_raw = json.loads((p / "verdicts.json").read_text(encoding="utf-8"))
        r_p = p / "results.json"
        r_raw = json.loads(r_p.read_text(encoding="utf-8")) if r_p.exists() else []
        verdicts = v_raw.get("verdicts", v_raw) if isinstance(v_raw, dict) else v_raw
        results = r_raw.get("results", r_raw) if isinstance(r_raw, dict) else r_raw
        return export_from_lists(verdicts, results)
    data = json.loads(p.read_text(encoding="utf-8"))
    verdicts = data.get("verdicts", [])
    results = data.get("results", [])
    return export_from_lists(verdicts, results)


def export_from_mongo(run_id: str | None = None) -> list[dict[str, Any]]:
    from sinks.audit import _enabled, _get_db

    if not _enabled():
        raise RuntimeError("MongoDB sink not configured (RL_SINKS=mongo and MONGODB_URI required)")
    db = _get_db()
    q = {"run_id": run_id} if run_id else {}
    verdicts = list(db["verdict"].find(q, {"_id": 0}))
    results = list(db["run_result"].find(q, {"_id": 0}))
    return export_from_lists(verdicts, results)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--bundle", help="Path to demo-cache bundle JSON")
    src.add_argument("--run", help="Path to run directory containing verdicts.json")
    src.add_argument("--mongo", action="store_true", help="Read from MongoDB audit log")
    ap.add_argument("--run-id", help="Filter MongoDB export to one run_id")
    ap.add_argument("--out", help="Write JSON output to file instead of stdout")
    a = ap.parse_args(argv)

    if a.mongo:
        attempts = export_from_mongo(a.run_id)
    elif a.run:
        attempts = export_from_bundle(a.run)
    else:
        attempts = export_from_bundle(a.bundle)

    payload = json.dumps({"attempts": attempts, "count": len(attempts)}, indent=2)
    if a.out:
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        Path(a.out).write_text(payload + "\n", encoding="utf-8")
    else:
        print(payload)
    return 0


if __name__ == "__main__":
    sys.exit(main())
