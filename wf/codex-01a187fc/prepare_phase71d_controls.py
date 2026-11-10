from pathlib import Path
import ast
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1'
FA = Q / 'typed-copy-contributor-v1/row-copy-v1/schedule-preinvoke-v1/stack-location-v1/output-preserve-v1/DIAG-PAPER-STACK0EAC-ARM-A/fresh-annotations-v1'
N = FA / 'schedule-phase-oracle-v1'
X = Path('\\\\?\\' + str(N))
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
HEAD = '71d38b496e9c40eaf6ee121247aee7cf42b95872'
BASE = '4c4200fc3c1153ab101696d04d7b4d7f388e248b'
TREE = '0d5ac0d4e8b3ae27f1601e0b19c1ef7347bb60bf'
TEST = 'tests/unit/risk/test_market_source_quality_copy.py'
FUNC = 'test_actual_owned_fresh_annotations_match_full_hints_and_avoid_repeated_resolution'
def git(*args):
    return subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, env=env, check=True, capture_output=True).stdout
def put(name, value):
    path = X / name
    raw = (json.dumps(value, indent=2) + '\n').encode('utf-8')
    if path.exists():
        assert path.read_bytes() == raw
    else:
        path.write_bytes(raw)
    return hashlib.sha256(raw).hexdigest()
assert git('rev-parse', HEAD + '^{tree}').decode().strip() == TREE
assert set(git('diff', '--name-only', BASE, HEAD).decode().splitlines()) == {TEST, 'docs/HANDOFF.md', 'AGENTS.md'}
old = ast.parse(git('show', BASE + ':' + TEST).decode('utf-8'))
new = ast.parse(git('show', HEAD + ':' + TEST).decode('utf-8'))
changed = []
assert len(old.body) == len(new.body)
for a, b in zip(old.body, new.body, strict=True):
    if ast.dump(a, include_attributes=False) != ast.dump(b, include_attributes=False):
        assert isinstance(a, ast.FunctionDef) and isinstance(b, ast.FunctionDef)
        assert a.name == b.name == FUNC
        changed.append(a.name)
assert changed == [FUNC]
pg = json.loads((X / 'current-pregate/RESULT.json').read_bytes())
assert pg['head'] == HEAD and pg['tree'] == TREE and pg['exit'] == 0
assert pg['included_RAW_and_all_metadata_before_after_exact']
prior = json.loads((Path('\\\\?\\' + str(FA)) / 'DIAG-P5-FRESH4C-ARM-A/ROOT_ACTUAL_RESULT.json').read_bytes())
assert prior['outcomes'] == {'failed': 1, 'passed': 82}
review = {
    'source': HEAD, 'tree': TREE, 'prior_product': BASE,
    'reviewer': 'Root nonauthor', 'status': 'CLOSED0_SOURCE_ONLY',
    'scope': 'One positive test phase/setup correction; no product/runtime qualification',
    'proof': ['Only this test function AST changed; all other test nodes held',
              'Product and PAGE compile guard whole bytes held relative to 4c',
              'AGENTS adds rule87 matching genuine session phase; no runtime/gate waiver',
              'Schedule primes actual _drive_row before observation as original baseline',
              'Original one-PUBLISHED window/count assertion retained without broadening',
              'Real schedule apply counter also newly asserted in instrument variant'],
    'preserved_actual': {'prior': '82 passed, 1 new schedule test failed', 'sha256': '9a9c80afdb7f725d536e504a2a776b9bfe8302e04451d931d764dbc155039876'},
    'workflow_preflight': 'First expected-name assertion stopped before evidence/runtime because AGENTS rule87 was omitted from expected docs; actual diff read and reviewed before correction',
    'next': ['Run both variants of this one changed function; reuse other 81 passing controls',
             'Only after both pass run unchanged original cost-OFF PAPER financial case once'],
    'acceptance': 'Both phases OPEN; no performance or accepted order claim',
}
print('REVIEW_SHA', put('ROOT_SCHEDULE_PHASE_SOURCE_REVIEW.json', review))
print('SELECTORS_SHA', put('two_changed_cases.json', [TEST + '::' + FUNC]))
print('PAPER_SHA', put('original_paper_case.json', ['tests/unit/service/test_native_paper_market_refresh.py::test_actual_positive_rtt_market_full_fills_once_and_retains_original_oms_debt']))
print('N_REL', N.relative_to(R).as_posix())
handoff = (R / 'docs/HANDOFF.md').read_text(encoding='utf-8')
for line in handoff.splitlines():
    if line.startswith('|') and ('quality-copy' in line or 'copy' in line.lower() and 'UID' in line or 'P6 connection-worker' in line):
        print('BOARD', line[:1800])
