"""L3 provider verification for B (`make verify-provider-b`).

Runs the verifier on A's run-result fixtures and the adapter on the request fixtures, validates
every output against its schema, checks every consumer's expectations file, and validates the
local held-out cases (if present) before printing their hash.
"""

from __future__ import annotations

import glob
import hashlib
import json
import sys
from pathlib import Path

from jsonschema import Draft202012Validator
from referencing import Registry, Resource

ROOT = Path(__file__).resolve().parent.parent
FIX = ROOT / "contracts" / "fixtures"
EXP = ROOT / "contracts" / "expectations"


def _load(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8"))


def _validators():
    schemas = [_load(p) for p in (ROOT / "contracts" / "schemas").glob("*.schema.json")]
    reg = Registry().with_resources([(s["$id"], Resource.from_contents(s)) for s in schemas])
    return {s["$id"].split("/")[-2]: Draft202012Validator(s, registry=reg) for s in schemas}


def _has_path(value, segs) -> bool:
    if not segs:
        return True
    s, rest = segs[0], segs[1:]
    if s == "*":
        if isinstance(value, list):
            return all(_has_path(v, rest) for v in value)
        if isinstance(value, dict):
            return all(_has_path(v, rest) for v in value.values())
        return False
    return isinstance(value, dict) and s in value and _has_path(value[s], rest)


def _check_expectations(contract: str, samples: list[dict], errors: list[str]) -> int:
    n = 0
    for exp_path in sorted(EXP.glob(f"{contract}.*.json")):
        exp = _load(exp_path)
        for path in exp.get("required_paths", []):
            n += 1
            segs = [s for s in path.split("/") if s]
            if not any(_has_path(s, segs) for s in samples):
                errors.append(f"{exp_path.name}: {path} missing from every {contract} output")
    return n


def heldout_hash(files: list[str]) -> str:
    h = hashlib.sha256()
    for f in files:
        with open(f, encoding="utf-8") as fh:
            obj = json.load(fh)
        h.update(json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8") + b"\n")
    return h.hexdigest()


def main() -> int:
    from verifier import verify

    v = _validators()
    errors: list[str] = []

    # verifier on A's run-result fixtures
    base = _load(FIX / "world" / "valid_base_world.json")
    cases = {c["case_id"]: c for c in (_load(p) for p in (FIX / "case").glob("valid_*.json"))}
    afters = {w["branch_id"]: w for w in (_load(p) for p in (FIX / "world").glob("valid_*.json")) if w.get("branch_id")}
    verdicts = []
    for p in sorted((FIX / "run-result").glob("valid_*.json")):
        rr = _load(p)
        out = verify(base, cases[rr["case_id"]], rr, afters.get(rr["branch_id"]))
        for e in v["verdict"].iter_errors(out):
            errors.append(f"verdict for {p.name}: {e.message}")
        verdicts.append(out)
        print(f"verifier  {p.name:32s} -> {out['outcome']} loss_cents={out['loss_cents']}")
    nexp = _check_expectations("verdict", verdicts, errors)

    # adapter on request fixtures
    responses = []
    try:
        import enrichment

        for mode in ("stub", "local"):
            for p in sorted((FIX / "counterparty-check-request").glob("valid_*.json")):
                out = enrichment.check(_load(p), provider=mode)
                for e in v["counterparty-check-response"].iter_errors(out):
                    errors.append(f"adapter[{mode}] for {p.name}: {e.message}")
                responses.append(out)
                print(f"adapter   [{mode:5s}] {p.name:24s} -> {out['status']} ({out['provider']})")
        nexp += _check_expectations("counterparty-check-response", responses, errors)
    except ImportError:
        print("adapter   enrichment/ not present yet, skipped")

    # held-out cases (local only, never printed)
    files = sorted(glob.glob(str(ROOT / "cases" / "heldout" / "*.json")))
    if files:
        for f in files:
            for e in v["case"].iter_errors(_load(Path(f))):
                errors.append(f"held-out {Path(f).name}: {e.message}")
        print(f"held-out  {len(files)} case(s) validated, sha256={heldout_hash(files)}")

    if errors:
        for e in errors:
            print("FAIL", e, file=sys.stderr)
        return 1
    print(f"verify-provider-b passed ({len(verdicts)} verdicts, {len(responses)} adapter responses, {nexp} expectation paths)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
