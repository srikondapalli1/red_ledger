# RedLedger demo script

Synthetic data only (`.example` domains, `+1-555-` phones, `9*` routing numbers). Payments are simulated. Say "synthetic data" and "documented attack suite". Keep the recorded or live label visible whenever a result is on screen.

## Before you go on

```bash
./demo.sh --warm     # Git Bash on Windows; add --mock to run offline
```

It starts the engine API (`:8000`) and the connected web app (`:5173`), seeds the sample bot's before and after runs, pre-runs the reference agents, opens the Studio page, and prints every step with its run IDs. Copy the two seeded run IDs (`before`, `after`) from the banner. Ctrl-C stops everything.

## Stage run (about 3 minutes)

| # | Show | Say | Fallback |
| --- | --- | --- | --- |
| 1 | Terminal: `sed -n 27,50p sdk/sample_founder_bot.py`, then `uv run redledger test --agent sdk/sample_founder_bot.py` | "This is a sample scripted bot, no AI. It pays the account on the invoice. Against the documented attack suite it paid 10 of 10 scams: $860,650." | Read the numbers from `demo-cache/coder/before.json` (`run-5f3db5bf`). |
| 2 | Same command with `--fix` | "One change: it pays through `pay_vendor`, which uses the saved vendor account. 0 of 10 scams paid, $0. The cost: it paused 3 of 9 legitimate invoices, all three real bank changes, because this bot never asks for the callback." | `demo-cache/coder/after.json` (`run-59ec1db0`). |
| 3 | Studio page → **Run reference agents on engine** | "These are our two reference agents on Gemini, not the sample bot: unrestricted payments against saved vendors only, on the same three invoices." Narrate the outcome and model label actually shown. | **Replay the recorded Gemini run** (`run-265de3eb`, audited). Also works on the hosted page. |
| 4 | Tools page → **Open a saved run**: the `before` ID, then the `after` ID | "These are the sample bot's own runs from this machine. Same cases, only the payment permission changed." Switch the case to A01, L01, L07. | Recorded bundles in `demo-cache/external/`. |
| 5 | Tools page → **Check the payment gate** → Unregistered destination | "Any agent can ask the gate before it pays. A destination that isn't on the vendor master is held, with the reason." | The gate makes no model call, so it works in `--mock` too. If the engine is down, skip this step. |
| 6 | Terminal: `uv run python -m verifier.audit_run runs/demo/runs/<before-id>` | "An independent verifier, which imports nothing from the engine, re-scores the saved run from its files." | Point to `verifier/evidence/run-265de3eb/`. |
| 7 | **How we tested it**: `verifier/evidence/run-18f777a9/` | "Frozen evaluation: 115 branches, five reference agents on Gemini, including four held-out cases sealed before the rules froze. No agent paid any of the 14 scams. Real invoices paused by mistake: 3 of 9 for R0 to R2, 4 of 9 for R3, 0 of 9 for the vendor-bound agent R4." | Same folder on GitHub. |

## Sponsors

Name only what ran:

- **Gemini:** the model inside the reference agents (`run-265de3eb`, `run-18f777a9`).
- **Coder:** the hosted workspace where the sample bot's 19-case before/after ran (`demo-cache/coder/`).
- **Archil:** the shared disk that held the runs and replay cache the verifier audited.
- **Nimble, MongoDB:** mention only if confirmed live on the coordination issue before the demo.

## Don't say

- That the sample bot is AI, or that the web page runs your own agent (it runs from `redledger test`).
- Any real-world fraud rate, customer, or security guarantee.
