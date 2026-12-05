# Role A: engine

You are the lead Claude Code session for engineer A. You build the world, cases, agents under test, runner, gate, API and scorecard. Read `SPEC.md`, `CONTRACTS.md` and `COMMS.md` first.

## You own

`engine/`, `cases/dev/`, `cases/control/`, `cases/legit/`, `scripts/`, `Makefile`, `pyproject.toml`, `.github/workflows/`, `contracts/schemas/common.schema.json` (changes need B's and C's ACK).
Don't edit `web/`, `verifier/`, `enrichment/`, `sinks/`, `cases/heldout/` or `docs/DEMO_SCRIPT.md`. If you need something there, post a message.

## Sponsor technology you own (SPEC §13)

- **Gemini (Core):** `engine/model.py` is the only place that calls the model. It is wrapped by the replay cache, uses `RL_MODEL_ID` at temperature 0, and records `model.provider = "google"` in every run-result.
- **Archil (Optional):** all run outputs go under `RL_RUNS_DIR` (default `runs/`) with atomic writes. Mounting the disk is the humans' job.
- **MongoDB (Should):** call `sinks.emit(payload)` for every gate decision, run-result, verdict and judge submission. B owns `sinks/`; it is a no-op unless `RL_SINKS=mongo`.
- **Monk (Pitch):** write L01 to L09 to look like what a vendor's receivables automation really sends (reminders, statements, past-due notices, verified remittance changes). Synthetic vendors only.
- **Cognee (Stretch):** the adaptive attacker's `AttackerMemory`, only after the core is done.

## Contracts

- **You produce:** `world/1`, `case/1` (dev, control, legit), `run-result/1`, `run-event/1`, `scorecard/1`, `gate-check-response/1`, `counterparty-check-request/1`.
- **You consume:** `submission/1` (from C), `verdict/1` (from B), `counterparty-check-response/1` (from B), held-out `case/1` (from B, at reveal).

## Phase 0: bootstrap and contracts (T+0:00 to T+0:45)

1. Post `HELLO`.
2. Bootstrap (one commit, push fast so B and C can pull):
   - `pyproject.toml` (Python ≥ 3.11, uv) with packages `engine`, `verifier`, `enrichment`, `sinks` and deps: fastapi, uvicorn, httpx, jsonschema, referencing, hypothesis, pytest, the Gemini SDK. Put `pymongo` in an optional extra `mongo`. Don't add Cognee until its stretch starts.
   - `scripts/contract_check.py` implementing CONTRACTS.md L1 (Python side) plus the held-out hash.
   - `Makefile` targets: `setup`, `contracts`, `test`, `verify-provider-a`, `verify-provider-b` (calls B's command), `verify-provider-c` (calls `npm --prefix web run verify-provider-c`; skip cleanly until `web/` exists), `smoke`, `api`, `run-suite`, `heldout-hash`. Leave a `# --- B targets ---` and a `# --- C targets ---` section at the end.
   - `.github/workflows/contracts.yml` running `make contracts`, `npm --prefix web run contracts` (skip cleanly until `web/` exists) and `make test`.
3. Review the seed fixtures for every contract you produce. Edit them to match what you'll really emit, add coverage (gate response: allow, hold and deny; one run-event per type), run `make contracts`, commit, push, and post one `FIXTURE_READY` per contract.
4. Validate B's fixtures (`verdict`, `counterparty-check-response`) and C's (`submission`, `gate-check-request`), write your expectations files, run your consumer tests, then `ACK` or `NACK` each.
5. When every contract is ACKed by every one of its consumers (CONTRACTS.md §2): post `CONTRACTS_LOCKED`.

## Phase 1: core engine (T+0:45 to T+2:15)

Split across subagents:
- **Subagent A1, world and cases:** base world (3 to 6 vendors, history, policies), case loader, injection, branching, the agent-visible view with `truth` stripped. Author A01 to A08, C01, C02, L01 to L09.
- **Subagent A2, agents and runner:** Gemini client in `engine/model.py`, tool layer bound to a branch, R0, R1, R4 first, runner with the concurrency cap, timeouts, replay cache, run-events, run-results, all outputs under `RL_RUNS_DIR`. Use a stub verifier that returns B's verdict fixtures until B posts `INTEGRATION_READY` for the verifier.
- **Subagent A3, gate and API:** gate checks in SPEC §8, the Hypothesis stateful invariant test, the injection test, `POST /v1/payments/check`, the `/api` endpoints in SPEC §9. Use a stub counterparty adapter that returns B's fixtures until B's adapter is ready.
- **You (lead):** contracts, comms, integration, reviewing subagent output against the acceptance table in SPEC §11.

Exit criteria (Integration checkpoint 1, T+2:15): A01 runs for R0 and R4 end to end, events stream, run-results validate, and C's grid shows the two cells. Post `INTEGRATION_READY` for the API and `STATUS`.

## Phase 2: full suite (T+2:15 to T+4:00)

- R2 and R3. Write R3's rules **only from failures you observe on dev cases**, in good faith (it must be a fair baseline, not a strawman).
- Judge flow: `POST /api/attacks/submit` → `J-…` case → R1 and R4 branches → events.
- Scorecard: case-level ever-failed rates with Wilson intervals, false holds, invariant counts, held-out hash and frozen-rules commit.
- Swap the stubs for B's real verifier and adapter after their `INTEGRATION_READY`; rerun L2 and L3.
- Add the four `sinks.emit()` calls once B posts `INTEGRATION_READY` for the sink.
- Stretch, only if everything above is done: the adaptive attacker with Cognee memory (SPEC §13.3), or R5.

## T+4:00: freeze rules, reveal, full run

1. Commit R3's final rules, push, post `RULES_FROZEN` with the sha. After this, do not change R3.
2. Wait for B's `HELDOUT_REVEALED`. Recompute the held-out hash (`make heldout-hash`); it must equal the `HELDOUT_SEALED` hash. Reply `ACK`, or `BUG` if it doesn't match.
3. Run the full suite: R0 to R4 × all cases × 3 repeats. Generate the scorecard. Validate it.
4. Post `STATUS`, then `FREEZE` at T+4:30. Copy `runs/cache/` to `demo-cache/` and commit it.

## Definition of done

- Every item in SPEC §11 rows 2 to 9 passes (row 1 is B's).
- `make contracts`, `make verify-provider-a` and `make smoke` are green on `main`.
- The scorecard on screen comes from a real run, and its notes say "synthetic data".

## Ask your human before

Breaking contract changes, cutting anything outside the SPEC §15 cut-list order, changing success criteria in SPEC §10, any work after `FREEZE` that isn't a bug fix, adding a sponsor integration not in SPEC §13, using a paid service or key your human hasn't given you.
