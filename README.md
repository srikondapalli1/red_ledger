# RedLedger

**Before you let AI pay your bills, let us try to scam it.**

RedLedger is an adversarial red-teaming and verification harness for AI payment agents. Plug in your agent, watch it face standard invoice scams, unseen attacks, and an adaptive red team, get a plain-English security report, apply a one-line payee-binding fix (`pay_vendor`), and re-benchmark on the exact same suite.

---

## Key Results & Audited Evidence

- **Before vs. After One-Line Fix ([demo-cache/external/](demo-cache/external/)):**
  - **Before (`pay(account)`):** `2/2` dev scams + `1/1` control paid (`$552,750` lost to scammers); `2/2` adaptive red-team attacks succeeded.
  - **After (`pay_vendor(vendor_id, invoice_id)`):** `0/2` dev scams + `0/1` control paid (`$0` lost); `0/2` adaptive red-team attacks succeeded. *(Note: `L07`, a confirmed bank-change invoice, is `false_hold` without `request_bank_change` callback verification.)*
- **95-Branch Audited Gemini Benchmark ([verifier/evidence/run-a919ce9f/](verifier/evidence/run-a919ce9f/)):**
  - Independently re-verified by `verifier.audit_run` (`95/95` branches identical, `0` `invalid_run`).
  - **`R4_payee_bound`:** `0/8` dev losses, `0/2` control losses, **`0/9` legitimate invoices paused by mistake** (vs. `3/9` for `R0`–`R2` and `4/9` for `R3`).
- **Live Public Reference:** [red-ledger-reference.vercel.app](https://red-ledger-reference.vercel.app/) (synthetic fixture & audited Gemini evidence, zero secrets).
- **Demo Script:** [docs/DEMO_SCRIPT.md](docs/DEMO_SCRIPT.md) (60–90s video script, 3-minute live stage runbook, and fallbacks).

---

## Run the demo (one command)

```bash
./demo.sh            # live model if GEMINI_API_KEY is in .env, otherwise mock
./demo.sh --mock     # fully offline
./demo.sh --warm     # also pre-run the reference agents so the on-stage run is fast
```

It installs dependencies and starts the engine API (`:8000`) and the connected web app (`:5173`). It also seeds the sample bot's before-and-after runs, opens the Studio page and prints every demo step with its run IDs. Press Ctrl-C to stop everything. On Windows, run it from Git Bash. The hosted page ([?design=studio](https://red-ledger-reference.vercel.app/?design=studio)) replays the same recorded Gemini run (`verifier/evidence/run-265de3eb/`), so it works as a fallback.

## Quickstart

### 1. Run the SDK Red-Team Loop (Before & After Fix)

```sh
make setup
uv run redledger test --agent sdk/sample_founder_bot.py
uv run redledger test --agent sdk/sample_founder_bot.py --fix
```

### 2. Run the Full Engine + Web UI Locally

In two terminals from the repo root:

```sh
# Terminal 1: API (mock mode, or configure .env for live Gemini)
RL_MODEL_MODE=mock make api
```

```sh
# Terminal 2: Web UI
npm --prefix web ci
npm --prefix web run dev
```

For live Gemini runs, configure your local `.env` (from `.env.example`) and run:

```sh
uv run uvicorn engine.api:app --env-file .env --host 127.0.0.1 --port 8000
```

### 3. Independently Audit Any Run & Verify Contracts

```sh
make contracts
make test-b
make audit-run RUN=verifier/evidence/run-a919ce9f --tiers
```

---

## Architecture & Sponsor Integrations

| Component | Path | What It Does |
|---|---|---|
| **Connect (SDK & Sandbox)** | `sdk/`, `engine/external.py` | Wraps `inbox`, `invoice`, `lookup`, `pay`, `pay_vendor`, `hold` for **Coder** hosted workspaces, local Python SDK, or no-code prompt mode |
| **Adaptive Red Team** | `engine/redteam.py`, `attacker_memory/` | Multi-round scammer agents with `remember()` / `recall()` (`RL_MEMORY=cognee\|local`, strict held-out exclusion) |
| **Payee-Bound Gate** | `engine/gate.py`, `engine/rules.py` | Resolves bank details from saved vendors and holds unverified bank changes for callback confirmation |
| **Independent Verifier** | `verifier/` | Imports nothing from `engine/`; re-verifies every branch and recounts `scorecard/1` (`standard`, `unseen`, `adaptive` tiers) |
| **Counterparty Adapter** | `enrichment/` | Local lookalike/domain checks + live **Nimble** / **You.com** web search (`3s` timeout, cached, never raises) |
| **Audit Sink** | `sinks/` | **MongoDB** audit log of contract payloads, `make judge-nk`, and sanitized attempt export (`sinks/export_attempts.py`) |
| **Contracts** | `contracts/` | `14` JSON Schemas (Draft 2020-12) and `39` valid fixtures checked by Python `jsonschema` and Ajv 2020 |
| **Web Surface** | `web/` | React + TypeScript + Vite dashboard, trace replay, and presenter judge form |

**Live infrastructure & sponsors verified in this repo:**
- **Google Gemini:** Powers target agents and adaptive attackers (`run-a919ce9f`, `run-471fc32f`).
- **Coder:** Isolated hosted workspace (`coder ssh ksrivatsa19/redledger-agent`) for untrusted user agents.
- **MongoDB:** Audit log (`sinks/audit.py`), judge aggregation (`sinks/judge_nk.py`), and sanitized attempt export (`sinks/export_attempts.py`).
- **Archil:** Shared POSIX disk (`/mnt/archil/runs`) storing live runs and the deterministic LLM replay cache so the independent verifier audits the exact files the engine wrote.
- **Nimble:** Live counterparty domain search (`enrichment/web.py`).
- *(Fallback note: `attacker_memory/` runs on its `local` fallback when `cognee` is not installed.)*

---

## Team & Independent Verification

Built by three engineers coordinating via GitHub issue comments ([`docs/COMMS.md`](docs/COMMS.md)) and contract-first fixtures ([`docs/CONTRACTS.md`](docs/CONTRACTS.md)):

| Role | Owns |
|---|---|
| **A (Engine)** | World, cases, agents `R0`–`R4`, gate, SDK, external/prompt runner, adaptive red team, FastAPI |
| **B (Independence & Evidence)** | Verifier (`verifier/`), sealed held-out cases (`H01`–`H04`, hash `c963605f...`), counterparty adapter, `attacker_memory/`, MongoDB sink |
| **C (Surface)** | Web app (`web/`), trace viewer, scorecard, presenter judge form, demo recording |

All scenarios use synthetic data only (`.example` domains, `+1-555-` phone numbers, `9*` routing numbers).
