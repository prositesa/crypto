| Id | Mutation | Result | Evidence | s |
|---|---|---|---|---|
| baseline | none | PASS | 204 passed in 38.16s | 40 |
| R-A1 | symbol until <= effect check removed | SURVIVED | 204 passed in 32.76s | 34 |
| R-A2 | regime recovery one-level cap widened to two levels | SURVIVED | 204 passed in 27.84s | 29 |
| R-A3 | candidate clock ordering check removed | SURVIVED | 204 passed in 25.47s | 27 |
| R-A4 | HUMAN proposer not required for undo/restore gate exemption | SURVIVED | 204 passed in 25.58s | 27 |
| R-A5 | new version label may equal the parent label | SURVIVED | 204 passed in 24.79s | 26 |
| R-A6 | m_learn_of family/cell mismatch accepted | SURVIVED | 204 passed in 22.36s | 24 |
| R-A7 | manifest canonical key order not enforced | SURVIVED | 204 passed in 21.70s | 23 |
| R-A8 | change identity applied twice accepted | SURVIVED | 204 passed in 24.48s | 26 |
| R-A9 | exec stale old value accepted | SURVIVED | 204 passed in 35.36s | 37 |
| R-A10 | reference stale old value accepted | SURVIVED | 204 passed in 37.84s | 39 |
| R-A11 | OFF/RETIRED/THROTTLED state move always TIGHTEN | SURVIVED | 204 passed in 35.92s | 38 |
| R-A12 | AI proposer provenance not required | SURVIVED | 204 passed in 30.87s | 32 |
| R-A13 | ParamSpec MIXED direction accepted | SURVIVED | 204 passed in 34.73s | 36 |
| R-A14 | minor version without parent accepted | SURVIVED | 204 passed in 35.45s | 37 |
| R-A15 | shortened check ignores in-force (any stored entry) | KILLED | FAILED tests/unit/learn/test_adapt.py::test_symbol_downward_only_including_time_extension_and_human_restore | 1 failed, 15 passed in 1.09s | 3 |
| R-S1 | CUSUM sigma floor 0.5R removed at registration | SURVIVED | 204 passed in 37.50s | 39 |
| R-S2 | CUSUM alarm at S >= h instead of S > h | SURVIVED | 204 passed in 37.26s | 39 |
| R-S3 | EB crossing strict instead of E >= 1/alpha | SURVIVED | 204 passed in 32.90s | 34 |
| R-S4 | CS half-width uses ln(1/alpha) instead of ln(2/alpha) | KILLED | FAILED tests/unit/learn/test_seq.py::test_kernel_golden_hash_in_this_process | 1 failed, 23 passed in 1.08s | 2 |
| R-S5 | FIR start ignored at registration | KILLED | FAILED tests/unit/learn/test_seq.py::test_registration_takes_h_from_siegmund_and_the_clip_from_the_class_c_ratio | 1 failed, 22 passed in 0.87s | 2 |
| R-R1 | recorded shortfall not bound to execution inputs | SURVIVED | 204 passed in 42.42s | 44 |
| R-R2 | bad data-quality verdict not forced out of learning | SURVIVED | 204 passed in 35.30s | 37 |
| R-R3 | brain probabilities need not sum to 100 | SURVIVED | 204 passed in 28.38s | 30 |
| R-R4 | m_learn not required in the recorded multiplier chain | SURVIVED | 204 passed in 28.52s | 30 |
| R-R5 | planned entry/stop not bound to shortfall input | SURVIVED | 204 passed in 24.83s | 26 |
