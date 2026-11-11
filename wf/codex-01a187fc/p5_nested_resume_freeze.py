from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-quality-copy-baseline'
REL = '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1/typed-copy-contributor-v1/row-copy-v1/schedule-preinvoke-v1/stack-location-v1/output-preserve-v1/DIAG-PAPER-STACK0EAC-ARM-A/fresh-annotations-v1/schedule-phase-oracle-v1/DIAG-PAPER-FRESH71D-ARM-A/clone-fresh-v1/nested-checked-copy-v1'
normal = R / REL
assert normal.is_absolute() and normal.is_relative_to(R / '.cache')
prefix = chr(92) * 2 + '?' + chr(92)
N = Path(prefix + str(normal))
assert str(N).startswith(prefix + str(R) + chr(92))
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
def git(*args):
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=W, env=env)
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
def record(p):
    return json.loads(p.read_text(encoding='utf-8'))
assert not git('status', '--porcelain=v1', '-uno').strip()
head = git('rev-parse', 'HEAD').decode().strip()
tree = git('rev-parse', 'HEAD^{tree}').decode().strip()
remote = git('ls-remote', 'origin', 'refs/heads/codex/p5-quality-copy-baseline').decode().split()[0]
assert remote == head
names = git('diff', '--name-only', '3bd64d42e0147cd92269b4f8872df09995c22b68', 'HEAD').decode().splitlines()
assert set(names) == {'AGENTS.md', 'docs/HANDOFF.md', 'docs/spec/mistakes-ledger.md', 'src/trader_domain/market_source.py', 'tests/unit/risk/test_market_source_quality_copy.py', 'tests/unit/service/test_native_paper_order_records.py'}
entries = git('ls-tree', '-r', '-z', 'HEAD').split(b'\0')
metadata = [item for item in entries if item]
assert len(metadata) == 2564
protected = b'deploy/router/bootstrap.toml'
protected_rows = [row for row in metadata if row.split(b'\t', 1)[1] == protected]
assert len(protected_rows) == 1
assert protected_rows[0].split(b'\t', 1)[0].split()[-1] == b'007735c8c2f6a76bc7e5788597dbf8b32228b47f'
assert record(N / 'MYPY_RESULT.json')['code'] == 1
assert record(N / 'MYPY_FAILED_TEST_ONLY2_RESULT.json')['code'] == 0
assert record(N / 'PAGE_COMPILE7_RESULT.json')['code'] == 0
selectors = record(N / 'NEW50_SELECTORS.json')
assert len(selectors) == 5
packet = {
    'status': 'FROZEN_SOURCE_STATIC_ONLY_NO_RUNTIME_QUALIFICATION',
    'head': head, 'tree': tree, 'branch': 'codex/p5-quality-copy-baseline', 'worktree': str(W),
    'root_release': 'ef8909a99864b84a6363c14632204f24e1865f9a',
    'claim': '8d66865f5', 'base': '3bd64d42e0147cd92269b4f8872df09995c22b68',
    'clean': True, 'pushed_head_verified': remote,
    'git_metadata_count': len(metadata), 'public_name_count': len(metadata) - 1,
    'protected_name': protected.decode(), 'protected_oid': '007735c8c2f6a76bc7e5788597dbf8b32228b47f',
    'protected_physical': 'UNREAD_UNQUALIFIED; no path/stat/read/hash constructed',
    'changed_files': {name: {'worktree_sha256': sha(W / name), 'git_blob_oid': git('rev-parse', 'HEAD:' + name).decode().strip()} for name in names},
    'source_proof': {'file': 'SOURCE_INVERSE_PROOF.json', 'sha256': sha(N / 'SOURCE_INVERSE_PROOF.json')},
    'statics': {'ruff_format_and_check': 'configured all3 pass; changed test-only retry after explicit import repair passed', 'mypy': 'initial3 checked with1new-test export error; failed test only repaired/rechecked0; other2 unchanged', 'page_compile7': 'PASS; only actual803-to828 source pin'},
    'evidence': {name: sha(N / name) for name in ('PREPARATION_FAILURES.json', 'MYPY_RESULT.json', 'MYPY.stdout.log', 'MYPY_FAILED_TEST_ONLY2_RESULT.json', 'MYPY_FAILED_TEST_ONLY2.stdout.log', 'PAGE_COMPILE7_RESULT.json', 'PAGE_COMPILE7.stdout.log', 'NEW50_SELECTORS.json')},
    'old_cases': 126, 'new_cases': 50, 'whole_declared_cases': 176,
    'new_selectors': selectors,
    'runtime': 'ALL current176 UNRUN; prior3bd126PASS retained, oldfinancial1FAIL1ERROR retained. Root owns current PG/full affected/native and unchanged original financial case after qualified controls.',
    'boundaries': ['same original strict constructor once', 'no unchecked/value/schema cache or authority', 'old2 copier bodies/dependencies held', 'separate fixed selected metadata groups', 'independent Store and Root copies preserved', 'no clock/limit/money/dependency change'],
    'source_duplicate': 'proven original pretyped-plus-strict-constructor recursion; runtime savings/readiness unproven',
    'no_author_tests_or_imports_or_gates_or_native_or_ssh': True,
    'created_utc': datetime.now(timezone.utc).isoformat(),
}
out = N / 'NESTED_CHECKED_FROZEN.json'
assert not out.exists()
out.write_text(json.dumps(packet, indent=2) + '\n', encoding='utf-8', newline='\n')
print(json.dumps({'head': head, 'tree': tree, 'packet': str(normal / out.name), 'sha256': sha(out), 'git_count': 2564, 'public_names': 2563, 'new': 50, 'whole': 176}))
