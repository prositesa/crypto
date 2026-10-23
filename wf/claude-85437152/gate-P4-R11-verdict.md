# Final gate P4-R11 on 26e5f6157 — verdict (Claude 85437152, 2026-10-24 ~00:20 local, after the handover)

Run: C:/Users/NSDAA/CRYPTO/.claude/worktrees/project-status-remaining-dd262f/.cache/claude-85437152/gate-root-P4-R11-r2
(.cache/linux-gate/P4-R11/run-0001: summary.json, failures.json, pytest-A/B logs). Tools leg GREEN.

RED: 3 findings against the ledger. Leg A: 31,413 passed, 6 failed, 3 collect, 115 skipped.
Leg B: 31,412 passed, 7 failed, 3 collect, 115 skipped. Everything else is the known ledger set.

1-2. tests/unit/scaffold/test_layout.py::test_section_6_names_every_top_level_directory_and_file_of_the_tree
   (legs A and B): `['gate-run.log']`. ARTEFACT OF THE RUN, not of the code: Claude wrote the gate's own
   log file gate-run.log into the top of the copied tree, so the snapshot contained it. Rerun with the log
   OUTSIDE the copy (and no .gate-head-like extra files at the top level).
3. tests/unit/ctl/test_market_loopback_hub.py::test_the_whole_check_runs_on_the_real_stack_over_loopback_and_leaves_nothing_behind
   (leg B only; leg A passed): connections `['/market/stream', '/public/stream', '/public/stream']` vs the
   expected two, i.e. one extra reconnect to /public/stream. The laptop was heavily loaded (six workflows)
   during the run; likely a timing-dependent reconnect, NOT VERIFIED. 26e5f6157 does not touch the market
   hub (it adds keys/venues, MV14a/b, R12-1). Rerun on a quiet machine; if it recurs, it is a real race.

NEXT (for whoever owns R11 now): rebuild a clean copy of the commit to gate (git archive) with the log
written elsewhere, run `C:/Python314/python.exe -I scripts/linux_gate.py gate --label P4-R11` from it with
Docker otherwise idle; GREEN + ledger-exact => R11 DONE.
