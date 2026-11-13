"""Freeze only the released architecture2; prove original bytes/AST and actual AST controls."""
from pathlib import Path
from copy import deepcopy
import ast
import hashlib
import json

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p6-portal-core-ipc'
B = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1'
E = B / 'portal-runtime-next-v1/root-architecture-client-v1'
F = E / 'final-source-v1'
assert not F.exists()
sha = lambda raw: hashlib.sha256(raw).hexdigest()
claim = json.loads((E / 'claim-v1/CLAIM.json').read_bytes())
static_path = E / 'static-002/RESULT.json'
static = json.loads(static_path.read_bytes())
assert sha(static_path.read_bytes()) == 'c8f5885c58a8bf74e401670396e462dce92e14da9a176787d4637e964956f559'
assert static['source_held_during_checks'] and static['dependencies_before_after_exact']
assert all(row['exit'] == 0 for row in static['checks'].values())
control_path = E / 'ast-controls-001/RESULT.json'
control = json.loads(control_path.read_bytes())
assert sha(control_path.read_bytes()) == '76b766fd9181dd81ddefb6a903387d9d8ae7675d07ff4c5fb6d4745348c25a25'
assert control['exit'] == 0 and control['all_source_inputs_before_after_exact'] and control['inner_script_before_after_exact']
observed_path = E / 'ast-controls-001/OBSERVATIONS.json'
observed = json.loads(observed_path.read_bytes())
assert observed['failure'] is None and len(observed['observations']) == 17
assert all(row['actual_return'] == 'None' and 'exception' not in row for row in observed['observations'])
assert observed['finding_count'] == 2 and observed['grant_matches_per_row'] == [1, 1]
assert observed['grant_occurrences_in_ALL_GRANTS'] == [1, 1]
assert not observed['product_module_imported'] and not observed['pytest_session_or_product_runtime_invoked']
pins = static['dependency_pins'] | static['source_pins']
assert pins == observed['source_pins_before'] == observed['source_pins_after']
assert {name: sha((W / name).read_bytes()) for name in pins} == pins
F.mkdir()
proofs = {}
sources = {}
selectors = []
census = {}
for name in claim['paths']:
    raw = (W / name).read_bytes()
    old = (E / 'before-v1' / name).read_bytes()
    assert sha(old) == claim['before'][name]
    assert sha(raw) == static['source_pins'][name]
    before_ast = ast.parse(old.decode('utf-8'))
    after_ast = ast.parse(raw.decode('utf-8'))
    old_functions = {node.name: node for node in before_ast.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
    after_functions = {node.name: node for node in after_ast.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
    assert all(ast.dump(node) == ast.dump(after_functions[key]) for key, node in old_functions.items())
    new_names = sorted(set(after_functions) - set(old_functions))
    normal = deepcopy(after_ast)
    edits = json.loads((E / 'before-v1' / (Path(name).name + '.edits.json')).read_bytes())
    prefix = old
    for operation in edits['operations']:
        a, b = operation['before'].encode('utf-8'), operation['after'].encode('utf-8')
        assert prefix.count(a) == 1
        prefix = prefix.replace(a, b, 1)
    assert raw.startswith(prefix), name
    inverse = raw[:len(prefix)]
    for operation in reversed(edits['operations']):
        a, b = operation['before'].encode('utf-8'), operation['after'].encode('utf-8')
        assert inverse.count(b) == 1
        inverse = inverse.replace(b, a, 1)
    assert inverse == old
    if name.endswith('scope_portal.py'):
        assert not new_names
        additions = [node for node in normal.body if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.target.id == 'PORTAL_CORE_GRANTS']
        assert len(additions) == 1
        normal.body.remove(additions[0])
    else:
        normal.body = [node for node in normal.body if not (isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and node.name in new_names)]
        additions = [node for node in normal.body if isinstance(node, ast.AugAssign) and isinstance(node.target, ast.Name) and node.target.id == 'ALL_GRANTS' and isinstance(node.value, ast.Name) and node.value.id == 'PORTAL_CORE_GRANTS']
        assert len(additions) == 1
        normal.body.remove(additions[0])
        imports = [node for node in normal.body if isinstance(node, ast.ImportFrom) and node.module == 'tests.architecture.rules.scope_portal']
        assert len(imports) == 1
        assert sum(alias.name == 'PORTAL_CORE_GRANTS' and alias.asname is None for alias in imports[0].names) == 1
        imports[0].names = [alias for alias in imports[0].names if alias.name != 'PORTAL_CORE_GRANTS']
        for key in new_names:
            node = after_functions[key]
            if not key.startswith('test_'):
                continue
            assert isinstance(node, ast.FunctionDef)
            count = 1
            for decorator in node.decorator_list:
                assert isinstance(decorator, ast.Call) and isinstance(decorator.func, ast.Attribute) and decorator.func.attr == 'parametrize'
                args = ast.literal_eval(decorator.args[0])
                assert 'request' not in (args.split(',') if isinstance(args, str) else args)
                count *= len(ast.literal_eval(decorator.args[1]))
            selectors.append(name + '::' + key)
            census[key] = count
    assert ast.dump(normal) == ast.dump(before_ast), name
    target = F / 'SOURCE' / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(raw)
    inverse_target = F / 'INVERSE' / name
    inverse_target.parent.mkdir(parents=True, exist_ok=True)
    inverse_target.write_bytes(inverse)
    sources[name] = {'before_sha256': sha(old), 'sha256': sha(raw), 'bytes': len(raw)}
    proofs[name] = {'whole_byte_inverse_exact': inverse == old, 'whole_module_AST_inverse_exact': ast.dump(normal) == ast.dump(before_ast),
                    'all_old_top_level_definitions_AST_exact': len(old_functions), 'new_definitions': new_names,
                    'original_raw_prefix_with_only_claimed_import_and_wiring_additions_exact': raw.startswith(prefix),
                    'appended_bytes': len(raw) - len(prefix)}
assert len(selectors) == 2 and sum(census.values()) == 17
assert {name: sha((W / name).read_bytes()) for name in pins} == pins
raw_scan = {'source': 'src/trader_dash/core.py', 'source_sha256': pins['src/trader_dash/core.py'],
            'findings': observed['findings'], 'finding_count': observed['finding_count'],
            'grant_matches_per_row': observed['grant_matches_per_row'],
            'grant_occurrences_in_ALL_GRANTS': observed['grant_occurrences_in_ALL_GRANTS'],
            'original_scanner_sha256': pins['tests/architecture/rules/scope.py'],
            'observations_sha256': sha(observed_path.read_bytes()), 'scope': 'ACTUAL_PURE_AST_ONLY_NO_RUNTIME_ACCEPTANCE'}
(F / 'CURRENT_RAW_SCAN.json').write_text(json.dumps(raw_scan, indent=2) + '\n', encoding='utf-8')
proof = {'claim_sha256': sha((E / 'claim-v1/CLAIM.json').read_bytes()), 'claimed_commit': '323fb51810d9975d307c29212ac8a5dfd620654d',
         'effective_answers_qualification': claim['effective_answers_qualification'], 'sources': sources, 'inverse_proofs': proofs,
         'all_source_pins_before_after_held': pins, 'static_sha256': sha(static_path.read_bytes()),
         'actual_pure_AST_controls_result_sha256': sha(control_path.read_bytes()), 'actual_observations_sha256': sha(observed_path.read_bytes()),
         'actual_observations': observed['observations'], 'new_test_literal_census': census,
         'unchanged': ['Original scanner and restricted grant rules', 'HTTP7 and Pair4 tables and helpers', 'Every original function/test/class AST and raw prefix', 'client ccc57', 'Root factory and author3 source', 'Role/UID/ABI/wire/authority/limit definitions'],
         'rule_for_parent': 'An exact network import grant also needs finite owning source/role/endpoint/native-peer/frame/EOF/cleanup AST controls. Mutate the same source and invoke the original guard, including mutations the original import finding alone would hide; whole-file hashes and copied scanner results are not context controls.',
         'scope': 'SOURCE2_STATIC_AND_ACTUAL_PURE_AST_CONTROLS_ONLY_NOT_PYTEST_RUNTIME_NATIVE_DEFAULT_OR_PHASE_ACCEPTANCE'}
(F / 'PROOF.json').write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8')
(F / 'SELECTORS.json').write_text(json.dumps(selectors, indent=2) + '\n', encoding='utf-8')
checkpoint = {'status': 'FROZEN_HOLD_FOR_PARENT_GIT_AND_INDEPENDENT_INTEGRATED_SOURCE_REVIEW', 'sources': sources,
              'proof_sha256': sha((F / 'PROOF.json').read_bytes()), 'selectors_sha256': sha((F / 'SELECTORS.json').read_bytes()),
              'current_raw_scan_sha256': sha((F / 'CURRENT_RAW_SCAN.json').read_bytes()),
              'static_result_sha256': sha(static_path.read_bytes()), 'AST_controls_result_sha256': sha(control_path.read_bytes()),
              'literal_test_functions': len(selectors), 'literal_cases': sum(census.values()),
              'pytest_or_product_runtime_run': False, 'scope': proof['scope']}
(F / 'CHECKPOINT.json').write_text(json.dumps(checkpoint, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'checkpoint_sha256': sha((F / 'CHECKPOINT.json').read_bytes()), 'sources': sources, 'proof_sha256': checkpoint['proof_sha256'], 'selectors_sha256': checkpoint['selectors_sha256'], 'cases': sum(census.values()), 'old_defs_AST_exact': {name: row['all_old_top_level_definitions_AST_exact'] for name, row in proofs.items()}}))
