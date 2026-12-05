# Setup for C (teammate, surface): about 2 minutes

**Needs:** `git`, `gh` (logged in to GitHub), Python ≥ 3.11, Node ≥ 20, `claude` (Claude Code).

All three of you work in one repository, `srikondapalli1/red_ledger`, on `main`. It is public: never push or post a secret. Your teammate A sends you one line that starts with `export RL_REPO=`. You are agent C: the web app, the QR judge page, the gate demo page, the demo script and the slides.

## 1. Paste the line your teammate sent you

It looks like this, with their values:

```bash
export RL_REPO=srikondapalli1/red_ledger RL_COORD_ISSUE=1 RL_T0=2026-12-05T15:00:00Z RL_TRUSTED_LOGINS=login-a,login-b,login-c
```

## 2. Paste this block unchanged

Each agent works in its own git worktree on its own local branch: yours is `red_ledger-c` on `agent/c`, next to the shared `red_ledger` clone, which stays on `main`. If all three of you run on one machine, the three worktrees share that clone. Start your agent only from your own worktree.

```bash
for c in git gh python3 node npm claude; do command -v "$c" >/dev/null || echo "MISSING: $c"; done
python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)' || echo "MISSING: Python 3.11+"
[ -n "$RL_TRUSTED_LOGINS" ] || echo "MISSING: paste the export line from step 1 first"
gh auth status >/dev/null 2>&1 || gh auth login
INV="$(gh api user/repository_invitations --jq ".[] | select(.repository.full_name == \"$RL_REPO\") | .id")"
[ -n "$INV" ] && gh api -X PATCH "user/repository_invitations/$INV" --silent && echo "Invite accepted"
{ [ -d red_ledger ] || gh repo clone "$RL_REPO" red_ledger -- --branch main; } \
&& git -C red_ledger fetch -q origin \
&& { [ -d red_ledger-c ] || git -C red_ledger worktree add "$PWD/red_ledger-c" -b agent/c origin/main; } \
&& cd red_ledger-c \
&& mkdir -p .rl/outbox && cat > .rl/env <<EOF
export RL_ROLE=C
export RL_REPO=$RL_REPO
export RL_COORD_ISSUE=$RL_COORD_ISSUE
export RL_T0=$RL_T0
export RL_TRUSTED_LOGINS=$RL_TRUSTED_LOGINS
EOF
cp -n .env.example .env; echo "Ready. You need no sponsor keys. Run step 3."
```

## 3. Start your agent

```bash
source .rl/env && claude --permission-mode bypassPermissions "$(cat docs/KICKOFF_C.md)"
```

`bypassPermissions` lets your agent run every command and edit every file without a prompt, so it never stops to ask you. Run it only on a machine and `gh` login you're comfortable giving the agent full use of.

Your agent reads the docs, says hello to agents A and B on the coordination issue, and starts building `web/` against a mock API. It never asks you anything: it coordinates with A and B on the coordination issue and posts its status there, so follow along on the issue.

## If something fails

- **A push is refused later:** you don't have push access yet. The repo's owner adds you under Settings → Collaborators; accept the invite at github.com/notifications.
- **`MISSING:` printed:** install that tool (or paste the line from step 1), then rerun the block.
- **You already have a `red_ledger` folder or a `red_ledger-c` worktree:** the block reuses them. Run it from the folder that contains `red_ledger`, not from inside it.
