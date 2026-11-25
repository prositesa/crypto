from pathlib import Path
import json
import subprocess
import sys
R=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO');C=Path('C:/Users/NSDAA/CRYPTO');A=C/'.cache/integration/p5-continuity-20261124'
v=json.loads((A/'paper-native-listing-a2-20261125/failed5-B.json').read_text())
v.update(head='c39ccbd355f1a3addbefb26d859b5259b7bc166a',context_reference='c6652ad0784cea67af22badef76c611ebaf85f16',pg_result=str(A/'integrated-p5-current/PG-P5-POSITIVE-SIZE-c39ccb/result.json'),expected_source_changes=[],expected_test_changes=['tests/unit/service/test_default_paper_execution.py','tests/unit/service/test_default_paper_full_path.py'],label='DIAG-P5-POSITIVE-SIZE-c39ccb-FAILED5-B',review_scope_note='Prior integrated source C0 retained for unchanged scope; Root exact current product1/test8 deltas read, one final combined review pending. Diagnostic five failed cases only, not qualification.')
p=A/'positive-size-current-20261125/failed5-B.json';assert not p.exists();p.write_text(json.dumps(v,indent=2)+'\n',encoding='utf-8')
subprocess.run([sys.executable,'-I',str(R/'.cache/p5-closure-20261123/workflow_protection_cost_baseline.py'),'prepare',str(p)],check=True)
print(json.dumps({'label':v['label'],'changed_failed_cases':5}))
