"""Post-sync SAME-R11 adoption only; no product imports, tests or deployment."""
from __future__ import annotations

import argparse
import ast
from datetime import UTC, datetime
import hashlib
import json
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent
SOURCES = [
    'src/trader_domain/market_source.py', 'src/trader/risk/market_source.py',
    'src/trader/admin/ctl/market_source.py', 'src/trader/adapters/binance/market_client.py',
]
TESTS = ['tests/unit/ctl/test_risk_instrument_source.py']
ARTIFACTS = {
    'claim_risk_instrument_source.py': 'ed4ed376edaf52bea2f1454df2509bc734970ba820d5456ea24bc20100386e31',
    'risk-instrument-source-api.json': '2bdda6936106177eb073bc3f7ad6a44fcd176a69b650460560a7256f6e252325',
    'risk-instrument-source-api.md': 'a7728cdb903addca7666c27b4820e75bcc903110cee742e1e0dfb19d3620e38e',
    'risk-instrument-source-implementation-review.json': '9cf5432a37a0833d077041807857a6f331a93bfc4d9910561e9aae5f31e04cb2',
    'risk-instrument-source-implementation-review.md': '6b8a541fa0e312b032de825a2a27fed9879515d62b5b3f466bd9ca1cb71974a5',
    'risk-instrument-source-independent-review.json': 'f33973ba767cafa847a499d6d132e54fbd6b896d2c42fd786179f2f303fb307b',
    'risk-instrument-source-independent-review.md': 'd13bed31b7e14c232a25654157d86065342e7d571722f848feda52113e0c8cc4',
}
MEMORY = (
    Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/MEMORY.md'),
    Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_ai-trader-desktop.md'),
)
UPDATER = ROOT / '.cache/kr-design/harden-scripts/router-resume-20261019/update_memory.py'


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def regular(path: Path) -> bytes:
    assert path.is_file() and not path.is_symlink() and not path.is_junction(), str(path)
    return path.read_bytes()


def git(*parts: str) -> str:
    return subprocess.check_output(
        ['git', '-c', 'core.fsmonitor=false', *parts], cwd=ROOT,
    ).decode('utf-8').strip()


def cache_json(name: str, digest: str | None = None) -> tuple[dict, bytes]:
    path = (HERE / name).resolve(strict=True)
    assert path.is_relative_to(HERE)
    raw = regular(path)
    if digest is not None:
        assert re.fullmatch('[0-9a-f]{64}', digest) and sha(raw) == digest, name
    value = json.loads(raw)
    assert type(value) is dict, name
    return value, raw


def inventory() -> dict[str, dict[str, str | int]]:
    names = [name for name in git('ls-files', '-z').split('\0') if name]
    assert len(names) == len(set(names)) == 940
    result = {}
    for name in sorted(names):
        path = ROOT / name
        raw = regular(path)
        result[name] = {'sha256': sha(raw), 'bytes': len(raw)}
    return result


def assignment(tree: ast.Module, name: str) -> ast.expr:
    nodes = [node.value for node in tree.body if isinstance(node, ast.Assign)
             and any(isinstance(item, ast.Name) and item.id == name for item in node.targets)]
    assert len(nodes) == 1, name
    return nodes[0]


def rendered_note(tree: ast.Module, values: dict[str, str]) -> str:
    """Read the pinned claim's literal f-string without executing claim code."""
    template = assignment(tree, 'note')
    assert isinstance(template, ast.JoinedStr)
    pieces = []
    for item in template.values:
        if isinstance(item, ast.Constant):
            assert type(item.value) is str
            pieces.append(item.value)
            continue
        assert isinstance(item, ast.FormattedValue) and item.conversion == -1 and item.format_spec is None
        expr = item.value
        if isinstance(expr, ast.Name):
            pieces.append(values[expr.id])
        else:
            assert isinstance(expr, ast.Subscript) and isinstance(expr.value, ast.Name)
            sl = expr.slice
            assert isinstance(sl, ast.Slice) and sl.lower is None and sl.step is None
            assert isinstance(sl.upper, ast.Constant) and type(sl.upper.value) is int
            pieces.append(values[expr.value.id][:sl.upper.value])
    return ''.join(pieces)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--claim-head', required=True, help='actual committed and synced full SHA')
    parser.add_argument('--memory-receipt', required=True, help='cache-relative JSON path=SHA256')
    args = parser.parse_args()
    assert re.fullmatch('[0-9a-f]{40}', args.claim_head)
    assert git('branch', '--show-current') == 'main'
    assert git('rev-parse', 'HEAD') == git('rev-parse', 'refs/remotes/origin/main') == args.claim_head
    assert not git('status', '--porcelain', '--untracked-files=all')
    artifacts = {name: regular(HERE / name) for name in ARTIFACTS}
    assert all(sha(raw) == ARTIFACTS[name] for name, raw in artifacts.items())
    api = json.loads(artifacts['risk-instrument-source-api.json'])
    scope, scope_raw = cache_json('risk-instrument-claim-scope.json')
    assert scope['same_R11_claim'] is True and scope['phase_acceptance'] is False
    assert scope['source_paths'] == SOURCES and scope['test_paths'] == scope['new_paths'] == TESTS
    assert scope['source_owners'] == {'root': SOURCES[:2], 'router_tests': SOURCES[2:]}
    assert scope['test_owner'] == 'recorder_review' and scope['baseline_tracked'] == 940
    assert scope['api_sha256'] == ARTIFACTS['risk-instrument-source-api.json']
    assert scope['review_sha256'] == ARTIFACTS['risk-instrument-source-implementation-review.json']
    assert scope['completed_genesis_head'] != args.claim_head
    assert git('merge-base', scope['completed_genesis_head'], args.claim_head) == scope['completed_genesis_head']
    assert git('diff', '--name-only', scope['completed_genesis_head'], args.claim_head) == 'docs/HANDOFF.md'
    for name in TESTS:
        path = ROOT / name
        assert not path.exists() and not path.is_symlink() and not path.is_junction(), name
    baseline, baseline_raw = cache_json('risk-instrument-root-baseline/tracked-before.json')
    current = inventory()
    assert len(baseline) == 940 and set(current) == set(baseline)
    changed = [name for name in current if current[name] != baseline[name]]
    assert changed == ['docs/HANDOFF.md'], changed
    assert api['source_paths'] == SOURCES
    originals = {}
    for name in SOURCES:
        original = regular(HERE / 'risk-instrument-root-baseline/before' / name)
        assert sha(original) == baseline[name]['sha256'] == current[name]['sha256'] == api['source_pins'][name]['sha256']
        originals[name] = {'sha256': sha(original), 'bytes': len(original)}
    for name, digest in api['genesis_nine_frozen_after'].items():
        assert current[name]['sha256'] == digest, name
    for name, row in api['source_pins'].items():
        assert sha(regular(ROOT / name)) == row['sha256'], name
    implementation = json.loads(artifacts['risk-instrument-source-implementation-review.json'])
    independent = json.loads(artifacts['risk-instrument-source-independent-review.json'])
    assert implementation['api_sha256'] == independent['api']['json_sha256'] == scope['api_sha256']
    assert implementation['md_sha256'] == independent['api']['md_sha256'] == ARTIFACTS['risk-instrument-source-api.md']
    assert implementation['unresolved_design_findings'] == independent['unresolved_concrete_blockers'] == []
    publication, publication_raw = cache_json(scope['publication']['path'], scope['publication']['sha256'])
    assert publication['allExact'] is True

    # Match the actual claim text from its fixed script and actual scope values.
    tree = ast.parse(artifacts['claim_risk_instrument_source.py'])
    note = rendered_note(tree, {'now': scope['utc'], 'head': scope['completed_genesis_head'],
                               'publication_name': scope['publication']['path'],
                               'publication_sha': scope['publication']['sha256']})
    hf_raw = regular(ROOT / 'docs/HANDOFF.md')
    hf = hf_raw.decode('utf-8').replace('\r\n', '\n')
    header = ast.literal_eval(assignment(tree, 'header'))
    assert hf.count(header + note) == 1
    assert hf.count(ast.literal_eval(assignment(tree, 'new'))) == 1
    assert git('show', args.claim_head + ':docs/HANDOFF.md').replace('\r\n', '\n') == hf.strip()
    updater_before = regular(HERE / 'risk-instrument-root-baseline/update_memory.before.py')
    old_updater = updater_before.decode('utf-8')
    point = old_updater.index('CURRENT ')
    expected_updater = (old_updater[:point] + 'CURRENT ' + scope['utc']
                        + ' ACTIVE SAME R11 risk-instrument source claimed; no code yet.\n'
                        + note + old_updater[point:]).encode('utf-8')
    updater = regular(UPDATER)
    assert updater == expected_updater
    memory_name, memory_digest = args.memory_receipt.rsplit('=', 1)
    memory_receipt, memory_raw = cache_json(memory_name, memory_digest)
    assert memory_receipt['schema'] == 'same-shared-memory-inplace-v1'
    assert memory_receipt['same_existing_files_only'] is True
    assert memory_receipt['updater_sha256'] == sha(updater)
    assert datetime.fromisoformat(memory_receipt['utc']) >= datetime.fromisoformat(scope['utc'])
    results = memory_receipt['results']
    assert len(results) == 2 and {Path(row['path']).resolve() for row in results} == set(MEMORY)
    memory_pins = {}
    for row in results:
        path = Path(row['path']).resolve()
        assert path in MEMORY and row['outside_updated_region_exact'] is True
        raw = regular(path)
        assert sha(raw) == row['sha256_after'] and len(raw) == row['bytes_after']
        memory_pins[str(path)] = {'sha256': sha(raw), 'bytes': len(raw)}

    # Re-read every frozen input before the one exclusive evidence write.
    assert inventory() == current
    assert regular(HERE / 'risk-instrument-claim-scope.json') == scope_raw
    assert regular(HERE / 'risk-instrument-root-baseline/tracked-before.json') == baseline_raw
    assert regular(UPDATER) == updater
    assert regular((HERE / memory_name).resolve(strict=True)) == memory_raw
    assert regular((HERE / scope['publication']['path']).resolve(strict=True)) == publication_raw
    assert all(sha(regular(Path(name))) == row['sha256'] for name, row in memory_pins.items())
    assert all(regular(HERE / name) == raw for name, raw in artifacts.items())
    assert git('rev-parse', 'HEAD') == git('rev-parse', 'refs/remotes/origin/main') == args.claim_head
    assert not git('status', '--porcelain', '--untracked-files=all')
    receipt = {
        'utc': datetime.now(UTC).isoformat(),
        'status': 'ROOT_ADOPTED_CLAIM_SYNC_COMPLETE_SOURCE_IMPLEMENTATION_AUTHORIZED',
        'helper_sha256': sha(regular(Path(__file__))), 'claim_head': args.claim_head,
        'origin_main': args.claim_head, 'scope': scope, 'tracked_count': 940,
        'api_and_reviews': ARTIFACTS, 'baseline_sha256': sha(baseline_raw),
        'before_hashes': {name: row['sha256'] for name, row in current.items()},
        'before_sizes': {name: row['bytes'] for name, row in current.items()},
        'late_handoff_only': changed, 'handoff_sha256': sha(hf_raw),
        'handoff_claim_exact': True, 'preserved_source_originals': originals,
        'genesis_nine_exact': api['genesis_nine_frozen_after'], 'new_paths_absent': TESTS,
        'memory_receipt': {'path': memory_name, 'sha256': memory_digest},
        'same_existing_memory': memory_pins, 'updater_sha256': sha(updater),
        'product_or_test_edits_by_helper': False, 'runtime_tests': False, 'router_deploy': False,
        'phase_acceptance': False,
        'limits': 'Finite historical risk-listing producer only; no corrected-UTC InstrumentSource, fees/brackets/guard/full69/ENTRY/recheck/durability or full R11 acceptance.',
    }
    path = HERE / 'risk-instrument-root-adoption.json'
    with path.open('x', encoding='utf-8', newline='\n') as stream:
        json.dump(receipt, stream, indent=2)
        stream.write('\n')
    print(json.dumps({'adopted': True, 'head': args.claim_head, 'tracked': 940,
                      'source_paths': 4, 'new_test_paths': 1, 'receipt_sha256': sha(path.read_bytes())}))


if __name__ == '__main__':
    main()
