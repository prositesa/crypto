from pathlib import Path
from datetime import datetime, timezone
import ast
import hashlib
import json
import os
import subprocess
import sys
from types import CodeType

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-quality-copy-baseline'
REL = '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1/typed-copy-contributor-v1/row-copy-v1/schedule-preinvoke-v1/stack-location-v1/output-preserve-v1/DIAG-PAPER-STACK0EAC-ARM-A/fresh-annotations-v1/schedule-phase-oracle-v1/DIAG-PAPER-FRESH71D-ARM-A/clone-fresh-v1/nested-checked-copy-v1/origin-remedy-v1'
normal = R / REL
assert normal.is_absolute() and normal.is_relative_to(R / '.cache')
prefix = chr(92) * 2 + '?' + chr(92)
N = Path(prefix + str(normal))
assert str(N).startswith(prefix + str(R) + chr(92))
N.mkdir(parents=True, exist_ok=True)
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
BASE = '3bd64d42e0147cd92269b4f8872df09995c22b68'
def git(*args):
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=W, env=env)
def save(name, value):
    raw = (json.dumps(value, indent=2) + '\n').encode('utf-8')
    out = N / name
    if out.exists():
        assert out.read_bytes() == raw, name
    else:
        out.write_bytes(raw)
    return hashlib.sha256(raw).hexdigest()
def dump(node):
    return ast.dump(node, include_attributes=False)
def assignment(node, name):
    return isinstance(node, ast.Assign) and any(isinstance(item, ast.Name) and item.id == name for target in node.targets for item in ast.walk(target))
domain = 'src/trader_domain/market_source.py'
candle = 'src/trader/marketdata/candle_store.py'
quality = 'tests/unit/risk/test_market_source_quality_copy.py'
contract = 'tests/unit/service/test_native_paper_contract_prices.py'
page = 'tests/unit/service/test_native_paper_order_records.py'
old_text = git('show', BASE + ':' + domain).decode('utf-8')
new_text = (W / domain).read_text(encoding='utf-8')
old = ast.parse(old_text)
current = ast.parse(new_text)
inverse = ast.parse(new_text)
original_clone = next(n for n in old.body if isinstance(n, ast.FunctionDef) and n.name == '_clone')
current_clone = next(n for n in current.body if isinstance(n, ast.FunctionDef) and n.name == '_clone')
assert ast.get_source_segment(old_text, original_clone) == ast.get_source_segment(new_text, current_clone)
remove = [n for n in inverse.body if isinstance(n, ast.FunctionDef) and n.name == '_complete_nested_market_clone' or assignment(n, '_clone') or assignment(n, '_CONTRACT_VALUE_ROLES')]
assert len(remove) == 3
for n in remove:
    inverse.body.remove(n)
old_contract = next(n for n in old.body if assignment(n, '_CONTRACT_VALUE_ROLES'))
inverse.body.insert(old.body.index(old_contract), old_contract)
assert dump(inverse) == dump(old), 'whole Domain inverse'
order = {name: next(n.lineno for n in current.body if assignment(n, name)) for name in ('_clone', '_CONTRACT_VALUE_ROLES', '_CHECKED_MARKET_COPY', '_QUALITY_PASS_UPDATE_COMPLETION')}
assert order['_clone'] < order['_CONTRACT_VALUE_ROLES'] < order['_CHECKED_MARKET_COPY'] < order['_QUALITY_PASS_UPDATE_COMPLETION']
assert '_CHECKED_NESTED_MARKET_COPY' not in new_text
roles_node = next(n for n in current.body if assignment(n, '_CONTRACT_VALUE_ROLES'))
names_tuple = roles_node.value.args[0].generators[0].iter
assert ast.literal_eval(names_tuple) == ('_copy_market_value', '_clone', '_typed', '_checked_fields', '_series_with_contract_price')
old_candle = ast.parse(git('show', BASE + ':' + candle).decode('utf-8'))
new_candle = ast.parse((W / candle).read_text(encoding='utf-8'))
def contract_gen(node):
    return isinstance(node, ast.GeneratorExp) and any(isinstance(g.iter, ast.Name) and g.iter.id == '_CONTRACT_VALUE_ROLES' for g in node.generators)
before = [n for n in ast.walk(old_candle) if contract_gen(n)]
after = [n for n in ast.walk(new_candle) if contract_gen(n)]
assert len(before) == len(after) == 1
class Restore(ast.NodeTransformer):
    def visit_GeneratorExp(self, node):
        return before[0] if contract_gen(node) else self.generic_visit(node)
assert dump(Restore().visit(new_candle)) == dump(old_candle), 'whole candle inverse'

test_proofs = {}
selectors = []
for path in (quality, contract):
    before = ast.parse(git('show', BASE + ':' + path).decode('utf-8'))
    after = ast.parse((W / path).read_text(encoding='utf-8'))
    functions_before = {n.name: n for n in before.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
    functions_after = {n.name: n for n in after.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
    assert all(dump(functions_after[name]) == dump(node) for name, node in functions_before.items()), path
    new_tests = [node for name, node in functions_after.items() if name not in functions_before and name.startswith('test_')]
    case_count = 0
    for node in new_tests:
        cases = 1
        for decorator in node.decorator_list:
            if isinstance(decorator, ast.Call) and isinstance(decorator.func, ast.Attribute) and decorator.func.attr == 'parametrize':
                assert ast.literal_eval(decorator.args[0]) != 'request'
                cases *= len(ast.literal_eval(decorator.args[1]))
        case_count += cases
        selectors.append({'selector': path + '::' + node.name, 'cases': cases})
    test_proofs[path] = {'all_old_function_and_class_AST_held': len(functions_before), 'new_cases': case_count}
assert test_proofs[quality]['new_cases'] == 57
assert test_proofs[contract]['new_cases'] == 5
assert (W / page).read_text(encoding='utf-8') == git('show', BASE + ':' + page).decode('utf-8')
for path in ('src/trader_domain/__init__.py', 'src/trader_domain/quality_publication.py', 'src/trader/admin/ctl/market_source.py', 'src/trader/risk/market_source.py', 'src/trader/marketdata/state.py'):
    assert (W / path).read_text(encoding='utf-8') == git('show', BASE + ':' + path).decode('utf-8'), path
proof = {
    'status': 'SOURCE_ONLY_RUNTIME_UNRUN', 'base': BASE,
    'root_lease': 'ed3ab9afa154d0f5b9f7c5377b31e9c729ee193b', 'claim': '314e661f6',
    'source942': 'PRESERVED; OPEN finding NESTED-COPY-ORIGIN-1; original50 never run',
    'whole_domain_inverse': 'EXACT; remove fixed new factory/rebinding, restore old metadata-only table location/body',
    'original_clone_body': 'EXACT_LITERAL', 'old_two_copier': 'EXACT_BODY_DEPENDENCIES',
    'whole_candle_inverse': 'EXACT except existing contract-role generator expands actual closure/default witnesses',
    'initialization_order': order, 'contract_role_member_names': list(ast.literal_eval(names_tuple)),
    'test_proofs': test_proofs, 'new_total': 62, 'quality_old': 126, 'quality_current': 183,
    'page': 'EXACT3bd restored803; compile7 next', 'parent_four_cell': 'unchanged parent/child old function bodies',
    'legacy_joint_global_pair_test': 'obsolete pair inert while complete genuine frame copy succeeds; active original body cell with matching global witness refuses donor0; restore positive',
    'native_candle_controls': 'real CandleStore on real source reader, actual accepted original raw price, alias/Code/closure/default refusal before read then real next price',
    'source_duplicate': 'proven; runtime performance/readiness unproven',
    'protected_name': 'no physical path/stat/read/hash; no generic inventory',
    'source_sha256': {path: hashlib.sha256((W / path).read_bytes()).hexdigest() for path in (domain, candle, quality, contract, page)},
}
if '--proof-only' in sys.argv:
    compiled = compile(new_text, domain, 'exec', dont_inherit=True)
    pending = [compiled]
    codes = {}
    while pending:
        item = pending.pop()
        codes[item.co_qualname] = item
        pending.extend(value for value in item.co_consts if isinstance(value, CodeType))
    entry = codes['_complete_nested_market_clone.<locals>.clone']
    assert entry.co_argcount == 1 and entry.co_varnames[0] == 'value'
    assert entry.co_flags & (0x04 | 0x08 | 0x20 | 0x80 | 0x200) == 0
    quality_tree = ast.parse((W / quality).read_text(encoding='utf-8'))
    cold = next(ast.literal_eval(n.value) for n in quality_tree.body if assignment(n, '_COLD_NESTED_ORIGIN'))
    compile(cold, '<cold-nested-origin>', 'exec', dont_inherit=True)
    proof['compile_only_entry'] = {'argcount': entry.co_argcount, 'freevars': list(entry.co_freevars), 'no_variadic_or_async_generator': True}
    proof['cold_subject_before_absence_assertion'] = cold.index('copied = source._copy_market_value') < cold.index('assert previous_pair is absent')
    assert proof['cold_subject_before_absence_assertion']
    print('SOURCE_FINAL', save('ORIGIN_SOURCE_FINAL.json', proof), flush=True)
    raise SystemExit(0)
print('SOURCE_PROOF', save('ORIGIN_SOURCE_INVERSE_FIXED2.json', proof), flush=True)
save('NEW62_SELECTORS.json', [r['selector'] for r in selectors])
save('PREPARATION_FINDINGS.json', {'first_source_transform': 'asserted single _clone node but new source has original function plus rebound assignment; STOP before writes; corrected FunctionDef-only witness', 'order_proof': 'direct Name target matcher missed existing tuple completion assignment; STOP before checks/evidence; fixed target AST traversal', 'first_ruff': 'new test branch13/statement55 and exec helper refused; extracted new test-only mutation helper and constructed donor FunctionType from compiled Code; no product split/lint waiver', 'runtime': 'UNRUN'})
commands = [
    ('RUFF_CHANGED2', [str(R / '.venv/Scripts/ruff.exe'), 'check', domain, contract]),
    ('FORMAT_CHANGED2', [str(R / '.venv/Scripts/ruff.exe'), 'format', '--check', domain, contract]),
    ('MYPY_FAILED2', [str(R / '.venv/Scripts/python.exe'), '-I', '-B', '-X', 'utf8', '-m', 'mypy', domain, contract]),
    ('PAGE_COMPILE7', ['C:/Python314/python.exe', '-I', '-B', '-X', 'utf8', str(R / '_wf/codex-01a187fc/page_source_pin_preflight.py'), str(W)]),
]
for label, argv in commands:
    assert not (N / (label + '_INTENT.json')).exists(), ('no replay', label)
    save(label + '_INTENT.json', {'argv': argv, 'cwd': str(W), 'started_utc': datetime.now(timezone.utc).isoformat(), 'source_only': True})
    result = subprocess.run(argv, cwd=W, env=env, capture_output=True, timeout=180)
    (N / (label + '.stdout.log')).write_bytes(result.stdout)
    (N / (label + '.stderr.log')).write_bytes(result.stderr)
    save(label + '_RESULT.json', {'code': result.returncode, 'stdout_sha256': hashlib.sha256(result.stdout).hexdigest(), 'stderr_sha256': hashlib.sha256(result.stderr).hexdigest(), 'ended_utc': datetime.now(timezone.utc).isoformat()})
    print(label, result.returncode, result.stdout.decode('utf-8', errors='replace')[-9000:], result.stderr.decode('utf-8', errors='replace')[-1500:], flush=True)
    if result.returncode:
        raise SystemExit(result.returncode)
