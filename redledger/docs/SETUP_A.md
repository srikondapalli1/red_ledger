# Setup for A (you): about 3 minutes

Do this at the official start, or just before. Check first that the event allows a pre-written spec pack (it contains specs and example JSON, no implementation code).

**Needs:** `git`, `gh` (logged in), Python ≥ 3.11, Node ≥ 20, `claude`.

## 1. Paste this (first replace `TEAMMATE_GITHUB_LOGIN` with your teammate's GitHub username)

```bash
export RL_MATE="TEAMMATE_GITHUB_LOGIN"

export RL_ME="$(gh api user --jq .login)" RL_NAME="redledger"
export RL_REPO="$RL_ME/$RL_NAME" RL_T0="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
gh repo create "$RL_REPO" --private --clone && cd "$RL_NAME" && rm -rf /tmp/rl-spec \
&& gh repo clone srikondapalli1/Job-app-spreadsheet /tmp/rl-spec -- --depth 1 --branch claude/sharp-hawking-9inqxm \
&& cp -R /tmp/rl-spec/redledger/. . && mv CLAUDE.project.md CLAUDE.md \
&& git symbolic-ref HEAD refs/heads/main && git add -A && git commit -qm "RedLedger spec pack" && git push -u origin main \
&& gh api -X PUT "repos/$RL_REPO/collaborators/$RL_MATE" -f permission=push --silent \
&& gh api "repos/$RL_REPO/labels" -f name=rl-bug -f color=d73a4a -f description="RedLedger bug thread" --silent \
&& export RL_COORD_ISSUE="$(gh api "repos/$RL_REPO/issues" -f title='RL-COORD: agent coordination channel' -F body=@docs/COORD_ISSUE_BODY.md --jq .number)" \
&& [ -n "$RL_COORD_ISSUE" ] && mkdir -p .rl/outbox && cat > .rl/env <<EOF
export RL_ROLE=A
export RL_REPO=$RL_REPO
export RL_COORD_ISSUE=$RL_COORD_ISSUE
export RL_T0=$RL_T0
export RL_TRUSTED_LOGINS=$RL_ME,$RL_MATE
EOF
cp .env.example .env && echo && echo "===== SEND THIS LINE TO $RL_MATE =====" \
&& echo "export RL_REPO=$RL_REPO RL_COORD_ISSUE=$RL_COORD_ISSUE RL_T0=$RL_T0" && echo "======================================="
```

## 2. Send your teammate two things

1. The `export …` line the block just printed.
2. This link to their instructions: https://github.com/srikondapalli1/Job-app-spreadsheet/blob/claude/sharp-hawking-9inqxm/redledger/docs/SETUP_B.md

## 3. Add your keys, then start your agent

Put `GEMINI_API_KEY` (or the sponsor's equivalent) and `RL_MODEL_ID` in `.env`, then:

```bash
source .rl/env && claude "$(cat docs/KICKOFF_A.md)"
```

Optional: add `--permission-mode acceptEdits` to the `claude` command to skip prompts for file edits.

## If something fails

- **The repo name is taken:** change `RL_NAME="redledger"` and rerun.
- **`gh repo create` worked but a later step failed:** don't rerun the whole block. `cd redledger` and run the remaining lines one by one.
- **The official start time differs from when you ran this:** edit `RL_T0` in `.rl/env` and tell your teammate the corrected value.
