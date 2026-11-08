from __future__ import annotations
import hashlib,json,subprocess
from pathlib import Path
Q=Path(__file__).parent
W=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-reconciliation-runtime')
proof=json.loads((Q/'PROOF.json').read_text(encoding='utf-8'))
assert hashlib.sha256((W/'src/trader_domain/exec_publication.py').read_bytes()).hexdigest()==proof['source_sha256']
assert hashlib.sha256((W/'tests/unit/domain/test_native_recon_schema_adapter.py').read_bytes()).hexdigest()==proof['test_sha256']
packet=json.loads((Q/'CHECKS.json').read_text(encoding='utf-8'))
assert [r['exit'] for r in packet['results']]==[0,0,0,0,0,2]
(Q/'CHECKS_PREP_ERROR.json').write_bytes((Q/'CHECKS.json').read_bytes())
(Q/'IMPORTS_PREP_ERROR.log').write_bytes((Q/'IMPORTS.log').read_bytes())
argv=['C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe','-I','-B','-X','utf8',str(Q.parents[4]/'IMPORTS_ACTUAL_SYSTEM_UNION.py')]
with (Q/'IMPORTS.log').open('wb') as log:
    done=subprocess.run(argv,cwd=W,stdout=log,stderr=subprocess.STDOUT)
packet['results'][-1]={'name':'imports','argv':argv,'exit':done.returncode,'log_sha256':hashlib.sha256((Q/'IMPORTS.log').read_bytes()).hexdigest()}
packet['source_sha256']=proof['source_sha256']
packet['test_sha256']=proof['test_sha256']
packet['prep_correction']='Only nonexistent helper path parent index5->4; original before-target failure preserved. Five completed unchanged source checks reused, not replayed.'
(Q/'CHECKS.json').write_text(json.dumps(packet,indent=2)+'\n',encoding='utf-8')
print((Q/'IMPORTS.log').read_text(encoding='utf-8',errors='replace')[-5000:])
raise SystemExit(done.returncode)
