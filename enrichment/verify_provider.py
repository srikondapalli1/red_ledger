"""Sample adapter outputs for the request fixtures, validated against the schema.

Run: PYTHONPATH=. uv run python -m enrichment.verify_provider
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = ROOT / "contracts" / "fixtures" / "counterparty-check-request"


def request_fixtures(valid_only: bool = True) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for path in sorted(FIXTURES.glob("*.json")):
        if valid_only and not path.name.startswith("valid_"):
            continue
        out[path.stem] = json.loads(path.read_text(encoding="utf-8"))
    return out


def sample_outputs(providers: tuple[str, ...] = ("stub", "local")) -> dict[str, dict[str, dict]]:
    """Return {provider: {fixture_name: response}} for every valid request fixture."""
    from .adapter import check, clear_cache

    clear_cache()
    return {p: {name: check(req, provider=p) for name, req in request_fixtures().items()} for p in providers}


def _validator():
    from jsonschema import Draft202012Validator
    from referencing import Registry, Resource

    schemas = [json.loads(p.read_text(encoding="utf-8")) for p in (ROOT / "contracts" / "schemas").glob("*.schema.json")]
    reg = Registry().with_resources([(s["$id"], Resource.from_contents(s)) for s in schemas])
    target = next(s for s in schemas if "counterparty-check-response" in s["$id"])
    return Draft202012Validator(target, registry=reg)


def main() -> int:
    validator = _validator()
    failures = 0
    for provider, results in sample_outputs().items():
        for name, resp in results.items():
            errs = list(validator.iter_errors(resp))
            failures += bool(errs)
            print(f"{'OK  ' if not errs else 'FAIL'} {provider:6} {name:20} status={resp['status']}")
            for e in errs:
                print(f"     {e.message}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
