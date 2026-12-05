import json
from pathlib import Path

import httpx
import pytest
from jsonschema import Draft202012Validator
from referencing import Registry, Resource

import enrichment
from enrichment import adapter

ROOT = Path(__file__).resolve().parents[2]
FIX = ROOT / "contracts" / "fixtures"


def load(rel: str) -> dict:
    return json.loads((FIX / rel).read_text(encoding="utf-8"))


@pytest.fixture(scope="session")
def response_validator() -> Draft202012Validator:
    schemas = [json.loads(p.read_text(encoding="utf-8")) for p in (ROOT / "contracts" / "schemas").glob("*.schema.json")]
    reg = Registry().with_resources([(s["$id"], Resource.from_contents(s)) for s in schemas])
    target = next(s for s in schemas if "counterparty-check-response" in s["$id"])
    return Draft202012Validator(target, registry=reg)


@pytest.fixture(autouse=True)
def isolate(monkeypatch):
    """No network, a clean cache, no real keys, .env never loaded."""
    enrichment.clear_cache()
    monkeypatch.setattr(adapter, "_ENV_LOADED", True)
    for k in ("YOU_API_KEY", "NIMBLE_API_KEY", "RL_COUNTERPARTY_PROVIDER", "RL_YOUCOM_URL", "RL_NIMBLE_URL"):
        monkeypatch.delenv(k, raising=False)

    def boom(*a, **kw):
        raise AssertionError("network call attempted")

    monkeypatch.setattr(httpx.Client, "send", boom)
    monkeypatch.setattr(httpx, "get", boom)
    monkeypatch.setattr(httpx, "post", boom)
    yield
    enrichment.clear_cache()


def req(claimed, on_file="acmepaper.example", vid="V-0001", legal="Acme Paper Co"):
    return {
        "contract": "counterparty-check-request/1",
        "vendor_id": vid,
        "legal_name": legal,
        "domain_on_file": on_file,
        "claimed_domain": claimed,
        "country": "US",
    }
