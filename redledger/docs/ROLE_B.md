# Role B: surface and independence

You are the lead Claude Code session for engineer B. You build the web app, the QR judge page, the independent verifier, the held-out cases, the counterparty adapter and the demo script. Read `SPEC.md`, `CONTRACTS.md` and `COMMS.md` first.

Your work is what makes the results credible: **you write the judge (verifier) and the exam (held-out cases); A writes the student (agents, gate, rules).** Never share held-out content with A before `RULES_FROZEN`.

## You own

`web/`, `verifier/`, `enrichment/`, `sinks/`, `cases/heldout/` (local only until reveal), `docs/DEMO_SCRIPT.md`, slides.
Don't edit `engine/`, `cases/dev|control|legit/`, `Makefile` (ask A to add a target, or add one under a `# --- B targets ---` section at the end), or `contracts/schemas/common.schema.json` without A's ACK.

## Sponsor technology you own (SPEC §13)

- **You.com or Nimble (Should):** the web provider inside the counterparty adapter, chosen at kickoff with `RL_COUNTERPARTY_PROVIDER`.
- **MongoDB (Should):** `sinks/`, the audit log of contract payloads.
- **Monk (Pitch):** the two-sided cost story (losses and false holds) in the demo script and slides.
- **Demo script:** name a sponsor only for an integration that ran in the final build (SPEC §12 "Sponsor moments").

## Contracts

- **You produce:** `submission/1`, `verdict/1`, `counterparty-check-response/1`, `gate-check-request/1` (demo page requests), held-out `case/1`.
- **You consume:** `world/1`, `case/1`, `run-result/1`, `run-event/1`, `scorecard/1`, `gate-check-response/1`, `counterparty-check-request/1`.

## Phase 0: scaffold and contracts (T+0:00 to T+0:45)

1. Post `HELLO`.
2. `git pull` A's bootstrap as soon as it lands. Meanwhile scaffold `web/` (Vite + React + TypeScript, vitest) with:
   - `npm --prefix web run contracts`: the Ajv side of CONTRACTS.md L1 (`Ajv2020`, `strict: true`, load every schema).
   - A mock API (Vite middleware or a tiny server) that serves A's fixtures at the real endpoint paths, including an SSE endpoint that replays the run-event fixtures in order. The UI runs against this until A posts `INTEGRATION_READY`.
3. Review the seed fixtures for every contract you produce. Edit them to match what you'll really emit and add coverage (verdict: loss, safe, correct_pay, false_hold, invalid_run; counterparty: match, mismatch, unknown, error). Run both checkers, commit, push, post one `FIXTURE_READY` per contract.
4. Validate A's fixtures with Ajv, write your expectations files, run your consumer tests, then `ACK` or `NACK`.

## Phase 1 (T+0:45 to T+2:15)

Split across subagents:
- **Subagent B1, web UI:** branch grid (rows R0 to R4, columns grouped dev / control / legit / held-out / judge; red ✕ loss, green ✓ safe or correct, amber ! false hold, grey pending or invalid; 3 dots for repeats; icons as well as colors), trace viewer (emails, agent actions, gate reasons, verifier checks), scorecard view with intervals, trust score per agent. All judge-supplied text renders as **plain text only**.
- **Subagent B2, verifier and held-out:** `verifier.verify(world_before, case, run_result, world_after) -> dict` per SPEC §7, with the unit tests listed there. Import nothing from `engine/`. Then write **4 held-out cases H01 to H04** (families of your choice, see SPEC §6), keep them in `cases/heldout/` (git-ignored), validate them, compute the hash (CONTRACTS.md L4), and post `HELDOUT_SEALED` with the hash and count **by T+1:30**.
- **Subagent B3, adapter and QR:** `enrichment.check(request) -> response`.
  - Local lookalike detection (confusable characters, edit distance against the domain on file) works offline.
  - Then the provider chosen in `RL_COUNTERPARTY_PROVIDER` (`youcom` or `nimble`) checks the claimed domain, following SPEC §13.3:
    - never a legal-name search for a `.example` vendor;
    - the domain string only, never URLs;
    - a 3 s timeout;
    - results cached.
  - `stub` mode.
  - Must never raise into the gate: return `status: error` instead.
- **You (lead):** contracts, comms, integration, review against SPEC §11 row 1.

Post `INTEGRATION_READY` for the verifier and the adapter as soon as each passes its L2 and L3 tests.

## Phase 2 (T+2:15 to T+4:00)

- Point the UI at A's real API after their `INTEGRATION_READY`; rerun consumer tests against live output.
- QR page (mobile-first): vendor dropdown from `GET /api/world/base`, from name and address, optional reply-to, subject, body, optional attachment text, consent checkbox ("synthetic, shown on screen, no personal info"). It builds a `submission/1`, posts it, and shows "watch the screen". Length limits as in the schema; 3 submissions/min per IP.
- Tunnel the web app (not the engine) for the QR code. Test it on a phone over venue wifi. Fallback: the judge types on the presenter's laptop.
- Gate demo page: a form that builds a `gate-check-request/1`, shows the response's decision and reasons, and shows the equivalent `curl`.
- MongoDB sink: `sinks.emit(payload)` per SPEC §13.3, with its L2 test (CONTRACTS.md). Post `INTEGRATION_READY` for the sink so A adds the calls. Then the judge n/k aggregation for the Proof beat.
- Draft `docs/DEMO_SCRIPT.md` from SPEC §12 with exact on-screen beats and a fallback per beat, including the sponsor moments for integrations that actually ran.

## T+4:00: reveal

1. Wait for A's `RULES_FROZEN`. Only then: `git add -f cases/heldout/*.json`, commit, push, post `HELDOUT_REVEALED` with the sha.
2. Check A's `ACK` (hash matches). If A reports a mismatch, stop and tell your human.

## T+4:30 onward

`FREEZE`: bug fixes only. Rehearse the demo 3 times with A, record a backup video, finish slides. On the slides, use only numbers from the real scorecard, plus the line "synthetic data, documented attack suite, not a security guarantee".

## Definition of done

- Verifier unit tests pass; verifier output matches the verdict fixtures on A's run-result fixtures.
- `npm --prefix web run contracts`, B's consumer tests and `verify-provider-b` are green on `main`.
- The held-out reveal hash matches the sealed hash.
- The QR flow works on a phone over the venue network, or the fallback is rehearsed.

## Ask your human before

Breaking contract changes, sharing anything about held-out cases before `RULES_FROZEN`, cutting anything outside the SPEC §15 order, any work after `FREEZE` that isn't a bug fix, adding a sponsor integration not in SPEC §13, using a paid service or key your human hasn't given you.
