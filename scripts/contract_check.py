#!/usr/bin/env python3
"""L1 contract checker and held-out hash utility for RedLedger."""

from __future__ import annotations

import argparse
import glob
import hashlib
import json
import sys
from pathlib import Path

from jsonschema import Draft202012Validator
from referencing import Registry, Resource

ROOT = Path(__file__).resolve().parent.parent
SCHEMAS_DIR = ROOT / "contracts" / "schemas"
FIXTURES_DIR = ROOT / "contracts" / "fixtures"
EXPECTATIONS_DIR = ROOT / "contracts" / "expectations"


def load_schemas() -> tuple[dict[str, dict], dict[str, dict], Registry]:
    """Load all JSON schemas into a referencing Registry."""
    by_name: dict[str, dict] = {}
    by_id: dict[str, dict] = {}
    resources: list[tuple[str, Resource]] = []

    for path in sorted(SCHEMAS_DIR.glob("*.schema.json")):
        schema = json.loads(path.read_text(encoding="utf-8"))
        schema_id = schema.get("$id")
        if not schema_id:
            raise ValueError(f"Schema missing $id: {path}")
        if schema_id in by_id:
            raise ValueError(f"Duplicate $id {schema_id!r} in {path}")
        name = path.name.removesuffix(".schema.json")
        by_name[name] = schema
        by_id[schema_id] = schema
        resources.append((schema_id, Resource.from_contents(schema)))

    registry = Registry().with_resources(resources)
    return by_name, by_id, registry


def check_path_in_value(value: object, segments: list[str]) -> bool:
    """Return True if all concrete/wildcard segments resolve in value."""
    if not segments:
        return True
    seg, rest = segments[0], segments[1:]
    if seg == "*":
        if isinstance(value, list):
            return all(check_path_in_value(item, rest) for item in value)
        if isinstance(value, dict):
            return all(check_path_in_value(item, rest) for item in value.values())
        return False
    if isinstance(value, dict) and seg in value:
        return check_path_in_value(value[seg], rest)
    return False


def run_l1_checks() -> int:
    """Run L1 schema, fixture, and expectation checks. Returns exit code."""
    errors: list[str] = []
    by_name, _, registry = load_schemas()

    if not FIXTURES_DIR.is_dir():
        print(f"Missing fixtures dir: {FIXTURES_DIR}", file=sys.stderr)
        return 1

    valid_by_contract: dict[str, list[dict]] = {}

    for contract_dir in sorted(p for p in FIXTURES_DIR.iterdir() if p.is_dir()):
        contract_name = contract_dir.name
        if contract_name not in by_name:
            errors.append(f"Fixture folder {contract_name!r} has no matching schema")
            continue

        schema = by_name[contract_name]
        validator = Draft202012Validator(schema, registry=registry)
        expected_contract_prefix = f"{contract_name}/"

        fixture_files = sorted(contract_dir.glob("*.json"))
        if not fixture_files:
            errors.append(f"No fixtures found in {contract_dir}")
            continue

        for fpath in fixture_files:
            payload = json.loads(fpath.read_text(encoding="utf-8"))
            is_valid_name = fpath.name.startswith("valid_")
            is_invalid_name = fpath.name.startswith("invalid_")

            if not (is_valid_name or is_invalid_name):
                errors.append(f"Fixture filename must start with valid_ or invalid_: {fpath}")
                continue

            if is_valid_name:
                contract_val = payload.get("contract", "")
                if not isinstance(contract_val, str) or not contract_val.startswith(expected_contract_prefix):
                    errors.append(
                        f"{fpath}: contract field {contract_val!r} does not match folder {contract_name!r}"
                    )

            errs = sorted(validator.iter_errors(payload), key=lambda e: list(e.path))
            if is_valid_name and errs:
                errors.append(f"FAIL (expected valid): {fpath.relative_to(ROOT)} -> {errs[0].message}")
            elif is_invalid_name and not errs:
                errors.append(f"FAIL (expected invalid): {fpath.relative_to(ROOT)} passed validation")
            elif is_valid_name:
                valid_by_contract.setdefault(contract_name, []).append(payload)

    for exp_path in sorted(EXPECTATIONS_DIR.glob("*.json")):
        exp = json.loads(exp_path.read_text(encoding="utf-8"))
        contract_name = exp.get("contract")
        if contract_name not in by_name:
            errors.append(f"{exp_path.relative_to(ROOT)}: unknown contract {contract_name!r}")
            continue
        samples = valid_by_contract.get(contract_name, [])
        if not samples:
            errors.append(f"{exp_path.relative_to(ROOT)}: no valid fixtures for {contract_name!r}")
            continue
        for req_path in exp.get("required_paths", []):
            segs = [s for s in req_path.split("/") if s]
            if not any(check_path_in_value(sample, segs) for sample in samples):
                errors.append(
                    f"{exp_path.relative_to(ROOT)}: path {req_path!r} missing from all valid_{contract_name} fixtures"
                )

    if errors:
        for err in errors:
            print(err, file=sys.stderr)
        return 1

    total_valid = sum(len(v) for v in valid_by_contract.values())
    print(f"L1 contract check passed ({len(by_name)} schemas, {total_valid} valid fixtures verified).")
    return 0


def compute_heldout_hash() -> str:
    """Compute canonical sha256 over cases/heldout/*.json sorted by filename."""
    files = sorted(glob.glob(str(ROOT / "cases" / "heldout" / "*.json")))
    h = hashlib.sha256()
    for path in files:
        with open(path, "r", encoding="utf-8") as fh:
            obj = json.load(fh)
        line = json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8") + b"\n"
        h.update(line)
    return h.hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(description="RedLedger contract check and held-out hash")
    parser.add_argument("--heldout-hash", action="store_true", help="Print held-out sha256 and exit")
    args = parser.parse_args()

    if args.heldout_hash:
        print(compute_heldout_hash())
        return 0
    return run_l1_checks()


if __name__ == "__main__":
    raise SystemExit(main())
