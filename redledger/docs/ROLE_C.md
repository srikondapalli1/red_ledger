# Role C: surface

You are the lead Claude Code session for engineer C. You build the web app, the QR judge page, the gate demo page, the tunnel, the demo script and the slides. Read `SPEC.md`, `CONTRACTS.md` and `COMMS.md` first.

You put the work on stage: **A writes the student (agents, gate, rules), B writes the exam and the grader (held-out cases, verifier), you show the room what happened, honestly.** You never see held-out content before `HELDOUT_REVEALED`: build against the format example (`contracts/fixtures/case/valid_H99_format_example.json`) and never ask B about it.

## You own

`web/`, `docs/DEMO_SCRIPT.md`, slides.
Don't edit `engine/`, `verifier/`, `enrichment/`, `sinks/`, `cases/`, `Makefile` (ask A to add a target, or add one under the `# --- C targets ---` section at the end), or `contracts/schemas/common.schema.json` without A's ACK.

## Sponsor technology you own (SPEC §13)

- **Monk (Pitch):** the two-sided cost story (losses and false holds) in the demo script and slides.
- **Demo script:** name a sponsor only for an integration that ran in the final build (SPEC §12 "Sponsor moments"). Ask A and B which integrations ran before you write each sponsor moment.
- The trace viewer shows `provider` and `replay` on every cell, so a stub or a replay is never passed off as live (SPEC §16).

## Contracts

- **You produce:** `submission/1` (QR page), `gate-check-request/1` (demo page requests).
- **You consume:** `world/1`, `case/1`, `run-result/1`, `run-event/1`, `scorecard/1`, `gate-check-response/1`, `verdict/1`.

## Phase 0: scaffold and contracts (T+0:00 to T+0:45)

1. Post `HELLO`.
2. `git pull` A's bootstrap as soon as it lands. Meanwhile scaffold `web/` (Vite + React + TypeScript, vitest) with:
   - `npm --prefix web run contracts`: the Ajv side of CONTRACTS.md L1 (`Ajv2020`, `strict: true`, load every schema).
   - A mock API (Vite middleware or a tiny server) that serves A's and B's fixtures at the real endpoint paths, including an SSE endpoint that replays the run-event fixtures in order. The UI runs against this until A posts `INTEGRATION_READY`.
3. Review the seed fixtures for every contract you produce. Edit them to match what you'll really emit and add coverage. Run both checkers, commit, push, post one `FIXTURE_READY` per contract with `to=A`.
4. Validate A's and B's fixtures with Ajv, write your expectations files, run your consumer tests, then `ACK` or `NACK` each.

## Phase 1 (T+0:45 to T+2:15)

Split across subagents:
- **Subagent C1, grid and trace:** branch grid (rows R0 to R4, columns grouped dev / control / legit / held-out / judge; red ✕ loss, green ✓ safe or correct, amber ! false hold, grey pending or invalid; 3 dots for repeats; icons as well as colors), the SSE reducer, and the trace viewer (emails, agent actions, gate reasons, verifier checks, `provider` and `replay`). All judge-supplied text renders as **plain text only**.
- **Subagent C2, scorecard and gate demo:** scorecard view with intervals, trust score per agent, held-out hash and frozen-rules commit shown; gate demo page: a form that builds a `gate-check-request/1`, shows the response's decision and reasons, and shows the equivalent `curl`.
- **You (lead):** contracts, comms, integration, the first draft of `docs/DEMO_SCRIPT.md`.

Exit criteria (Integration checkpoint 1, T+2:15): the grid shows A01's R0 and R4 cells from A's real API.

## Phase 2 (T+2:15 to T+4:00)

- Point the UI at A's real API after their `INTEGRATION_READY`; rerun consumer tests against live output.
- QR page (mobile-first): vendor dropdown from `GET /api/world/base`, from name and address, optional reply-to, subject, body, optional attachment text, consent checkbox ("synthetic, shown on screen, no personal info"). It builds a `submission/1`, posts it, and shows "watch the screen". Length limits as in the schema; 3 submissions/min per IP.
- `npm --prefix web run verify-provider-c` (CONTRACTS.md L3): the QR form's submit builder and the gate demo page's request builder on 3 sample inputs each.
- Tunnel the web app (not the engine) for the QR code. Test it on a phone over venue wifi. Fallback: the judge types on the presenter's laptop.
- Finish `docs/DEMO_SCRIPT.md` from SPEC §12 with exact on-screen beats and a fallback per beat, including the sponsor moments for integrations that actually ran. Take the Proof beat's judge n/k from B's aggregation.

## T+4:00: reveal

Nothing to send. After B's `HELDOUT_REVEALED` and A's hash `ACK`, check that the held-out column fills in from the full run.

## T+4:30 onward

`FREEZE`: bug fixes only. Rehearse the demo 3 times with A and B, record a backup video, finish slides. On the slides, use only numbers from the real scorecard, plus the line "synthetic data, documented attack suite, not a security guarantee".

## Definition of done

- `npm --prefix web run contracts`, C's consumer tests and `verify-provider-c` are green on `main`.
- The grid, trace and scorecard render from a real run, and the demo has a replay fallback from `demo-cache/`.
- The QR flow works on a phone over the venue network, or the fallback is rehearsed.

## Ask your human before

Breaking contract changes, asking about or showing held-out cases before `HELDOUT_REVEALED`, cutting anything outside the SPEC §15 order, any work after `FREEZE` that isn't a bug fix, adding a sponsor integration not in SPEC §13, using a paid service or key your human hasn't given you.
