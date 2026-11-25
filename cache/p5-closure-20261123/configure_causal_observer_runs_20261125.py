"""Fresh diagnostic labels only after actual frozen static and exact source review."""
from pathlib import Path
import ast
import hashlib
import importlib.util
import json
import sys

R = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
C = Path('C:/Users/NSDAA/CRYPTO')
HEAD = sys.argv[1]
PG = Path(sys.argv[2])
assert len(sys.argv) in (3, 4)
mode = sys.argv[3] if len(sys.argv) == 4 else '--causal-observers'
BASE, union_area, directory_prefix, label_prefix = {
    '--causal-observers': ('b2dcca8b125512ed1844d5137e17462aa21d1b25', 'causal-observers-20261125', 'p5-causal-observer-runs-', 'DIAG-P5-CAUSE-'),
    '--measured-repairs': ('d62a92644cfe9334328df94a4fc113c4ca1370a4', 'measured-runtime-causes-20261125', 'p5-measured-cause-runs-', 'DIAG-P5-FIX-'),
    '--guard-codec-reservation': ('22efb1970c3c6df26115e9d6c6c47eb36cdd56b4', 'guard-codec-reservation-20261125', 'p5-codec-lineage-runs-', 'DIAG-P5-CODEC-'),
    '--detached-risk-event': ('16306fc69b19a43222b1784994d81c602e12b785', 'detached-risk-event-20261125', 'p5-detached-event-runs-', 'DIAG-P5-EVENT-'),
    '--protection-job-scope': ('a3b670eee484d97024a89e825953a0ad656b950a', 'protection-job-scope-20261125', 'p5-protection-job-runs-', 'DIAG-P5-JOB-'),
    '--setting-models': ('f808ca3d8984d5fab41b70da134597673d59ca99', 'setting-model-data-20261125', 'p5-setting-model-runs-', 'DIAG-P5-MODEL-'),
    '--dispatch-intake': ('92fe26c4712fddadec53fa39c6fccc98709b3ce5', 'dispatch-intake-data-20261125', 'p5-dispatch-intake-runs-', 'DIAG-P5-DISPATCH-'),
    '--physical-observer': ('526c0c6748faaeadd15f01533ee0355ecf78a90c', 'physical-observer-coverage-20261125', 'p5-physical-observer-runs-', 'DIAG-P5-PHYSICAL-'),
    '--query-capture': ('ccbbcf527bf7faf95067929e08065534214b885a', 'causal-query-observed-capture-20261125', 'p5-query-capture-runs-', 'DIAG-P5-PAIR-'),
    '--checkpoint-own-full': ('59a039a5976ee72dd6b93c0a6d474bbe8cbb4f99', 'checkpoint-own-full-20261125', 'p5-checkpoint-own-full-runs-', 'DIAG-P5-OWN-'),
    '--history-delivery': ('76bcee2c7f081e849f8bc66247e1505c9fa92fee', 'history-delivery-20261125', 'p5-history-delivery-runs-', 'DIAG-P5-HD-'),
    '--query-evidence-lifecycle': ('cf152a666254f2d51489c06dfbedaf1c640097a9', 'query-evidence-lifecycle-20261125', 'p5-query-evidence-runs-', 'DIAG-P5-QER-'),
    '--semantic-money': ('19625064b8875e5b2e80fdce07e5a45374261770', 'query-semantic-money-20261125', 'p5-semantic-money-runs-', 'DIAG-P5-MONEY-'),
    '--publish-pair': ('cd2f96a1968925db00c8653cb79226aacc7e1415', 'publish-validated-pair-20261125', 'p5-publish-pair-runs-', 'DIAG-P5-PUBPAIR-'),
}[mode]
spec = importlib.util.spec_from_file_location('causal_config_git', R / '.cache/p5-closure-20261123/checked_git_evidence.py')
g = importlib.util.module_from_spec(spec)
spec.loader.exec_module(g)
assert not g.git(R, 'status', '--porcelain')
g.runner(['git', '-C', str(R), 'merge-base', '--is-ancestor', HEAD, 'HEAD'])
assert not g.git(R, 'diff', '--name-only', HEAD, 'HEAD', '--', '.', ':(exclude)docs/**')
proof_name = 'literal-oracle-successor-proof.json' if mode == '--publish-pair' else 'source-proof.json'
proof = json.loads((C / '.cache/integration/p5-continuity-20261124' / union_area / proof_name).read_text())
assert proof['head'] == HEAD and proof['clean']
paths = sorted(row['path'] for row in proof['paths'] if row['path'].startswith('tests/'))
source_paths = sorted(row['path'] for row in proof['paths'] if row['path'].startswith(('src/', 'scripts/')))
assert g.git(R, 'diff', '--name-only', BASE, HEAD, '--', 'src', 'scripts').splitlines() == source_paths
assert g.git(R, 'diff', '--name-only', BASE, HEAD, '--', 'tests').splitlines() == paths
for row in proof['paths']:
    assert hashlib.sha256((R / row['path']).read_bytes()).hexdigest() == row['sha256']
pg = json.loads(PG.read_text())
assert pg['head'] == HEAD and pg['exit'] == 0
assert json.loads((PG.parent / 'cleanup.json').read_text())['removed']
review_path = Path(proof['direct_review_path']) if mode == '--physical-observer' else R / '.cache/p5-closure-20261123/review/p5-financial-8314.json'
raw = review_path.read_bytes()
review = json.loads(raw)
assert review['head'] == HEAD
if mode == '--physical-observer':
    assert review['status'] == 'ROOT_DIRECT_SMALL_TEST_REVIEW'
    assert review['independent_product_head'] == BASE
    assert review['independent_final_batch_review'] == 'OPEN_REQUIRED_BEFORE_MERGE'
    assert not g.git(R, 'diff', '--name-only', BASE, HEAD, '--', '.', ':(exclude)docs/**', ':(exclude)tests/**')
else:
    assert review['status'] == 'CLOSED0_SOURCE_REVIEW_ONLY'
assert review['combined_source_review_complete'] and not review['findings']
digest = hashlib.sha256(raw).hexdigest()
name = review_path.stem + '.closed-' + HEAD[:8] + '-' + digest[:8] + '.json'
for root in (R, C):
    target = root / '.cache/p5-closure-20261123/review' / name
    assert not target.exists() or target.read_bytes() == raw
    if not target.exists():
        target.write_bytes(raw)
out = R / ('.cache/' + directory_prefix + HEAD[:6] + '-20261125')
out.mkdir(exist_ok=False)
config = json.loads((R / '.cache/p5-three-repair-runs-b2dcca-20261125/B.json').read_text())
fill_path = 'tests/unit/service/test_native_paper_fill_protection.py'
fill_bytes = (R / fill_path).read_bytes()
assert fill_bytes == g.runner(['git', '-C', str(R), 'show', HEAD + ':' + fill_path]).stdout
config.update(head=HEAD, source=str(R), context_reference=BASE, pg_result=str(PG), review_path=str(R / '.cache/p5-closure-20261123/review' / name), review_sha256=digest, expected_source_changes=source_paths, expected_test_changes=paths, test_sha256=hashlib.sha256(fill_bytes).hexdigest())
config.pop('nodes', None)
monitor = (R / '.cache/p5-prelude-runs-984f1fa5/monitor-B.py').read_text()
old_label = "label = 'DIAG-P5-PRELUDE-984f1fa5-B'"
head_lines = [line for line in monitor.splitlines() if line.startswith('head = ')]
assert len(head_lines) == 1 and monitor.count(old_label) == 1
old_head = head_lines[0]
run_specs = (
    ('NEW4', 'x86', ['tests/unit/store/test_primary_observed_source_after_own_full.py']),
    ('B', 'x86', None),
    ('NB', 'test3', None),
)
if mode == '--query-evidence-lifecycle':
    lifecycle = 'tests/unit/service/test_native_paper_query_lifecycle.py::'
    run_specs = (
        ('CODEC', 'x86', ['tests/unit/execution/test_liquidation_metadata.py']),
        ('NEW4', 'x86', ['tests/unit/store/test_primary_observed_source_after_own_full.py']),
        ('LIFE', 'x86', [lifecycle + name for name in (
            'test_active_delivery_ready_retires_without_supplying_startup_or_s9',
            'test_busy_delivery_admission_preserves_the_other_actual_read_loan',
            'test_cancelled_delivery_caller_joins_its_real_opener_and_keeps_debt',
            'test_source_close_joins_the_real_delivery_read_loan_without_clearing_debt',
        )]),
        ('B', 'x86', None),
        ('NB', 'test3', None),
    )
if mode == '--semantic-money':
    lifecycle = 'tests/unit/service/test_native_paper_query_lifecycle.py::'
    run_specs = (
        ('B', 'x86', None),
        ('LIFE', 'x86', [lifecycle + name for name in (
            'test_active_delivery_ready_retires_without_supplying_startup_or_s9',
            'test_busy_delivery_admission_preserves_the_other_actual_read_loan',
        )]),
        ('NB', 'test3', None),
    )
if mode == '--publish-pair':
    run_specs = (
        ('REG', 'x86', ['tests/unit/store/test_publish_validates_once.py']),
        ('B', 'x86', None),
        ('NB', 'test3', None),
    )
for suffix, target, nodes in run_specs:
    if mode in ('--protection-job-scope', '--physical-observer', '--checkpoint-own-full') and suffix == 'NEW4':
        continue  # Unchanged primary scenarios do not reach the changed checkpoint path.
    label = label_prefix + HEAD[:6] + '-' + suffix
    value = dict(config, label=label, target=target)
    if nodes:
        value['nodes'] = nodes
    (out / (suffix + '.json')).write_text(json.dumps(value, indent=2) + '\n')
    if target == 'x86':
        source = monitor.replace(old_label, 'label = ' + repr(label)).replace(old_head, 'head = ' + repr(HEAD))
        if mode == '--query-evidence-lifecycle' and suffix == 'LIFE':
            assert source.count('window_s = 180') == 1
            source = source.replace('window_s = 180', 'window_s = 600')
        ast.parse(source)
        (out / ('monitor-' + suffix + '.py')).write_text(source)
(C / '.cache/p5-closure-20261123/configure_causal_observer_runs_20261125.py').write_bytes(Path(__file__).read_bytes())
print(json.dumps({'head': HEAD, 'configs': str(out), 'review_sha256': digest, 'diagnostic': True}))
