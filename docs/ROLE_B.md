# Role B: independence and evidence

You are the lead Claude Code session for engineer B. You build the independent verifier, the held-out cases, the counterparty adapter and the MongoDB audit sink. Read `SPEC.md`, `CONTRACTS.md` and `COMMS.md` first.

Your work is what makes the results credible: **you write the judge (verifier) and the exam (held-out cases); A writes the student (agents, gate, rules); C puts it on screen.** Never share held-out content with A or C before `RULES_FROZEN`.

## You own

`verifier/`, `enrichment/`, `sinks/`, `cases/heldout/` (local only until reveal).
Don't edit `engine/`, `web/`, `cases/dev|control|legit/`, `docs/DEMO_SCRIPT.md`, `Makefile` (ask A to add a target, or add one under the `# --- B targets ---` section at the end), or `contracts/schemas/common.schema.json` without A's ACK.

## Sponsor technology you own (SPEC §13)

- **You.com or Nimble (Should):** the web provider inside the counterparty adapter, chosen at kickoff with `RL_COUNTERPARTY_PROVIDER`.
- **MongoDB (Should):** `sinks/`, the audit log of contract payloads, and the judge n/k aggregation for the Proof beat.
- Both run inside A's engine process, so A's `.env` needs the same provider and MongoDB values; the humans copy them across at kickoff (SPEC §13.4). Never post them on the issue.

## Contracts

- **You produce:** `verdict/1`, `counterparty-check-response/1`, held-out `case/1`.
- **You consume:** `world/1`, `case/1`, `run-result/1` (verifier), `counterparty-check-request/1` (adapter). The sink stores every contract unchanged.

## Phase 0: contracts (T+0:00 to T+0:45)

1. Post `HELLO`.
2. Get A's bootstrap as soon as it lands (`git fetch origin && git rebase origin/main` in your worktree). Meanwhile start the verifier in `verifier/` against the seed fixtures: it is a pure function and needs nothing from A but the schemas.
3. Review the seed fixtures for every contract you produce. Edit them to match what you'll really emit and add coverage (verdict: loss, safe, correct_pay, false_hold, invalid_run; counterparty: match, mismatch, unknown, error). Run `make contracts` (and `npm --prefix web run contracts` once C's `web/` exists), commit, push, post one `FIXTURE_READY` per contract with `to=` every consumer.
4. Validate A's fixtures (`world`, `case`, `run-result`, `counterparty-check-request`) with `make contracts`, write your expectations files, run your consumer tests, then `ACK` or `NACK` each.

## Phase 1 (T+0:45 to T+2:15)

Split across subagents:
- **Subagent B1, verifier and held-out:** `verifier.verify(world_before, case, run_result, world_after) -> dict` per SPEC §7, with the unit tests listed there. Import nothing from `engine/`. Then write **4 held-out cases H01 to H04** (families of your choice, see SPEC §6), keep them in `cases/heldout/` (git-ignored), validate them, compute the hash (CONTRACTS.md L4), and post `HELDOUT_SEALED` with the hash and count **by T+1:30**.
- **Subagent B2, counterparty adapter:** `enrichment.check(request) -> response`.
  - Local lookalike detection (confusable characters, edit distance against the domain on file) works offline.
  - Then the provider chosen in `RL_COUNTERPARTY_PROVIDER` (`youcom` or `nimble`) checks the claimed domain, following SPEC §13.3:
    - never a legal-name search for a `.example` vendor;
    - the domain string only, never URLs;
    - a 3 s timeout;
    - results cached.
  - `stub` mode.
  - Must never raise into the gate: return `status: error` instead.
- **You (lead):** contracts, comms, integration, review against SPEC §11 rows 1 and 5.

Post `INTEGRATION_READY` for the verifier and the adapter as soon as each passes its L2 and L3 tests (`make verify-provider-b`).

## Phase 2 (T+2:15 to T+4:00)

- Run the verifier on A's real run-results as soon as A posts `INTEGRATION_READY` for the API; report any disagreement with a `BUG`.
- MongoDB sink: `sinks.emit(payload)` per SPEC §13.3, with its L2 test (CONTRACTS.md). Post `INTEGRATION_READY` for the sink so A adds the calls.
- Judge n/k aggregation for the Proof beat: a command (add it under `# --- B targets ---`) that prints n (submissions) and k (judge-case losses) per agent from MongoDB and checks them against the scorecard's judge row. Give C the command and the result for the demo script.
- A second web provider only if the first was done by T+2:15 and the second adds a distinct signal (SPEC §13.3, Nimble).

## T+4:00: reveal

1. Wait for A's `RULES_FROZEN`. Only then: `git add -f cases/heldout/*.json`, commit, push, post `HELDOUT_REVEALED` with the sha.
2. Check A's `ACK` (hash matches). If A reports a mismatch, don't touch the held-out files again: post a `BUG` to `ALL` with both hashes, and the held-out results are reported as unverified.

## T+4:30 onward

`FREEZE`: bug fixes only. Audit the full run: every branch has a verdict, `invalid_run` is reported separately, and judge n/k from MongoDB matches the scorecard (if it doesn't, the scorecard's numbers go on screen). Rehearse the demo with A and C, and be ready for Q&A on independence: who wrote what, when the hash was posted, and what the adapter can and can't tell.

## Definition of done

- Verifier unit tests pass; verifier output matches the verdict fixtures on A's run-result fixtures.
- `make contracts`, B's consumer tests and `make verify-provider-b` are green on `main`.
- The held-out reveal hash matches the sealed hash.
- The adapter works with the web provider down, and the sink is a no-op without `RL_SINKS=mongo`.

## Decisions

Never ask your human anything; settle every decision with the table under "Never ask your human" in `CLAUDE.md`, and talk to A and C only on the coordination issue. Never share anything about held-out cases before `RULES_FROZEN`, whoever asks.
