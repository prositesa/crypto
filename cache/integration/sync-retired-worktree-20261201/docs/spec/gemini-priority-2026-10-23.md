# User decision — Gemini priority (2026-10-23)

**Binding.** This supersedes RD-Q-24 ("DISABLED in v1, adapter interface kept") in `docs/spec/readme-answers.md` until that file is fully aligned.

## Decision

1. **Remove DISABLED** for Gemini in v1 policy.
2. **Add Gemini to priorities** immediately after R11 / Phase 4 close-out (MV14, R12, R14 as needed).
3. Build the real Gemini adapter, harness integration, isolation/tests, and enablement — do not leave a permanent stub.
4. PRB-12 remains available if the build requires it; the user did not re-forbid it.

## Source

User (Arabic): «ازل تعليق disabled اضف جيميناي الى الاولوليات» after confirming Gemini should be prioritized after R11.

## Priority order (post-R11)

1. Finish R11 (mutations + final gate)
2. Close remaining Phase 4 items (MV14 / R12 / R14…)
3. **Gemini build + enable**
4. Continue OMS (Phase 5) and later phases per plan

## Stale wording

Owner documents that still say "Gemini DISABLED in v1" (e.g. DEP-04, ARCHITECTURE AR-P-08 notes, DEPLOYMENT_DESKTOP DP-W6) are **stale** relative to this decision. Agents treat this file and the superseded RD-Q-24 answer as binding.
