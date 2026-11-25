from pathlib import Path
import hashlib
import json
import subprocess
import sys
R=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
C=Path('C:/Users/NSDAA/CRYPTO')
A=C/'.cache/integration/p5-continuity-20261124'
D=A/'paper-native-listing-a2-20261125'
s=json.loads((A/'tool-selected-current/P5-LOCAL-BRAIN-f58ae3-A/terminal-summary.json').read_text())
cases=s['steps']['pytest-A']['report']['failures']
assert len(cases)==5
review=C/'.cache/p5-closure-20261123/review/p5-financial-f58ae3.json'
digest='3f34239501605f895d50434782a5616d810baa20a7db953881b7e72cfdcc1593'
assert hashlib.sha256(review.read_bytes()).hexdigest()==digest
v={'head':'8b5fde8cabbc0b6d086f7b3a01d29a2e659b8fe8','context_reference':'f58ae3cadc809f6586c96d9dd856d0670b557c0f','source':str(R),'test_sha256':hashlib.sha256((R/'tests/unit/service/test_native_paper_fill_protection.py').read_bytes()).hexdigest(),'review_path':str(review),'review_sha256':digest,'review_scope_note':'Prior f58 integrated C0 reused unchanged; exact publicGET/current-owner delta1 read directly by Root, final batch delta review pending; diagnostic only','pg_result':str(A/'integrated-p5-current/PG-P5-NATIVE-LISTING-8b5fde/result.json'),'expected_source_changes':['src/trader/sys/service/paper_service.py'],'expected_test_changes':[],'label':'DIAG-P5-NATIVE-LISTING-8b5fde-FAILED5-B','target':'x86','nodes':[r['id'] for r in cases]}
p=D/'failed5-B.json';assert not p.exists()
p.write_text(json.dumps(v,indent=2)+'\n',encoding='utf-8')
subprocess.run([sys.executable,'-I',str(R/'.cache/p5-closure-20261123/workflow_protection_cost_baseline.py'),'prepare',str(p)],check=True)
print(json.dumps({'config':str(p),'failed_cases':5,'scope':'DIAGNOSTIC_NOT_QUALIFYING'}))
