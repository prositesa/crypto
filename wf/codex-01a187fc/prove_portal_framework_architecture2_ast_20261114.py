from pathlib import Path
import ast
import hashlib
import importlib
import json
import sys

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p6-portal-http-runtime'
E = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-http-runtime-next-v1/framework-architecture2-repair-v1'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
preparation = json.loads((E / 'PREPARATION.json').read_text(encoding='utf-8'))
static = json.loads((E / 'static-002/RESULT.json').read_text(encoding='utf-8'))
assert all(row['exit'] == 0 for row in static['checks'].values())
assert {p: sha((W / p).read_bytes()) for p in static['sources']} == static['sources']
assert {p: sha((W / p).read_bytes()) for p in preparation['fixed_dependencies']} == preparation['fixed_dependencies']
sys.path.insert(0, str(W))
scanner = importlib.import_module('tests.architecture.rules.scope')
conftest = importlib.import_module('tests.conftest')
portal = importlib.import_module('tests.architecture.rules.scope_portal')
assert Path(scanner.__file__).resolve() == W / 'tests/architecture/rules/scope.py'
assert conftest.PROJECT_ROOT == W
assert sha(Path(scanner.__file__).read_bytes()) == '23119c6a25726528ecd37e6d07f1d96af8ad9008930910e5fbb1acd8392b8527'
source = (W / 'src/trader_dash/app.py').read_text(encoding='utf-8')
trip = ast.parse((W / 'tests/architecture/test_tripwires.py').read_text(encoding='utf-8'))
functions = {n.name: n for n in trip.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
names = ['_portal_core_function', '_assert_portal_app_import_context', '_assert_portal_app_unshadowed_imports', '_assert_portal_app_factory_context', '_assert_portal_app_network_context', '_assert_portal_app_grant_identity']
namespace = {'ast': ast, 'Grant': scanner.Grant, 'PORTAL_APP_GRANTS': portal.PORTAL_APP_GRANTS}
program = ast.Module(body=[functions[name] for name in names], type_ignores=[])
exec(compile(program, str(W / 'tests/architecture/test_tripwires.py'), 'exec'), namespace)
guard = namespace['_assert_portal_app_network_context']
guard(source)
guard(ast.unparse(ast.parse(source)))
findings = scanner.scan_scope_law(ast.parse(source), 'src/trader_dash/app.py')
assert len(findings) == 2
assert [(f.rule, f.detail) for f in findings] == [('SCOPE-NET', 'imports fastapi'), ('SCOPE-NET', 'imports starlette')]
assert [sum(row.matches(f) for f in findings) for row in portal.PORTAL_APP_GRANTS] == [1, 1]
assert scanner.apply_grants(findings, portal.PORTAL_APP_GRANTS) == []
wiring = [n for n in trip.body if isinstance(n, ast.AugAssign) and isinstance(n.target, ast.Name) and n.target.id == 'ALL_GRANTS' and isinstance(n.value, ast.Name) and n.value.id == 'PORTAL_APP_GRANTS']
assert len(wiring) == 1 and isinstance(wiring[0].op, ast.Add)
all_portal = portal.PORTAL_HTTP_GRANTS + portal.EARLY_PORTAL_GRANTS + portal.PORTAL_CORE_GRANTS + portal.PORTAL_APP_GRANTS
identity = namespace['_assert_portal_app_grant_identity']
identity(portal.PORTAL_APP_GRANTS, all_portal)
identity_cases = {
    'copied_rows': (tuple(scanner.Grant(x.path, x.rule, x.detail, x.document, x.reason) for x in portal.PORTAL_APP_GRANTS), all_portal),
    'duplicate_wiring': (portal.PORTAL_APP_GRANTS, all_portal + portal.PORTAL_APP_GRANTS[:1]),
    'missing_wiring': (portal.PORTAL_APP_GRANTS, tuple(x for x in all_portal if x is not portal.PORTAL_APP_GRANTS[0])),
}
for fault, (rows, grants) in identity_cases.items():
    try:
        identity(rows, grants)
    except AssertionError:
        pass
    else:
        raise AssertionError('Identity mutation survived: ' + fault)
context = functions['test_portal_app_framework_imports_cannot_admit_a_changed_context']
replacement_node = next(n for n in context.body if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name) and n.targets[0].id == 'replacements')
replacements = ast.literal_eval(replacement_node.value)
context_results = []
for fault, (before, after) in replacements.items():
    assert source.count(before) == 1, fault
    changed = source.replace(before, after, 1)
    raw = scanner.scan_scope_law(ast.parse(changed), 'src/trader_dash/app.py')
    assert len(raw) == 2 and scanner.apply_grants(raw, portal.PORTAL_APP_GRANTS) == [], fault
    try:
        guard(changed)
    except AssertionError:
        context_results.append({'fault': fault, 'raw_findings': 2, 'raw_import_grants_alone': 'would admit', 'context': 'REFUSED'})
    else:
        raise AssertionError('Context mutation survived: ' + fault)
unrelated = functions['test_portal_app_import_rows_do_not_grant_unrelated_capabilities']
addition_node = next(n for n in unrelated.body if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name) and n.targets[0].id == 'additions')
additions = ast.literal_eval(addition_node.value)
unrelated_results = []
for fault, (addition, expected_rule) in additions.items():
    raw = scanner.scan_scope_law(ast.parse(source + addition), 'src/trader_dash/app.py')
    remaining = scanner.apply_grants(raw, portal.PORTAL_APP_GRANTS)
    assert remaining and expected_rule in {f.rule for f in remaining}, fault
    unrelated_results.append({'fault': fault, 'remaining_rules': sorted({f.rule for f in remaining}), 'expected_rule': expected_rule, 'original_scanner_after_APP2': 'REFUSED'})
assert len(replacements) == 13 and len(additions) == 5
assert not any(name == 'trader' or name.startswith(('trader.', 'trader_')) for name in sys.modules)
assert {p: sha((W / p).read_bytes()) for p in static['sources']} == static['sources']
assert {p: sha((W / p).read_bytes()) for p in preparation['fixed_dependencies']} == preparation['fixed_dependencies']
record = {'status': 'PURE_AST_HELPER_AND_ORIGINAL_SCANNER_PROOF_ONLY_NOT_PYTEST_OR_LINUX_OR_NATIVE', 'sources': static['sources'], 'original_scanner': preparation['fixed_dependencies']['tests/architecture/rules/scope.py'], 'real_conftest_imported': True, 'product_modules_imported': False, 'test_module_imported': False, 'pytest_test_functions_invoked': False, 'healthy_original_and_ast_unparse_context': 'PASS', 'raw_app_findings': [{'rule': f.rule, 'detail': f.detail} for f in findings], 'raw_match_counts': [1, 1], 'exact_once_wiring_AST': True, 'identity_helper_data_mutants': list(identity_cases), 'identity_scope': 'Actual original table objects, helper Data controls and exact actual wiring AST; full ALL_GRANTS collection execution reserved for original architecture gate', 'context_mutants': context_results, 'unrelated_original_scanner_mutants': unrelated_results, 'source_and74dependencies_held': True, 'Linux_actual_original_scanner68f68_retained_not_replayed': True, 'runtime52': 'UNRUN', 'host': sys.platform}
target = E / 'PURE_AST_PROOF.json'
assert not target.exists()
target.write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8', newline='\n')
print(json.dumps({'pure_AST_proof_sha256': sha(target.read_bytes()), 'healthy': 'PASS', 'context_mutants': len(context_results), 'unrelated_scanner_mutants': len(unrelated_results), 'identity_mutants': len(identity_cases), 'pytest_or_native': False, 'product_modules_imported': False}, indent=2))
