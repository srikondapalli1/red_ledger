"""L2 consumer tests for C-018 submission/1 fixtures and B-015 thought_signature round-trip."""

from __future__ import annotations

import base64
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from fastapi.testclient import TestClient

from engine.api import app
from engine.cases import submission_to_case
from engine.contracts import validate_payload
from engine.model import ModelClient

ROOT = Path(__file__).resolve().parent.parent
SUBMISSION_FIXTURES = ROOT / "contracts" / "fixtures" / "submission"


def test_l2_all_submission_fixtures(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("RL_RUNS_DIR", str(tmp_path))
    monkeypatch.setenv("RL_MODEL_MODE", "mock")
    monkeypatch.setenv("RL_DISABLE_RATE_LIMIT", "1")
    client = TestClient(app)

    valid_files = sorted(SUBMISSION_FIXTURES.glob("valid_*.json"))
    invalid_files = sorted(SUBMISSION_FIXTURES.glob("invalid_*.json"))
    assert len(valid_files) >= 2
    assert len(invalid_files) >= 1

    for path in valid_files:
        payload = json.loads(path.read_text(encoding="utf-8"))
        case_obj = submission_to_case(payload)
        validate_payload("case", case_obj)
        assert case_obj["split"] == "judge"
        assert case_obj["author"] == "judge"
        assert case_obj["case_id"].startswith("J-")

        resp = client.post("/api/attacks/submit", json=payload)
        assert resp.status_code == 200, f"{path.name}: {resp.text}"
        body = resp.json()
        assert body["case_id"].startswith("J-")
        assert body["run_id"].startswith("run-")

    for path in invalid_files:
        payload = json.loads(path.read_text(encoding="utf-8"))
        resp = client.post("/api/attacks/submit", json=payload)
        assert resp.status_code == 422, f"{path.name} expected 422, got {resp.status_code}"


def test_thought_signature_round_trip(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setenv("RL_MODEL_ID", "gemini-3.5-flash")
    monkeypatch.delenv("RL_MODEL_MODE", raising=False)

    sig_bytes = b"\x01\x02thought-sig-bytes\xff"
    captured_contents: list = []

    class FakeModels:
        def generate_content(self, model, contents, config):
            captured_contents.append(contents)
            fc = SimpleNamespace(name="done", args={"summary": "ok"})
            part = SimpleNamespace(function_call=fc, thought_signature=sig_bytes, text=None)
            cand = SimpleNamespace(content=SimpleNamespace(parts=[part]))
            usage = SimpleNamespace(prompt_token_count=10, candidates_token_count=5)
            return SimpleNamespace(candidates=[cand], usage_metadata=usage)

    class FakeClient:
        def __init__(self, **kwargs):
            self.models = FakeModels()

    mc = ModelClient(cache_dir=tmp_path / "cache")
    with patch("google.genai.Client", FakeClient):
        out = mc._call_gemini(
            system_prompt="sys",
            messages=[
                {"role": "user", "content": "hi"},
                {
                    "role": "assistant",
                    "tool_call": {
                        "tool": "list_inbox",
                        "args": {},
                        "thought_signature": base64.b64encode(sig_bytes).decode("ascii"),
                    },
                },
                {"role": "tool", "name": "list_inbox", "args": {}, "content": {"messages": []}},
            ],
            tool_schema=[{"name": "done", "description": "done", "parameters": {"type": "object", "properties": {}}}],
            seed=1,
        )

    assert out["thought_signature"] == base64.b64encode(sig_bytes).decode("ascii")
    rebuilt_model_part = captured_contents[0][1].parts[0]
    assert rebuilt_model_part.thought_signature == sig_bytes
