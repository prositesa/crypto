# Native router legs of Claude's phase-lane branches (trader-test .3, leg B, measurement only)

User decision ROUTER-WHILE-CODEX-STOPPED-20261116. One job at a time through run_with_receipt.py --diagnostic router-pytest --leg B from each lane's frozen worktree. Logs: linux-runs/<label>/; receipts: .cache/integration/receipts/.

| lane | head | verdict | outcomes | seconds | complete | run dir removed | receipt |
|---|---|---|---|---|---|---|---|
| p7 | 0eb40fd6b | GREEN | passed 1521 | 1377.6 | True | True | PROVEN_CLEAN_AND_UNCHANGED |
| p15 | 30fe38481 | GREEN | passed 1953 | 1425.9 | True | True | PROVEN_CLEAN_AND_UNCHANGED |
| p19 | 88dd9bdbd | GREEN | passed 2380 | 1501.1 | True | True | PROVEN_CLEAN_AND_UNCHANGED |
| p14 | 3caaf9b6c | GREEN | passed 2883 | 1521.0 | True | True | PROVEN_CLEAN_AND_UNCHANGED |
| p13 | cae1880dc | GREEN | passed 2824 | 1402.9 | True | True | PROVEN_CLEAN_AND_UNCHANGED |
| p16 | 6db9819ea | GREEN | passed 2900 | 1410.1 | True | True | PROVEN_CLEAN_AND_UNCHANGED |
| p18 | bf9069ae6 | RED | failed 4, passed 3927 | 6653.6 | True | True | PROVEN_CLEAN_AND_UNCHANGED |
| p17 | 9fbd6d51b | RED | failed 1, passed 4218 | 6800.7 | True | True | PROVEN_CLEAN_AND_UNCHANGED |
| p9 | 553b65a41 | RED | failed 1, passed 7067 | 2072.4 | True | True | PROVEN_CLEAN_AND_UNCHANGED |
| p20 | acaca3e81 | RED | failed 1, passed 2370 | 1424.3 | True | True | PROVEN_CLEAN_AND_UNCHANGED |
| p7 | f685231c9 | GREEN | passed 1530 | 1381.6 | True | True | PROVEN_CLEAN_AND_UNCHANGED |
| p8 | b8fd8b8f6 | RED | failed 9, passed 9944 | 7079.7 | True | True | PROVEN_CLEAN_AND_UNCHANGED |

## p18 failed tests
- tests/security/test_proc_sweep.py::test_a_real_child_finds_every_planted_canary_in_its_own_proc_files
- tests/security/test_proc_sweep.py::test_a_real_child_without_canaries_is_clean_for_its_pid
- tests/security/test_proc_sweep.py::test_a_guarded_child_has_its_environ_refused_and_its_cmdline_swept
- tests/security/test_proc_sweep.py::test_an_unguarded_child_mutant_has_its_environ_read

## p17 failed tests
- tests/unit/domain/test_portal_candle_reads.py::test_the_window_property_finds_the_cap_removed

## p9 failed tests
- tests/unit/brain/test_candidates.py::test_an_owner_control_holds_and_its_mutant_turns_it_red[owner-journal-custody]

## p20 failed tests
- tests/unit/domain/test_release_model_mutants.py::test_mutant_turns_its_control_red[exactly 10 GiB refused]

## p8 failed tests
- tests/unit/deploy/test_build_cli_bundle.py::test_installed_mode_0755_mutant_fails_the_admitted_mode_control
- tests/unit/deploy/test_build_cli_bundle.py::test_builder_hashing_the_gzip_bytes_breaks_the_tar_identity
- tests/unit/deploy/test_build_cli_bundle.py::test_named_mutant_turns_its_control_red[artifact-member-rename]
- tests/unit/deploy/test_build_cli_bundle.py::test_named_mutant_turns_its_control_red[bundle-format-rename]
- tests/unit/deploy/test_build_cli_bundle.py::test_named_mutant_turns_its_control_red[bundle-gnu-format]
- tests/unit/deploy/test_build_cli_bundle.py::test_named_mutant_turns_its_control_red[manifest-member-rename]
- tests/unit/deploy/test_build_cli_bundle.py::test_named_mutant_turns_its_control_red[tree-digest-without-format]
- tests/unit/deploy/test_build_cli_bundle.py::test_named_mutant_turns_its_control_red[tree-format-rename]
- tests/unit/deploy/test_build_ollama_model_bundle.py::test_qwen_projector_control_detects_the_removed_check

