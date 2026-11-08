import subprocess,json
from pathlib import Path
WT='C:\\Users\\NSDAA\\CRYPTO\\.claude\\worktrees\\p5-native-paper-issuer'
HEAD='4bd03873b052c51972c91879c17814bca87d9eb8'
SELECTORS=('tests/unit/service/test_paper_runtime.py::test_native_configuration_local_monitoring_diagnostic',)
assert len(SELECTORS)==1
assert subprocess.check_output(['git','-C',WT,'rev-parse','HEAD'],text=True).strip()==HEAD
assert not subprocess.check_output(['git','-C',WT,'status','--porcelain'])
pg=json.loads(Path('C:\\Users\\NSDAA\\CRYPTO\\.cache\\p6-full-closure\\native-execution-prerequisites-20261107\\paper-native-issuer-v1\\native-default500-performance-v1\\BUCKET_DEFAULT_PREGATE.json').read_text(encoding='utf-8'))
assert pg['exit']==0 and pg['held'] and pg['before']['head'].strip()=='857e2dbe81d553ce449eebd5d30100b196430eb8'
assert len(subprocess.check_output(['docker','ps','--format','{{.Names}}'],text=True).splitlines())<4
raise SystemExit(subprocess.run(['C:/Python314/python.exe','-I','C:/Users/NSDAA/CRYPTO/_wf/claude-85437152/run_with_receipt.py',WT,'PAPER-BUCKET500-RECOVERY-4bd0','pytest','--leg','A','--label','PAPER-BUCKET500-RECOVERY-4bd0','--','--capture=tee-sys','-x',*SELECTORS],cwd=WT).returncode)
