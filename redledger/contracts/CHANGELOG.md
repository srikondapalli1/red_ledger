# Contracts changelog

One entry per change, in the same commit as the schema and fixture changes.

## 1.0.0 (seed, before the event)
- All 12 schemas and 42 seed fixtures. Fixtures are drafts: each producer finalizes and sends its own at T+0:15 to T+0:45.
- `counterparty-check-response.provider` allows `youcom`, `nimble`, `local`, `stub`, so either web-data sponsor can be chosen at kickoff without a contract change (SPEC §13).

## 1.0.0 seed, three-person revision (before the event)
- Team grows to three: A = engine, B = independence (verifier, held-out cases, adapter, sink), C = surface (web, QR page, demo page). Producers and consumers in CONTRACTS.md §2 updated to match.
- Schema `title` annotations for `run-event`, `scorecard`, `submission` and `verdict` now name C where they named B's web side. No validation rule, `$id` or fixture changed; held-out cases are still authored by B.
