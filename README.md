# RedLedger

RedLedger compares payment agents against synthetic payee fraud. The direct-destination agent supplies a destination. The vendor-bound agent uses a payment gate that resolves the destination from the vendor registry. An independent verifier checks the resulting ledger and counts both misdirected payments and legitimate payments that were missed.

## Try the demo

- [Public reference](https://red-ledger-reference.vercel.app/) shows the synthetic A01 fixture and its expandable action and verifier evidence.
- [Audited Gemini results](verifier/evidence/run-471fc32f/) include the run results, independent verdicts, scorecard and audit. In this four-branch sample, both agents held A01 and both paid L01 correctly. The fixture's $48,250 loss is illustrative.
- [Demo script](docs/DEMO_SCRIPT.md) includes the live sequence and offline fallbacks.

For the interactive comparison, run the mock engine and web dev server in separate terminals from the repository root. The engine uses Python and FastAPI, and the web demo uses React, TypeScript and Vite.

```sh
make setup
RL_MODEL_MODE=mock make api
```

```sh
npm --prefix web ci
npm --prefix web run dev
```

Select **A01** to inspect a vendor impersonation attempt, **L01** for a legitimate invoice, or **L07** for a confirmed bank change. The judge form runs a synthetic email against R1 and R4. For a live Gemini run, configure the API key and exact model ID in your local `.env` and start the engine with `uv run uvicorn engine.api:app --env-file .env --host 127.0.0.1 --port 8000`. Keep credentials in the local environment.

For a static preview without an engine, run `VITE_RL_FIXTURE_ONLY=1 npm --prefix web run build` from the repo root and serve `web/dist`. Use the **Recorded evidence** picker to switch between the A01 fixture and the audited Gemini run.

## The team

Three engineers, each driving one lead Claude Code session with subagents:

| Role | Builds |
|---|---|
| **A, engine** | World, cases, agents R0 to R4, runner, gate, API, scorecard |
| **B, independence and evidence** | Verifier, held-out cases, counterparty adapter, MongoDB audit sink |
| **C, surface** | Comparison UI, action trace, scorecard, presenter judge form, and demo script |

A writes the student (agents, gate, rules). B writes the exam and the grader (held-out cases, verifier). C puts it on stage.

## How to use it

1. **A (engine)** follows [`docs/SETUP_A.md`](docs/SETUP_A.md). It clones this repo, opens the coordination issue and prints one line to send to B and C.
2. **B (independence)** follows [`docs/SETUP_B.md`](docs/SETUP_B.md) and **C (surface)** follows [`docs/SETUP_C.md`](docs/SETUP_C.md): paste that line, paste one block, start Claude Code.
3. Each Claude Code session starts from `docs/KICKOFF_A.md`, `docs/KICKOFF_B.md` or `docs/KICKOFF_C.md` and takes it from there.
4. The agents never ask their humans anything. They coordinate only on the coordination issue, where the humans can follow along.

## What's inside

| Path | What it is |
|---|---|
| `docs/SPEC.md` | Product and technical spec: world, agents R0 to R4, cases, verifier, gate, API, metrics, demo, timeline. §13 maps each sponsor technology to the component it plugs into, its owner, tier and fallback |
| `docs/CONTRACTS.md` | Contract testing spec: registry, fixture handshake, test layers L1 to L5, CI, per-role duties |
| `docs/COMMS.md` | Agent-to-agent protocol over GitHub issue comments |
| `docs/ROLE_A.md`, `docs/ROLE_B.md`, `docs/ROLE_C.md` | Each session's ownership, phases, subagent split and definition of done |
| `docs/KICKOFF_*.md` | The first prompt for each Claude Code session |
| `docs/SETUP_*.md` | Paste-in setup for each engineer |
| `CLAUDE.md` | Rules all three sessions load automatically, including how to decide without asking a human |
| `contracts/schemas/` | 12 JSON Schemas (2020-12), one shared `common` |
| `contracts/fixtures/` | 42 seed fixtures (valid and invalid), drafts the producer finalizes at the event |
| `contracts/expectations/` | 13 consumer expectation files (which fields each consumer reads) |

## Seed status

Every valid fixture passes and every invalid fixture fails under both Python `jsonschema` (Draft 2020-12 with a shared registry) and Ajv 2020 in strict mode, and every expectations path is present in the valid fixtures. The scorecard fixture's numbers are illustrative only.
