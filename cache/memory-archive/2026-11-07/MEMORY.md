- [AI trader desktop app](project_ai-trader-desktop.md) - the project, its history and working rules; CURRENT state is docs/HANDOFF.md (Now + work board)
- [Continue without asking](feedback_continue-without-asking.md) — sequential handoff in the same checkout; reuse completed work and saved checks, continue at the first unfinished step; chain phases without needless questions
- [Isolate secret output](feedback_secret-output-isolation.md) — he pastes whole terminal sessions; secret-printing commands go in their own window/step

Index note (2026-10-22, Claude 4dacd28e): this file is only the index (it is loaded every session and was cut off at ~115 of 3589 lines).
The long dated status log that was here is now at the end of project_ai-trader-desktop.md, section "Index status log (moved 2026-10-22)"; keep new status in docs/HANDOFF.md.
- [Codex <-> Claude cross memory](reference_codex-claude-cross-memory.md) — Codex's own memory DB is empty; its context is ~/.codex/sessions transcripts; how each reads the other safely
- [PR workflow and current claims](project_pr-workflow.md) — current task/source/evidence/owner/NEXT are in docs/HANDOFF.md; reuse completed proofs and merge reviewed ready PRs under the current rule. Old dated PR pointers are historical; never resume PR4/R11 or closed Phase4 from this index.
- Kimi Code joined the balance 2026-10-23 (readme-answers, AGENTS.md section 3): third balancing assistant beside Claude and Codex — SAME shared memory, SAME GitHub, SAME HANDOFF work board and PR rule; claims named (Kimi Code + session + win-naji); its session logs at C:/Users/NSDAA/.kimi-code/sessions/ (see reference_codex-claude-cross-memory.md)
- HISTORICAL 2026-10-29 owners: Claude finishes P5, Kimi Code owns P6, Codex01a187fc owns P7/P8 (P8 added by user2026-10-30) through their qualified continuation; original P5-P20 takeover is superseded for P6/P7. See current HANDOFF and project_pr-workflow.md.
- [Lean agent use](feedback_lean-agent-use.md) — no agents for small things, no re-mapping, gates/merges by command, one review per real PR; pace the quota
- [Arabic only](feedback_arabic-only.md) — every reply to the user in Arabic, short; he objected to English replies on 2026-10-30
- [Status reports credit others](feedback_status-reports-credit-others.md) — check Codex/Kimi branches before saying 'not started'; report logic-written vs wired vs merged

- 2026-10-31 latest ownership: user transfers stoppedClaude85437152 Phase5 toROOTCodex01a187fc, continuingSAMEPR76/branch/work. His nextinstruction explicitly runs independent5/6 inparallel withdisjointfileleases. Fullyclose5/6, thenpreserved7then8. Samecanonicalmemory/GitHub/evidence; currentHANDOFF controls. No9-20transfer oracceptance/user-only waiver.
- [Stop at 1% quota left](feedback_stop-at-2-percent.md) — at 99% weekly used (user 2026-11-04; was 98%): stop, hand over to Codex to continue from the exact point with a prompt that reuses passed checks
- [Fix, don't just record](feedback_fix-dont-just-record.md) — defects the hardening finds are fixed by the finder (claim, own branch, review, gates), not only logged for another owner
- [Share Docker slots](feedback_docker-slot-share.md) — at most 4 of 6 gate slots for me; 2026-11-06 my 3 gates starved Codex's smoke runs ~2.5 h
