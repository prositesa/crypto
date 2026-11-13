"""Exact test-only delta delivery following accepted independent-review observations."""
from pathlib import Path
import ast
import difflib
import hashlib
import json

E = Path(__file__).parent
C = E / 'control-gap-repair-v1'
W = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_716d3a0b-6d1-1')
name = 'tests/unit/store/test_paper_primary_effect_completion_v2.py'
old = (E / 'delivery' / name).read_bytes()
new = (C / 'candidate' / name).read_bytes()
old_pin, new_pin = (hashlib.sha256(raw).hexdigest() for raw in (old, new))
assert old_pin == 'dc5dd5104fd9bf2b9c8dbc255426da8f3a096f38810fb4a1b477541179e7c5bd'
assert new_pin == '05d8fdc0f431e134a83b2924e311872f5f7f1130c376d744d92d03bd9f72fe9b'
source_pin = hashlib.sha256((W / 'src/trader/store/repos/paper_risk.py').read_bytes()).hexdigest()
assert source_pin == '91b68cb3aad9fe0c32720aaccbdb942b5964d90584cba81cd4e292f92c57c1de'
result = json.loads((C / 'CONTROL_GAP_MYPY1_RESULT.json').read_text(encoding='utf-8'))
assert result['exit'] == 0 and result['identity_qualified']
assert result['after'][name] == new_pin
static = json.loads((C / 'CONTROL_GAP_STATIC1.json').read_text(encoding='utf-8'))
assert all(item['exit'] == 0 for item in static['commands'])
assert static['test_after'] == new_pin
target = C / 'delivery' / name
assert not target.exists()
target.parent.mkdir(parents=True, exist_ok=True)
target.write_bytes(new)
patch = ''.join(difflib.unified_diff(old.decode('utf-8').splitlines(keepends=True), new.decode('utf-8').splitlines(keepends=True), fromfile='a/' + name, tofile='b/' + name))
(C / 'TEST_CONTROL_DELTA.patch').write_text(patch, encoding='utf-8', newline='\n')
tree = ast.parse(new)
cases = 0
selectors = []
for node in tree.body:
    if isinstance(node, ast.FunctionDef) and node.name.startswith('test_'):
        selectors.append(name + '::' + node.name)
        count = 1
        for deco in node.decorator_list:
            if isinstance(deco, ast.Call) and isinstance(deco.func, ast.Attribute) and deco.func.attr == 'parametrize':
                assert isinstance(deco.args[1], (ast.List, ast.Tuple))
                count *= len(deco.args[1].elts)
        cases += count
manifest = {
    'owner': '/root/recovery_source', 'scope': 'TEST_ONLY final integrated review two exact hostile DATA predicate gaps; original pure V2 source unchanged',
    'test_path': name, 'old_test_sha256': old_pin, 'new_test_sha256': new_pin,
    'retained_source_sha256': source_pin, 'old_test_definitions_ast_exact': static['old_test_definitions_ast_exact'],
    'selectors': selectors, 'model_cases': cases, 'added_selectors': static['added_selectors'],
    'patch_sha256': hashlib.sha256((C / 'TEST_CONTROL_DELTA.patch').read_bytes()).hexdigest(),
    'static_receipt_sha256': hashlib.sha256((C / 'CONTROL_GAP_STATIC1.json').read_bytes()).hexdigest(),
    'mypy_receipt_sha256': hashlib.sha256((C / 'CONTROL_GAP_MYPY1_RESULT.json').read_bytes()).hexdigest(),
    'context_source': 'CONTROL_GAP_MYPY1_START.json: all2089 original current Root src/tests/scripts files pinned before overlay; snapshot immutable while checked',
    'runtime': 'UNRUN-PENDING-LINUX', 'physical_changes_by_agent': False, 'review': 'maintenance_recovery final disposition pending',
    'explicit_limit': 'UNKNOWN empty-effects QUERY DATA is intentionally inconsistent/unreachable under original E2 and projection checks. Direct private predicate tests do not issue original Verified index/Source/SQL completion. Pending-op substitution is likewise hostile private DATA; no new producer.',
}
(C / 'DELIVERY_MANIFEST.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')
ledger = {
    'prior_action_ledger_sha256': hashlib.sha256((E / 'ACTION_LEDGER.json').read_bytes()).hexdigest(),
    'actions': [
        {'step': 'read reviewer2 observations and Root exact TEST-only release', 'result': 'accepted direct DATA predicate isolation for upstream-unreachable UNKNOWN guard; retained original source91b'},
        {'step': 'freeze original testdc5 and append2 labelled controls with healthy counterfactuals', 'result': 'all20 old helper/test definitions AST unchanged; 12selectors/37MODELcases'},
        {'step': 'logical-path Ruff format/check', 'result': 'exit0 both; CONTROL_GAP_STATIC1 receipt'},
        {'step': 'Mypy isolated current Root source91b plus newtest05d8', 'result': 'exit0, identity-qualified exact2, all2089 context files pinned; no product imports or runtime'},
        {'step': 'freeze delivery and bounded test-only delta', 'result': 'source/Funding/donor primary files untouched; review disposition pending'},
    ],
    'new_preparation_or_check_failures': [], 'runtime': 'UNRUN-PENDING-LINUX', 'physical_changes_by_agent': False,
    'acceptance_debt': 'Original same-FULL V2 hooks/readers/cross-version uniqueness, genuine Writer/Lifetime/PROTECT controls, UNKNOWN reconciliation/S9 and phase gates remain OPEN.',
}
(C / 'ACTION_LEDGER.json').write_text(json.dumps(ledger, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'manifest_sha256': hashlib.sha256((C / 'DELIVERY_MANIFEST.json').read_bytes()).hexdigest(), 'patch_sha256': manifest['patch_sha256'], 'ledger_sha256': hashlib.sha256((C / 'ACTION_LEDGER.json').read_bytes()).hexdigest(), 'test': new_pin, 'model_cases': cases}))
