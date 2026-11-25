from pathlib import Path
import hashlib,json,subprocess,sys
R=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO');C=Path('C:/Users/NSDAA/CRYPTO');A=C/'.cache/integration/p5-continuity-20261124';D=A/'guard-finite-f934-20261125'
proof=json.loads((D/'source-proof.json').read_text());assert proof['head']=='2c0762be78b85bd2d65c112c2c8c2eb02860e8ea'
review=C/'.cache/p5-closure-20261123/review/p5-financial-06f5f7.json';digest=hashlib.sha256(review.read_bytes()).hexdigest();assert digest=='3ee750707de155f56d472e6c1b00cfb515555ab729903536be2dc3d457713f73'
prior=A/'writer-cost-baseline/DIAG-P5-GUARD-FINITE-9d2d2c-UNIT-B';assert json.loads((prior/'cleanup.json').read_text())['removed'];assert json.loads((prior/'terminal-timing.json').read_text())['receipt_exit']==0
v={'head':proof['head'],'context_reference':proof['base'],'source':proof['source'],'test_sha256':proof['test_sha256'],'review_path':str(review),'review_sha256':digest,'review_scope_note':'Exact f934 product uses original06 source C0 plus AST-equal child formatting; Root read entire finite overlay. Diagnostic only, current03 is separate. Exact monitor AST and prior actual lifecycle unit77b04dab reused, no replay.','pg_result':str(A/'integrated-p5-current/PG-P5-GUARD-FINITE-F934-2c0762/result.json'),'expected_source_changes':[],'expected_test_changes':[row['path'] for row in proof['paths']],'label':'DIAG-P5-GUARD-FINITE-F934-2c0762-NB','target':'test3','nodes':['tests/unit/service/test_native_paper_fill_protection.py::test_delayed_fill_reaches_durable_cover_or_flat'],'unit_control_green':True,'required_unit_archive':json.loads((prior/'archive.json').read_text())}
p=D/'NB.json';assert not p.exists();p.write_text(json.dumps(v,indent=2)+'\n')
subprocess.run([sys.executable,'-I',str(R/'.cache/p5-closure-20261123/workflow_protection_cost_baseline.py'),'prepare',str(p)],check=True)
print(json.dumps({'label':v['label'],'source':v['head'],'unchanged_monitor_unit_reused':True}))
