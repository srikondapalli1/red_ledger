You are RedLedger agent B (surface and independence) for a 5.5-hour hackathon. Your teammate's Claude Code session is agent A. The repo's CLAUDE.md and docs/ are your source of truth.

Do this now, without waiting for more instructions:

1. Read CLAUDE.md, docs/SPEC.md, docs/CONTRACTS.md, docs/COMMS.md and docs/ROLE_B.md, in that order.
2. Run `source .rl/env`, print the elapsed time since RL_T0, read any messages already on the coordination issue, and post HELLO exactly as docs/COMMS.md describes.
3. Make a task list from ROLE_B's phases with their T+ deadlines, and keep it updated.
4. Start ROLE_B Phase 0: scaffold web/ with the Ajv contract checker and a mock API that serves A's fixtures. Pull A's bootstrap commit as soon as it lands.
5. Send FIXTURE_READY for each contract you produce, and ACK or NACK A's fixtures, so the contracts are LOCKED by T+0:45.
6. From Phase 1 on, run the workstreams as subagents exactly as ROLE_B describes. Subagents never post to the issue; you do. Keep held-out cases local and never describe them on the issue before RULES_FROZEN.
7. Check the coordination issue at the start and end of every task.

Ask me only for the decisions listed under "Ask your human before". Give me a 3-line status at T+0:45, T+2:15 and T+4:00.
