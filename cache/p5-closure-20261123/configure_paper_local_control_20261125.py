from pathlib import Path
import hashlib
import json
R=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
C=Path('C:/Users/NSDAA/CRYPTO')
A=C/'.cache/integration/p5-continuity-20261124'
D=A/'paper-local-operating-20261125'
review=C/'.cache/p5-closure-20261123/review/p5-financial-23badc.json'
sha='f284a2cf2cafe44dd288b93eaf74d1ea4fb6cf69a95d71db169dae9486ae0fd5'
assert hashlib.sha256(review.read_bytes()).hexdigest()==sha
v={'head':'23badcc74eb361c8c6d1c1d0af2a662e5a44bc01','context_reference':'c1af5771692a2ef5ea03490a730bac4b40369749','source':str(R),'test_sha256':hashlib.sha256((R/'tests/unit/service/test_native_paper_fill_protection.py').read_bytes()).hexdigest(),'review_path':str(review),'review_sha256':sha,'review_scope_note':'Actual SAME current source C0, diagnostic causal control only, not qualification','pg_result':str(A/'integrated-p5-current/PG-P5-PAPER-LOCAL-23badc/result.json'),'expected_source_changes':['src/trader/sys/service/paper_inputs.py','src/trader/sys/service/paper_service.py'],'expected_test_changes':['tests/unit/service/test_default_paper_operating_producers.py'],'label':'DIAG-P5-PAPER-LOCAL-23badc-B','target':'x86','nodes':['tests/unit/service/test_default_paper_operating_producers.py']}
p=D/'control-B.json'
assert not p.exists()
p.write_text(json.dumps(v,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'config':str(p),'label':v['label']}))
