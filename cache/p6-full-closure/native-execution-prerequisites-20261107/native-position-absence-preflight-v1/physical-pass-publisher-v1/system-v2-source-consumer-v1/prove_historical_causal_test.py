from __future__ import annotations

import ast
import hashlib
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path

W = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-reconciliation-runtime')
Q = Path(__file__).parent
CANON = Path('C:/Users/NSDAA/CRYPTO')
PATH = 'tests/unit/service/test_native_system_query_receiver.py'
NAME = 'test_actual_source_close_adopts_system_fills_from_two_physical_full_intervals_once'
BASE = 'd916e8da688431c41d6c3944e9f5c0abd18e7fc3'


def git(*args: str) -> bytes:
    return subprocess.check_output(['git', *args], cwd=W)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def dump(node: ast.AST) -> str:
    return ast.dump(node, include_attributes=False)


old_source = git('show', BASE + ':' + PATH)
new_source = (W / PATH).read_bytes()
old = ast.parse(old_source.decode('utf-8'))
new = ast.parse(new_source.decode('utf-8'))
added = [n for n in new.body if isinstance(n, ast.FunctionDef) and n.name == NAME]
assert len(added) == 1
case = added[0]
assert not case.decorator_list
assert dump(ast.Module(body=[n for n in new.body if n is not case], type_ignores=new.type_ignores)) == dump(old)
assert not git('diff', BASE, '--', 'src').strip(), 'product change outside test lease'
changed = git('diff', '--name-only', BASE).decode().splitlines()
assert set(changed) <= {PATH, 'docs/HANDOFF.md', 'AGENTS.md'}, changed
for argument in (*case.args.posonlyargs, *case.args.args, *case.args.kwonlyargs):
    assert argument.arg != 'request', 'reserved test parameter'
calls = [node for node in ast.walk(case) if isinstance(node, ast.Call)]
full_calls = [c for c in calls if isinstance(c.func, ast.Attribute) and c.func.attr == 'full']
reasons = [ast.literal_eval(c.args[0]) for c in full_calls]
assert reasons == [
    'SYSTEM_SOURCE_PRIMARY_QUERY_FILL', 'SYSTEM_SOURCE_ORIGINAL_FIRST_COVER',
    'SYSTEM_SOURCE_GENUINE_PARTIAL_PRIOR_FULL', 'SYSTEM_SOURCE_CLOSE_WITH_GENUINE_PRIOR_FULL_FILL',
], reasons
for c in full_calls:
    assert {kw.arg: ast.literal_eval(kw.value) for kw in c.keywords} == {'boot': True, 'execute': False}
pg_before = json.loads((Q / 'b2wait/meaningful/leaf/remedy/pg3/PG_RECEIPT.json').read_text(encoding='utf-8'))['before']
effective = {}
for path, digest in pg_before['canonical_plans'].items():
    current = sha((CANON / path).read_bytes())
    effective[path] = {'sha256': current, 'previous': digest, 'unchanged': current == digest}
    assert current == digest, ('effective plan moved', path)
for path, digest in pg_before['tools'].items():
    assert sha((CANON / path).read_bytes()) == digest, ('tool changed', path)
packet = {
    'grade': 'NEW_TEST_PREPARATION_ONLY_NO_NATIVE', 'utc': datetime.now(timezone.utc).isoformat(),
    'base': BASE, 'claim_head': 'ed5b30d3ec386d08d2983da69ca06a0f344f9cb9',
    'test_file': PATH, 'old_sha256': sha(old_source), 'new_sha256': sha(new_source),
    'whole_old_module_AST_exact_after_removing_only_appended_test': True,
    'all_product_src_bytes_unchanged_by_git_diff': True,
    'changed_paths': changed, 'literal_selector': PATH + '::' + NAME, 'cases': 1,
    'function_AST_sha256': sha(dump(case).encode('utf-8')),
    'new_assertions': sum(isinstance(n, ast.Assert) for n in ast.walk(case)),
    'reserved_request_param': False, 'actual_original_full_calls': reasons,
    'existing_transitive_helpers': ['_historical_system_receiver', '_reopen_native_source_history', '_seed_native_primary_history'],
    'helpers_and_suppliers_unchanged': True,
    'current_effective_canonical_plans': effective,
    'current_tools_match_original_qualified_pins': True,
    'static_checks': {
        'full_config_Ruff': {'exit': 0, 'chunk': 'e1f660'},
        'format_check': {'exit': 0, 'chunk': '83b958'},
        'mypy_one': {'exit': 0, 'chunk': '11f4a4'},
    },
    'preserved_preparation_failures': [
        'Bare system Python has no Ruff module; original chunks35a7fc/6214e1 retained, no product/test execution. Corrected to existing locked project venv; no install.',
        'Initial full-config lint/style findings corrected only inside appended node; no selected-rule autofix or original suppression change.',
        'Mypy incorrectly carried mutable cover.trade state narrowing across await. Bound actual immutable prior_trade before its partial-state oracle; both old/new functional assertions retained.',
        'Initial AST preparation check overreached into a nested ordinary GateReadRequest argument named request. Corrected only the proof to inspect pytest test/parametrize arguments; no test payload or signature was changed.',
    ],
    'normal_sync': {'session': 86296, 'terminal': 'LOCK_HELD', 'override': False},
    'native': 'NEW_ONE_UNRUN; prior14 distinct actual passes retained without replay',
    'default_pregate': 'PENDING_NEW_EXACT_CLEAN_SOURCE',
    'scope_limit': 'TEST ONLY. No historical producer/API/schema/codec/cache/financial or Source permission change. Root owns independent review/native dispatch.',
}
out = Q / 'HISTORICAL_CAUSAL_TEST_SOURCE_PROOF.json'
out.write_text(json.dumps(packet, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'path': str(out), 'sha256': sha(out.read_bytes()), 'test_sha256': sha(new_source)}, indent=2))
