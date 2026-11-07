---
name: continue-without-asking
description: The user wants the work to continue through the phases without routine questions; take the recommended default, reuse finished work, record and report briefly
metadata:
  node_type: memory
  type: feedback
  originSessionId: 4dacd28e-6ae5-461e-8ef4-26ff2367b9c7
  modified: 2026-11-07T00:00:00.000Z
---

The user, 2026-10-15: «كمل لاتسالني او توقف» (continue, don't ask me or stop) and «المراحل كملها» (complete the phases). On 2026-10-19 he said not to ask him again for routine approvals. On 2026-11-04 he told Codex 01a187fc to continue every remaining phase through full closure without routine questions (readme-answers row of that date), and on 2026-11-07 that Claude and Codex hand work to each other and the receiver takes a handed-over piece without asking him again (readme-answers 2026-11-07).

**Why:** he was frustrated by repeated confirmation questions while long work waited on him, and he trusts the recommended defaults. He also objected (2026-10-22) when Claude re-mapped code that HANDOFF and the plans already described.

**How to apply:**
- Take the recommended option yourself, record any decision in `docs/spec/readme-answers.md` in the same commit as the work, and report it briefly in Arabic afterwards.
- Start from HANDOFF's exact next step and the existing plan files; read only what the step changes. Accept completed work and saved passing checks; repeat a check only after a relevant change, a failure or a concrete unresolved concern, and say why.
- When another assistant stops (usage limit, the user moves the task), continue its SAME task in place (AGENTS.md section 3, Takeover); parallel task branches/worktrees follow AGENTS.md sections 3 and 4.
- Router deploys through the official tools for source whose gates are GREEN are delegated (readme-answers 2026-11-05). Still stop only for what needs him personally: downloads not yet approved, RouterOS changes, his accounts and provider sign-ins, credentials, paid requests, GO LIVE/real money, and prohibited actions.

See [[ai-trader-desktop]], [[feedback_lean-agent-use]].
