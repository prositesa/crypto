import subprocess,json
from pathlib import Path
WT='C:\\Users\\NSDAA\\CRYPTO\\.claude\\worktrees\\p5-native-paper-issuer'
HEAD='04c1e0b8b74a004b929b7fca8070c6a4b2dee7de'
SELECTORS=('tests/unit/service/test_paper_runtime.py::test_native_configuration_local_monitoring_diagnostic',)
assert len(SELECTORS)==1
assert subprocess.check_output(['git','-C',WT,'rev-parse','HEAD'],text=True).strip()==HEAD
assert not subprocess.check_output(['git','-C',WT,'status','--porcelain'])
pg=json.loads(Path('C:\\Users\\NSDAA\\CRYPTO\\.cache\\p6-full-closure\\native-execution-prerequisites-20261107\\paper-native-issuer-v1\\native-default500-performance-v1\\LOCAL_DEFAULT_PREGATE.json').read_text(encoding='utf-8'))
assert pg['exit']==0 and pg['held'] and pg['before']['head'].strip()==HEAD
assert len(subprocess.check_output(['docker','ps','--format','{{.Names}}'],text=True).splitlines())<4
raise SystemExit(subprocess.run(['C:/Python314/python.exe','-I','C:/Users/NSDAA/CRYPTO/_wf/claude-85437152/run_with_receipt.py',WT,'PAPER-LOCAL500-04c1','pytest','--leg','A','--label','PAPER-LOCAL500-04c1','--','--capture=tee-sys','-x',*SELECTORS],cwd=WT).returncode)
