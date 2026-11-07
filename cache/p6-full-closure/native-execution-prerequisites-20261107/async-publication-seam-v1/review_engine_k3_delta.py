import ast
import hashlib
import json
import pathlib
import subprocess

w = pathlib.Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-async-publication')
q = pathlib.Path('C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/native-execution-prerequisites-20261107/async-publication-seam-v1')
head = 'dd36aa7c840664c53e135b49692234f25c907d0e'
base = '529d041ed'
def git(*args):
    return subprocess.check_output(['git', '-C', str(w), *args])
assert git('rev-parse', 'HEAD').decode().strip() == head
assert not git('status', '--porcelain')
paths = ['src/trader/execution/engine.py', 'tests/unit/execution/test_async_native_publication.py', 'tests/unit/execution/test_async_slice_lifecycle.py']
pins = {}
for path in paths:
    assert (w / path).read_bytes() == git('show', head + ':' + path)
    pins[path] = hashlib.sha256((w / path).read_bytes()).hexdigest()
before = ast.parse(git('show', base + ':' + paths[0]).decode('utf-8'))
after = ast.parse((w / paths[0]).read_text(encoding='utf-8'))
def engine(tree):
    return next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'ExecEngine')
old = {n.name: ast.dump(n) for n in engine(before).body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
new = {n.name: ast.dump(n) for n in engine(after).body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
changed = sorted(n for n in new if n not in old or new[n] != old[n])
assert changed == sorted(['_current_clock_refused', '_handoff', '_handoff_committed', '_submit_system', '_system_handoff'])
for tree in (before, after):
    tree.body = [n for n in tree.body if not isinstance(n, ast.ClassDef) or n.name != 'ExecEngine']
assert ast.dump(before) == ast.dump(after)
testproof = {}
total = 0
for path in paths[1:]:
    oldnodes = {n.name: ast.dump(n) for n in ast.parse(git('show', base + ':' + path).decode('utf-8')).body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
    nodes = {n.name: n for n in ast.parse((w / path).read_text(encoding='utf-8')).body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
    assert all(ast.dump(nodes[n]) == value for n, value in oldnodes.items())
    added = sorted(nodes.keys() - oldnodes.keys())
    count = 0
    for name in added:
        node = nodes[name]
        cases = 1
        for dec in node.decorator_list:
            if isinstance(dec, ast.Call) and isinstance(dec.func, ast.Attribute) and dec.func.attr == 'parametrize':
                assert 'request' not in ast.literal_eval(dec.args[0]).split(',')
                cases *= len(ast.literal_eval(dec.args[1]))
        count += cases
    total += count
    testproof[path] = {'old_named_nodes_exact': len(oldnodes), 'new_named_functions': added, 'literal_new_cases': count}
assert total == 5
anchors = []
source = (w / paths[0]).read_text(encoding='utf-8')
for path in (w / 'tests/hardening/h5/rows').glob('*.json'):
    assert path.read_bytes() == git('show', base + ':' + path.relative_to(w).as_posix())
    for row in json.loads(path.read_text(encoding='utf-8')):
        if row.get('module') == 'trader.execution.engine' and row.get('kind') == 'RUN':
            assert source.count(row['anchor']) == 1, row['id']
            anchors.append(row['id'])
assert (w / 'src/trader/execution/dispatch.py').read_bytes() == git('show', base + ':src/trader/execution/dispatch.py')
assert (w / 'tests/unit/execution/test_async_dispatch_uncertainty.py').read_bytes() == git('show', base + ':tests/unit/execution/test_async_dispatch_uncertainty.py')
prior = q / 'INDEPENDENT_INTEGRATED_REVIEW.json'
assert hashlib.sha256(prior.read_bytes()).hexdigest() == 'b61e1198fff14efc739d8d44f6c702a070c94eaff22609a50ec8414f7544bc7c'
report = {
    'format': 'independent-integrated-source-delta-review.v1',
    'reviewer': '/root/e11_integrated_review', 'head': head, 'base': base,
    'prior_review_preserved_sha256': hashlib.sha256(prior.read_bytes()).hexdigest(),
    'status': 'OPEN_PENDING_ACTUAL_COHERENT_CONTROLS',
    'root_authored_source_findings': [],
    'prior_finding': {'id': 'ASYNC-K3-POSTAWAIT-01', 'disposition': 'Root-authored Engine continuations source-remedied; actual combined controls still unrun at review time.'},
    'owned_dispatch_exclusion': 'Reviewer authored dispatch.py and its new test file. Their unchanged bytes are pinned only for source identity, NOT independently reviewed here. Root is the independent reviewer for that subtask.',
    'source_pins': pins, 'exact_changed_engine_methods': changed,
    'all_other_engine_methods_and_module_nodes_exact': True,
    'test_inverse': testproof,
    'actual_affected_engine_RUN_anchors_exact_once': anchors,
    'all_catalogues_exact_to_base': True,
    'reviewed_semantics': [
        'The helper uses the original strict int/nonnegative/captured-cap predicate, alpha-renamed current only; original inline K3 guard and NEW-E11-CF-06 anchor/killer remain untouched.',
        '_handoff_committed now checks after logical TX1/open/commit independent of machine shape. A slice-only async reservation cannot bypass the predicate merely because _machine_port is None.',
        'Primary handoff passes the same actual self._uncertainty object to dispatch when an actual machine claim owner exists. No wrapper clock/boolean receipt/default or renewed budget is created.',
        'SYSTEM checks the same original predicate after actual async reserve completion, before dispatch. Refusal invokes original owner never_sent_async on its newly CREATED operation, awaits honest completion and reports CLOCK_SKEW/NOT_SENT; uncertainty at actual claim is routed to dispatch and remains SENT/UNKNOWN, not O2.',
        'The SYSTEM native owner remains responsible for independent CREATED-only CAS and physical retirement; this protocol carrier adds no permission from DATA or synthesized effect truth.',
        'Both dispatch paths retain original bounds, original stored record and latest_sign calculation. Reduction has no newly invented exemption or global permission gate; original SYSTEM uncertainty policy is preserved across its new suspension.',
        'Five new integration cases pause actual named commit/claim barriers. They distinguish CREATED O2 from durable SENT/no-O2, and cover slice-only open and later commit. Tests explicitly remain synthetic owners/ManualClock metadata over original mechanics, not native financial/PAPER authority.'
    ],
    'native': {'reviewer_executed': False, 'combined_proposed_scope': '15 new plus 12 genuinely affected = 27, preparing/not run', 'retained_evidence': 'Original35 and isolated fixture1 remain separate, no fresh36.'},
    'remaining': ['Actual coherent 27-case terminal and all original source/image/archive/retirement guards.', 'Root independent dispatch subtask source disposition.', 'Actual native receiver/full factory/full required gates and phase acceptance stay separate.'],
}
dest = q / 'INDEPENDENT_ENGINE_K3_DELTA_REVIEW_DD36.json'
dest.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
print(str(dest))
print(hashlib.sha256(dest.read_bytes()).hexdigest())
