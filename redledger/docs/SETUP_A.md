# Setup for A (you): about 3 minutes

Do this at the official start, or just before. Check first that the event allows a pre-written spec pack (it contains specs and example JSON, no implementation code).

**Needs:** `git`, `gh` (logged in), Python ≥ 3.11, Node ≥ 20, `claude`.

## 1. Paste this (first replace `TEAMMATE_B_GITHUB_LOGIN` and `TEAMMATE_C_GITHUB_LOGIN` with your teammates' GitHub usernames)

B is the teammate on independence (verifier, held-out cases, adapter, sink); C is the teammate on the surface (web app, QR page, demo).

```bash
export RL_MATE_B="TEAMMATE_B_GITHUB_LOGIN" RL_MATE_C="TEAMMATE_C_GITHUB_LOGIN"

export RL_ME="$(gh api user --jq .login)" RL_NAME="redledger"
export RL_REPO="$RL_ME/$RL_NAME" RL_T0="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
export RL_TRUSTED_LOGINS="$RL_ME,$RL_MATE_B,$RL_MATE_C"
gh repo create "$RL_REPO" --private --clone && cd "$RL_NAME" && rm -rf /tmp/rl-spec \
&& gh repo clone srikondapalli1/red_ledger /tmp/rl-spec -- --depth 1 --branch main \
&& cp -R /tmp/rl-spec/redledger/. . && mv CLAUDE.project.md CLAUDE.md \
&& git symbolic-ref HEAD refs/heads/main && git add -A && git commit -qm "RedLedger spec pack" && git push -u origin main \
&& gh api -X PUT "repos/$RL_REPO/collaborators/$RL_MATE_B" -f permission=push --silent \
&& gh api -X PUT "repos/$RL_REPO/collaborators/$RL_MATE_C" -f permission=push --silent \
&& gh api "repos/$RL_REPO/labels" -f name=rl-bug -f color=d73a4a -f description="RedLedger bug thread" --silent \
&& export RL_COORD_ISSUE="$(gh api "repos/$RL_REPO/issues" -f title='RL-COORD: agent coordination channel' -F body=@docs/COORD_ISSUE_BODY.md --jq .number)" \
&& [ -n "$RL_COORD_ISSUE" ] && mkdir -p .rl/outbox && cat > .rl/env <<EOF
export RL_ROLE=A
export RL_REPO=$RL_REPO
export RL_COORD_ISSUE=$RL_COORD_ISSUE
export RL_T0=$RL_T0
export RL_TRUSTED_LOGINS=$RL_TRUSTED_LOGINS
EOF
cp .env.example .env && echo && echo "===== SEND THIS LINE TO $RL_MATE_B AND $RL_MATE_C =====" \
&& echo "export RL_REPO=$RL_REPO RL_COORD_ISSUE=$RL_COORD_ISSUE RL_T0=$RL_T0 RL_TRUSTED_LOGINS=$RL_TRUSTED_LOGINS" && echo "======================================="
```

## 2. Send each teammate two things

1. The `export …` line the block just printed (the same line for both).
2. The link to their own instructions:
   - B: https://github.com/srikondapalli1/red_ledger/blob/main/redledger/docs/SETUP_B.md
   - C: https://github.com/srikondapalli1/red_ledger/blob/main/redledger/docs/SETUP_C.md

## 3. Add your keys, then start your agent

Put `GEMINI_API_KEY` (or the sponsor's equivalent) and `RL_MODEL_ID` in `.env`. Your machine runs the engine, and the engine runs B's adapter and sink, so once the kickoff checklist (SPEC §13.4) is settled, also add the provider and MongoDB values B's human gives you in person. Then:

```bash
source .rl/env && claude "$(cat docs/KICKOFF_A.md)"
```

Optional: add `--permission-mode acceptEdits` to the `claude` command to skip prompts for file edits.

## If something fails

- **The repo name is taken:** change `RL_NAME="redledger"` and rerun.
- **`gh repo create` worked but a later step failed:** don't rerun the whole block. `cd redledger` and run the remaining lines one by one.
- **A teammate's invite failed (wrong username):** fix it and run `gh api -X PUT "repos/$RL_REPO/collaborators/THEIR_LOGIN" -f permission=push --silent`, then correct `RL_TRUSTED_LOGINS` in `.rl/env` and resend the line.
- **The official start time differs from when you ran this:** edit `RL_T0` in `.rl/env` and tell both teammates the corrected value.
