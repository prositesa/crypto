from pathlib import Path
import hashlib
import json
R = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
C = Path('C:/Users/NSDAA/CRYPTO')
A = C / '.cache/integration/p5-continuity-20261124'
D = A / 'current-guard-inner-diagnostic-20261125'
proof = json.loads((D / 'source-proof.json').read_text())
review = C / '.cache/p5-closure-20261123/review/p5-financial-c1af57.json'
assert hashlib.sha256(review.read_bytes()).hexdigest() == '744f0efd4fce719242feef5664e2cdce2be6e2afa98a37297256f41b9ca2c688'
value = {'head':proof['head'], 'context_reference':proof['base'], 'source':proof['source'], 'test_sha256':proof['test_sha256'], 'review_path':str(review), 'review_sha256':hashlib.sha256(review.read_bytes()).hexdigest(), 'review_scope_note':'Actual independent c1af product C0 reused only for byte-held product; Root direct bounded diagnostic instrumentation review; no phase acceptance', 'pg_result':str(A / 'integrated-p5-current/PG-P5-GUARD-INNER-c577b0/result.json'), 'expected_source_changes':[], 'expected_test_changes':['tests/unit/service/test_native_paper_fill_protection.py'], 'label':'DIAG-P5-GUARD-INNER-c577b0-NB', 'target':'test3', 'nodes':['tests/unit/service/test_native_paper_fill_protection.py::test_delayed_fill_reaches_durable_cover_or_flat']}
p = D / 'NB.json'
assert not p.exists()
p.write_text(json.dumps(value,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'config':str(p),'head':value['head'],'label':value['label']}))
