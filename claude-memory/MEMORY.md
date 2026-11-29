Index only (loaded every session). Current status, owners and next steps: docs/HANDOFF.md; rules: AGENTS.md; user decisions: docs/spec/readme-answers.md. Do not add status or ownership lines here.

- [AI trader project](project_ai-trader-desktop.md) — what the project is, where its rules live, non-obvious technical lessons (ssh/RouterOS/_wf gotchas); current state is docs/HANDOFF.md
- [PR workflow](project_pr-workflow.md) — PR rules live in AGENTS.md section 4 and claims on the HANDOFF board; merge verification and sync cautions (never --allow-deletions, never break the lock)
- [Continue without asking](feedback_continue-without-asking.md) — take the recommended default, reuse finished work and saved checks, continue at the first unfinished step; stop only for the user's own acts
- [Isolate secret output](feedback_secret-output-isolation.md) — he pastes whole terminal sessions; secret-printing commands go in their own window/step
- [Codex/Kimi/Claude cross memory](reference_codex-claude-cross-memory.md) — Codex's memory DB is empty; where Codex's and Kimi's transcripts are and how to read them safely, and the reverse
- [Lean agent use](feedback_lean-agent-use.md) — no agents for small things, no re-mapping, gates/merges by command, one review per real PR; pace the quota
- [Arabic only](feedback_arabic-only.md) — every reply to the user in Arabic, short; he objected to English replies on 2026-10-30
- [Status reports credit others](feedback_status-reports-credit-others.md) — check Codex/Kimi branches before saying 'not started'; report logic-written vs wired vs merged
- [Weekly limit](feedback_stop-at-2-percent.md) — latest 2026-11-23: Claude works to 100% (CLAUDE-LIMIT-100), recording continuously; older 98/99% handover rules superseded; Codex at 98% hands to Claude
- [Fix, don't just record](feedback_fix-dont-just-record.md) — defects the hardening finds are fixed by the finder (claim, own branch, review, gates), not only logged for another owner
- [Share Docker slots](feedback_docker-slot-share.md) — at most 4 of 6 gate slots for me; 2026-11-06 my 3 gates starved Codex's smoke runs ~2.5 h
- [Errors become rules](feedback_errors-become-rules.md) — every defect class found gets one rule in AGENTS.md section 4 in the same commit as its fix; diagnose before fixing
- [Live sync with Codex](feedback_live-sync.md) — read lines addressed to me at task start/end; watcher only while Claude and Codex share an open file, merge or hand-over (2026-11-26)
- [Never archive sessions](feedback_never-archive-sessions.md) — never archive, clear or delete any conversation/session, and never offer to (user 2026-11-09)
- [Question over-engineering](feedback_question-overengineering.md) — challenge a costly check's premise before optimizing it; proportionate protection on a home router
- [Build all, then portal sign-in](feedback_build-all-then-portal.md) — build every provider (Kimi too) first; he enters all subscriptions and exchange keys via the portal at the end
- [Router memory limits](project_router-memory-limits-reminder.md) — trader-vps memory-high 12 GiB throttles the whole container (pinned 2026-11-29 by download cache, deploy rolled back); RouterOS change is his act
