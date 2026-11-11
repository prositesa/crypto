from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-quality-copy-baseline'
REL = '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1/typed-copy-contributor-v1/row-copy-v1/schedule-preinvoke-v1/stack-location-v1/output-preserve-v1/DIAG-PAPER-STACK0EAC-ARM-A/fresh-annotations-v1/schedule-phase-oracle-v1/DIAG-PAPER-FRESH71D-ARM-A/clone-fresh-v1/nested-checked-copy-v1/origin-remedy-v1'
normal = R / REL
assert normal.is_absolute() and normal.is_relative_to(R / '.cache')
prefix = chr(92) * 2 + '?' + chr(92)
N = Path(prefix + str(normal))
assert str(N).startswith(prefix + str(R) + chr(92))
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
def git(*args):
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=W, env=env)
def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
def read(path):
    return json.loads(path.read_text(encoding='utf-8'))
assert not git('status', '--porcelain=v1', '-uno').strip()
head = git('rev-parse', 'HEAD').decode().strip()
tree = git('rev-parse', 'HEAD^{tree}').decode().strip()
remote = git('ls-remote', 'origin', 'refs/heads/codex/p5-quality-copy-baseline').decode().split()[0]
assert remote == head
changed = git('diff', '--name-only', '942f836c5815ad5402d201940f82025f4c99931b', 'HEAD').decode().splitlines()
assert set(changed) == {'AGENTS.md', 'docs/HANDOFF.md', 'docs/spec/mistakes-ledger.md', 'src/trader_domain/market_source.py', 'src/trader/marketdata/candle_store.py', 'tests/unit/risk/test_market_source_quality_copy.py', 'tests/unit/service/test_native_paper_contract_prices.py', 'tests/unit/service/test_native_paper_order_records.py'}
metadata = [r for r in git('ls-tree', '-r', '-z', 'HEAD').split(b'\0') if r]
assert len(metadata) == 2564
protected = [r for r in metadata if r.split(b'\t', 1)[1] == b'deploy/router/bootstrap.toml']
assert len(protected) == 1 and protected[0].split(b'\t', 1)[0].split()[-1] == b'007735c8c2f6a76bc7e5788597dbf8b32228b47f'
proof = read(N / 'ORIGIN_SOURCE_FINAL.json')
assert proof['new_total'] == 62
for path, expected in proof['source_sha256'].items():
    assert sha(W / path) == expected, path
for name in ('RUFF_CURRENT', 'FORMAT_CURRENT', 'RUFF_CHANGED2', 'FORMAT_CHANGED2', 'MYPY_FAILED2', 'PAGE_COMPILE7'):
    assert read(N / (name + '_RESULT.json'))['code'] == 0, name
assert read(N / 'MYPY5_RESULT.json')['code'] == 1
selectors = read(N / 'NEW62_SELECTORS.json')
assert len(selectors) == 7
packet = {
    'status': 'FROZEN_SAME_FINDING_SOURCE_REPAIR_RUNTIME_UNRUN',
    'head': head, 'tree': tree, 'branch': 'codex/p5-quality-copy-baseline', 'worktree': str(W),
    'root_lease': 'ed3ab9afa154d0f5b9f7c5377b31e9c729ee193b', 'claim': '314e661f6',
    'source_base': '3bd64d42e0147cd92269b4f8872df09995c22b68', 'reviewed_failed_source': '942f836c5815ad5402d201940f82025f4c99931b',
    'review_finding': 'NESTED-COPY-ORIGIN-1; SAME8d61516e review must disposition current repair; no independent closure claimed by author',
    'clean': True, 'remote_verified': remote, 'git_metadata_count': 2564, 'public_name_count': 2563,
    'protected_name': 'deploy/router/bootstrap.toml', 'protected_oid': '007735c8c2f6a76bc7e5788597dbf8b32228b47f',
    'protected_physical': 'UNREAD_UNQUALIFIED; no physical path/stat/read/hash',
    'changed_since942': {p: {'worktree_sha256': sha(W / p), 'git_blob_oid': git('rev-parse', 'HEAD:' + p).decode().strip()} for p in changed},
    'source_proof': {'file': 'ORIGIN_SOURCE_FINAL.json', 'sha256': sha(N / 'ORIGIN_SOURCE_FINAL.json')},
    'statics': {
        'ruff_format_check': 'all5 configured pass by unchanged-pass reuse plus changed2/quality payload rechecks; no waiver',
        'mypy': 'all5 checked; first10 findings in2 files fixed, failed2 only rechecked0; other3 unchanged. Later cold payload DATA-only causal ordering change compiled; typed function nodes held.',
        'page_compile7': 'PASS; original3bd803 restored, whole observer file exact3bd',
        'entry_compile': proof['compile_only_entry'],
    },
    'current_scopes': {'quality_old_held_cases': 126, 'new_quality': 57, 'quality_whole': 183, 'new_actual_candle_contract': 5, 'new_total': 62, 'all_current_runtime': 'UNRUN'},
    'new_selectors': selectors,
    'evidence': {name: sha(N / name) for name in ('ORIGIN_SOURCE_INVERSE.json', 'ORIGIN_SOURCE_INVERSE_FIXED2.json', 'ORIGIN_SOURCE_FINAL.json', 'PREPARATION_FINDINGS.json', 'MYPY5_RESULT.json', 'MYPY5.stdout.log', 'MYPY_FAILED2_RESULT.json', 'MYPY_FAILED2.stdout.log', 'PAGE_COMPILE7_RESULT.json', 'NEW62_SELECTORS.json')},
    'invariants': ['original3bd generic body literal', 'old2 factory bodies/dependencies held', 'whole Domain inverse exact except newfactory/binding and five-name metadata completion', 'candle module inverse exact except actual role validation generator', 'old126 and all old contract test function/class AST held', 'parent4cell unchanged', 'no late factory, global dispatched pair, new authority/cache, limits/clock/money/dependencies change'],
    'next': 'Root same integrated review, current PG actual affected scope including hardening, required native when P6exclusivewindow ends, then original financial case after controls qualify',
    'no_author_tests_imports_gates_native_or_ssh': True, 'no_runtime_or_performance_acceptance': True,
    'created_utc': datetime.now(timezone.utc).isoformat(),
}
out = N / 'ORIGIN_FROZEN.json'
assert not out.exists()
out.write_text(json.dumps(packet, indent=2) + '\n', encoding='utf-8', newline='\n')
print(json.dumps({'head': head, 'tree': tree, 'packet': str(normal / out.name), 'sha256': sha(out), 'new': 62, 'quality_whole': 183, 'git_count': 2564, 'public_names': 2563}))
