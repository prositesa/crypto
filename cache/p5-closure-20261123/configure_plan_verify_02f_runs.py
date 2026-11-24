from pathlib import Path
import ast
import hashlib
import json

ROOT = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
CANON = Path('C:/Users/NSDAA/CRYPTO')
HEAD = '02f238356a415f211f2aa0e16f1eea0af86df4fe'
LABEL = 'DIAG-P5-PLAN-02f238-'
review = ROOT / '.cache/p5-closure-20261123/review/p5-financial-8314.json'
raw = review.read_bytes()
assert hashlib.sha256(raw).hexdigest() == 'd4134267c8acc1d29b54610e4364a4caac39d9e759c0604100474373b020f5a7'
value = json.loads(raw)
assert value['head'] == HEAD and value['status'] == 'CLOSED0_SOURCE_REVIEW_ONLY' and not value['findings']
for parent in (ROOT, CANON):
    target = parent / '.cache/p5-closure-20261123/review/p5-financial-8314.closed-02f238-d4134267.json'
    assert not target.exists() or target.read_bytes() == raw
    if not target.exists():
        target.write_bytes(raw)
review = ROOT / '.cache/p5-closure-20261123/review/p5-financial-8314.closed-02f238-d4134267.json'
pg = CANON / '.cache/integration/p5-continuity-20261124/plan-return-verify-20261125/PG-P5-PLAN-02f238/result.json'
result = json.loads(pg.read_text())
assert result['head'] == HEAD and result['exit'] == 0
keys = ('head', 'tree', 'detached', 'status_porcelain', 'tracked_files', 'tracked_index_sha256')
assert all(result['before'][key] == result['after'][key] for key in keys)
assert result['after']['detached'] and not result['after']['status_porcelain']
out = ROOT / '.cache/p5-plan-verify-runs-20261125'
out.mkdir(exist_ok=False)
base = json.loads((ROOT / '.cache/p5-source-reuse-runs-20261124/B.json').read_text())
base.update(head=HEAD, context_reference='ec2d3cea04b76ebaba0b2b26d5803f04dc272741', source=str(ROOT / '.cache/p5-workers/plan-return-verify-20261125'), test_sha256='3f493fa9daa82d576838814a5107947704e5a273982ff91a0c85b558c2b968bd', review_path=str(review), review_sha256=hashlib.sha256(raw).hexdigest(), pg_result=str(pg), expected_source_changes=[], expected_test_changes=['tests/unit/service/test_native_paper_fill_protection.py'])
for name, target in (('B', 'x86'), ('NB', 'test3')):
    config = dict(base, label=LABEL + name, target=target)
    (out / (name + '.json')).write_text(json.dumps(config, indent=2) + '\n', encoding='utf-8')
monitor = (ROOT / '.cache/p5-source-reuse-runs-20261124/monitor-B.py').read_text()
assert monitor.count("label = 'DIAG-P5-SOURCE-ec2d3c-B'") == 1
assert monitor.count("head = 'ec2d3cea04b76ebaba0b2b26d5803f04dc272741'") == 1
monitor = monitor.replace("label = 'DIAG-P5-SOURCE-ec2d3c-B'", 'label = ' + repr(LABEL + 'B')).replace("head = 'ec2d3cea04b76ebaba0b2b26d5803f04dc272741'", 'head = ' + repr(HEAD))
ast.parse(monitor)
(out / 'monitor-B.py').write_text(monitor, encoding='utf-8')
print(json.dumps({'head':HEAD, 'configs':str(out), 'scope':'DIAGNOSTIC_NOT_QUALIFYING'}))
