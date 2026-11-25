from pathlib import Path
import hashlib,json,subprocess,sys
R=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO'); C=Path('C:/Users/NSDAA/CRYPTO'); A=C/'.cache/integration/p5-continuity-20261124'
D=A/'B33-two-fixtures-current-20261125'
prior=json.loads((A/'writer-cost-baseline/DIAG-P5-B33-REPAIRS-c6652a-CAUSAL-B/terminal-summary.json').read_text())
nodes=[r['id'] for r in prior['steps']['pytest-B']['report']['failures']]
assert len(nodes)==2
proof=json.loads((D/'adopted-union-source-proof.json').read_text())
review=C/'.cache/p5-closure-20261123/review/p5-financial-f58ae3.json'
config={'head':proof['head'],'context_reference':proof['base'],'source':str(R),'test_sha256':hashlib.sha256((R/'tests/unit/service/test_native_paper_fill_protection.py').read_bytes()).hexdigest(),'review_path':str(review),'review_sha256':hashlib.sha256(review.read_bytes()).hexdigest(),'review_scope_note':'Prior C0 reused only for unchanged source; Root read actual two fixture corrections. One final combined review pending. Diagnostic only.','pg_result':str(A/'integrated-p5-current/PG-P5-B33-TWO-816641/result.json'),'expected_source_changes':[],'expected_test_changes':sorted(r['path'] for r in proof['paths']),'label':'DIAG-P5-B33-TWO-816641-CAUSAL-B','target':'x86','nodes':nodes}
p=D/'two-controls-B.json'; assert not p.exists();p.write_text(json.dumps(config,indent=2)+'\n')
subprocess.run([sys.executable,'-I',str(R/'.cache/p5-closure-20261123/workflow_protection_cost_baseline.py'),'prepare',str(p)],check=True)
print(json.dumps({'label':config['label'],'nodes':nodes}))
