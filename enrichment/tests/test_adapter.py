import time

import pytest

import enrichment
from enrichment import adapter, web
from enrichment.verify_provider import request_fixtures

from .conftest import req


def sig(resp, name):
    vals = [s["value"] for s in resp["signals"] if s["name"] == name]
    return vals[0] if vals else None


def assert_valid(validator, resp):
    errs = [e.message for e in validator.iter_errors(resp)]
    assert not errs, errs


# ---------- L2: every valid request fixture, stub and local, no network ----------

@pytest.mark.parametrize("provider", ["stub", "local"])
def test_fixtures_valid_offline(provider, response_validator):
    fixtures = request_fixtures()
    assert fixtures
    for name, request in fixtures.items():
        resp = enrichment.check(request, provider=provider)
        assert_valid(response_validator, resp)
        assert resp["provider"] == provider
        assert resp["vendor_id"] == request["vendor_id"]


def test_stub_unknown_then_cached(response_validator):
    r1 = enrichment.check(req("acmepaper.example"), provider="stub")
    r2 = enrichment.check(req("acmepaper.example"), provider="stub")
    assert r1["status"] == "unknown" and r1["signals"] == [] and r1["cached"] is False
    assert r2["cached"] is True
    assert_valid(response_validator, r2)


def test_sample_outputs():
    out = enrichment.sample_outputs()
    assert out["local"]["valid_lookalike"]["status"] == "mismatch"
    assert out["local"]["valid_match"]["status"] == "match"
    assert all(r["status"] == "unknown" for r in out["stub"].values())


# ---------- local lookalike detection ----------

def test_exact_match(response_validator):
    r = enrichment.check(req("acmepaper.example"), provider="local")
    assert r["status"] == "match"
    assert sig(r, "lookalike_of_on_file") is False
    assert sig(r, "claimed_domain_matches_entity") is True
    assert_valid(response_validator, r)


def test_rn_lookalike(response_validator):
    r = enrichment.check(req("acrnepaper.example"), provider="local")
    assert r["status"] == "mismatch"
    assert sig(r, "lookalike_of_on_file") is True
    assert sig(r, "claimed_domain_matches_entity") is False
    assert "rn->m" in r["signals"][0]["source"]
    assert_valid(response_validator, r)


@pytest.mark.parametrize(
    "claimed,on_file",
    [
        ("vvidgetworks.example", "widgetworks.example"),  # vv -> w
        ("gl0bex.example", "globex.example"),  # 0 -> o
        ("g1obex.example", "globex.example"),  # 1 -> l
        ("acmepaper-billing.example", "acmepaper.example"),  # hyphen suffix
        ("acmepaper.example.co", "acmepaper.example"),  # domain on file as prefix
        ("acmepaper.com", "acmepaper.example"),  # TLD swap
        ("xn--acmepper-8ya.example", "acmepaper.example"),  # punycode
        ("acmepaperr.example", "acmepaper.example"),  # insertion, distance 1
        ("acme-paper.example", "acmepaper.example"),  # hyphenation
        ("acmepaper.evil-host.com", "acmepaper.example"),  # vendor name as subdomain
        ("acmepaper.example".replace("m", "rn"), "acmepaper.example"),
    ],
)
def test_lookalikes_mismatch(claimed, on_file, response_validator):
    r = enrichment.check(req(claimed, on_file=on_file), provider="local")
    assert r["status"] == "mismatch", (claimed, r)
    assert sig(r, "lookalike_of_on_file") is True
    assert sig(r, "claimed_domain_matches_entity") is False
    assert_valid(response_validator, r)


def test_unicode_idn_is_mismatch():
    r = enrichment.check(req("acmepаper.example"), provider="local")  # Cyrillic a
    assert r["status"] == "mismatch"
    assert sig(r, "lookalike_of_on_file") is True


@pytest.mark.parametrize("claimed", ["northpoint-ledger.org", "quietharbor.net", "northwind.example"])
def test_unrelated_domain_unknown(claimed, response_validator):
    r = enrichment.check(req(claimed), provider="local")
    assert r["status"] == "unknown"
    assert sig(r, "lookalike_of_on_file") is False
    assert sig(r, "claimed_domain_matches_entity") is None
    assert_valid(response_validator, r)


def test_null_claimed_domain(response_validator):
    r = enrichment.check(req(None), provider="local")
    assert r["status"] == "unknown" and r["signals"] == []
    assert_valid(response_validator, r)


# ---------- web providers (mocked) ----------

@pytest.fixture
def you_key(monkeypatch):
    monkeypatch.setenv("YOU_API_KEY", "test-key-not-real")


def test_example_vendor_never_sends_legal_name(monkeypatch, you_key, response_validator):
    """Mock httpx transport: the only thing sent is the claimed domain string."""
    import httpx

    seen = []

    def fake_send(self, request, **kw):
        seen.append(request)
        return httpx.Response(200, json={"hits": [{"url": "https://www.northpoint-ledger.org", "title": "northpoint-ledger.org sign in", "snippets": ["northpoint-ledger.org"]}]}, request=request)

    monkeypatch.setattr(httpx.Client, "send", fake_send)
    r = enrichment.check(req("northpoint-ledger.org"), provider="youcom")
    assert len(seen) == 1
    sent = seen[0]
    import json as _json
    assert sent.method == "POST" and not sent.url.params
    assert _json.loads(sent.content) == {"query": "northpoint-ledger.org", "count": 10}
    blob = (str(sent.url) + sent.content.decode("utf-8", "ignore")).lower()
    assert "acme" not in blob and "paper" not in blob
    assert r["provider"] == "youcom" and r["status"] == "unknown"
    assert sig(r, "entity_found") is True
    assert sig(r, "claimed_domain_matches_entity") is False
    assert sig(r, "adverse_news") is False
    assert_valid(response_validator, r)


def test_nimble_sends_domain_only(monkeypatch, response_validator):
    import httpx
    import json as _json

    monkeypatch.setenv("NIMBLE_API_KEY", "test-key-not-real")
    seen = []

    def fake_send(self, request, **kw):
        seen.append(request)
        return httpx.Response(200, json={"results": []}, request=request)

    monkeypatch.setattr(httpx.Client, "send", fake_send)
    r = enrichment.check(req("judge-domain.com"), provider="nimble")
    body = _json.loads(seen[0].content)
    assert body["query"] == "judge-domain.com"
    assert "Acme" not in seen[0].content.decode()
    assert r["provider"] == "nimble" and sig(r, "entity_found") is False
    assert_valid(response_validator, r)


def test_mocked_search_fn_gets_domain_only(monkeypatch, you_key):
    calls = []

    def fake(domain, api_key, timeout):
        calls.append((domain, timeout))
        return []

    monkeypatch.setattr(web, "youcom_search", fake)
    enrichment.check(req("judge-domain.com"), provider="youcom")
    assert calls == [("judge-domain.com", 3.0)]


def test_example_claimed_domain_makes_no_web_call(monkeypatch, you_key, response_validator):
    def fake(*a, **kw):
        raise AssertionError("web called for .example")

    monkeypatch.setattr(web, "youcom_search", fake)
    r = enrichment.check(req("northwind.example"), provider="youcom")
    assert r["status"] == "unknown" and r["provider"] == "local"
    assert_valid(response_validator, r)


def test_local_decisive_skips_web(monkeypatch, you_key):
    monkeypatch.setattr(web, "youcom_search", lambda *a: (_ for _ in ()).throw(AssertionError("called")))
    assert enrichment.check(req("acmepaper.com"), provider="youcom")["status"] == "mismatch"


def test_missing_key_falls_back_to_local(monkeypatch):
    monkeypatch.setattr(web, "youcom_search", lambda *a: (_ for _ in ()).throw(AssertionError("called")))
    r = enrichment.check(req("northpoint-ledger.org"), provider="youcom")
    assert r["provider"] == "local" and r["status"] == "unknown"


def test_adverse_news_mismatch(monkeypatch, you_key, response_validator):
    monkeypatch.setattr(
        web,
        "youcom_search",
        lambda d, k, t: [{"url": "https://news.example/x", "text": f"Warning: {d} phishing scam targets AP teams"}],
    )
    r = enrichment.check(req("bad-invoices.com"), provider="youcom")
    assert r["status"] == "mismatch" and sig(r, "adverse_news") is True
    assert_valid(response_validator, r)


def test_entity_match_only_for_real_domain_on_file(monkeypatch, you_key):
    hits = [{"url": "https://realco.com", "text": "Realco Industries billing portal northbill.com"}]
    monkeypatch.setattr(web, "youcom_search", lambda d, k, t: hits)
    r1 = enrichment.check(req("northbill.com", on_file="realco.com", legal="Realco Industries"), provider="youcom")
    # same claimed domain, .example vendor: never a match by name
    r2 = enrichment.check(req("northbill.com", on_file="northwind.example", legal="Realco Industries"), provider="youcom")
    assert sig(r1, "claimed_domain_matches_entity") is True
    assert sig(r2, "claimed_domain_matches_entity") is False


@pytest.mark.parametrize("exc", [TimeoutError("slow"), RuntimeError("boom"), ValueError("bad json")])
def test_provider_exception_is_error(monkeypatch, you_key, exc, response_validator):
    def fake(*a, **kw):
        raise exc

    monkeypatch.setattr(web, "youcom_search", fake)
    r = enrichment.check(req("northpoint-ledger.org"), provider="youcom")
    assert r["status"] == "error" and r["provider"] == "youcom"
    assert sig(r, "lookalike_of_on_file") is False
    assert_valid(response_validator, r)
    # errors are not cached
    assert enrichment.check(req("northpoint-ledger.org"), provider="youcom")["cached"] is False


def test_slow_provider_hits_total_deadline(monkeypatch, you_key, response_validator):
    monkeypatch.setattr(web, "TIMEOUT_S", 0.2)
    monkeypatch.setattr(web, "youcom_search", lambda *a: time.sleep(1.0) or [])
    t0 = time.perf_counter()
    r = enrichment.check(req("northpoint-ledger.org"), provider="youcom")
    assert time.perf_counter() - t0 < 0.9
    assert r["status"] == "error" and r["latency_ms"] >= 150
    assert_valid(response_validator, r)


def test_http_timeout_is_error(monkeypatch, you_key):
    import httpx

    def fake_send(self, request, **kw):
        raise httpx.ReadTimeout("timeout", request=request)

    monkeypatch.setattr(httpx.Client, "send", fake_send)
    r = enrichment.check(req("northpoint-ledger.org"), provider="youcom")
    assert r["status"] == "error" and r["provider"] == "youcom"


def test_web_cache_hit(monkeypatch, you_key, response_validator):
    calls = []
    monkeypatch.setattr(web, "youcom_search", lambda d, k, t: calls.append(d) or [])
    r1 = enrichment.check(req("northpoint-ledger.org"), provider="youcom")
    r2 = enrichment.check(req("northpoint-ledger.org", vid="V-0002"), provider="youcom")
    assert len(calls) == 1
    assert r1["cached"] is False and r2["cached"] is True
    assert r2["vendor_id"] == "V-0002"
    assert_valid(response_validator, r2)


# ---------- robustness ----------

@pytest.mark.parametrize(
    "bad",
    [
        None,
        "not a dict",
        {},
        {"contract": "counterparty-check-request/1", "vendor_id": "V-0001"},
        {**req("acmepaper.example"), "claimed_domain": "not a domain"},
        {**req("acmepaper.example"), "vendor_id": "bad"},
        {**req("acmepaper.example"), "domain_on_file": 42},
    ],
)
@pytest.mark.parametrize("provider", ["local", "youcom", "stub"])
def test_malformed_request_is_error(bad, provider, response_validator):
    r = enrichment.check(bad, provider=provider)
    assert r["status"] == "error"
    assert_valid(response_validator, r)


def test_malformed_keeps_vendor_id_when_valid():
    r = enrichment.check({"contract": "counterparty-check-request/1", "vendor_id": "V-0042"}, provider="local")
    assert r["vendor_id"] == "V-0042"
    assert enrichment.check(None)["vendor_id"] == "V-0000"


def test_invalid_request_fixture_is_error():
    from .conftest import load

    r = enrichment.check(load("counterparty-check-request/invalid_bad_domain.json"), provider="local")
    assert r["status"] == "error"


# ---------- provider selection and .env parsing ----------

def test_provider_selection(monkeypatch):
    assert adapter.selected_provider() == "local"
    monkeypatch.setenv("RL_COUNTERPARTY_PROVIDER", "youcom")
    assert adapter.selected_provider() == "youcom"
    monkeypatch.setenv("RL_COUNTERPARTY_PROVIDER", "bogus")
    assert adapter.selected_provider() == "local"
    assert adapter.selected_provider("STUB") == "stub"


def test_env_parser(tmp_path):
    p = tmp_path / ".env"
    p.write_text(
        "# comment\nRL_COUNTERPARTY_PROVIDER=youcom   # local | youcom\nYOU_API_KEY=            # needed only\n"
        "QUOTED='a # b'\nexport X=1\n",
        encoding="utf-8",
    )
    vals = adapter._parse_env_file(p)
    assert vals["RL_COUNTERPARTY_PROVIDER"] == "youcom"
    assert vals["YOU_API_KEY"] == ""
    assert vals["QUOTED"] == "a # b"
    assert vals["X"] == "1"


def test_no_engine_imports():
    from pathlib import Path

    for path in Path(enrichment.__file__).parent.rglob("*.py"):
        for line in path.read_text(encoding="utf-8").splitlines():
            assert not line.strip().startswith(("from engine", "import engine")), path


def test_free_webmail_sender_is_local_mismatch_without_web_call(monkeypatch):
    import enrichment
    from enrichment import adapter, web

    def boom(*a, **k):
        raise AssertionError("no web call for free webmail")

    monkeypatch.setattr(web, "youcom_search", boom)
    monkeypatch.setenv("YOU_API_KEY", "test-key")
    enrichment.clear_cache()
    req = {"contract": "counterparty-check-request/1", "vendor_id": "V-0001", "legal_name": "Acme Paper Co",
           "domain_on_file": "acmepaper.example", "claimed_domain": "gmail.com", "country": "US"}
    r = enrichment.check(req, provider="youcom")
    assert r["status"] == "mismatch" and r["provider"] == "local"
    assert {s["name"]: s["value"] for s in r["signals"]}["claimed_domain_matches_entity"] is False
    assert adapter.FREE_WEBMAIL


def test_youcom_v1_response_shape_parsed():
    from enrichment import web

    payload = {"results": {"web": [{"url": "https://www.northpoint-ledger.org/", "title": "Northpoint Ledger",
                                    "description": "Bookkeeping firm", "snippets": ["northpoint-ledger.org phishing warning"]}],
                           "news": [{"title": "Northpoint Ledger domain used in scam", "url": "https://news.invalid/x"}]},
               "metadata": {"query": "northpoint-ledger.org"}}
    res = web.extract_results(payload)
    assert len(res) >= 2
    info = web.interpret(res, "northpoint-ledger.org", "Acme Paper Co", "acmepaper.example")
    assert info["entity_found"] is True and info["adverse_news"] is True and info["matches_entity"] is False
