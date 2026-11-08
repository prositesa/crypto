import subprocess,json
from pathlib import Path
WT='C:\\Users\\NSDAA\\CRYPTO\\.claude\\worktrees\\p5-native-paper-issuer'
HEAD='2ddaa656e0e879b3bf00194c06e35d6dac38d4a4'
SELECTORS=('tests/unit/service/test_paper_runtime.py::test_native_configuration_production_default_500_unprofiled', 'tests/unit/service/test_paper_runtime.py::test_configuration_own_full_lost_or_copied_trust_uses_full_replay[lost]', 'tests/unit/service/test_paper_runtime.py::test_configuration_own_full_lost_or_copied_trust_uses_full_replay[copied]', 'tests/unit/service/test_paper_runtime.py::test_configuration_external_commit_forces_full_replay_and_refuses_duplicate', 'tests/unit/service/test_paper_runtime.py::test_closed_optional_configuration_source_preserves_actual_financial_read', 'tests/unit/service/test_paper_runtime.py::test_configuration_actual_full_survives_observer_loss_without_active_permission[cancel]', 'tests/unit/service/test_paper_runtime.py::test_foreign_registered_backend_refuses_actual_issued_configuration_before_full', 'tests/unit/service/test_paper_runtime.py::test_native_configuration_fee_mismatch_rolls_back_and_keeps_initial_failure_fatal', 'tests/unit/service/test_paper_runtime.py::test_native_configuration_full_activation_and_same_task_source_read', 'tests/unit/service/test_paper_runtime.py::test_configuration_actual_full_survives_observer_loss_without_active_permission[expire]')
assert len(SELECTORS)==10
assert subprocess.check_output(['git','-C',WT,'rev-parse','HEAD'],text=True).strip()==HEAD
assert not subprocess.check_output(['git','-C',WT,'status','--porcelain'])
pg=json.loads(Path('C:\\Users\\NSDAA\\CRYPTO\\.cache\\p6-full-closure\\native-execution-prerequisites-20261107\\paper-native-issuer-v1\\native-default500-performance-v1\\TRUST_CORRECTED_DEFAULT_PREGATE.json').read_text(encoding='utf-8'))
assert pg['exit']==0 and pg['held'] and pg['before']['head'].strip()==HEAD
assert not subprocess.check_output(['docker','ps','--format','{{.Names}}'],text=True).strip()
raise SystemExit(subprocess.run(['C:/Python314/python.exe','-I','C:/Users/NSDAA/CRYPTO/_wf/claude-85437152/run_with_receipt.py',WT,'PAPER-TRUST10-2dda','pytest','--leg','A','--label','PAPER-TRUST10-2dda','--','-x',*SELECTORS],cwd=WT).returncode)
