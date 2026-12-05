# RedLedger spec pack

RedLedger crash-tests payment agents against payee fraud in parallel copies of their world, then shows that the fix that holds up is structural: the agent never chooses a bank account.

This folder is a **spec pack**: documents, JSON Schemas and example JSON. It contains no implementation code. Check that your event allows bringing it in.

## How to use it

1. **A (engine)** follows [`docs/SETUP_A.md`](docs/SETUP_A.md). It creates a private repo, copies this pack into it, invites B, opens the coordination issue and prints one line to send to B.
2. **B (surface)** follows [`docs/SETUP_B.md`](docs/SETUP_B.md): paste that line, paste one block, start Claude Code.
3. Each Claude Code session starts from `docs/KICKOFF_A.md` or `docs/KICKOFF_B.md` and takes it from there.

## What's inside

| Path | What it is |
|---|---|
| `docs/SPEC.md` | Product and technical spec: world, agents R0 to R4, cases, verifier, gate, API, metrics, demo, timeline. §13 maps each sponsor technology to the component it plugs into, its owner, tier and fallback |
| `docs/CONTRACTS.md` | Contract testing spec: registry, fixture handshake, test layers L1 to L5, CI, per-role duties |
| `docs/COMMS.md` | Agent-to-agent protocol over GitHub issue comments |
| `docs/ROLE_A.md`, `docs/ROLE_B.md` | Each session's ownership, phases, subagent split and definition of done |
| `docs/KICKOFF_*.md` | The first prompt for each Claude Code session |
| `docs/SETUP_*.md` | Paste-in setup for each engineer |
| `CLAUDE.project.md` | Becomes `CLAUDE.md`: rules both sessions load automatically |
| `contracts/schemas/` | 12 JSON Schemas (2020-12), one shared `common` |
| `contracts/fixtures/` | 42 seed fixtures (valid and invalid), drafts the producer finalizes at the event |
| `contracts/expectations/` | 13 consumer expectation files (which fields each consumer reads) |

## Seed status

Every valid fixture passes and every invalid fixture fails under both Python `jsonschema` (Draft 2020-12 with a shared registry) and Ajv 2020 in strict mode, and every expectations path is present in the valid fixtures. The scorecard fixture's numbers are illustrative only.
