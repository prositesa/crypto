from pathlib import Path
import hashlib
import json
import subprocess
import sys
R=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO');C=Path('C:/Users/NSDAA/CRYPTO');A=C/'.cache/integration/p5-continuity-20261124';D=A/'guard-finite-current-20261125'
proof=json.loads((D/'source-proof.json').read_text());review=C/'.cache/p5-closure-20261123/review/p5-financial-f58ae3.json';digest=hashlib.sha256(review.read_bytes()).hexdigest();assert digest=='3f34239501605f895d50434782a5616d810baa20a7db953881b7e72cfdcc1593'
v={'head':proof['head'],'context_reference':proof['base'],'source':proof['source'],'test_sha256':proof['test_sha256'],'review_path':str(review),'review_sha256':digest,'review_scope_note':'Prior unchanged source C0 retained; Root exact finite monitoring/lifecycle diagnostic read, no independent instrumentation/phase credit','pg_result':str(A/'integrated-p5-current/PG-P5-GUARD-FINITE-9d2d2c/result.json'),'expected_source_changes':[],'expected_test_changes':sorted(row['path'] for row in proof['paths']),'label':'DIAG-P5-GUARD-FINITE-9d2d2c-UNIT-B','target':'x86','nodes':[proof['first_run_selector']]}
p=D/'unit-B.json';assert not p.exists();p.write_text(json.dumps(v,indent=2)+'\n',encoding='utf-8')
subprocess.run([sys.executable,'-I',str(R/'.cache/p5-closure-20261123/workflow_protection_cost_baseline.py'),'prepare',str(p)],check=True)
print(json.dumps({'label':v['label'],'unit_before_native':True}))
