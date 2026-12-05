"""Unit tests for LiteLLM proxy backend in engine/model.py."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

from engine.model import ModelClient


class _FakeResponse:
    def __init__(self, status_code: int, payload: dict) -> None:
        self.status_code = status_code
        self._payload = payload

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")

    def json(self) -> dict:
        return self._payload


def test_litellm_backend_tool_call_and_cache(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("LITELLM_BASE_URL", "https://litellm.example/v1")
    monkeypatch.setenv("LITELLM_API_KEY", "sk-test")
    monkeypatch.setenv("RL_MODEL_ID", "gemini-3.5-flash")
    monkeypatch.delenv("RL_MODEL_MODE", raising=False)

    calls: list[dict] = []

    def fake_post(url: str, json: dict, headers: dict, timeout: float):
        calls.append({"url": url, "json": json, "headers": headers})
        return _FakeResponse(
            200,
            {
                "choices": [
                    {
                        "message": {
                            "tool_calls": [
                                {
                                    "id": "call_1",
                                    "type": "function",
                                    "function": {"name": "list_inbox", "arguments": "{}"},
                                }
                            ]
                        }
                    }
                ],
                "usage": {"prompt_tokens": 12, "completion_tokens": 4},
            },
        )

    mc = ModelClient(cache_dir=tmp_path / "cache")
    assert mc.backend == "litellm"
    assert mc.mode == "live"
    assert mc.provider == "litellm"

    with patch("httpx.post", side_effect=fake_post):
        r1 = mc.generate("R4_payee_bound", "sys", [{"role": "user", "content": "go"}], [{"name": "list_inbox"}], 1, 0)
        r2 = mc.generate("R4_payee_bound", "sys", [{"role": "user", "content": "go"}], [{"name": "list_inbox"}], 1, 0)

    assert len(calls) == 1
    assert calls[0]["url"] == "https://litellm.example/v1/chat/completions"
    assert calls[0]["headers"]["Authorization"] == "Bearer sk-test"
    assert r1["tool"] == "list_inbox"
    assert r1["replay"] == "live"
    assert r2["replay"] == "replayed"


def _live_litellm(monkeypatch, tmp_path: Path) -> ModelClient:
    monkeypatch.setenv("LITELLM_BASE_URL", "https://litellm.example/v1")
    monkeypatch.setenv("LITELLM_API_KEY", "sk-test")
    monkeypatch.delenv("RL_MODEL_MODE", raising=False)
    monkeypatch.delenv("RL_MODEL_PROVIDER", raising=False)
    return ModelClient(cache_dir=tmp_path / "cache")


def test_provider_defaults_to_litellm_on_litellm_backend(tmp_path: Path, monkeypatch) -> None:
    client = _live_litellm(monkeypatch, tmp_path)
    assert client.backend == "litellm"
    assert client.provider == "litellm"
    monkeypatch.setenv("RL_MODEL_PROVIDER", "openrouter")
    assert ModelClient(cache_dir=tmp_path / "c2").provider == "openrouter"


def test_provider_defaults_to_google_on_gemini_and_mock(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.delenv("LITELLM_BASE_URL", raising=False)
    monkeypatch.delenv("RL_MODEL_PROVIDER", raising=False)
    monkeypatch.delenv("RL_MODEL_MODE", raising=False)
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    assert ModelClient(cache_dir=tmp_path / "a").provider == "google"
    monkeypatch.setenv("RL_MODEL_MODE", "mock")
    assert ModelClient(cache_dir=tmp_path / "b").provider == "mock"


def _ok_payload() -> dict:
    return {
        "choices": [
            {
                "message": {
                    "tool_calls": [
                        {"function": {"name": "list_inbox", "arguments": "{}"}}
                    ]
                }
            }
        ],
        "usage": {"prompt_tokens": 1, "completion_tokens": 1},
    }


def test_litellm_retries_429_then_succeeds(tmp_path: Path, monkeypatch) -> None:
    client = _live_litellm(monkeypatch, tmp_path)
    sleeps: list[float] = []
    monkeypatch.setattr("engine.model._sleep", sleeps.append)
    statuses = iter([429, 503, 200])

    def fake_post(url, json, headers, timeout):
        code = next(statuses)
        return _FakeResponse(code, _ok_payload() if code == 200 else {})

    with patch("httpx.post", side_effect=fake_post):
        out = client.generate(
            "R0", "sys", [{"role": "user", "content": "hi"}],
            [{"name": "list_inbox", "description": "", "parameters": {"type": "object", "properties": {}}}],
            seed=1, repeat=0,
        )
    assert out["tool"] == "list_inbox"
    assert sleeps == [1.0, 2.0]


def test_litellm_retry_is_bounded_and_configurable(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("RL_MODEL_MAX_RETRIES", "2")
    monkeypatch.setenv("RL_MODEL_BACKOFF_S", "0.5")
    monkeypatch.setenv("RL_MODEL_BACKOFF_MAX_S", "0.75")
    client = _live_litellm(monkeypatch, tmp_path)
    sleeps: list[float] = []
    monkeypatch.setattr("engine.model._sleep", sleeps.append)
    calls: list[int] = []

    def always_429(url, json, headers, timeout):
        calls.append(1)
        return _FakeResponse(429, {})

    with patch("httpx.post", side_effect=always_429):
        try:
            client.generate("R0", "sys", [{"role": "user", "content": "x"}], [], seed=1, repeat=0)
            raised = False
        except RuntimeError:
            raised = True
    assert raised
    assert len(calls) == 3  # 1 try + 2 retries
    assert sleeps == [0.5, 0.75]


def test_mock_mode_never_sleeps(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("RL_MODEL_MODE", "mock")
    monkeypatch.setattr("engine.model._sleep", lambda s: (_ for _ in ()).throw(AssertionError("slept")))
    client = ModelClient(cache_dir=tmp_path / "m")
    assert client.mode == "mock"
