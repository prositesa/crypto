from pathlib import Path
import hashlib
import json
import subprocess
import sys
R=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
C=Path('C:/Users/NSDAA/CRYPTO')
A=C/'.cache/integration/p5-continuity-20261124'
D=A/'guard-cost-current-20261125'
proof=json.loads((D/'source-proof.json').read_text())
review=C/'.cache/p5-closure-20261123/review/p5-financial-f58ae3.json'
digest='3f34239501605f895d50434782a5616d810baa20a7db953881b7e72cfdcc1593'
assert hashlib.sha256(review.read_bytes()).hexdigest()==digest
pg=A/'integrated-p5-current/PG-P5-GUARD-COST-752ca7/result.json'
assert json.loads(pg.read_text())['exit']==0
v={'head':proof['head'],'context_reference':proof['base'],'source':proof['source'],'test_sha256':proof['test_sha256'],'review_path':str(review),'review_sha256':digest,'review_scope_note':'Actual f58 independent product/fixture C0 reused only for unchanged product; Root direct bounded profile/Future/exception diagnostic review. No independent instrumentation/phase/performance credit','pg_result':str(pg),'expected_source_changes':[],'expected_test_changes':['tests/unit/service/test_native_paper_fill_protection.py'],'label':'DIAG-P5-GUARD-COST-752ca7-NB','target':'test3','nodes':['tests/unit/service/test_native_paper_fill_protection.py::test_delayed_fill_reaches_durable_cover_or_flat']}
p=D/'NB.json'
assert not p.exists()
p.write_text(json.dumps(v,indent=2)+'\n',encoding='utf-8')
subprocess.run([sys.executable,'-I',str(R/'.cache/p5-closure-20261123/workflow_protection_cost_baseline.py'),'prepare',str(p)],check=True)
print(json.dumps({'config':str(p),'label':v['label'],'native_metadata':'TWO_FIXED_PROC_SAMPLES_INSIDE_DIAGNOSTIC_NO_PRODUCTION_SSH','overhead':'NOT_ISOLATED'}))
