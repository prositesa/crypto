import subprocess,sys,json
from pathlib import Path
WT='C:\\Users\\NSDAA\\CRYPTO\\.claude\\worktrees\\p5-live-runtime-inputs'
Q='C:\\Users\\NSDAA\\CRYPTO\\.cache\\p6-full-closure\\p5-native-order-machine-20261106\\source-ready-v2\\runtime-composition-next\\implementation-inputs\\consumed-aggregate-v2\\system-startup-consumer-v1\\causal-controls-v1'
SELECTORS=('tests/unit/service/test_runtime_inputs.py::test_actual_system_startup_cancelled_observer_revoke_retains_physical_read', 'tests/unit/service/test_runtime_inputs.py::test_actual_system_startup_rechecks_original_method_and_startup_owner[instance_resume]', 'tests/unit/service/test_runtime_inputs.py::test_actual_system_startup_rechecks_original_method_and_startup_owner[class_resume]', 'tests/unit/service/test_runtime_inputs.py::test_actual_system_startup_rechecks_original_method_and_startup_owner[startup_owner]', 'tests/unit/service/test_runtime_inputs.py::test_actual_system_startup_missing_secondary_actor_uses_original_records_census')
assert tuple(json.loads((Path(Q)/'SELECTORS.json').read_text(encoding='utf-8')))==SELECTORS
assert subprocess.check_output(['git','-C',WT,'rev-parse','HEAD'],text=True).strip()=='acfa252623ebd79d0193fb6068ebb5f6d25eabf0'
assert not subprocess.check_output(['git','-C',WT,'status','--porcelain'])
subprocess.run(['docker','info','--format','{{.ServerVersion}}'],check=True)
assert not subprocess.check_output(['docker','ps','-q']).strip()
command=[sys.executable,'-I','C:/Users/NSDAA/CRYPTO/_wf/claude-85437152/run_with_receipt.py',WT,'ROOTSYS-CAUSAL5-acfa','pytest','--leg','A','--label','ROOTSYS-CAUSAL5-acfa','--','-x',*SELECTORS]
r=subprocess.run(command,cwd=WT,capture_output=True,text=True,encoding='utf-8',errors='replace')
(Path(Q)/'NATIVE5_WRAPPER.log').write_text(r.stdout+r.stderr,encoding='utf-8')
print(r.stdout[-6000:]);print(r.stderr[-1000:]);sys.exit(r.returncode)
