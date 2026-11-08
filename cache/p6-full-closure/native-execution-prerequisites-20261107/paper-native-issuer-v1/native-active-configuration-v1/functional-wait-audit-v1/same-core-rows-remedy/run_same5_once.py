import subprocess
WT='C:\\Users\\NSDAA\\CRYPTO\\.claude\\worktrees\\p5-native-paper-issuer'
SELECTORS=('tests/unit/service/test_paper_runtime.py::test_native_configuration_full_activation_and_same_task_source_read', 'tests/unit/service/test_paper_runtime.py::test_native_configuration_fee_mismatch_rolls_back_and_keeps_initial_failure_fatal', 'tests/unit/service/test_paper_runtime.py::test_closed_optional_configuration_source_preserves_actual_financial_read', 'tests/unit/service/test_paper_runtime.py::test_foreign_registered_backend_refuses_actual_issued_configuration_before_full', 'tests/unit/service/test_paper_runtime.py::test_configuration_actual_full_survives_observer_loss_without_active_permission[cancel]')
assert len(SELECTORS)==5
assert subprocess.check_output(["git","-C",WT,"rev-parse","HEAD"],text=True).strip()=='f4b1e44fea63bbc1c3c045cabe521c0c3eec1b01'
assert not subprocess.check_output(["git","-C",WT,"status","--porcelain"])
raise SystemExit(subprocess.run(["C:/Python314/python.exe","-I","C:/Users/NSDAA/CRYPTO/_wf/claude-85437152/run_with_receipt.py",WT,"PAPER-CFG-SAMEROW5-f4b1","pytest","--leg","A","--label","PAPER-CFG-SAMEROW5-f4b1","--","-x",*SELECTORS],cwd=WT).returncode)
