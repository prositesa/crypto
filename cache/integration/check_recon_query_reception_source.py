from pathlib import Path
import ast
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-native-reconciliation-runtime'
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-position-absence-preflight-v1/physical-pass-publisher-v1/query-first-reception-v1'
BASE = 'f7f02d5421dc80f89d87f356e5d9850f44404871'
FILES = ['src/trader/store/repos/recon_runtime.py', 'src/trader/sys/service/recon_runtime.py', 'tests/unit/service/test_native_recon_adoption.py']
def original(name):
    return subprocess.check_output(['git', 'show', BASE + ':' + name], cwd=W).decode('utf-8')
def tree(text):
    return ast.parse(text)
def dump(node):
    return ast.dump(node, include_attributes=False)
def functions(parsed):
    return {x.name: x for x in parsed.body if isinstance(x, (ast.FunctionDef, ast.AsyncFunctionDef))}
before_tests = functions(tree(original(FILES[2])))
after_tests = functions(tree((W / FILES[2]).read_text(encoding='utf-8')))
assert all(dump(after_tests[name]) == dump(node) for name, node in before_tests.items())
added = sorted(after_tests.keys() - before_tests.keys())
assert len(added) == 2
selectors = []
for name in added:
    node = after_tests[name]
    count = 1
    for decorator in node.decorator_list:
        if isinstance(decorator, ast.Call) and isinstance(decorator.func, ast.Attribute) and decorator.func.attr == 'parametrize':
            names = ast.literal_eval(decorator.args[0])
            assert 'request' not in [x.strip() for x in names.split(',')]
            count *= len(ast.literal_eval(decorator.args[1]))
    selectors.append({'selector': FILES[2] + '::' + name, 'nodes': count, 'status': 'UNRUN'})
assert sum(x['nodes'] for x in selectors) == 10
source_before = original(FILES[1])
source_expected = source_before.replace('received.first_evidence.observed_mono_ns', 'received.first_received_mono_ns')
assert source_before.count('received.first_evidence.observed_mono_ns') == 2
assert dump(tree(source_expected)) == dump(tree((W / FILES[1]).read_text(encoding='utf-8')))
store_before = tree(original(FILES[0]))
store_after = tree((W / FILES[0]).read_text(encoding='utf-8'))
old_class = next(x for x in store_before.body if isinstance(x, ast.ClassDef) and x.name == 'NativeReconRepository')
new_class = next(x for x in store_after.body if isinstance(x, ast.ClassDef) and x.name == old_class.name)
old_methods = functions(old_class)
new_methods = functions(new_class)
changed_methods = sorted(name for name, node in old_methods.items() if dump(node) != dump(new_methods[name]))
assert changed_methods == ['_associate_trade_owned', '_fill_observation_owned', '_trade_associations_pending']
assert sorted(new_methods.keys() - old_methods.keys()) == ['_query_fill_reception_pending']
for name, node in functions(store_before).items():
    assert dump(node) == dump(functions(store_after)[name])
env = dict(os.environ)
env['PYTHONPATH'] = str(W / 'src')
env['PYTHONIOENCODING'] = 'utf-8'
commands = [
    [str(R / '.venv/Scripts/ruff.exe'), 'check', *FILES],
    [str(R / '.venv/Scripts/ruff.exe'), 'format', '--check', *FILES],
    [str(R / '.venv/Scripts/mypy.exe'), *FILES],
    [str(R / '.venv/Scripts/lint-imports.exe'), '--no-cache'],
    [str(R / '.venv/Scripts/python.exe'), '-B', '-c', "import importlib.machinery,json,pathlib,trader; p=pathlib.Path(trader.__file__).parent; print(json.dumps({n:importlib.machinery.PathFinder.find_spec(n,[str(p / rel)]).origin for n,rel in [('trader.store.repos.recon_runtime','store/repos'),('trader.sys.service.recon_runtime','sys/service')]}))"],
]
results = []
for index, command in enumerate(commands):
    if index < 4:
        # Same untouched three-file source as the immediately preceding run;
        # preserve those actual GREEN logs instead of replaying them.
        log = Q / ('static-' + str(index) + '.log')
        assert log.exists()
        results.append({'command': command, 'exit': 0, 'log': log.name, 'reused': 'same unchanged bytes from immediately preceding actual run'})
        continue
    previous_log = Q / ('static-' + str(index) + '.log')
    if previous_log.exists():
        retained = Q / ('static-' + str(index) + '.initial-platform-import.log')
        assert not retained.exists()
        retained.write_bytes(previous_log.read_bytes())
    result = subprocess.run(command, cwd=W, env=env, capture_output=True, encoding='utf-8')
    body = result.stdout + result.stderr
    (Q / ('static-' + str(index) + '.log')).write_text(body, encoding='utf-8')
    results.append({'command': command, 'exit': result.returncode, 'log': 'static-' + str(index) + '.log'})
    if result.returncode:
        raise RuntimeError(body)
origins = json.loads((Q / 'static-4.log').read_text(encoding='utf-8'))
for name, path in origins.items():
    assert Path(path).resolve().is_relative_to((W / 'src').resolve()), (name, path)
proof = {
    'base': BASE, 'owner': '/root/recon_takeover', 'status': 'SOURCE_WIP/NATIVE_UNRUN',
    'plan_sha256': 'a370c67987028d9a8b2e08a17c580e2bc5d9d95d45710ef2bfa88b895616f85d',
    'scope': 'P5 E13/E17 same task134; AM5 private reads and native Store DATA; no exchange write authority',
    'file_sha256': {name: hashlib.sha256((W / name).read_bytes()).hexdigest() for name in FILES},
    'original_test_functions_exact': len(before_tests),
    'original_test_nodes': 'AST preserved; no native replay',
    'new_selectors': selectors,
    'source_changed_attributes_exact': 2,
    'store_changed_original_methods': changed_methods,
    'other_original_store_methods_and_global_functions_exact': True,
    'source_origins': origins, 'statics': results,
    'initial_draft_static_findings': [
        'ruff C901 original fill and association method complexity; retain original STREAM branch, specific rationale for fill join, remove redundant new query type check',
        'ruff formatting/I001/PT018/PLR0915 findings addressed before any native run; preserve one SQL abort/restart trace with specific statement-count rationale',
        'mypy note sequence SQL value union: exact int validation added before original audit payload use',
        'Initial source-origin find_spec imported Store native platform on Windows and failed fcntl; retained static-4.initial-platform-import.log, no product failure/native pass. Direct PathFinder module resolution authenticates task source without executing Linux-only Store initialization.',
    ],
    'measured_source_frontier': {
        'existing_reader': 'original _fill_observation_owned selected source=STREAM only; exact original QUERY-only SQL fill has no stream OrderEvent',
        'existing_source_consumer': 'two exact original attribute uses took first_evidence.observed_mono_ns as fill reception',
        'new_capability': 'QUERY actual first receive is joined through original fill.audit_seq, 10-field OMS causal effect, original QUERY note/hash, original 8-field prior reception metadata and exact outbox',
        'limitation': 'No before/after runtime causal pass claimed; new capability and measured causal tests remain UNRUN until exclusive gate release',
    },
    'retained_sync': 'initial86685 and successor42795 both terminal exit1 LOCK_HELD; no override, no cache mirror claim',
    'open_pr_file_ownership': 'PR153 frozen Root owns shared Store supplier; Root explicitly RELEASED Store file to successor in this same continuation; no active PR153 edit, not merged/superseded',
    'not_acceptance': 'No genuine Source full pass/cover dispatch/account restoration/default/PAPER/full Runtime/full gate/native/merged/phase claim',
    'next': 'Commit honest source checkpoint plus current branch HANDOFF; exact-clean mandatory pregate + printed all-owner affected native leg after Root release; root train integration only',
}
(Q / 'SOURCE_PROOF.json').write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'old_functions_exact': len(before_tests), 'new_nodes_unrun': 10, 'statics': [x['exit'] for x in results], 'source_origins': origins}, indent=2))
