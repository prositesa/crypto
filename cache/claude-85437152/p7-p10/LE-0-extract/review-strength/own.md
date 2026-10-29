# Reviewer mutation phase 'own' (2026-10-29 12:36:04; Windows .venv; HYPOTHESIS_PROFILE=gate; scratch copies of C:\Users\NSDAA\CRYPTO\.claude\worktrees\wf_2d4b76c0-7a4-8 at a06a5a563; paths ['tests/unit/learn'])

Baseline: exit 0, 30.5 s: `204 passed in 29.15s`

| Id | Category | Mutation | File | Result | First failing test / summary | s |
|---|---|---|---|---|---|---|
| A01 | refusal | human-restore exception granted to any proposer kind | src/trader_domain/learn_adapt.py | SURVIVED | 204 passed in 49.87s | 52.3 |
| A02 | refusal | human-restore exception granted to any change kind | src/trader_domain/learn_adapt.py | SURVIVED | 204 passed in 49.95s | 52.4 |
| A03 | ordering | effect before the manifest's own time accepted | src/trader_domain/learn_adapt.py | SURVIVED | 204 passed in 49.68s | 52.2 |
| A04 | ordering | cooldown ending before the effect accepted | src/trader_domain/learn_adapt.py | SURVIVED | 204 passed in 50.02s | 52.4 |
| A05 | ordering | probation ending before the effect accepted | src/trader_domain/learn_adapt.py | SURVIVED | 204 passed in 42.40s | 44.1 |
| A06 | boundary | regime recovery may jump two levels (0 -> 1) | src/trader_domain/learn_adapt.py | SURVIVED | 204 passed in 42.50s | 44.2 |
| A07 | boundary | symbol throttle expiring AT the effect time accepted | src/trader_domain/learn_adapt.py | SURVIVED | 204 passed in 42.25s | 43.8 |
| A08 | boundary | symbol throttle of exactly 14 days refused | src/trader_domain/learn_adapt.py | SURVIVED | 204 passed in 42.50s | 44.2 |
| A09 | boundary | same-expiry symbol tighten treated as shortened | src/trader_domain/learn_adapt.py | SURVIVED | 204 passed in 36.99s | 38.5 |
| A10 | boundary | predicted frequency of exactly +50 percent refused | src/trader_domain/learn_adapt.py | SURVIVED | 204 passed in 36.93s | 38.4 |
| A11 | boundary | step of exactly 20 percent relative refused | src/trader_domain/learn_adapt.py | SURVIVED | 204 passed in 37.41s | 38.9 |
| A12 | untrusted | stale parameter old value accepted | src/trader_domain/learn_adapt.py | SURVIVED | 204 passed in 37.05s | 38.6 |
| A13 | refusal | new rule version id equal to the old accepted | src/trader_domain/learn_adapt.py | SURVIVED | 204 passed in 35.63s | 37.0 |
| A14 | refusal | new version label equal to the old accepted | src/trader_domain/learn_adapt.py | SURVIVED | 204 passed in 35.51s | 36.9 |
| A15 | refusal | a parameter step does not put the lineage on half-size probation | src/trader_domain/learn_adapt.py | KILLED | FAILED tests/unit/learn/test_adapt.py::test_parameter_step_creates_a_distinct_version_and_half_size_probation | 2.5 |
| A16 | untrusted | champion version of another lineage accepted | src/trader_domain/learn_adapt.py | SURVIVED | 204 passed in 35.54s | 36.9 |
| A17 | untrusted | multiplier query with a family other than the cell's accepted | src/trader_domain/learn_adapt.py | SURVIVED | 204 passed in 32.10s | 33.4 |
| A18 | direction | lowering a raise-TIGHTEN parameter classified TIGHTEN (not LOOSEN) | src/trader_domain/learn_adapt.py | SURVIVED | 204 passed in 32.44s | 33.8 |
| A19 | direction | lowering a NEUTRAL parameter classified TIGHTEN | src/trader_domain/learn_adapt.py | SURVIVED | 204 passed in 33.95s | 35.5 |
| A20 | refusal | ParamSpec with MIXED direction accepted | src/trader_domain/learn_adapt.py | SURVIVED | 204 passed in 32.25s | 33.6 |
| A21 | refusal | ParamSpec default off its grid accepted | src/trader_domain/learn_adapt.py | SURVIVED | 204 passed in 27.93s | 29.4 |
| A22 | direction | PROBATION entry from non-ACTIVE no longer forced LOOSEN | src/trader_domain/learn_adapt.py | KILLED | FAILED tests/unit/learn/test_adapt.py::test_same_factor_recovery_is_still_loosen_and_needs_gate | 2.5 |
| A23 | direction | same-factor demotion (PROBATION->THROTTLED, OFF->RETIRED) not TIGHTEN | src/trader_domain/learn_adapt.py | SURVIVED | 204 passed in 31.80s | 33.5 |
| A24 | refusal | retired lineage resurrected by a state change | src/trader_domain/learn_adapt.py | KILLED | FAILED tests/unit/learn/test_adapt.py::test_recovery_cannot_skip_probation_or_resurrect_a_retired_lineage[RETIRED-new2-PROBATION] | 2.5 |
| A25 | ordering | unsorted symbol throttles accepted in a manifest | src/trader_domain/learn_adapt.py | SURVIVED | 204 passed in 30.73s | 32.1 |
| A26 | ordering | symbol update stops sorting the throttle map | src/trader_domain/learn_adapt.py | KILLED | FAILED tests/unit/learn/test_adapt.py::test_symbol_throttle_is_added_for_an_unlisted_symbol_in_canonical_order | 2.3 |
| A27 | untrusted | duplicate manifest bindings accepted | src/trader_domain/learn_adapt.py | SURVIVED | 204 passed in 28.01s | 29.5 |
| A28 | untrusted | a manifest that names itself as parent accepted | src/trader_domain/learn_adapt.py | SURVIVED | 204 passed in 27.92s | 29.4 |
| A29 | idempotence | duplicate change ids in a manifest accepted | src/trader_domain/learn_adapt.py | SURVIVED | 204 passed in 36.03s | 37.8 |
| A30 | idempotence | re-applied change identity not refused (expected equivalent) | src/trader_domain/learn_adapt.py | SURVIVED | 204 passed in 28.26s | 29.7 |
| A31 | untrusted | evidence window end before start accepted | src/trader_domain/learn_adapt.py | SURVIVED | 204 passed in 30.47s | 31.7 |
| A32 | untrusted | AI proposal without provider/model/CLI/episode accepted | src/trader_domain/learn_adapt.py | SURVIVED | 204 passed in 29.72s | 31.3 |
| A33 | untrusted | stale cell factor old value accepted | src/trader_domain/learn_adapt.py | SURVIVED | 204 passed in 46.42s | 48.7 |
| A34 | untrusted | stale execution factor old value accepted | src/trader_domain/learn_adapt.py | SURVIVED | 204 passed in 30.93s | 32.3 |
| A35 | untrusted | stale reference slot old value accepted | src/trader_domain/learn_adapt.py | SURVIVED | 204 passed in 35.99s | 38.3 |
| A36 | untrusted | champion change from a non-incumbent old version accepted | src/trader_domain/learn_adapt.py | SURVIVED | 204 passed in 37.50s | 39.3 |
| A37 | untrusted | only-STATE-carries-states check removed from CellChange | src/trader_domain/learn_adapt.py | SURVIVED | 204 passed in 51.32s | 53.2 |
| A38 | untrusted | challenger versions unsorted or repeated accepted | src/trader_domain/learn_adapt.py | SURVIVED | 204 passed in 37.23s | 38.8 |
| V01 | untrusted | ManifestView accepts a non-native book | src/trader_domain/learn_view.py | SURVIVED | 204 passed in 45.84s | 48.1 |
| R01 | boundary | SLIPPAGE fires at exactly the allowed excess | src/trader_domain/learn_records.py | SURVIVED | 204 passed in 44.72s | 46.4 |
| R02 | boundary | STOP_TOO_TIGHT fires at exactly stop_min_atr | src/trader_domain/learn_records.py | SURVIVED | 204 passed in 42.23s | 43.8 |
| R03 | boundary | OVERTRADING fires at exactly the allowed excess | src/trader_domain/learn_records.py | SURVIVED | 204 passed in 53.09s | 54.8 |
| R04 | boundary | LATE_ENTRY fires at exactly the allowed extension | src/trader_domain/learn_records.py | SURVIVED | 204 passed in 51.59s | 53.5 |
| R05 | boundary | STOP_TOO_WIDE fires at exactly stop_max_atr | src/trader_domain/learn_records.py | SURVIVED | 204 passed in 51.12s | 53.1 |
| R06 | refusal | quality-flagged example may stay in learning | src/trader_domain/learn_records.py | SURVIVED | 204 passed in 42.76s | 44.5 |
| R07 | refusal | FAIL/UNKNOWN dq verdict example may stay in learning | src/trader_domain/learn_records.py | SURVIVED | 204 passed in 47.91s | 49.6 |
| R08 | refusal | missing fee facts example may stay in learning | src/trader_domain/learn_records.py | SURVIVED | 204 passed in 43.35s | 45.6 |
| R09 | refusal | missing observed ledger example may stay in learning | src/trader_domain/learn_records.py | SURVIVED | 204 passed in 42.97s | 45.2 |
| R10 | refusal | automated example with both or neither plan ids accepted | src/trader_domain/learn_records.py | SURVIVED | 204 passed in 47.05s | 49.0 |
| R11 | refusal | multiplier chain without m_learn accepted | src/trader_domain/learn_records.py | SURVIVED | 204 passed in 42.07s | 43.8 |
| R12 | refusal | brain probability vector not summing to 100 accepted | src/trader_domain/learn_records.py | SURVIVED | 204 passed in 41.56s | 43.3 |
| R13 | refusal | a brain role repeated in one example accepted | src/trader_domain/learn_records.py | SURVIVED | 204 passed in 41.79s | 43.4 |
| R14 | untrusted | frozen plan entry/stop not bound to the shortfall input | src/trader_domain/learn_records.py | SURVIVED | 204 passed in 48.38s | 49.9 |
| R15 | untrusted | recorded shortfall not bound to its execution inputs | src/trader_domain/learn_records.py | SURVIVED | 204 passed in 40.29s | 41.8 |
| R16 | untrusted | instrument margin model / side not bound to the execution | src/trader_domain/learn_records.py | SURVIVED | 204 passed in 47.23s | 49.3 |
| R17 | refusal | long with stop above entry accepted | src/trader_domain/learn_records.py | SURVIVED | 204 passed in 47.31s | 49.4 |
| R18 | refusal | linear contract multiplier other than one accepted | src/trader_domain/learn_records.py | SURVIVED | 204 passed in 43.13s | 45.2 |
| R19 | untrusted | non-normalized ExactRatio accepted | src/trader_domain/learn_records.py | SURVIVED | 204 passed in 45.70s | 47.4 |
| R20 | untrusted | Shortfall with economic net not equal to its terms accepted | src/trader_domain/learn_records.py | SURVIVED | 204 passed in 49.69s | 51.8 |
| R21 | untrusted | Shortfall settlement difference not checked | src/trader_domain/learn_records.py | SURVIVED | 204 passed in 49.61s | 51.7 |
| R22 | untrusted | expected regime UNKNOWN scored as WRONG_REGIME | src/trader_domain/learn_records.py | SURVIVED | 204 passed in 45.91s | 47.4 |
| R23 | untrusted | observed regime UNKNOWN scored as WRONG_REGIME | src/trader_domain/learn_records.py | SURVIVED | 204 passed in 48.73s | 50.4 |
| R24 | refusal | autopsy policy with stop_min > stop_max accepted | src/trader_domain/learn_records.py | SURVIVED | 204 passed in 42.50s | 44.0 |
| R25 | refusal | short with stop below entry accepted | src/trader_domain/learn_records.py | SURVIVED | 204 passed in 42.43s | 44.0 |
| S01 | boundary | design effect floor at 1 removed | src/trader_domain/learn_stats.py | SURVIVED | 204 passed in 41.65s | 43.6 |
| S02 | boundary | HAC factor floor at 1 removed | src/trader_domain/learn_stats.py | SURVIVED | 204 passed in 42.46s | 44.4 |
| S03 | boundary | DL n0 lower clamp removed | src/trader_domain/learn_stats.py | SURVIVED | 204 passed in 46.07s | 48.0 |
| S04 | boundary | DL n0 upper clamp removed for tau > 0 | src/trader_domain/learn_stats.py | SURVIVED | 204 passed in 46.31s | 48.1 |
| S05 | untrusted | DL non-positive cell variance no longer falls back | src/trader_domain/learn_stats.py | SURVIVED | 204 passed in 43.21s | 45.1 |
| S06 | boundary | window eviction includes the exact window edge | src/trader_domain/learn_stats.py | KILLED | FAILED tests/unit/learn/test_seq.py::test_kernel_golden_hash_in_this_process | 17.6 |
| S07 | boundary | capacity check ignores an oldest item exactly at the window edge | src/trader_domain/learn_stats.py | SURVIVED | 204 passed in 42.02s | 43.8 |
| S08 | ordering | exchange time regression in advance() accepted | src/trader_domain/learn_stats.py | SURVIVED | 204 passed in 42.02s | 43.9 |
| S09 | untrusted | negative Kish weights accepted | src/trader_domain/learn_stats.py | SURVIVED | 204 passed in 59.10s | 61.2 |
| S10 | untrusted | normal_cdf tails swapped (untested public function) | src/trader_domain/learn_stats.py | SURVIVED | 204 passed in 43.29s | 44.9 |
| S11 | untrusted | Wilson successes > total accepted | src/trader_domain/learn_stats.py | SURVIVED | 204 passed in 47.00s | 49.3 |
| S12 | ordering | long window starts decaying (all-history window) | src/trader_domain/learn_stats.py | KILLED | FAILED tests/unit/learn/test_seq.py::test_kernel_golden_hash_in_this_process | 17.8 |
| Q01 | boundary | CUSUM alarms at score == h | src/trader_domain/learn_seq.py | SURVIVED | 204 passed in 36.21s | 37.8 |
| Q02 | untrusted | CUSUM clipped-increment state bound removed | src/trader_domain/learn_seq.py | SURVIVED | 204 passed in 44.03s | 46.0 |
| Q03 | untrusted | EB log-e equation check removed (nonzero observations) | src/trader_domain/learn_seq.py | SURVIVED | 204 passed in 54.19s | 56.0 |
| Q04 | boundary | CUSUM sigma_ref floor 0.5R removed at registration | src/trader_domain/learn_seq.py | SURVIVED | 204 passed in 56.26s | 58.5 |
| Q05 | refusal | infeasible ARL0 target accepted by h_for_arl0 | src/trader_domain/learn_seq.py | SURVIVED | 204 passed in 37.22s | 39.3 |
| Q06 | boundary | e-LOND threshold rounded down (overspends alpha) | src/trader_domain/learn_seq.py | KILLED | FAILED tests/unit/learn/test_seq.py::test_kernel_golden_hash_in_this_process | 18.4 |
| Q07 | untrusted | EB bounded-sum state checks removed | src/trader_domain/learn_seq.py | SURVIVED | 204 passed in 37.33s | 38.8 |
| Q08 | untrusted | upper CUSUM uses mu_ref instead of mu_bad as reference | src/trader_domain/learn_seq.py | KILLED | FAILED tests/unit/learn/test_seq.py::test_kernel_golden_hash_in_this_process | 20.4 |
| Q09 | untrusted | mixture n_needed with sd 0 no longer unknown | src/trader_domain/learn_seq.py | SURVIVED | 204 passed in 31.47s | 32.9 |
| Q10 | boundary | EB crossed uses strict inequality (expected near-equivalent) | src/trader_domain/learn_seq.py | SURVIVED | 204 passed in 58.42s | 60.3 |
