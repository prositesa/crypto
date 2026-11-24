"""Pin one reviewed diagnostic successor using the existing run workflow."""
from pathlib import Path
import ast
import hashlib
import json

ROOT = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
OUT = ROOT / '.cache/p5-source-reuse-runs-20261124'
HEAD = '358ce62e87f13cbdf4f9165b9c1783de0f3cdb1a'
LABEL = 'DIAG-P5-SOURCE-358ce6-ERROR'
review = ROOT / '.cache/p5-closure-20261123/review/p5-error-control-observer-358ce62.json'
pg = Path('C:/Users/NSDAA/CRYPTO/.cache/integration/p5-system-source-reuse-20261124/PG-P5-SOURCE-ERROR-358ce6/result.json')
result = json.loads(pg.read_text(encoding='utf-8'))
assert result['head'] == HEAD and result['exit'] == 0 and result['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED'
assert json.loads(review.read_text(encoding='utf-8'))['head'] == HEAD
config = json.loads((OUT / 'B.json').read_text(encoding='utf-8'))
config.update(head=HEAD, label=LABEL, review_path=str(review), review_sha256=hashlib.sha256(review.read_bytes()).hexdigest(), pg_result=str(pg), nodes=['tests/unit/service/test_native_paper_system_journal.py::test_genuine_system_post_full_source_error_accounts_and_retires_original_work'])
target = OUT / 'ERROR-358.json'
assert not target.exists()
target.write_text(json.dumps(config, indent=2) + '\n', encoding='utf-8')
monitor = (OUT / 'monitor-B.py').read_text(encoding='utf-8')
assert monitor.count("label = 'DIAG-P5-SOURCE-ec2d3c-B'") == 1
assert monitor.count("head = 'ec2d3cea04b76ebaba0b2b26d5803f04dc272741'") == 1
monitor = monitor.replace("label = 'DIAG-P5-SOURCE-ec2d3c-B'", 'label = ' + repr(LABEL)).replace("head = 'ec2d3cea04b76ebaba0b2b26d5803f04dc272741'", 'head = ' + repr(HEAD))
ast.parse(monitor)
(OUT / 'monitor-ERROR-358.py').write_text(monitor, encoding='utf-8')
print(json.dumps({'head':HEAD, 'config':str(target)}))
