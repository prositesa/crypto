"""Pin current reviewed source and three existing diagnostic workflows."""
from pathlib import Path
import ast
import hashlib
import json

ROOT = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
CANON = Path('C:/Users/NSDAA/CRYPTO')
HEAD = 'ec2d3cea04b76ebaba0b2b26d5803f04dc272741'
REVIEW = ROOT / '.cache/p5-closure-20261123/review/p5-financial-8314.json'
PG = CANON / '.cache/integration/p5-system-source-reuse-20261124/PG-P5-SOURCE-ec2d3c/result.json'
review = json.loads(REVIEW.read_text(encoding='utf-8'))
assert review['head'] == HEAD and review['status'] == 'CLOSED0_SOURCE_REVIEW_ONLY'
assert not review['findings'] and not review['production_source_findings']
pg = json.loads(PG.read_text(encoding='utf-8'))
assert pg['head'] == HEAD and pg['exit'] == 0 and pg['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED'
out = ROOT / '.cache/p5-source-reuse-runs-20261124'
out.mkdir(exist_ok=False)
common = {
    'head': HEAD,
    'context_reference': '7e2838cc6e33be51d3b06f397e8c8be823f7d04d',
    'source': str(ROOT / '.cache/p5-workers/system-source-reuse'),
    'test_sha256': '76af610bc06ca5810a8dc1d1e307f83ef8bd163a4fcee8fac17ff27cf0b44fdf',
    'review_path': str(REVIEW),
    'review_sha256': hashlib.sha256(REVIEW.read_bytes()).hexdigest(),
    'pg_result': str(PG),
    'expected_source_changes': ['src/trader/store/repos/paper.py', 'src/trader/store/repos/paper_risk.py'],
    'expected_test_changes': ['tests/unit/service/test_native_paper_system_journal.py', 'tests/unit/store/test_system_incremental_after_own_full.py'],
}
controls = [
    'tests/unit/store/test_system_incremental_after_own_full.py',
    'tests/unit/service/test_native_paper_system_journal.py::test_genuine_system_post_full_source_error_accounts_and_retires_original_work',
]
for name, target, nodes in [('CONTROLS', 'x86', controls), ('B', 'x86', None), ('NB', 'test3', None)]:
    config = dict(common, label='DIAG-P5-SOURCE-ec2d3c-' + name, target=target)
    if nodes is not None:
        config['nodes'] = nodes
    (out / (name + '.json')).write_text(json.dumps(config, indent=2) + '\n', encoding='utf-8')
    if target == 'x86':
        monitor = (ROOT / '.cache/p5-closure-20261123/monitor_current_combined_x86_20261124.py').read_text(encoding='utf-8')
        assert monitor.count("label = 'DIAG-P5-CURRENT-7e2838-B'") == 1
        assert monitor.count("head = '7e2838cc6e33be51d3b06f397e8c8be823f7d04d'") == 1
        monitor = monitor.replace("label = 'DIAG-P5-CURRENT-7e2838-B'", 'label = ' + repr(config['label']))
        monitor = monitor.replace("head = '7e2838cc6e33be51d3b06f397e8c8be823f7d04d'", 'head = ' + repr(HEAD))
        ast.parse(monitor)
        (out / ('monitor-' + name + '.py')).write_text(monitor, encoding='utf-8')
print(json.dumps({'head': HEAD, 'review_sha256': common['review_sha256'], 'config_directory': str(out)}))
