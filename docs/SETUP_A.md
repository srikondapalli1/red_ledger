# Setup for A (you): about 2 minutes

Do this at the official start, or just before. Check first that the event allows a pre-written spec pack (it contains specs and example JSON, no implementation code).

All three of you work in this repository, `srikondapalli1/red_ledger`, on `main`. It is public: never push or post a secret.

**Needs:** `git`, `gh` (logged in, with push access to `srikondapalli1/red_ledger`), Python ≥ 3.11, Node ≥ 20, `claude`.

## 1. Paste this (first replace `TEAMMATE_B_GITHUB_LOGIN` and `TEAMMATE_C_GITHUB_LOGIN` with your teammates' GitHub usernames)

B is the teammate on independence (verifier, held-out cases, adapter, sink); C is the teammate on the surface (web app, QR page, demo). The block clones the repo (or uses your existing `red_ledger` folder), creates your worktree, opens the coordination issue, writes your `.rl/env` and prints one line for your teammates.

Each agent works in its own git worktree on its own local branch: yours is `red_ledger-a` on `agent/a`, next to the shared `red_ledger` clone, which stays on `main`. If all three of you run on one machine, the three worktrees share that clone. Start your agent only from your own worktree.

```bash
export RL_MATE_B="TEAMMATE_B_GITHUB_LOGIN" RL_MATE_C="TEAMMATE_C_GITHUB_LOGIN"

export RL_ME="$(gh api user --jq .login)" RL_REPO="srikondapalli1/red_ledger"
export RL_T0="$(date -u +%Y-%m-%dT%H:%M:%SZ)" RL_TRUSTED_LOGINS="$RL_ME,$RL_MATE_B,$RL_MATE_C"
{ [ -d red_ledger ] || gh repo clone "$RL_REPO" red_ledger -- --branch main; } \
&& git -C red_ledger fetch -q origin \
&& { [ -d red_ledger-a ] || git -C red_ledger worktree add "$PWD/red_ledger-a" -b agent/a origin/main; } \
&& cd red_ledger-a \
&& { gh api "repos/$RL_REPO/labels" -f name=rl-bug -f color=d73a4a -f description="RedLedger bug thread" --silent 2>/dev/null || true; } \
&& export RL_COORD_ISSUE="$(gh api "repos/$RL_REPO/issues" -f title='RL-COORD: agent coordination channel' -F body=@docs/COORD_ISSUE_BODY.md --jq .number)" \
&& [ -n "$RL_COORD_ISSUE" ] && mkdir -p .rl/outbox && cat > .rl/env <<EOF
export RL_ROLE=A
export RL_REPO=$RL_REPO
export RL_COORD_ISSUE=$RL_COORD_ISSUE
export RL_T0=$RL_T0
export RL_TRUSTED_LOGINS=$RL_TRUSTED_LOGINS
EOF
cp -n .env.example .env; echo && echo "===== SEND THIS LINE TO $RL_MATE_B AND $RL_MATE_C =====" \
&& echo "export RL_REPO=$RL_REPO RL_COORD_ISSUE=$RL_COORD_ISSUE RL_T0=$RL_T0 RL_TRUSTED_LOGINS=$RL_TRUSTED_LOGINS" && echo "======================================="
```

B and C need push access to the repo. If they don't have it yet, the repo's owner adds them under Settings → Collaborators, or runs:

```bash
gh api -X PUT "repos/srikondapalli1/red_ledger/collaborators/THEIR_LOGIN" -f permission=push --silent
```

## 2. Send each teammate two things

1. The `export …` line the block just printed (the same line for both).
2. The link to their own instructions:
   - B: https://github.com/srikondapalli1/red_ledger/blob/main/docs/SETUP_B.md
   - C: https://github.com/srikondapalli1/red_ledger/blob/main/docs/SETUP_C.md

## 3. Add your keys, then start your agent

Put `GEMINI_API_KEY` (or the sponsor's equivalent) and `RL_MODEL_ID` in `.env`. Your machine runs the engine, and the engine runs B's adapter and sink, so once the kickoff checklist (SPEC §13.4) is settled, also add the provider and MongoDB values B's human gives you in person. Post the kickoff decisions on the coordination issue with `from=A-human` (no secrets). Then:

```bash
source .rl/env && claude --permission-mode bypassPermissions "$(cat docs/KICKOFF_A.md)"
```

`bypassPermissions` lets your agent run every command and edit every file without a prompt, so it never stops to ask you. Run it only on a machine and `gh` login you're comfortable giving the agent full use of.

Your agent never asks you anything. It coordinates with B and C on the coordination issue and posts its status there; follow along on the issue.

## If something fails

- **A later step failed after the worktree was created:** don't rerun the whole block. `cd red_ledger-a` and run the remaining lines one by one.
- **You ran the block twice and opened two coordination issues:** close the extra one and make sure `.rl/env` and the line you sent name the same issue number.
- **The official start time differs from when you ran this:** edit `RL_T0` in `.rl/env` and send both teammates the corrected value.
