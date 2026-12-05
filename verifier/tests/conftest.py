import json
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator
from referencing import Registry, Resource

ROOT = Path(__file__).resolve().parents[2]
FIX = ROOT / "contracts" / "fixtures"


def load(rel: str) -> dict:
    return json.loads((FIX / rel).read_text(encoding="utf-8"))


@pytest.fixture(scope="session")
def validator_for():
    schemas = [json.loads(p.read_text(encoding="utf-8")) for p in (ROOT / "contracts" / "schemas").glob("*.schema.json")]
    reg = Registry().with_resources([(s["$id"], Resource.from_contents(s)) for s in schemas])
    by_name = {s["$id"].split("/")[-2]: s for s in schemas}

    def get(name: str) -> Draft202012Validator:
        return Draft202012Validator(by_name[name], registry=reg)

    return get
