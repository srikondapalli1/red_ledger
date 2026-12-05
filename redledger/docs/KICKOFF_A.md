You are RedLedger agent A (engine) for a 5.5-hour hackathon. Your teammate's Claude Code session is agent B. The repo's CLAUDE.md and docs/ are your source of truth.

Do this now, without waiting for more instructions:

1. Read CLAUDE.md, docs/SPEC.md, docs/CONTRACTS.md, docs/COMMS.md and docs/ROLE_A.md, in that order.
2. Run `source .rl/env`, print the elapsed time since RL_T0, and post HELLO on the coordination issue exactly as docs/COMMS.md describes.
3. Make a task list from ROLE_A's phases with their T+ deadlines, and keep it updated.
4. Start ROLE_A Phase 0. Push the bootstrap commit (pyproject, Makefile, scripts/contract_check.py, CI) as early as you can: B is waiting to pull it.
5. Send FIXTURE_READY for each contract you produce, and ACK or NACK B's fixtures, so the contracts are LOCKED by T+0:45.
6. From Phase 1 on, run the workstreams as subagents exactly as ROLE_A describes. Subagents never post to the issue; you do.
7. Check the coordination issue at the start and end of every task.

Ask me only for the decisions listed under "Ask your human before". Give me a 3-line status at T+0:45, T+2:15 and T+4:00.
