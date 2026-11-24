"""Build fresh diagnostic configs only from delivered actual source/review/static facts."""
from pathlib import Path
import argparse
import ast
import hashlib
import importlib.util
import json
import re

ROOT = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
CANON = Path('C:/Users/NSDAA/CRYPTO')
BASE = 'ca81e128c7c1bef6424b0896d84cce84eaa309b0'
NODE = 'tests/unit/service/test_native_paper_fill_protection.py'
EXPECTED = 'ca2aaa0ea64240644c64dd40ac854f3e92e2700b39f419e56cf779035a7368a7'

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--head', required=True)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--pg-result', type=Path, required=True)
    args = parser.parse_args()
    head = args.head
    assert re.fullmatch('[0-9a-f]{40}', head)
    source = args.source.resolve(strict=True)
    spec = importlib.util.spec_from_file_location('prelude_config_git', ROOT / '.cache/p5-closure-20261123/checked_git_evidence.py')
    g = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(g)
    assert not g.git(source, 'status', '--porcelain')
    g.runner(['git', '-C', str(source), 'merge-base', '--is-ancestor', head, 'HEAD'])
    assert not g.git(source, 'diff', '--name-only', head, 'HEAD', '--', '.', ':(exclude)docs/**')
    assert not g.git(source, 'diff', '--name-only', BASE, head, '--', 'src', 'scripts')
    assert g.git(source, 'diff', '--name-only', BASE, head, '--', 'tests').splitlines() == [NODE]
    assert hashlib.sha256((source / NODE).read_bytes()).hexdigest() == EXPECTED
    review = ROOT / '.cache/p5-closure-20261123/review/p5-financial-8314.json'
    raw = review.read_bytes()
    verdict = json.loads(raw)
    assert verdict['head'] == head and verdict['status'] == 'CLOSED0_SOURCE_REVIEW_ONLY' and not verdict['findings']
    assert verdict['combined_source_review_complete']
    digest = hashlib.sha256(raw).hexdigest()
    name = 'p5-financial-8314.closed-' + head[:8] + '-' + digest[:8] + '.json'
    for parent in (ROOT, CANON):
        target = parent / '.cache/p5-closure-20261123/review' / name
        assert not target.exists() or target.read_bytes() == raw
        if not target.exists():
            target.write_bytes(raw)
    pg = json.loads(args.pg_result.read_text())
    assert pg['head'] == head and pg['exit'] == 0
    keys = ('head', 'tree', 'detached', 'status_porcelain', 'tracked_files', 'tracked_index_sha256')
    assert all(pg['before'][key] == pg['after'][key] for key in keys)
    assert pg['after']['detached'] and not pg['after']['status_porcelain']
    assert json.loads((args.pg_result.parent / 'cleanup.json').read_text())['removed']
    out = ROOT / ('.cache/p5-prelude-runs-' + head[:8])
    out.mkdir(exist_ok=False)
    label = 'DIAG-P5-PRELUDE-' + head[:8] + '-'
    config = json.loads((ROOT / '.cache/p5-current-ca81-runs-20261125/B.json').read_text())
    config.update(head=head, context_reference=BASE, source=str(source), test_sha256=EXPECTED,
        review_path=str(ROOT / '.cache/p5-closure-20261123/review' / name), review_sha256=digest,
        pg_result=str(args.pg_result.resolve()), expected_source_changes=[], expected_test_changes=[NODE])
    for suffix, target in (('B', 'x86'), ('NB', 'test3')):
        (out / (suffix + '.json')).write_text(json.dumps(dict(config, label=label + suffix, target=target), indent=2) + '\n', encoding='utf-8')
    monitor = (ROOT / '.cache/p5-current-ca81-runs-20261125/monitor-B.py').read_text()
    old_label = "label = 'DIAG-P5-CURRENT-ca81e1-B'"
    old_head = "head = 'ca81e128c7c1bef6424b0896d84cce84eaa309b0'"
    assert monitor.count(old_label) == monitor.count(old_head) == 1
    monitor = monitor.replace(old_label, 'label = ' + repr(label + 'B')).replace(old_head, 'head = ' + repr(head))
    ast.parse(monitor)
    (out / 'monitor-B.py').write_text(monitor, encoding='utf-8')
    print(json.dumps({'head':head, 'configs':str(out), 'labels':[label + 'B', label + 'NB'], 'review_sha256':digest, 'scope':'DIAGNOSTIC_NOT_QUALIFYING'}))

if __name__ == '__main__':
    main()
