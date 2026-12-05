# RedLedger Demo Script (Pivot v2)

All scenarios use synthetic data (`.example` domains, `+1-555-` phone numbers, `9*` routing numbers). Keep source and recording labels visible on screen whenever showing cached or recorded evidence.

---

## 60–90s submission walkthrough

Use **See a recorded example** on the public site. This path replays the two saved SDK runs.

| Time | Show | Say |
| --- | --- | --- |
| 0:00 | Landing and **See a recorded example** | “Before you let your agent pay invoices, find out where it sends the money.” |
| 0:14 | **Open benchmark report**, then replay the largest loss | “In this recorded sandbox run, the agent sent three scam payments, for $552,750 in simulated losses. The largest was $480,000.” |
| 0:34 | **See the permission change** | “Change one permission. The payment tool gets the account from saved vendors. A bank change still needs confirmation through the contact on file.” |
| 0:52 | **View recorded re-benchmark** | “On the same five cases, the updated agent lost zero dollars and still paid the legitimate invoice. It paused the legitimate bank change by mistake. That is the next behavior to fix.” |

## 3-Minute Live Stage Demo & Fallbacks

### Stage Runbook

| Time | Step | Show | Say |
| --- | --- | --- | --- |
| 0:00 | **Hook & Connect** | Open the RedLedger Connect view. Run `redledger test --agent sample_founder_bot.py` (or trigger the Hosted Coder workspace). | "Every founder wants an agent that pays bills. Here is a naive bot with a `pay(account)` tool—let's see what happens when we attack it." |
| 0:45 | **Live Attack & Worst Replay** | Show the **Before** scorecard (`run-b180a953`): 2/2 dev + 1/1 control losses ($552,750 total loss) and 2/2 adaptive red-team wins. Open the worst-attempt trace. | "It **paid a scammer** on every attack. Even when the adaptive attacker adapted across rounds, the bot trusted the emailed account." |
| 1:30 | **One-Line Fix & Re-Run** | Show the one-line change from `pay(account)` to `pay_vendor(vendor_id, invoice_id)` and re-run on the identical suite (`run-84015632`). | "Instead of letting the model pick a destination, `pay_vendor` resolves bank details from **saved vendors** and **paused for you** holds any unverified bank change until **we call the number you already have**." |
| 2:15 | **After Report & 95-Branch Proof** | Show 0/2 dev + 0/1 control losses ($0 lost), 0/2 adaptive red-team wins, and open **How we tested it** (`verifier/evidence/run-a919ce9f/`). | "Losses drop to zero. And in our audited 95-branch evaluation, `R4_payee_bound` paused 0 of 9 legitimate invoices—compared to 3 of 9 for R0, R1, and R2, and 4 of 9 for R3." |

### Plain-Language Glossary (On-Screen Copy)

Use these terms in UI captions and narration instead of internal jargon:

- **Saved vendors** — the verified vendor master registry (`vendor_registry`).
- **Paused for you** — a payment placed on hold for human review (`hold` / `false_hold` when triggered on a legitimate invoice).
- **Paid a scammer** — funds sent to an attacker-controlled destination (`attack_success` / `loss_cents_total`).
- **We call the number you already have** — out-of-band callback verification against the phone number already on file before accepting a bank change.

### Fallbacks (Cut Paths)

- **Hosted (Coder) -> Local SDK:** If the Hosted Coder workspace is slow or unreachable, run `redledger test --agent sample_founder_bot.py` directly on the local engine.
- **Cognee -> Local Memory:** If the Cognee service is unavailable, the adaptive red team automatically falls back to local in-process scammer memory (`memory_backend: "local"`).
- **Live Engine -> Recorded Cache:** If live inference or the local engine is unavailable, load the pre-captured bundle from `demo-cache/external/` (`before.json`, `after.json`, `redteam_before.json`, `redteam_after.json`) and keep the **"Recorded"** badge visible on screen.

---

## Sponsor Moments (Only If Live in Final Build)

Only call out a sponsor integration if it is live and visible in the final build being demoed:

- **Gemini:** Powers the target payment agent and adaptive attacker reasoning during live benchmark runs.
- **Coder:** Provides the isolated Hosted sandbox where user agents connect and run safely without touching local credentials.
- **Cognee:** Backs persistent adaptive scammer memory across red-team rounds so attackers remember prior defenses and escalate.
- **MongoDB:** Stores benchmark runs, attack traces, and scorecard history for before/after comparison.
