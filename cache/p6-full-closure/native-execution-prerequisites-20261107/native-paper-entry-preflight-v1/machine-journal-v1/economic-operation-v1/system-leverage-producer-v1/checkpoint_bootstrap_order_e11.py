from pathlib import Path
import ast
import copy
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-native-paper-system-settings'
Q = Path(__file__).parent / 'bootstrap-order-v1'
Q.mkdir(exist_ok=True)
BASE = '8b37924ea4c41034719f280aa8c8836af85662c9'
PRODUCT = 'src/trader/sys/service/paper_runtime.py'
TEST = 'tests/unit/service/test_native_paper_system_settings.py'


def run(*args):
    return subprocess.run(args, cwd=W, check=True, capture_output=True).stdout


def original(rel):
    return run('git', 'show', f'{BASE}:{rel}')


def digest(data):
    return hashlib.sha256(data).hexdigest()


def dump(tree):
    return ast.dump(tree, include_attributes=False)


assert run('git', 'rev-parse', 'HEAD').decode().strip() == BASE
changed = run('git', 'diff', '--name-only').decode().splitlines()
assert set(changed) == {PRODUCT, TEST}, changed
before_product = ast.parse(original(PRODUCT).decode('utf-8'))
after_product = ast.parse((W / PRODUCT).read_text(encoding='utf-8'))


class UndoOrdering(ast.NodeTransformer):
    def visit_AnnAssign(self, node):
        if isinstance(node.target, ast.Name) and node.target.id == 'bootstrap_backend':
            return None
        return self.generic_visit(node)

    def visit_Assign(self, node):
        if any(isinstance(x, ast.Name) and x.id == 'bootstrap_backend' for x in node.targets):
            return None
        return self.generic_visit(node)

    def visit_Expr(self, node):
        if ast.unparse(node) == 'bootstrap_backend.check_metadata()':
            return None
        return self.generic_visit(node)

    def visit_If(self, node):
        if ast.unparse(node.test) == 'bootstrap_backend is not None and backend is not bootstrap_backend':
            assert len(node.body) == 1 and isinstance(node.body[0], ast.Raise)
            return None
        return self.generic_visit(node)


assert dump(UndoOrdering().visit(copy.deepcopy(after_product))) == dump(before_product)
before_test = ast.parse(original(TEST).decode('utf-8'))
after_test = ast.parse((W / TEST).read_text(encoding='utf-8'))
new_helpers = {'_assert_unstarted_backend', '_observe_bootstrap_binding', '_actual_bootstrap_backend_order'}


class UndoTestObserver(ast.NodeTransformer):
    def visit_FunctionDef(self, node):
        return None if node.name in new_helpers else self.generic_visit(node)

    def visit_With(self, node):
        if len(node.items) == 1 and ast.unparse(node.items[0].context_expr) == '_actual_bootstrap_backend_order()':
            assert len(node.body) == 2
            assert isinstance(node.body[0], ast.AsyncWith)
            assert ast.unparse(node.body[1]) == 'assert all(bootstrap_seen.values()), bootstrap_seen'
            return node.body[:1]
        return self.generic_visit(node)


assert dump(UndoTestObserver().visit(copy.deepcopy(after_test))) == dump(before_test)
# All UID Store/ledger/retained-GENESIS inputs remain the reviewed supplier.
uid = 'ed4df34b8764ade20ef4b11da8052d7e1e89e5a5'
uid_files = [
    'src/trader/store/repos/paper.py', 'src/trader/store/repos/paper_risk.py',
    'tests/unit/service/test_native_paper_system_journal.py',
    'tests/unit/service/test_native_paper_initial_state.py',
]
for rel in uid_files:
    assert (W / rel).read_bytes() == run('git', 'show', f'{uid}:{rel}')

scope = []
for rel in (TEST, uid_files[2]):
    tree = ast.parse((W / rel).read_text(encoding='utf-8'))
    count = 0
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith('test_'):
            cases = 1
            for decorator in node.decorator_list:
                if isinstance(decorator, ast.Call) and isinstance(decorator.func, ast.Attribute) and decorator.func.attr == 'parametrize':
                    assert 'request' not in ast.literal_eval(decorator.args[0]).replace(' ', '').split(',')
                    assert isinstance(decorator.args[1], (ast.List, ast.Tuple))
                    cases *= len(decorator.args[1].elts)
            count += cases
    scope.append({'path': rel, 'literal_cases': count, 'sha256': digest((W / rel).read_bytes())})
assert [x['literal_cases'] for x in scope] == [48, 21], scope
raw_path = W / '.cache/linux-gate/ROOT-SYSTEM-FIRST-8B-X86-A/run-0001/pytest-A.log'
raw = raw_path.read_bytes()
assert b'native PAPER economic actual backend required' in raw
(Q / 'ORIGINAL_8B_NATIVE_RED.log').write_bytes(raw)
proof = {
    'grade': 'SOURCE_ONLY_BOOTSTRAP_ORDER_REMEDY_NO_NATIVE_ACCEPTANCE',
    'base': BASE,
    'actual_before': {'label': 'ROOT-SYSTEM-FIRST-8B-X86-A', 'result': 'RED1_CLEAN_14.66_SECONDS',
                     'frontier': 'fresh G1 actual GENESIS FULL/install before P4 or SYSTEM; actual backend not yet issued',
                     'raw_path': str(raw_path), 'raw_sha256': digest(raw)},
    'lease': 'Root released Runtime.start nested restore native-flat-only actual binding before bootstrap, no early Runtime exposure; exact same backend after bootstrap',
    'source': [{'path': rel, 'before_sha256': digest(original(rel)), 'after_sha256': digest((W / rel).read_bytes())} for rel in (PRODUCT, TEST)],
    'inverse': {'runtime': 'WHOLE_MODULE_AST_EXACT after removing ONLY local bootstrap_backend annotation/assignment/original metadata check/same-identity refusal',
                'test': 'WHOLE_MODULE_AST_EXACT after removing ONLY 3 new monitoring helpers and one outer With+completion assertion; original genuine subject/oracles exact',
                'all_other_tracked_source_tests': 'BYTE_EXACT_8B', 'uid_four_files': 'BYTE_EXACT_ED4'},
    'monitor': {'fixed_codeobjects': ['actual completed issuer.wrapped_binding PY_RETURN', 'original NativePaperFinancialSource.bootstrap PY_START/PY_RETURN', 'original NativePaperRiskRepository.__init__ PY_START'],
                'native_unrun': True, 'no_product_replacement': True, 'no_frames_locals': True,
                'checks': ['same genuine backend metadata current before GENESIS', 'Runtime backend/repository/startup result and Paper native owner remain absent', 'actual Source has no economic actor or admission', 'original require_started_repository refuses', 'bootstrap completes before same original cached binding and Risk constructor', 'unconditional local monitoring retirement'],
                'boundary': 'Instrumented functional ordering, not default performance acceptance'},
    'scope': scope,
    'focused_checks': [
        {'argv': ['ruff', 'check', PRODUCT, TEST], 'exit': 0, 'stdout': 'All checks passed!\n'},
        {'argv': ['ruff', 'format', PRODUCT, TEST], 'exit': 0, 'stdout': '2 files left unchanged\n'},
        {'argv': ['mypy', PRODUCT, TEST, '--follow-imports=silent'], 'MYPYPATH': str(W / 'src'), 'exit': 0, 'stdout': 'Success: no issues found in 2 source files\n'},
    ],
    'historical_prep': 'new observer C901 66 then54; pre-extraction mypy optional financial.source error retained tool output, corrected with finite helper split/actual financial non-None assertion; no native or product guard waiver',
    'open': ['samebatch successor source review', 'fresh current default pregate', 'actual unchanged first genuine setting native positive', 'remaining genuinely affected/uncollected controls', 'postLEVERAGE reopen/default/final 5/6 train'],
}
(Q / 'PRE_COMMIT_SOURCE_PROOF.json').write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8')

# Update this task's existing current summary/Now/row, preserving all other owners.
p = W / 'docs/HANDOFF.md'
t = p.read_text(encoding='utf-8')
old = next(x for x in t.splitlines() if x.startswith('E11 NATIVE PAPER SYSTEM SOURCE WIP:'))
new = 'E11 NATIVE PAPER SYSTEM SOURCE WIP: /root/e11_takeover / Root01a187fc / win-naji. Original8b wholefixedreview CLOSED0_SOURCE RECON_FIXED36ad preserved; actualROOT-SYSTEM-FIRST-8B-X86-A RED1/CLEAN14.66s collectionpassed but genuineGENESIS install requires actualBackend beforeRuntime oldbindingpoint; P4/SYSTEM subject NOT reached. Root-released exactRuntime.start nativeflat ordering remedy authored: SAME real native_binding/check_metadata local afterprepare_runtime andbeforebootstrap; initializeNativeRisk/Runtime backend+repository/publisher/started remainoriginal laterpoint; sameBackend identity required afteractualbootstrap. No missingBackendfallback/newgrant/SQL/math/Clock/age change. FocusedRuntime+test Ruff/format/mypy2GREEN. WholeRuntime AST inverse exceptonly localbinding/order/check; wholeoldtestAST exact afterremoving3fixedCode monitorhelpers+outerwith; genuine48+UID21 oracles held andincomingUID4 byteexacted4. Monitor observes noRuntime/Risk/economic exposure beforeG1 andoriginalsamebinding/Riskctor afterG1, nativeUNRUN. NEXT freshcurrentPG/samebatch successordelta review thenRoot originalfirstgenuineONLY; remaining68/uncollected/postLEVERAGE/default/final5/6 remainOPEN. Q system-leverage-producer-v1/bootstrap-order-v1/PRE_COMMIT_SOURCE_PROOF.json; NO READY FOR FINAL TRAIN.'
t = t.replace(old, new, 1)
old = next(x for x in t.splitlines() if x.startswith('| P5 native PAPER SYSTEM setting producer |'))
t = t.replace(old, '| P5 native PAPER SYSTEM setting producer | E11 Runtime/Source/coordinator/worker; UID Store2+21controls; Rootreview/native | Actual8b firstRED1/CLEAN pretarget backendorder; exactrealbinding-before-G1 remedy static2GREEN/wholeinverse. Old48+21oracles held; currentPG/samebatch review/originalfirstpositive/remainingnative/default/finaltrain OPEN, notREADY. |', 1)
old = next(x for x in t.splitlines() if x.startswith('- E11:'))
t = t.replace(old, '- E11: اجتاز المسار التحميل ووصل إلى حفظ GENESIS، ثم كشف ترتيب ربط التخزين قبل بدء Risk. أُصلح الترتيب مع بقاء الحفظ والحسابات والمهل كما هي؛ فحوص المصدر ناجحة، والتشغيل الحقيقي التالي والمراجعة والقبول النهائي باقية.', 1)
p.write_text(t, encoding='utf-8', newline='\n')
p = W / 'AGENTS.md'
t = p.read_text(encoding='utf-8')
t += '\nA genuine constructor binding can supply physical-owner metadata before a dependent\nGENESIS without publishing Runtime/Risk started state. Preserve the original later\nRisk initialization and publisher point, recheck the SAME original binding after\nbootstrap, and observe the real constructor/return ordering in the functional case.\nNever replace a required backend with a missing-owner fallback.\n'
p.write_text(t, encoding='utf-8', newline='\n')
run('git', 'add', PRODUCT, TEST, 'docs/HANDOFF.md', 'AGENTS.md')
run('git', 'diff', '--cached', '--check')
run('git', 'commit', '-m', 'Bind original native PAPER metadata before GENESIS bootstrap')
run('git', 'push', 'origin', 'codex/p5-native-paper-system-settings')
proof['head'] = run('git', 'rev-parse', 'HEAD').decode().strip()
proof['tree'] = run('git', 'rev-parse', 'HEAD^{tree}').decode().strip()
assert not run('git', 'status', '--porcelain')
body = (json.dumps(proof, indent=2) + '\n').encode('utf-8')
(Q / 'SOURCE_PROOF.json').write_bytes(body)
print(json.dumps({'head': proof['head'], 'proof': str(Q / 'SOURCE_PROOF.json'), 'sha256': digest(body)}))
