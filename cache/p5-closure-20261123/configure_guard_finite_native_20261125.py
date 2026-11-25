from pathlib import Path
import json
import subprocess
import sys
R=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO');C=Path('C:/Users/NSDAA/CRYPTO');A=C/'.cache/integration/p5-continuity-20261124';D=A/'guard-finite-current-20261125'
v=json.loads((D/'unit-B.json').read_text());label=v['label'];unit=A/'writer-cost-baseline'/label
assert json.loads((unit/'cleanup.json').read_text())['removed']
timing=json.loads((unit/'terminal-timing.json').read_text());assert timing['receipt_exit']==0
v.update(label='DIAG-P5-GUARD-FINITE-9d2d2c-NB',target='test3',nodes=['tests/unit/service/test_native_paper_fill_protection.py::test_delayed_fill_reaches_durable_cover_or_flat'],required_unit_archive=json.loads((unit/'archive.json').read_text()),unit_control_green=True)
p=D/'NB.json';assert not p.exists();p.write_text(json.dumps(v,indent=2)+'\n',encoding='utf-8')
subprocess.run([sys.executable,'-I',str(R/'.cache/p5-closure-20261123/workflow_protection_cost_baseline.py'),'prepare',str(p)],check=True)
print(json.dumps({'label':v['label'],'unit_control_green':True}))
