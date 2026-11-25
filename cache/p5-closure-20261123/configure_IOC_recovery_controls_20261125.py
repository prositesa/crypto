from pathlib import Path
import hashlib,json,subprocess,sys
R=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO');C=Path('C:/Users/NSDAA/CRYPTO');A=C/'.cache/integration/p5-continuity-20261124';D=A/'IOC-recovery-current-20261125';H='b5ca93a31c0249d96d196c17d74c89c1da0955a8'
prior=json.loads((A/'writer-cost-baseline/DIAG-P5-POSITIVE-SIZE-c39ccb-FAILED5-B/terminal-summary.json').read_text())
nodes=[r['id'] for r in prior['steps']['pytest-B']['report']['failures']];assert len(nodes)==3
nodes+=['tests/unit/execution/test_plan.py']
review=C/'.cache/p5-closure-20261123/review/p5-financial-59e591.json'
config={'head':H,'context_reference':'8166414b4d4d80fe9ef0064132182c0451d115cb','source':str(R),'test_sha256':hashlib.sha256((R/'tests/unit/service/test_native_paper_fill_protection.py').read_bytes()).hexdigest(),'review_path':str(review),'review_sha256':hashlib.sha256(review.read_bytes()).hexdigest(),'review_scope_note':'Exact combined59e source/test review CLOSED0 reused; Root read only literal enum successor delta. Runtime not qualification; original two passed positive bodies held.','pg_result':str(A/'integrated-p5-current/PG-P5-IOC-LITERALS-b5ca93/result.json'),'expected_source_changes':['src/trader_domain/exec_plan.py'],'expected_test_changes':['tests/unit/execution/test_plan.py','tests/unit/service/test_default_paper_execution.py'],'label':'DIAG-P5-IOC-RECOVERY-b5ca93-CAUSAL-B','target':'x86','nodes':nodes}
p=D/'causal-B.json';assert not p.exists();p.write_text(json.dumps(config,indent=2)+'\n')
subprocess.run([sys.executable,'-I',str(R/'.cache/p5-closure-20261123/workflow_protection_cost_baseline.py'),'prepare',str(p)],check=True)
print(json.dumps({'label':config['label'],'remaining_positive_cases':3,'planner_scope':'whole changed planner test module'}))
