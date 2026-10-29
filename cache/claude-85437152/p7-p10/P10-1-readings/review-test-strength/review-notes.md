# P10-1-readings: adversarial review (test strength)

Reviewer: Claude (workflow subagent, worktree wf_2d4b76c0-7a4-6), 2026-10-29. Read-only on the
slice; nothing committed or pushed. Code read at 449b605f0 (origin/main moved to ea53483b1 since,
a HANDOFF-only change).

## Slice integrity (verified independently)

- PLAN.md is append-only: the sync-state mirror of 2026-10-23 (26137063f, 181,861 bytes, sha256
  65b1c521...551d) is a byte-exact prefix of the live file (207,346 bytes, f9ed28c5...74e5d1), and the
  sync-state mirror of 2026-10-29 (cf7788b1c) equals the live file.
- op-order.md sha256 7946a0be...0390b matches append-check.json.
- Every appended prose line is at most 120 characters and ASCII; table rows are longer.
- Every test name the amendment cites exists on 449b605f0; the code facts cited (brain_outputs.py
  143/382, brain_pack.py:17, brain_targets.py:16-19, plan_vocab B2_SEMANTICS and
  UNPINNED_REF_KINDS, plan_eval BASELINE_BARS/RETENTION_MS/70_000, regime_v1 FLIP_GROUPS and
  DONCHIAN_BARS, SessionType, GLOSSARY without rgm_, ARM64_SPOT_TESTS without trigger/scanner)
  match the code.

## Method

The slice changes no code, so its named mutations target future tasks (OP6-R, OP7-R, OP4, OP9,
OP11). The reviewer mutated the CODE ON MAIN whose behaviour the amendment declares "CONFIRMED as
built" (it relies on today's pins staying), plus the inverse of each decision that changes built
behaviour (to show which pins flip). Scratch copies of src and tests (git archive of 449b605f0)
under the worktree's ignored .cache; one file mutated at a time, restored and checked by sha256.
Windows, C:/Users/NSDAA/CRYPTO/.venv Python, pytest -q -p no:cacheprovider, the house PYTHONPATH.
Baseline on the copy: tests/unit/trigger + tests/unit/scanner 650 passed in 94.55 s.

Driver: mutate.py, runpt.py, run2.py, probe.py in this folder; raw rows: results-*.jsonl.

## Result

59 reviewer mutants on the code the amendment confirms or changes: 53 KILLED, 6 SURVIVED (table.md).
Survivors:
- R10 FORMULA_TAG changed: 64 passed. Real gap (LR-8 (a) requires the labels.3 bump; nothing pins the
  tag). Killed by probes/test_rv_extra.py::test_rv_the_formula_tag_and_the_default_classifier_are_pinned
  (passes unmutated, fails under R10; observed).
- V05 S1 ref REQUIRED -> OPTIONAL (kind-table digest deselected): 385 passed. Only the digest pins it, and
  OP6-R re-pins the digest. Killed by probes/test_rv_probe_s1.py (6 cases pass unmutated, 6 fail under
  V05; observed).
- P19 RETENTION_MS 18,000,000 -> 14,400,000: 386 passed (the retention test scales with the constant).
  Killed by probes/test_rv_probe_retention.py (passes unmutated, fails under P19; observed).
- P14 the `seen_ms > self.now` filter in _Pass.advance removed: 386 passed. Equivalent under the
  evaluator's per-event contract (run_plans ingests then evaluates every observation of a plan's symbols
  at once, and late observations never enter the log: P27 KILLED). If ever reached, the filter consumes
  and drops the newer observation (consumed = log_total). Delete it or assert the contract; no
  contract-respecting test kills it.
- V09 (LR-6 inverse) and P26 (LR-7 item 1 inverse): no current test pins today's behaviour; OP6-R adds
  the pins. P25/P29 (LR-5 inverses) and R09 (LR-8 (a) inverse) are killed exactly by the tests the
  amendment says to reverse (test_r1_a_stale_side_at_activation_is_no_known_false;
  test_a_lock_resets_the_market_groups_and_keeps_a_running_stress_episode plus SP-7).

Other observed facts:
- LR-4 "upper bound 70,000" is not enforced: TriggerParams(btc_state_max_age_ms=7_200_000) constructs on
  449b605f0; probes/test_rv_extra.py::test_rv_the_btc_state_age_cannot_be_raised_above_70_s FAILS on
  main (2 cases; observed).
- Lower-bound GE FALSE in an INVALIDATION: probes/test_rv_probe_trigger.py PASSES on main, i.e. a plan
  whose INVALIDATION is V6 LIQ_FLOW GE 1,000,000 USD FIRES while the V6 sample (a lower bound) reads
  400,000. LR-7 item 4 (b) refuses only LE and leaves this open.
- Open PRs: all 13 checked (gh pr view --json files; #20 and #41 also by git diff origin/main...head since
  gh caps at 100 files). None touches the OP6-R/OP7-R files; PR #42 (claude/p7-p8-docs, created
  2026-10-29T09:02Z) edits docs/GLOSSARY.md, which OP7-C edits for rgm_.
