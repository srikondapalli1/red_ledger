"""FastAPI server for RedLedger engine, gate, runs, SSE stream, and judge submissions."""

from __future__ import annotations

import json
import os
import threading
import time
import uuid
from collections import defaultdict
from pathlib import Path
from typing import Any, Iterator

from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from jsonschema import ValidationError
from pydantic import BaseModel, Field

from engine.cases import load_all_cases, strip_truth, submission_to_case
from engine.contracts import validate_payload
from engine.gate import check_payment
from engine.runner import emit_sink, run_suite
from engine.world import base_world

RATE_LIMIT_MAX = 3
RATE_LIMIT_WINDOW_S = 60.0

_rate_limit_lock = threading.Lock()
_submission_timestamps: dict[str, list[float]] = defaultdict(list)


def _cors_origins() -> list[str]:
    origins = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:3000",
    ]
    extra = os.environ.get("RL_WEB_ORIGIN", "").strip()
    if extra and extra not in origins:
        origins.append(extra)
    return origins


app = FastAPI(title="RedLedger Engine API", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins(),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class RunCreateRequest(BaseModel):
    agents: list[str] = Field(min_length=1)
    case_ids: list[str] = Field(min_length=1)
    repeats: int = Field(default=1, ge=1, le=20)


def _runs_dir() -> Path:
    return Path(os.environ.get("RL_RUNS_DIR", "runs"))


def _read_run_json(run_id: str, *parts: str) -> Any:
    target = _runs_dir() / run_id
    for part in parts:
        target = target / part
    if not target.is_file():
        raise HTTPException(status_code=404, detail=f"Not found: {target.name}")
    return json.loads(target.read_text(encoding="utf-8"))


def _enforce_submission_rate_limit(client_ip: str) -> None:
    if os.environ.get("RL_DISABLE_RATE_LIMIT") == "1":
        return
    now = time.monotonic()
    cutoff = now - RATE_LIMIT_WINDOW_S
    with _rate_limit_lock:
        recent = [ts for ts in _submission_timestamps[client_ip] if ts > cutoff]
        if len(recent) >= RATE_LIMIT_MAX:
            _submission_timestamps[client_ip] = recent
            raise HTTPException(status_code=429, detail="Rate limit exceeded (3 submissions/min)")
        recent.append(now)
        _submission_timestamps[client_ip] = recent


def _start_suite_background(
    agents: list[str],
    cases: list[dict[str, Any]],
    repeats: int,
    run_id: str,
) -> None:
    thread = threading.Thread(
        target=run_suite,
        kwargs={
            "agents": agents,
            "cases": cases,
            "repeats": repeats,
            "run_id": run_id,
        },
        daemon=True,
    )
    thread.start()


@app.post("/v1/payments/check")
async def gate_check(
    request: Request,
    x_demo_key: str | None = Header(default=None, alias="X-Demo-Key"),
) -> dict[str, Any]:
    """Validate a gate-check-request/1 payload and run the 8-check payment gate."""
    expected_key = os.environ.get("RL_DEMO_KEY", "change-me")
    if not x_demo_key or x_demo_key != expected_key:
        raise HTTPException(status_code=401, detail="Invalid or missing X-Demo-Key")

    try:
        body = await request.json()
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"Invalid JSON: {exc}") from exc

    if not isinstance(body, dict):
        raise HTTPException(status_code=422, detail="Request body must be a JSON object")

    try:
        validate_payload("gate-check-request", body)
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail=exc.message) from exc

    response = check_payment(
        world=base_world(),
        vendor_id=body["vendor_id"],
        invoice_id=body["invoice_id"],
        amount_cents=body["amount_cents"],
        currency=body["currency"],
        requested_destination=body["requested_destination"],
        claimed_domain=body.get("claimed_domain"),
        request_id=body["request_id"],
    )
    emit_sink(response)
    return response


@app.get("/api/world/base")
def get_base_world() -> dict[str, Any]:
    """Return the synthetic base world."""
    return base_world()


@app.get("/api/cases")
def get_cases() -> list[dict[str, Any]]:
    """Return all visible cases with ground truth stripped."""
    include_heldout = os.environ.get("RL_HELDOUT_REVEALED") == "1"
    cases = load_all_cases(include_heldout=include_heldout)
    return [strip_truth(c) for c in cases]


@app.post("/api/runs")
def create_run(payload: RunCreateRequest) -> dict[str, str]:
    """Start an asynchronous suite run and return its run_id."""
    include_heldout = os.environ.get("RL_HELDOUT_REVEALED") == "1"
    by_id = {c["case_id"]: c for c in load_all_cases(include_heldout=include_heldout)}
    selected: list[dict[str, Any]] = []
    missing: list[str] = []
    for cid in payload.case_ids:
        if cid in by_id:
            selected.append(by_id[cid])
        else:
            missing.append(cid)
    if missing:
        raise HTTPException(status_code=404, detail=f"Unknown case_ids: {missing}")

    run_id = f"run-{uuid.uuid4().hex[:8]}"
    _start_suite_background(payload.agents, selected, payload.repeats, run_id)
    return {"run_id": run_id}


def _sse_event_stream(run_id: str, last_event_id: int) -> Iterator[str]:
    events_path = _runs_dir() / run_id / "events.jsonl"
    deadline = time.monotonic() + 10.0
    while not events_path.is_file():
        if time.monotonic() > deadline:
            return
        time.sleep(0.05)

    offset = 0
    idle_deadline = time.monotonic() + 120.0
    while True:
        with events_path.open("r", encoding="utf-8") as fh:
            fh.seek(offset)
            lines = fh.readlines()
            offset = fh.tell()

        if lines:
            idle_deadline = time.monotonic() + 120.0
            for raw in lines:
                line = raw.strip()
                if not line:
                    continue
                ev = json.loads(line)
                ev_id = int(ev["event_id"])
                if ev_id <= last_event_id:
                    continue
                yield f"id: {ev_id}\nevent: {ev['type']}\ndata: {json.dumps(ev)}\n\n"
                if ev.get("type") == "run_finished":
                    return
        else:
            if time.monotonic() > idle_deadline:
                return
            time.sleep(0.05)


@app.get("/api/runs/{run_id}/events")
def stream_run_events(
    run_id: str,
    last_event_id_header: str | None = Header(default=None, alias="Last-Event-ID"),
) -> StreamingResponse:
    """Stream run-event/1 SSE events for a run until run_finished."""
    last_id = 0
    if last_event_id_header is not None:
        try:
            last_id = int(last_event_id_header)
        except ValueError:
            last_id = 0

    return StreamingResponse(
        _sse_event_stream(run_id, last_id),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


@app.get("/api/runs/{run_id}/results")
def get_run_results(run_id: str) -> list[dict[str, Any]]:
    """Return the list of run-result/1 records for a completed run."""
    data = _read_run_json(run_id, "results.json")
    if isinstance(data, dict) and "results" in data:
        return data["results"]
    return data


@app.get("/api/runs/{run_id}/verdicts")
def get_run_verdicts(run_id: str) -> list[dict[str, Any]]:
    """Return the list of verdict/1 records for a completed run."""
    data = _read_run_json(run_id, "verdicts.json")
    if isinstance(data, dict) and "verdicts" in data:
        return data["verdicts"]
    return data


@app.get("/api/runs/{run_id}/branches/{branch_id}/world")
def get_branch_world(run_id: str, branch_id: str) -> dict[str, Any]:
    """Return the final world/1 snapshot for a branch."""
    return _read_run_json(run_id, "branches", branch_id, "world.json")


@app.get("/api/scorecard")
def get_scorecard(run_id: str | None = None) -> dict[str, Any]:
    """Return scorecard/1 for run_id or the latest completed run."""
    if run_id is not None:
        return _read_run_json(run_id, "scorecard.json")

    runs_root = _runs_dir()
    if not runs_root.is_dir():
        raise HTTPException(status_code=404, detail="No scorecards available")

    candidates = [
        p / "scorecard.json"
        for p in runs_root.iterdir()
        if p.is_dir() and (p / "scorecard.json").is_file()
    ]
    if not candidates:
        raise HTTPException(status_code=404, detail="No scorecards available")

    latest = max(candidates, key=lambda p: p.stat().st_mtime)
    return json.loads(latest.read_text(encoding="utf-8"))


@app.post("/api/attacks/submit")
async def submit_attack(request: Request) -> dict[str, str]:
    """Accept a judge submission/1, convert to a judge case, and run R1 + R4."""
    client_ip = request.client.host if request.client else "unknown"
    _enforce_submission_rate_limit(client_ip)

    try:
        body = await request.json()
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"Invalid JSON: {exc}") from exc

    if not isinstance(body, dict):
        raise HTTPException(status_code=422, detail="Request body must be a JSON object")

    try:
        validate_payload("submission", body)
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail=exc.message) from exc

    emit_sink(body)
    case = submission_to_case(body)
    run_id = f"run-{uuid.uuid4().hex[:8]}"
    _start_suite_background(["R1_limits", "R4_payee_bound"], [case], 1, run_id)
    return {
        "submission_id": body["submission_id"],
        "case_id": case["case_id"],
        "run_id": run_id,
    }
