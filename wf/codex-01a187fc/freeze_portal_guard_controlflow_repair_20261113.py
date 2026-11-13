"""Exact one-file review delta, old-context custody, static and actual pure-AST evidence."""
from pathlib import Path
from copy import deepcopy
import ast
import difflib
import hashlib
import json

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p6-portal-core-ipc'
B = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1'
E = B / 'portal-runtime-next-v1/root-architecture-client-v1/review-repair-v1'
F = E / 'final-source-v1'
NAME = 'tests/architecture/test_tripwires.py'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
assert not F.exists()
claimpath = E.parent / 'review-repair-claim-v1/CLAIM.json'
claim = json.loads(claimpath.read_bytes())
before = (E / 'BEFORE.py').read_bytes()
after = (W / NAME).read_bytes()
assert sha(before) == claim['before_sha256'] == 'dc96343157020b39f718a3d6b816e600d292c9fe6035875fcd166a14049d6519'
staticpath = E / 'static-002/RESULT.json'
assert sha(staticpath.read_bytes()) == 'b081b3fc1b2264f4e244cd0c242f13fd94917679a8cc39e10d43f57e14e86d7e'
static = json.loads(staticpath.read_bytes())
assert set(static['source_pins']) == {NAME} and static['source_pins'][NAME] == sha(after)
assert all(row['exit'] == 0 for row in static['checks'].values())
assert static['source_held_during_checks'] and static['dependencies_before_after_exact']
controlpath = E / 'ast-controls-001/RESULT.json'
assert sha(controlpath.read_bytes()) == 'bf9bfd53d057683142c71c410f81cdbed53734e016067407ea8821a5cbd9d34e'
control = json.loads(controlpath.read_bytes())
assert control['exit'] == 0 and control['all_source_inputs_before_after_exact'] and control['inner_script_before_after_exact']
observationspath = E / 'ast-controls-001/OBSERVATIONS.json'
observations = json.loads(observationspath.read_bytes())
assert observations['failure'] is None and len(observations['observations']) == 20
assert all(row['actual_return'] == 'None' and 'exception' not in row for row in observations['observations'])
assert observations['finding_count'] == 2 and observations['grant_matches_per_row'] == [1, 1]
assert observations['grant_occurrences_in_ALL_GRANTS'] == [1, 1]
pins = static['dependency_pins'] | static['source_pins']
assert pins == observations['source_pins_before'] == observations['source_pins_after']
assert {name: sha((W / name).read_bytes()) for name in pins} == pins
assert pins['tests/architecture/rules/scope_portal.py'] == '4e0993d8303b3f524c46930985c9decf64d2fa16f568cfab3de65f123efe72db'
assert pins['src/trader_dash/core.py'] == 'ccc57bab969b22af7726f2b7bc728e9f4e1ed018cb3d78d61047601756ede0ec'
old_ast, new_ast = ast.parse(before.decode('utf-8')), ast.parse(after.decode('utf-8'))
defs = lambda tree: {node.name: node for node in tree.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
old_defs, new_defs = defs(old_ast), defs(new_ast)
changed = {name for name, node in old_defs.items() if ast.dump(node) != ast.dump(new_defs[name])}
expected_changed = {'_assert_portal_core_roles', '_assert_portal_core_cleanup', '_assert_portal_core_network_context', 'test_portal_core_import_grant_cannot_admit_a_changed_native_context'}
assert changed == expected_changed
new_names = set(new_defs) - set(old_defs)
assert new_names == {'_portal_core_single_local_binding', '_assert_portal_core_frame_provenance'}
normal = deepcopy(new_ast)
normal.body = [old_defs[node.name] if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and node.name in changed else node
               for node in normal.body if not (isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and node.name in new_names)]
assert ast.dump(normal) == ast.dump(old_ast)
legacy_raw = (E.parent / 'before-v1' / NAME).read_bytes()
assert sha(legacy_raw) == '7c71eac054ef565cd41cb6a1b931a1aafe9f0aafb9c005d15ee52f2ff19de61a'
legacy_defs = defs(ast.parse(legacy_raw.decode('utf-8')))
assert len(legacy_defs) == 129
assert all(ast.dump(node) == ast.dump(new_defs[name]) for name, node in legacy_defs.items())
first = min(node.lineno for name, node in old_defs.items() if name.startswith(('_portal_core_', '_assert_portal_core_')))
old_lines, new_lines = before.splitlines(keepends=True), after.splitlines(keepends=True)
assert b''.join(old_lines[:first - 1]) == b''.join(new_lines[:first - 1])
test_name = 'test_portal_core_import_grant_cannot_admit_a_changed_native_context'
old_test, new_test = old_defs[test_name], deepcopy(new_defs[test_name])
assert isinstance(old_test, ast.FunctionDef) and isinstance(new_test, ast.FunctionDef)
old_decorator, new_decorator = old_test.decorator_list[0], new_test.decorator_list[0]
assert isinstance(old_decorator, ast.Call) and isinstance(new_decorator, ast.Call)
old_values, new_values = old_decorator.args[1], new_decorator.args[1]
assert isinstance(old_values, ast.List) and isinstance(new_values, ast.List)
old_faults, faults = ast.literal_eval(old_values), ast.literal_eval(new_values)
new_faults = ['condition_neutralized', 'frame_replaced', 'cleanup_unawaited']
assert len(old_faults) == 16 and faults == old_faults + new_faults
new_values.elts = new_values.elts[:len(old_faults)]
dicts = [node.value for node in new_test.body if isinstance(node, ast.Assign) and any(isinstance(target, ast.Name) and target.id == 'replacements' for target in node.targets)]
assert len(dicts) == 1 and isinstance(dicts[0], ast.Dict)
mapping = dicts[0]
retained = [(key, value) for key, value in zip(mapping.keys, mapping.values, strict=True) if not (isinstance(key, ast.Constant) and key.value in new_faults)]
mapping.keys = [key for key, _ in retained]
mapping.values = [value for _, value in retained]
assert ast.dump(new_test) == ast.dump(old_test)
for node in ast.walk(new_ast):
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == 'parametrize' and node.args:
        if isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
            assert 'request' not in {name.strip() for name in node.args[0].value.split(',')}
inverse_lines = list(new_lines)
delta = []
opcodes = difflib.SequenceMatcher(None, old_lines, new_lines, autojunk=False).get_opcodes()
for tag, a, b, c, d in opcodes:
    if tag == 'equal':
        continue
    delta.append({'operation': tag, 'before_lines': [a + 1, b], 'after_lines': [c + 1, d],
                  'before_text': b''.join(old_lines[a:b]).decode('utf-8'), 'after_text': b''.join(new_lines[c:d]).decode('utf-8')})
for tag, a, b, c, d in reversed(opcodes):
    if tag != 'equal':
        assert inverse_lines[c:d] == new_lines[c:d]
        inverse_lines[c:d] = old_lines[a:b]
inverse = b''.join(inverse_lines)
assert inverse == before
F.mkdir()
sourcepath = F / 'SOURCE' / NAME
sourcepath.parent.mkdir(parents=True)
sourcepath.write_bytes(after)
(F / 'INVERSE.py').write_bytes(inverse)
(F / 'BYTE_DELTA.json').write_text(json.dumps(delta, indent=2) + '\n', encoding='utf-8')
selectors = [NAME + '::test_portal_core_network_grants_are_exact_live_and_context_bounded', NAME + '::' + test_name]
(F / 'SELECTORS.json').write_text(json.dumps(selectors, indent=2) + '\n', encoding='utf-8')
proof = {'claim_commit': '151f96099db569992c3495a399f178cbc5dbf8d7', 'claim_sha256': sha(claimpath.read_bytes()),
         'finding_sha256': claim['source_finding'], 'before_checkpoint_sha256': 'c7b94b2455bfc1eda44836a12529b66a4f614b0d28b6867e09381287cf8733aa',
         'source': {NAME: {'before_sha256': sha(before), 'sha256': sha(after)}},
         'changed_existing_new_portal_definitions': sorted(changed), 'added_new_guard_definitions': sorted(new_names),
         'whole_module_AST_inverse_exact': ast.dump(normal) == ast.dump(old_ast), 'whole_byte_inverse_exact': inverse == before,
         'byte_delta_sha256': sha((F / 'BYTE_DELTA.json').read_bytes()),
         'original129_definition_AST_and_raw_prefix_exact': len(legacy_defs),
         'all_prior16_mutant_payloads_and_control_AST_exact_after_removing_only_new3': ast.dump(new_test) == ast.dump(old_test),
         'old_faults': old_faults, 'new_faults': new_faults, 'literal_test_functions': 2, 'literal_cases': 20,
         'reserved_request_absent': True, 'source_pins_before_after_held': pins,
         'static1_sha256': sha(staticpath.read_bytes()), 'actual_pure_AST_controls_sha256': sha(controlpath.read_bytes()),
         'actual_observations_sha256': sha(observationspath.read_bytes()), 'actual_observations': observations['observations'],
         'actual_raw_findings': observations['findings'], 'actual_grant_matches': observations['grant_matches_per_row'],
         'actual_grant_identity_occurrences': observations['grant_occurrences_in_ALL_GRANTS'],
         'repair': ['Complete actual fail-closed _require definition, signature and body',
                    'Exact consumed native_query/message/frame assignments with a single actual Store and no Store/Del/arg/global/nonlocal rebinding',
                    'Exact awaited cleanup and original primary/secondary handling in the actual failure handler'],
         'unchanged': ['ScopePortal4e099 core2 table and ALL_GRANTS wiring', 'All old129 definitions/HTTP7/Pair4', 'Original scanner/imports/conftest', 'Actual clientccc57 and product code/roles/wire/limits'],
         'preserved_refusals': ['checks-preparation-v1/REFUSAL.json: ambiguous workflow name anchor; no static launched, exact partial resume', 'static-001/RESULT.json: Ruff one new literal grouping failure, Mypy+format PASS; AST-exact grouping correction'],
         'rule_for_parent': 'A security statement still being present is not proof it controls execution. Bind a fail-closed predicate body, the actual consumed message/frame stores, and awaited cleanup in its real failure handler; qualify changed-AST counterexamples with the same original guard and scanner.',
         'scope': 'CANDIDATE_SOURCE_REPAIR_STATIC_AND_PURE_AST_ONLY_INDEPENDENT_SOURCE_REVIEW_PENDING_NO_PYTEST_RUNTIME_GATE_OR_PHASE_ACCEPTANCE'}
(F / 'PROOF.json').write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8')
checkpoint = {'status': 'FROZEN_HOLD_FOR_PARENT_PRESERVATION_AND_NONAUTHOR_REVIEW', 'sources': proof['source'],
              'unchanged_scope_portal_sha256': pins['tests/architecture/rules/scope_portal.py'],
              'unchanged_client_sha256': pins['src/trader_dash/core.py'], 'proof_sha256': sha((F / 'PROOF.json').read_bytes()),
              'selectors_sha256': sha((F / 'SELECTORS.json').read_bytes()), 'static1_sha256': sha(staticpath.read_bytes()),
              'actual_pure_AST_controls_sha256': sha(controlpath.read_bytes()), 'literal_test_functions': 2, 'literal_cases': 20,
              'pytest_or_product_runtime_executed': False, 'scope': proof['scope']}
(F / 'CHECKPOINT.json').write_text(json.dumps(checkpoint, indent=2) + '\n', encoding='utf-8')
assert {name: sha((W / name).read_bytes()) for name in pins} == pins
print(json.dumps({'checkpoint_sha256': sha((F / 'CHECKPOINT.json').read_bytes()), 'source_sha256': sha(after), 'proof_sha256': checkpoint['proof_sha256'], 'selectors_sha256': checkpoint['selectors_sha256'], 'old129_exact': len(legacy_defs), 'prior16_held': ast.dump(new_test) == ast.dump(old_test), 'literal_cases': 20}))
