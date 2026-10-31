from pathlib import Path
import ast
import copy
import hashlib
import json
import subprocess

ROOT = Path('C:/Users/NSDAA/CRYPTO')
WORK = Path('C:/Users/NSDAA/.codex/worktrees/p6-status-intent/CRYPTO')
BASE = ROOT / '.cache/p6-full-closure/r12-codex-completion-preflight-20261031/status-contract-v1/core-transport-preflight-v1/runtime-source-v1/failed2-fixture-retarget-v1'
FIRST = ROOT / '.cache/p6-corestatus1'
SECOND = ROOT / '.cache/p6-corestatus2'
TEST = 'tests/unit/service/test_brain_account_status_transport.py'
LABEL = 'P6-R12-CORE-STATUS-FAILED2-10-0afe'
CHANGED = {
    'test_foreign_report_bindings_do_not_consume_current_pending_status',
    'test_completed_current_receipt_preserves_real_added_account_probe_and_budget_guards',
}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def dump(node):
    return ast.dump(node, include_attributes=False)


def write_new(path, value):
    assert not path.exists(), str(path)
    path.write_text(json.dumps(value, indent=2) + '\n', encoding='utf-8')


def git(*args):
    return subprocess.check_output(['git', *args], cwd=WORK, encoding='utf-8').strip()


before = json.loads((FIRST / 'manifest.json').read_text(encoding='utf-8'))
after = json.loads((SECOND / 'manifest.json').read_text(encoding='utf-8'))
assert before['head'] == '43aea8324658699ef4aa3837e86f369d1803abaa'
assert after['head'] == '0afe6b7d3f287b0e0ea8ff31fa22c1a5937e29f7'
assert set(before['files']) == set(after['files'])
delta = {name for name in before['files'] if before['files'][name] != after['files'][name]}
assert delta == {'docs/HANDOFF.md', TEST}, delta
assert git('rev-parse', 'HEAD') == after['head']
assert not git('status', '--porcelain')
assert sha(WORK / TEST) == after['files'][TEST] == '6601ca3e3a34fb06cafa9d462ff3a6d9435edda99e26aa71a2bf4233e3da0d7c'
old_tree = ast.parse((FIRST / 'source' / TEST).read_text(encoding='utf-8'))
new_tree = ast.parse((SECOND / 'source' / TEST).read_text(encoding='utf-8'))
kind = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
old_defs = {n.name: n for n in old_tree.body if isinstance(n, kind)}
new_defs = {n.name: n for n in new_tree.body if isinstance(n, kind)}
assert old_defs.keys() == new_defs.keys()
changed_defs = {name for name in old_defs if dump(old_defs[name]) != dump(new_defs[name])}
assert changed_defs == CHANGED | {'pipeline'}, changed_defs
for name in CHANGED:
    assert [dump(d) for d in old_defs[name].decorator_list] == [dump(d) for d in new_defs[name].decorator_list]
    assert dump(old_defs[name].args) == dump(new_defs[name].args)
    old_asserts = [dump(n) for n in ast.walk(old_defs[name]) if isinstance(n, ast.Assert)]
    new_asserts = [dump(n) for n in ast.walk(new_defs[name]) if isinstance(n, ast.Assert)]
    assert all(new_asserts.count(x) >= old_asserts.count(x) for x in set(old_asserts))
old_pipeline = old_defs['pipeline']
new_pipeline = new_defs['pipeline']
assert isinstance(new_pipeline, ast.AsyncFunctionDef)
assert new_pipeline.args.kwonlyargs[-1].arg == 'active_spare'
assert isinstance(new_pipeline.args.kw_defaults[-1], ast.Constant) and new_pipeline.args.kw_defaults[-1].value is False
guards = [n for n in ast.walk(new_pipeline) if isinstance(n, ast.If) and isinstance(n.test, ast.Name) and n.test.id == 'active_spare']
assert len(guards) == 1 and not guards[0].orelse
class RemoveSpareGuard(ast.NodeTransformer):
    def visit_If(self, node):
        if isinstance(node.test, ast.Name) and node.test.id == 'active_spare':
            return None
        return self.generic_visit(node)

normalized_pipeline = RemoveSpareGuard().visit(copy.deepcopy(new_pipeline))
normalized_pipeline.args.kwonlyargs.pop()
normalized_pipeline.args.kw_defaults.pop()
assert dump(old_pipeline) == dump(normalized_pipeline)
assert [dump(d) for d in old_pipeline.decorator_list] == [dump(d) for d in new_pipeline.decorator_list]
calls = [n for n in ast.walk(new_tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == 'pipeline']
explicit = [(n, k) for n in calls for k in n.keywords if k.arg == 'active_spare']
assert len(explicit) == 1 and isinstance(explicit[0][1].value, ast.Constant) and explicit[0][1].value.value is True
positive = new_defs['test_completed_current_receipt_preserves_real_added_account_probe_and_budget_guards']
assert explicit[0][0] in list(ast.walk(positive))
old_imports = [dump(n) for n in old_tree.body if isinstance(n, (ast.Import, ast.ImportFrom))]
new_imports = [n for n in new_tree.body if isinstance(n, (ast.Import, ast.ImportFrom))]
extra_pydantic = [n for n in new_imports if isinstance(n, ast.ImportFrom) and n.module == 'pydantic' and [a.name for a in n.names] == ['ValidationError']]
assert len(extra_pydantic) == 1
normalized_imports = []
for n in new_imports:
    if n in extra_pydantic:
        continue
    if isinstance(n, ast.ImportFrom) and n.module == 'tests.unit.brain.test_admin_accounts':
        n.names = [a for a in n.names if a.name != 'activate']
    normalized_imports.append(dump(n))
assert old_imports == normalized_imports
def count_cases(node):
    count = 1
    for decorator in node.decorator_list:
        if isinstance(decorator, ast.Call) and isinstance(decorator.func, ast.Attribute) and decorator.func.attr == 'parametrize':
            assert isinstance(decorator.args[1], (ast.List, ast.Tuple))
            count *= len(decorator.args[1].elts)
    return count
cases = {name: count_cases(node) for name, node in old_defs.items() if name.startswith('test_')}
assert sum(cases.values()) == 36 and sum(cases[name] for name in CHANGED) == 10
assert sum(value for name, value in cases.items() if name not in CHANGED) == 26
result_path = SECOND / (LABEL + '-result.json')
result = json.loads(result_path.read_text(encoding='utf-8'))
assert result['state'] == 'QUALIFIED_FOCUSED_ONLY' and result['qualified'] is True and result['exit'] == 0
assert result['head'] == after['head'] and result['archive_sha256'] == after['archive_sha256']
assert result['before'] == [] and result['after'] == []
report = result['summary']['steps']['pytest-B']['report']
assert report == {'exit_status': 0, 'outcomes': {'passed': 10}, 'deselected': 0, 'failures': [], 'skips': {}, 'skip_ids': {}}
assert sha(SECOND / (LABEL + '.log')) == result['log_sha256']
bridge = {
    'state': 'BOUNDED_NATIVE10_PASS_WITH_EXACT_PRIOR26_INPUT_BRIDGE_ONLY',
    'before_source': before['head'], 'after_source': after['head'],
    'after_zip': after['archive_sha256'], 'tracked_count': after['file_count'],
    'changed_files': sorted(delta), 'changed_definitions': sorted(changed_defs),
    'unchanged_other_definitions': sorted(set(old_defs) - changed_defs),
    'native_result': str(result_path), 'native_result_sha256': sha(result_path),
    'raw_sha256': result['log_sha256'], 'native_cases': 10,
    'prior_red_retained': 'e3adbe0d39a9ab477850acaa7bd0012db4f7371b7e4406248c4687193797593d',
    'prior_passed_cases_retained_by_input_bridge': 26,
    'prior_passed_cases_overlapping_fresh_run': 8,
    'facts': [
        'All production/package/grant/doc/config/direct frozen inputs except HANDOFF and new test module are byte-identical.',
        'All other test/helper definitions exact AST, including their decorators and payloads.',
        'Pipeline old body exact after removing one active_spare guard; default False and sole True caller is the repaired positive case.',
        'New Pydantic ValidationError import uses a module already imported by fixed wire/runtime; activate is from the already imported existing Admin helper module.',
        'Null account remains rejected at mandatory schema boundary; all old assertion nodes in both repaired functions preserved.',
        'Real HUMAN spare account first activation precedes target sign-in; target generation0 assertion retained. AP40 terms chip adds no acceptance gate.',
        'Fresh result is only10; original34P2F remainsRED, remaining26 retained by exact input bridge. No fresh36/44/fullgate or operational STATUS claim.'
    ],
    'open': 'Same integrated input review, 17 concretely affected old fixture inputs, SIZE actual split/classification/SI925, coupled Root/Runner/SBox/factory, native Core1001/target/P0/full gates/phase/release/deploy.'
}
write_new(BASE / 'native10-and-prior26-input-bridge.json', bridge)
print(json.dumps({'bridge_sha256': sha(BASE / 'native10-and-prior26-input-bridge.json'), 'result_sha256': sha(result_path), 'native_cases': 10, 'prior_retained': 26}))
