# MERGE OF brain-stage-a INTO main (2026-10-16)

State: the lead ran `git merge --no-commit --no-ff brain-stage-a` in the main tree C:/Users/NSDAA/CRYPTO.
- main side: HEAD 7422441 (Phase 4 R0-R4 risk L0, multi-venue MV0-MV1; plans .cache/p4-design/PLAN.md and .cache/mv-design/PLAN.md).
- brain side: 9956bf2 on branch brain-stage-a (brain stage A, B0-B5; plan .cache/brain-design/PLAN.md), worktree C:/Users/NSDAA/CRYPTO-brain (read it, never write there).
- Common base: 6ef8fe1.
- The merge is in progress, uncommitted. Textual conflicts: src/trader/config/keys.py and src/trader/config/settings.py. Everything else auto-merged, which does NOT mean it is right.

## Task MERGE-1: finish the merge so both sides keep every behaviour and the full gate is green

1. Resolve the two conflicted files by keeping BOTH sides' content and intent (read `git diff 6ef8fe1 7422441 -- <file>` and `git diff 6ef8fe1 9956bf2 -- <file>` for each). Never pick one side wholesale. Do not run git add, git commit, git checkout, git reset, git stash or git merge: leave the resolved files in the working tree; the lead stages and commits.
2. Known semantic hazards (resolve each at the root and test it):
   a. P4 R0's MONEY_TOKENS static rule flags brain_calibration.py log-loss names. Rename the brain names to *_log_score / *_prob_* style names that the rule accepts (in source, tests and docs); never shrink MONEY_TOKENS or weaken the rule.
   b. Two human-only mechanisms: P4 R1's HUMAN_ONLY_PREFIXES and B0's NamespaceRule.human_rows_only. Keep ONE mechanism that covers every key either side protects (the union), with one test table, and keep every existing test assertion of both sides passing (adapt tests only where they name the removed mechanism, keeping what they assert).
   c. Two canonical JSON encoders: keep trader_domain.canonical_json (the brain's module, if that is its name; otherwise the module the brain side created) as the single encoder; trader_domain.risk_records must import it instead of defining its own; byte-identical output for every existing golden of both sides (prove it with a test over both sides' goldens).
   d. Regenerate config/settings/defaults.export.toml with the project's own generator so it matches the merged registry (the test that pins it tells you how).
3. Also check the auto-merged shared tables for semantic overlaps: tests/architecture (tripwires, scope rules, contracts tables, import contracts and pyproject contracts: the contract count must be the union of both sides), config keys and registry rows, GLOSSARY, docs/AI_AGENT.md and docs/AI_PROVIDERS.md, and any duplicate public names.
4. Acceptance: the full gate green and ledger-exact (no new ledger rows), every test of both parents present and passing (compare the collected test ids of both parents with the merged tree and list any id that disappeared, each with a reason), and the mutations: (i) delete one key from the merged human-only set -> a test fails; (ii) make risk_records define its own encoder again with a different separator -> a test fails; (iii) put a log-loss name back into brain_calibration.py -> the MONEY_TOKENS rule fails; (iv) drop one contract from pyproject -> a test fails.
