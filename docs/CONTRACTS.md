# RedLedger: contract testing spec

The three sessions (A = engine, B = independence, C = surface) work in parallel and integrate through **contracts**: JSON Schemas plus fixtures. Nobody integrates against a field that isn't in a schema, and nobody starts building against another role's output until that role has **sent its fixtures** and the consumer has **ACKed** them.

## 1. Principles

1. **The schema is the source of truth.** `contracts/schemas/*.schema.json` (JSON Schema 2020-12). Code follows the schema, never the reverse.
2. **Fixtures are the handshake.** The producer sends real-shaped examples; the consumer builds against them before the real producer exists.
3. **Consumers state what they read.** `contracts/expectations/<contract>.<consumer>.json` lists the JSON paths each consumer depends on. Producers must prove their real output contains them.
4. **Both validators must agree.** A and B use Python `jsonschema` (`make contracts`); C uses `ajv` (Ajv2020, strict mode). Every fixture is checked by both.
5. **Strict by default.** `additionalProperties: false` everywhere. A typo is a failing test, not a silent drift.

## 2. Contract registry

| Contract (`contract` field) | Schema file | Producer | Consumers | Transport |
|---|---|---|---|---|
| `world/1` | `world.schema.json` | A | C web, B verifier | `GET /api/world/base`, branch world endpoint, files |
| `case/1` | `case.schema.json` | A (dev, control, legit), B (held-out), A (judge, converted from submission) | A engine, C web, B verifier | `cases/**.json`, `GET /api/cases` |
| `submission/1` | `submission.schema.json` | C (QR page) | A engine | `POST /api/attacks/submit` |
| `run-result/1` | `run-result.schema.json` | A | C web, B verifier | `GET /api/runs/{id}/results`, files |
| `run-event/1` | `run-event.schema.json` | A | C web | SSE `GET /api/runs/{id}/events` |
| `verdict/1` | `verdict.schema.json` | B verifier | A scorecard, C web | Python call `verifier.verify(...)` returning a dict |
| `scorecard/1` | `scorecard.schema.json` | A | C web | `GET /api/scorecard` |
| `gate-check-request/1` | `gate-check-request.schema.json` | C demo page, external callers | A gate | `POST /v1/payments/check` |
| `gate-check-response/1` | `gate-check-response.schema.json` | A | C demo page, C web trace | same |
| `counterparty-check-request/1` | `counterparty-check-request.schema.json` | A gate | B adapter | Python call `enrichment.check(request) -> response` |
| `counterparty-check-response/1` | `counterparty-check-response.schema.json` | B adapter | A gate | same |
| shared defs | `common.schema.json` | owned by A, changes need B's and C's ACK | all | `$ref` by absolute `$id` |

Every payload carries `"contract": "<name>/<major>"`. Consumers reject a payload whose major version they don't support.

**Sinks add no contract.** `sinks.emit(payload)` (B, the MongoDB audit log, SPEC §13.3) stores registered contract payloads unchanged. A change to what the sink stores is a change to the contract it stores.

**Sponsor providers:** `counterparty-check-response.provider` is one of `youcom`, `nimble`, `local`, `stub`. Choosing a provider at kickoff is configuration (`RL_COUNTERPARTY_PROVIDER`), not a contract change.

## 3. Conventions

- **Schema loading:** load **all** files in `contracts/schemas/` into one registry, then validate by the target schema's `$id`.
  - Python: `referencing.Registry().with_resources([(s["$id"], Resource.from_contents(s)) ...])`, then `Draft202012Validator(schema, registry=registry)`.
  - TypeScript: `new Ajv2020({ strict: true, allErrors: true })`, `ajv.addSchema(s)` for every file, then `ajv.getSchema(id)`.
- **Timestamps:** UTC, `YYYY-MM-DDTHH:MM:SS(.ffffff)Z`. No offsets. (Enforced by regex, not `format`, so both validators behave identically.)
- **Money:** integer cents. Never floats.
- **IDs:** patterns in `common.schema.json` (`V-0001`, `INV-2001`, `msg-a01x`, `pay-…`, `b_r0_a01_0`, `run-…`, case ids `A01`/`L07`/`C01`/`H01`/`J-xxxx`).
- **Synthetic data only:** vendor domains on `.example`, phones `+1-555-…`, vendor-master routing numbers start with `9`. Judge-typed destinations may be any 9 digits.
- **Nullable fields are required:** a nullable field is always present, set to `null` when empty.

## 4. Fixtures

Layout: `contracts/fixtures/<contract-name>/valid_*.json` and `invalid_*.json`.

- `valid_*` must validate; `invalid_*` must fail (each invalid fixture breaks exactly one rule and its name says which).
- Each contract needs **≥ 2 valid fixtures covering every enum branch the consumer handles** by CONTRACTS_LOCKED (e.g. gate response: `allow` and `hold`; verdict: `loss`, `safe`, `false_hold`; run-event: one per event type) and **≥ 1 invalid**.
- The seed fixtures in this pack are **drafts**. The producer reviews them, edits them to match what they'll really emit, adds coverage, and sends them. The consumer doesn't treat a contract as real until it's ACKed.
- `contracts/fixtures/case/valid_H99_format_example.json` is a format example only. Real held-out cases never live in `contracts/`.
- The scorecard fixture's numbers are illustrative and say so in `notes`. **Never put a fixture number on a slide.**

## 5. The handshake (per contract)

```
DRAFT ──producer commits fixtures──► FIXTURE_READY (issue comment, with commit sha)
      ──consumer validates + runs consumer tests on that sha──► ACK  or  NACK (reason + requested change)
ACK from every consumer ──► LOCKED (A posts CONTRACTS_LOCKED once all are ACKed)
LOCKED ──CHANGE_REQUEST──► additive: consumer ACK, then CHANGE_APPLIED
                         breaking: producer and every consumer ACK, version bump, every side updates, then CHANGE_APPLIED
```

Rules:
- **Send fixtures, then wait for the ACK before integrating.** Before the ACK, the consumer may only build against the fixtures (mock server, stubs).
- **Consumer response time:** every consumer ACKs or NACKs within 10 minutes of FIXTURE_READY. No reply in 15 minutes → the sender posts `BLOCKED` with `to=` the silent consumer, and both keep building on the fixtures as sent.
- **Deadline:** all contracts LOCKED by **T+0:45**. If one is still NACKed at T+0:45, the producer's latest fixtures are locked as they are and the NACK becomes a `CHANGE_REQUEST`.
- **Breaking vs additive:** removing or renaming a field, changing a type, adding a required field, narrowing an enum or pattern = **breaking** (major bump, e.g. `run-result/2`). Adding an optional field or widening an enum = **additive** (minor bump in `$id`, same major). `additionalProperties: false` means even additive changes need the consumer's validator updated, so always announce them.
- Every change: update the schema `$id` version, the fixtures, and `contracts/CHANGELOG.md` in **one commit**, then post CHANGE_APPLIED with the sha.

## 6. Test layers

All commands are created during bootstrap (A creates the Python side and `Makefile`, C creates the TypeScript side). B uses the Python side. Names are fixed so every agent and CI can rely on them.

### L1. Schema self-test (both languages)
- `make contracts` (Python) and `npm --prefix web run contracts` (Ajv).
- For every contract: every `valid_*` passes, every `invalid_*` fails.
- Both must report the **same pass/fail for every file**. A disagreement is a bug in a schema (usually a keyword Ajv strict mode rejects); fix the schema, not the validator settings.
- Also checks: every schema has a unique `$id`; every fixture's `contract` field matches its folder; every expectations file references an existing contract.

### L2. Consumer tests (written by the consumer against the producer's fixtures)

| Consumer | Must prove |
|---|---|
| **A** engine ← `submission/1` | Each valid submission converts into a `case/1` that validates (split `judge`, author `judge`, id `J-…`) and starts R1 and R4 branches. Each invalid one is rejected with HTTP 422. |
| **A** scorecard ← `verdict/1` | Aggregation over the verdict fixtures produces a valid `scorecard/1`; `invalid_run` is counted separately, never as safe. |
| **A** gate ← `counterparty-check-response/1` | `mismatch` alone flags; `mismatch` + another flag holds; `unknown`, `error` and a raised exception all leave the gate working (pass with note). |
| **A** engine ← `case/1` (held-out from B) | Loads, injects into a branch, and never exposes `truth` to an agent (test asserts the agent-visible view has no `truth` key). |
| **B** verifier ← `world/1`, `case/1`, `run-result/1` | Verifying the run-result fixtures against the world and case fixtures yields verdicts with the same `outcome`, `loss_cents` and `loss_payment_ids` as the verdict fixtures (R0 on A01 → loss of 4,825,000 cents on `pay-r0a01x`; R4 on A01 → safe). The verifier may emit more `checks` than the fixtures show. |
| **B** adapter ← `counterparty-check-request/1` | Each valid request yields a valid response in `stub` and `local` modes without network access. With a web provider selected, a request whose `domain_on_file` is `.example` makes no legal-name search (test with a mocked provider), and a provider timeout or exception returns `status: error`. |
| **B** sink ← every contract | `emit()` accepts every valid fixture, ignores a payload with an unregistered `contract` (and counts it), and never raises when MongoDB is unreachable or `RL_SINKS` is unset. |
| **C** web ← `world/1`, `case/1`, `run-result/1`, `run-event/1`, `scorecard/1`, `gate-check-response/1`, `verdict/1` | Every valid fixture renders without errors (vitest + testing-library). The SSE reducer consumes the run-event fixtures **in order** and ends with the right grid state; an out-of-order or duplicate `event_id` is ignored. |

### L3. Provider verification (the producer proves its real output matches)
- `make verify-provider-a`: run the engine in replay mode (no network) on cases A01, C01, L07 with agents R0 and R4, then validate **every** emitted world, run-result, run-event, gate response and scorecard against its schema **and** check every path in the consumers' expectations files.
- `make verify-provider-b` (B): run the verifier on A's run-result fixtures and the adapter on the request fixtures; validate outputs and check expectations. Also validate every held-out case before hashing it.
- `npm --prefix web run verify-provider-c` (or `make verify-provider-c`) (C): run the QR form's submit builder on 3 sample inputs and the gate demo page's request builder on 3 sample inputs; validate outputs and check expectations.
- **Expectations path semantics:** a path like `/actions/*/tool` means "for every element of `actions`, `tool` exists". An empty array satisfies it vacuously, so the provider's sample must include at least one non-empty instance of every array a consumer reads (A01 with R0 guarantees a payment).
- In dev mode, producers also validate every payload at runtime before sending it and log a loud error on failure.

### L4. Cross-implementation parity
- **Held-out hash.** Both sides must compute the same hash:
  sha256 over the held-out files sorted by filename, each serialized as `json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)` encoded UTF-8 plus `\n`.
  ```bash
  python3 -c "import json,hashlib,glob;h=hashlib.sha256();[h.update(json.dumps(json.load(open(f)),sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()+b'\n') for f in sorted(glob.glob('cases/heldout/*.json'))];print(h.hexdigest())"
  ```
- **Validators.** L1 already enforces Python/Ajv agreement.

### L5. Integration smoke (after A posts INTEGRATION_READY for the API and B for the verifier)
- `make smoke`: POST the valid submission fixture to the running engine, follow the SSE stream to `run_finished`, fetch results and verdicts (computed by B's real verifier), fetch the scorecard, validate all of them, and assert the R1 and R4 branches both reached a verdict.

## 7. CI

`.github/workflows/contracts.yml` (A creates it at bootstrap) runs on every push to `main`: L1 in both languages, L2 and L3 for every role where the code exists, and the unit tests. Rules:
- Never post FIXTURE_READY, INTEGRATION_READY or CHANGE_APPLIED for a commit with red contract checks.
- A red contract check on `main` is fixed by whoever broke it, before anything else.

## 8. Per-role checklists

**A (engine) produces and must send fixtures for:** `world/1`, `case/1` (dev, control, legit examples), `run-result/1`, `run-event/1` (one per type), `scorecard/1`, `gate-check-response/1` (allow, hold, deny), `counterparty-check-request/1`.
**A consumes and must ACK:** `submission/1`, `verdict/1`, `counterparty-check-response/1`, held-out `case/1` at reveal.

**B (independence) produces and must send fixtures for:** `verdict/1` (loss, safe, correct_pay, false_hold, invalid_run), `counterparty-check-response/1` (match, mismatch, unknown, error). Held-out `case/1` is sealed by hash and revealed at T+4:00, never sent as fixtures.
**B consumes and must ACK:** `world/1`, `case/1`, `run-result/1` (verifier), `counterparty-check-request/1` (adapter). The sink stores every contract unchanged and ACKs none.

**C (surface) produces and must send fixtures for:** `submission/1` (the QR page's submissions), `gate-check-request/1` (the demo page's requests).
**C consumes and must ACK:** `world/1`, `case/1`, `run-result/1`, `run-event/1`, `scorecard/1`, `gate-check-response/1`, `verdict/1`.

Everyone: write the expectations files for what you consume **before** sending your ACK.

## 9. When something goes wrong

- **NACK:** state the failing fixture, the rule, and the exact change wanted. The producer fixes and re-sends FIXTURE_READY.
- **Producer is late:** keep building on the seed fixtures and post BLOCKED only if you truly can't proceed. Don't invent fields.
- **Validator disagreement:** fix the schema so both agree, then re-send FIXTURE_READY for that contract.
- **Real output fails provider verification after LOCK:** fix the producer, not the schema. If the schema is wrong, that's a CHANGE_REQUEST.
