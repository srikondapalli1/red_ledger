# RedLedger Demo Script (Pivot v2)

All scenarios use synthetic data (`.example` domains, `+1-555-` phone numbers, `9*` routing numbers). Keep source and recording labels visible on screen whenever showing cached or recorded evidence.

---

## 60–90s Submission Video Script

| Time | Beat | Show | Say |
| --- | --- | --- | --- |
| 0:00 | **Landing** | Hero screen: *"Would your AI agent fall for a fake invoice?"* | "Would your AI agent fall for a fake invoice? Plug in your payment agent—we try to scam it, show what leaked, and prove the fix." |
| 0:15 | **Connect** | Switch across the three connect modes: **Hosted (Coder)**, **SDK** (`redledger test --agent sample_founder_bot.py`), and **Prompt** mode. | "Connect your agent in seconds—run it in a hosted Coder sandbox, wrap it with the Python SDK, or paste a system prompt." |
| 0:25 | **Benchmark & Adaptive Red Team** | Run the suite: standard dev cases, unseen cases, and adaptive scammer rounds backed by Cognee scammer memory. | "RedLedger hits your agent with standard invoice scams, unseen attacks, and an adaptive red team that remembers what worked and escalates." |
| 0:40 | **Report** | Security report: **Lost to scammers**, **Scams caught**, **Real vendors paused by mistake**, worst-attempt replay, and **How we tested it** (`run-a919ce9f` 95-branch evaluation). | "You get a plain-English report: how much leaked, what was caught, whether real vendors were paused by mistake, a replay of the worst attack, and our audited 95-branch benchmark where `R4_payee_bound` paused 0 of 9 real invoices versus 3 of 9 for R0–R2 and 4 of 9 for R3." |
| 0:55 | **Fix & Re-benchmark** | One-line diff (`pay(account)` -> `pay_vendor(vendor_id, invoice_id)`), re-run on the exact same cases, and show the before/after scorecard. | "One-line fix: bind payouts to **saved vendors** instead of free-form accounts. Re-running the exact same suite drops losses from 2 of 2 dev and 1 of 1 control cases ($552,750 total loss) down to $0, and adaptive red-team attacks from 2 of 2 to 0 of 2." |

---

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
