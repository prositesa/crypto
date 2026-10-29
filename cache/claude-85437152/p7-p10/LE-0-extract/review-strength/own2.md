# Reviewer mutation phase 'own2' (2026-10-29 12:37:54; Windows .venv; HYPOTHESIS_PROFILE=gate; scratch copies of C:\Users\NSDAA\CRYPTO\.claude\worktrees\wf_2d4b76c0-7a4-8 at a06a5a563; paths ['tests/unit/learn'])

Baseline: exit 0, 43.1 s: `204 passed in 41.27s`

| Id | Category | Mutation | File | Result | First failing test / summary | s |
|---|---|---|---|---|---|---|
| Q11 | boundary | increment clip band floored at h = 15 (only the THROTTLE h is tested) | src/trader_domain/learn_seq.py | SURVIVED | 204 passed in 42.44s | 44.6 |
| S13 | ordering | batch build sorts by time only, not by (time, source) | src/trader_domain/learn_stats.py | KILLED | FAILED tests/unit/learn/test_learn_properties_stats.py::test_equal_timestamp_batch_is_order_invariant_after_canonical_source_sort | 10.5 |
