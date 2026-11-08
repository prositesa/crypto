import ast
import copy
import hashlib
import json
import subprocess
from pathlib import Path

W = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-paper-issuer')
Q = Path(__file__).parent
BASE = '34b179ab033a3c03034e22abc4eb323248decb77'
TEST = 'tests/unit/service/test_native_paper_initial_state.py'
def git(*args):
    return subprocess.check_output(['git', *args], cwd=W)
def sha(b):
    return hashlib.sha256(b).hexdigest()
def tree(b):
    return ast.parse(b.decode('utf-8'))
old = git('show', f'{BASE}:{TEST}')
new = (W / TEST).read_bytes()
(Q / 'BEFORE_SETUP2_OBSERVER_TEST.py').write_bytes(old)
(Q / 'SETUP2_OBSERVER_DELTA.patch').write_bytes(git('diff', BASE, '--', TEST))
before, after = tree(old), tree(new)
def named(t):
    return {n.name: n for n in t.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
bn, an = named(before), named(after)
added = sorted(set(an) - set(bn))
assert added == ['_stored_point_flags', 'observe_original_setup_failure'], added
unchanged = [n for n in bn if ast.dump(bn[n]) == ast.dump(an[n])]
changed = sorted(set(bn) - set(unchanged))
assert changed == ['actual_initial_case'], changed
class Unwrap(ast.NodeTransformer):
    count = 0
    def visit_With(self, node):
        self.generic_visit(node)
        kept = []
        for item in node.items:
            if isinstance(item.context_expr, ast.Call) and isinstance(item.context_expr.func, ast.Name) and item.context_expr.func.id == 'observe_original_setup_failure':
                assert not item.context_expr.args and not item.context_expr.keywords and item.optional_vars is None
                self.count += 1
            else:
                kept.append(item)
        node.items = kept
        return node if kept else node.body
inverse = Unwrap()
normalized = inverse.visit(copy.deepcopy(after))
normalized.body = [n for n in normalized.body if not isinstance(n, (ast.Import, ast.ImportFrom)) and not getattr(n, 'name', '') in added]
old_noimports = copy.deepcopy(before)
old_noimports.body = [n for n in old_noimports.body if not isinstance(n, (ast.Import, ast.ImportFrom))]
assert inverse.count == 1
assert ast.dump(normalized) == ast.dump(old_noimports), 'WHOLE module inverse mismatch'
all_tests = sorted(n for n in bn if n.startswith('test_'))
assert all(n in unchanged for n in all_tests)
for call in ast.walk(after):
    if isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute) and call.func.attr == 'parametrize':
        names = ast.literal_eval(call.args[0])
        if isinstance(names, str):
            names = [n.strip() for n in names.split(',')]
        assert 'request' not in names
product_changes = git('diff', '--name-only', BASE, '--', 'src').decode('utf-8').splitlines()
assert not product_changes, product_changes
fixture = 'tests/unit/service/test_native_paper_fresh_bootstrap.py'
assert (W / fixture).read_bytes() == git('show', f'{BASE}:{fixture}')
proposal = json.loads((Q / 'FAILED_SETUP2_DIAGNOSTIC_PROPOSAL_V2.json').read_text(encoding='utf-8'))
for spec in proposal['fixed_original_codes'].values():
    source = tree((W / spec['path']).read_bytes())
    parent = source
    if spec.get('class'):
        parent = next(n for n in source.body if isinstance(n, ast.ClassDef) and n.name == spec['class'])
    if spec['function'] == '_gate_original_history.reply':
        parent = next(n for n in source.body if isinstance(n, ast.FunctionDef) and n.name == '_gate_original_history')
        node = next(n for n in parent.body if isinstance(n, ast.FunctionDef) and n.name == 'reply')
    else:
        node = next(n for n in parent.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == spec['function'])
    assert sha(ast.dump(node).encode()) == spec['ast_sha256'], spec
point = next(n for n in tree((W/'src/trader/sys/service/paper_funding.py').read_bytes()).body if isinstance(n, ast.FunctionDef) and n.name == '_point')
guard = next(n for n in point.body if isinstance(n, ast.If) and isinstance(n.test, ast.BoolOp))
assert [v.lineno for v in guard.test.values] == list(range(218, 228))
targets = [
    TEST+'::test_actual_missing_actor_never_donates_reconciled_or_publishes_state',
    TEST+'::test_actual_local_state_tamper_refuses_before_full_and_original_continues[replacement]',
]
result = {
    'grade': 'SOURCE_PREPARATION_ONLY_NATIVE_UNRUN',
    'base': BASE,
    'claim': git('rev-parse', 'HEAD').decode().strip(),
    'test_sha256': sha(new),
    'patch_sha256': sha((Q/'SETUP2_OBSERVER_DELTA.patch').read_bytes()),
    'whole_module_AST_inverse': 'EXACT removing2newhelpers/imports + unwrappingONEwith around unchanged original start await',
    'old_named_nodes_exact': unchanged,
    'all_old_test_function_nodes_exact': all_tests,
    'changed_old_node': 'actual_initial_case only ONE diagnosticwith; all original calls/arguments unchanged',
    'product_changes': product_changes,
    'fresh_bootstrap_peer_schedule_budget_source': 'BYTE_EXACT34b',
    'fixed9_original_nodes_AST': proposal['fixed_original_codes'],
    'original_guard_clause_lines': list(range(218,228)),
    'selectors': targets,
    'reserved_parametrize_request': 'ABSENT',
    'static': {'ruff_check':'GREEN', 'ruff_format':'GREEN', 'mypy_strict1':'GREEN/taskMYPYPATH'},
    'preparation_failures': ['inline stdlib shell SyntaxError beforeexecution; fixedfile then invalidLOCAL_PY_UNWIND ValueError beforetarget; no product imports/native', 'initial newhelper lint complexity20/longline; explicit boundedobserver rationale+splitliteral, statics nowGREEN', 'Initial inverse recognized nestedwith only, ruff combined samewithitems; normalized ONLY added contextitem thenwhole inverse exact; no dependent readiness beforeproof'],
    'probe_proofs': {'LINE':'ffe78078670af641844fcced03d2222663dbf44f3a859f7ef264812ae652c5b1','traceback':'a289bb42d418b2c2b530c83a4334d35373710a1daec43b08f310f970292e43f4','local_frame':'bfcb381975f49c7d116e7c03e1acbf6d6dace2f998cf323a681922a4b2fdf646'},
    'limits': 'HOST3.14.6 stdlib metadata only; native3.14.8 actualguard events pending; diagnostics overhead not performance; missing/ambiguous/overflow UNKNOWN; originalerrorbare-raise, no product/guard/capture/schedule/deadline changes',
    'reused': 'actualFIRST1+remaining4PASS source bodies/inputs unchanged; DO NOT replay; total5distinct bounded, not wholeS9/phase',
}
out=Q/'SETUP2_OBSERVER_SOURCE_PROOF.json'
out.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'proof':str(out),'sha256':sha(out.read_bytes()),'test_sha256':sha(new),'old_named_exact_count':len(unchanged),'all_old_tests_count':len(all_tests),'whole_inverse':'EXACT','products':'EXACT'}))
