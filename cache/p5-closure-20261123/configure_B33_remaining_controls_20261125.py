from pathlib import Path
import ast
import hashlib
import json
import subprocess
import sys
R=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO');C=Path('C:/Users/NSDAA/CRYPTO')
A=C/'.cache/integration/p5-continuity-20261124';D=A/'B33-current-repairs-20261125'
original=json.loads((A/'tool-selected-current/P5-INVALIDATION-c1af57-B/terminal-summary.json').read_text())['steps']['pytest-B']['report']['failures']
nodes=[];removed=[]
for row in original:
    path,subject=row['id'].split('::',1);name=subject.split('[',1)[0]
    current={n.name for n in ast.parse((R/path).read_bytes()).body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))}
    (nodes if name in current else removed).append(row['id'])
assert len(nodes)==5 and len(removed)==3
review=C/'.cache/p5-closure-20261123/review/p5-financial-f58ae3.json';digest=hashlib.sha256(review.read_bytes()).hexdigest()
assert digest=='3f34239501605f895d50434782a5616d810baa20a7db953881b7e72cfdcc1593'
value={'head':'c6652ad0784cea67af22badef76c611ebaf85f16','context_reference':'8b5fde8cabbc0b6d086f7b3a01d29a2e659b8fe8','source':str(R),'test_sha256':hashlib.sha256((R/'tests/unit/service/test_native_paper_fill_protection.py').read_bytes()).hexdigest(),'review_path':str(review),'review_sha256':digest,'review_scope_note':'Prior unchanged source/fixture C0 reused; Root actual publicGET+six-test contract deltas read directly, final integrated review pending; no qualification','pg_result':str(A/'integrated-p5-current/PG-P5-B33-REPAIRS-c6652a/result.json'),'expected_source_changes':[],'expected_test_changes':sorted(json.loads((D/'core/MANIFEST.json').read_text())['paths']),'label':'DIAG-P5-B33-REPAIRS-c6652a-CAUSAL-B','target':'x86','nodes':nodes,'original_failed_internal_forgery_cases_cancelled_by_user':removed}
p=D/'remaining-controls-B.json';assert not p.exists();p.write_text(json.dumps(value,indent=2)+'\n',encoding='utf-8')
subprocess.run([sys.executable,'-I',str(R/'.cache/p5-closure-20261123/workflow_protection_cost_baseline.py'),'prepare',str(p)],check=True)
print(json.dumps({'remaining_controls':5,'original_failed_internal_forgery_cases_retired':3,'scope':'DIAGNOSTIC_NOT_QUALIFYING'}))
