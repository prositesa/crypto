from pathlib import Path
from datetime import datetime, timezone
import ast
import hashlib
import json
import os
import subprocess
from types import CodeType

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-quality-copy-baseline'
BASE = '3bd64d42e0147cd92269b4f8872df09995c22b68'
REL = '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1/typed-copy-contributor-v1/row-copy-v1/schedule-preinvoke-v1/stack-location-v1/output-preserve-v1/DIAG-PAPER-STACK0EAC-ARM-A/fresh-annotations-v1/schedule-phase-oracle-v1/DIAG-PAPER-FRESH71D-ARM-A/clone-fresh-v1/nested-checked-copy-v1'
normal = R / REL
assert normal.is_absolute() and normal.is_relative_to(R / '.cache')
prefix = chr(92) * 2 + '?' + chr(92)
N = Path(prefix + str(normal))
assert str(N).startswith(prefix + str(R) + chr(92))
N.mkdir(parents=True, exist_ok=True)
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')

def git(*args):
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=W, env=env)

def save(name, obj):
    p = N / name
    raw = (json.dumps(obj, indent=2, ensure_ascii=False) + '\n').encode('utf-8')
    if p.exists():
        assert p.read_bytes() == raw, ('immutable evidence', name)
    else:
        p.write_bytes(raw)
    return hashlib.sha256(raw).hexdigest()

def dump(tree):
    return ast.dump(tree, include_attributes=False)

domain = 'src/trader_domain/market_source.py'
tests = 'tests/unit/risk/test_market_source_quality_copy.py'
page = 'tests/unit/service/test_native_paper_order_records.py'
old_domain = ast.parse(git('show', BASE + ':' + domain).decode('utf-8'))
current_domain = ast.parse((W / domain).read_text(encoding='utf-8'))
inverse = ast.parse((W / domain).read_text(encoding='utf-8'))
new_factory = [n for n in inverse.body if isinstance(n, ast.FunctionDef) and n.name == '_make_checked_nested_market_copy']
new_binding = [n for n in inverse.body if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == '_CHECKED_NESTED_MARKET_COPY' for t in n.targets)]
assert len(new_factory) == len(new_binding) == 1
inverse.body.remove(new_factory[0])
inverse.body.remove(new_binding[0])
clone = next(n for n in inverse.body if isinstance(n, ast.FunctionDef) and n.name == '_clone')
selected = [n for n in clone.body if isinstance(n, ast.If) and ast.unparse(n.test) == 'kind is OwnedSession or kind is OwnedSeries']
assert len(selected) == 1
clone.body.remove(selected[0])
assert dump(inverse) == dump(old_domain), 'whole Domain inverse differs'

old_tests = ast.parse(git('show', BASE + ':' + tests).decode('utf-8'))
current_tests = ast.parse((W / tests).read_text(encoding='utf-8'))
inverse_tests = ast.parse((W / tests).read_text(encoding='utf-8'))
new_imports = [n for n in inverse_tests.body if isinstance(n, ast.ImportFrom) and n.module in ('tests.unit.domain.candle_support', 'trader_domain.market_quality')]
assert len(new_imports) == 2
for n in new_imports:
    inverse_tests.body.remove(n)
assert all(dump(a) == dump(b) for a, b in zip(old_tests.body, inverse_tests.body[:len(old_tests.body)], strict=True))
new_nodes = inverse_tests.body[len(old_tests.body):]
assert new_nodes and all(isinstance(n, ast.FunctionDef) for n in new_nodes)
selectors = []
new_count = 0
for n in new_nodes:
    if not n.name.startswith('test_'):
        continue
    count = 1
    for deco in n.decorator_list:
        if isinstance(deco, ast.Call) and isinstance(deco.func, ast.Attribute) and deco.func.attr == 'parametrize':
            assert ast.literal_eval(deco.args[0]) != 'request'
            count *= len(ast.literal_eval(deco.args[1]))
    selectors.append({'selector': tests + '::' + n.name, 'cases': count})
    new_count += count
assert new_count == 50, new_count

page_before = git('show', BASE + ':' + page).decode('utf-8')
page_now = (W / page).read_text(encoding='utf-8')
assert page_now.replace('(_SourceOperations, "_complete", 828, "PAGE_PUBLISH", 0)', '(_SourceOperations, "_complete", 803, "PAGE_PUBLISH", 0)') == page_before

# Compile code only. No product module or tests are imported or executed.
code = compile((W / domain).read_text(encoding='utf-8'), domain, 'exec', dont_inherit=True)
pending = [code]
found = {}
while pending:
    item = pending.pop()
    found[item.co_qualname] = item
    pending.extend(c for c in item.co_consts if isinstance(c, CodeType))
copy_code = found['_make_checked_nested_market_copy.<locals>.copy']
assert len(copy_code.co_freevars) == 6, copy_code.co_freevars
assert found['_SourceOperations._complete'].co_firstlineno == 828

held = {}
for relative in ('src/trader_domain/__init__.py', 'src/trader_domain/quality_publication.py', 'src/trader/admin/ctl/market_source.py', 'src/trader/risk/market_source.py', 'src/trader/marketdata/state.py'):
    before = git('show', BASE + ':' + relative)
    now = (W / relative).read_bytes().replace(b'\r\n', b'\n')
    assert before == now, relative
    held[relative] = hashlib.sha256(before).hexdigest()
proof = {
    'status': 'SOURCE_PREPARATION_ONLY_RUNTIME_UNRUN',
    'base': BASE,
    'claim': git('rev-parse', 'HEAD').decode().strip(),
    'whole_domain_inverse': 'EXACT after removing one new selected branch, factory, binding only',
    'old_two_copy_factory_and_helper_bodies': 'EXACT_AST',
    'old126_test_nodes': 'EXACT_AST',
    'new_cases': new_count,
    'selectors': selectors,
    'page_inverse': 'EXACT_TEXT except compile-measured803-to828',
    'new_copy_freevars': list(copy_code.co_freevars),
    'held_public_files': held,
    'protected_name': 'NOT_OPENED_OR_STATTED; no generic physical inventory',
    'runtime': 'UNRUN; Root owns current qualification and native execution',
    'performance_or_readiness': 'UNPROVEN',
}
print('SOURCE_PROOF', save('SOURCE_INVERSE_PROOF.json', proof))
save('NEW50_SELECTORS.json', [r['selector'] for r in selectors])
save('PREPARATION_FAILURES.json', {
    'evidence_path_first': {'error': 'WinError3/206/123 before evidence directory/source checks', 'cause': 'extended path literal encoded only one leading backslash', 'fix': 'explicit two-backslash prefix and canonical cache containment before any file I/O', 'before_script_preserved': '_wf/codex-01a187fc/p5_nested_resume_source_proof_before_pathfix.py'},
    'ruff_first': {'exit': 1, 'errors': 6, 'scope': 'new test composite assert PT018 only', 'fixed': 'split each conjunction into separate exact assertions; no waiver'},
    'page_measurement': {'exit': 1, 'expected': 803, 'actual': 828, 'scope': 'compile-only measurement before moving only measured pin'},
    'ruff_current_actual': {'exit': 0, 'stdout': '3 files left unchanged\nAll checks passed!\n', 'command_scope': [domain, tests, page], 'configured_full_rules': True},
})
commands = [
    ('MYPY_FAILED_TEST_ONLY2', [str(R / '.venv/Scripts/python.exe'), '-I', '-B', '-X', 'utf8', '-m', 'mypy', tests]),
    ('PAGE_COMPILE7', ['C:/Python314/python.exe', '-I', '-B', '-X', 'utf8', str(R / '_wf/codex-01a187fc/page_source_pin_preflight.py'), str(W)]),
]
for label, argv in commands:
    intent = N / (label + '_INTENT.json')
    assert not intent.exists(), ('do not repeat', label)
    save(label + '_INTENT.json', {'argv': argv, 'cwd': str(W), 'started_utc': datetime.now(timezone.utc).isoformat(), 'source_only': True})
    done = subprocess.run(argv, cwd=W, env=env, capture_output=True, timeout=180)
    (N / (label + '.stdout.log')).write_bytes(done.stdout)
    (N / (label + '.stderr.log')).write_bytes(done.stderr)
    save(label + '_RESULT.json', {'code': done.returncode, 'stdout_sha256': hashlib.sha256(done.stdout).hexdigest(), 'stderr_sha256': hashlib.sha256(done.stderr).hexdigest(), 'ended_utc': datetime.now(timezone.utc).isoformat()})
    print(label, done.returncode, done.stdout.decode('utf-8', errors='replace')[-8000:], done.stderr.decode('utf-8', errors='replace')[-1500:])
    if done.returncode:
        raise SystemExit(done.returncode)
