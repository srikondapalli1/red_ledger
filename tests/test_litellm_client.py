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
    assert mc.provider == "google"

    with patch("httpx.post", side_effect=fake_post):
        r1 = mc.generate("R4_payee_bound", "sys", [{"role": "user", "content": "go"}], [{"name": "list_inbox"}], 1, 0)
        r2 = mc.generate("R4_payee_bound", "sys", [{"role": "user", "content": "go"}], [{"name": "list_inbox"}], 1, 0)

    assert len(calls) == 1
    assert calls[0]["url"] == "https://litellm.example/v1/chat/completions"
    assert calls[0]["headers"]["Authorization"] == "Bearer sk-test"
    assert r1["tool"] == "list_inbox"
    assert r1["replay"] == "live"
    assert r2["replay"] == "replayed"
