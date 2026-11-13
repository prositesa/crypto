---
name: feedback_errors-become-rules
description: "Every defect class found (gate, review, router, cleanup) gets one short rule in AGENTS.md section 4 in the same commit as its fix, so no assistant repeats it"
metadata:
  node_type: memory
  type: feedback
  originSessionId: 85437152-55c0-479b-ac80-6607b16cd72c
  modified: 2026-11-13T16:51:33.778745+00:00
---

When I or Codex find a class of error (a RED gate cause, a review finding, a router-only failure, a cleanup slip), write one short rule for it in AGENTS.md section 4 ("Lessons" list after the three test-authoring mistakes) in the same commit as the fix, and tell Codex in HANDOFF. Read that list at session start before writing tests or running gates.

**Why:** 2026-11-07 the user said «هاذي المشاكل والأخطاء اللي تكتشفونها تعلموها عشان ماتعيدونها» after a day of avoidable REDs (1 s functional deadline, sleep(0) spin starving a thread on arm64, a nested subprocess hang, guessed fixes before diagnosis, full gates too slow under load). Recorded in readme-answers 2026-11-07; first list is AGENTS.md section 4 items (4)-(11).

**How to apply:** fix → add the rule → commit both together. Diagnose with evidence (stack dumps, timings on the failing platform) before changing code; never stack guesses. Related: [[feedback_fix-dont-just-record]], [[feedback_docker-slot-share]].

**Added 2026-11-07 evening (user, binding until phase 20):** before any merge-supporting gate run `_wf/claude-85437152/pregate.py <worktree>` and the focused leg it prints (GREEN with a receipt); never guess a fix («ممنوع التخمين»): measure the cause first and state it; follow the parallel-work law in AGENTS.md section 4 (one writer per file, the changer runs every owner's affected tests, trains only, notices before shared-infrastructure changes, full gates run alone).

**2026-11-13 retained lessons:** Python-only replay and ancestry scans need the original Writer budget checkpoint even if later SQL is budgeted. Keep the complete exact-one-match scan after an early candidate; public/model selector controls do not establish native receiver authority. Strict Pydantic copies must preserve typed nested dataclass fields (`getattr`), not feed `model_dump()` dictionaries back into an exact-type contract. The concrete rules and original failures/results are in the existing PRIMARY branch's AGENTS.md, mistakes-ledger and HANDOFF (PR181); phase acceptance remains separate from bounded diagnostics. Discover source paths with `rg --files`; inspect the actual evidence producer's filenames before reading logs. Active `OUTER.*` outputs acquire `ROOT_OUTER.*` names only when archived.


**2026-11-13 host preparation lessons:** Source transformation proofs must use uniquely anchored original fragments and compare the complete reconstructed candidate bytes; repeated shared except clauses cannot identify a reverse replacement uniquely. Parse workflow Python before execution and fail before mutations. JavaScript raw templates still need nested literal backticks escaped or omitted; a parser/template refusal before tool invocation supplies no product or PR result. Preserve the refused workflow/output before correcting it.

**2026-11-13 native ownership and continuity lessons:** A retained public entrypoint also needs its replaceable native selector/helper definitions captured. Cleanup must preserve the first original error with secondary causes and still attempt every owned row and original owner cleanup. Explicit authenticated denial grants no work and proves no cleanup: genuine terminal, pipe EOF and original session close are separate facts; generic EOF or malformed transport is never evidence of revocation. Verify recovery through the actual production factory/restart call path, not only a direct recovery unit call. Closed-family bool guards do not narrow legacy callers statically; use exact native class checks before old-only fields, never a fake SID.

**2026-11-13 source and artifact preflight:** Compare current canonical amendments with the actual inherited task-branch bytes before sealing a pin. Preserve both and the exact Git delta; reconcile the same filename only after qualification, never strip text or repin to satisfy a check. Cache/evidence belong to the canonical CRYPTO owner: use resolved absolute canonical paths when reading them from temporary worktrees, and inspect actual JSON keys/producer paths before selecting fields. The detailed source findings, original failures and qualification limits stay in existing AGENTS, mistakes-ledger and HANDOFF; this shared note is durable guidance, not another current work board.
