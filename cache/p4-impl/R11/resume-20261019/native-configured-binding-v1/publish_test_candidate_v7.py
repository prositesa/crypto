from pathlib import Path
import ast
import copy
import hashlib
import json

HERE = Path(__file__).resolve().parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
dump = lambda n: ast.dump(n, include_attributes=False)
name = 'tests/unit/ctl/test_native_risk_policy_binding.py'
old, new = [ast.parse(p.read_bytes()) for p in (HERE / 'test-candidates-v6' / name, HERE / 'test-candidates-v7' / name)]
normalized = copy.deepcopy(new)
normalized.body = [n for n in normalized.body if not (isinstance(n, ast.ImportFrom) and n.module == 'trader.risk' and any(a.name == 'paper_config' and a.asname == 'configured_source' for a in n.names))]
target_name = 'test_original_held_risk_operations_refuse_substitution_without_calling_it'
function = next(n for n in normalized.body if isinstance(n, ast.FunctionDef) and n.name == target_name)
class Normalize(ast.NodeTransformer):
    def visit_List(self, node):
        node.elts = [n for n in node.elts if not isinstance(n, ast.Constant) or n.value != '_same_context_risk_value']
        return self.generic_visit(node)
    def visit_If(self, node):
        if isinstance(node.test, ast.Compare) and any(isinstance(n, ast.Constant) and n.value == '_same_context_risk_value' for n in ast.walk(node.test)):
            assert len(node.orelse) == 1
            return node.orelse
        return self.generic_visit(node)
Normalize().visit(function)
assert dump(normalized) == dump(old)
cases = {}
for f in new.body:
    if not isinstance(f, ast.FunctionDef) or not f.name.startswith('test_'):
        continue
    count = 1
    for dec in f.decorator_list:
        if isinstance(dec, ast.Call) and isinstance(dec.func, ast.Attribute) and dec.func.attr == 'parametrize':
            assert isinstance(dec.args[1], (ast.List, ast.Tuple))
            count *= len(dec.args[1].elts)
    cases[f.name] = count
assert sum(cases.values()) == 38
assert cases[target_name] == 6
proof = {'schema': 'configured-native-binding-cache-v7-two-additional-held-helper-controls-only', 'prior_v6_test_sha256': sha(HERE / 'test-candidates-v6' / name), 'new_v7_test_sha256': sha(HERE / 'test-candidates-v7' / name), 'all_prior_module_AST_exact_after_removing_two_new_parameter_cases_import_and_its_module_target_branch': True, 'all_original_economic_and_rejection_assertions_AST_exact': True, 'only_added_cases': ['early module helper substitution: financial approval+verifier BEFORE mutation, InvalidCommit and never called', 'late module helper substitution after actual original fee check returns: same precondition, Stale and never called'], 'source_three_and_fee_bytes_unchanged': True, 'case_counts': cases, 'new_test_total_cases': 38, 'full_four_modules_total_cases': 148, 'test_statics_sha256': sha(HERE / 'test-statics-v7/receipt.json'), 'runtime_status': 'v6 full146 running; v7 added2 unexecuted; no full148 claim'}
proof_path = HERE / 'test-v7-two-helper-controls-ast-proof.json'
assert not proof_path.exists()
proof_path.write_text(json.dumps(proof, indent=2) + '\n')
bundle = json.loads((HERE / 'candidate-bundle-sourcev3-testv6.json').read_text())
for path, row in bundle['paths'].items():
    if path.startswith('tests/'):
        row['candidate'] = str(HERE / 'test-candidates-v7' / path)
        row['candidate_sha256'] = sha(HERE / 'test-candidates-v7' / path)
bundle['schema'] = 'native-configured-binding-minimal-five-path-cache-candidate-sourcev3-testv7'
bundle['status'] = 'STATICS_PASS_V6_FULL146_AND_V7_ADDED2_AND_PEER_PENDING'
bundle['new_test_cases'] = cases
bundle['new_test_total_cases'] = 38
bundle['prototype_runtime_expected_cases'] = 148
bundle['test_static_sha256'] = sha(HERE / 'test-statics-v7/receipt.json')
bundle['test_v7_delta_ast_proof_sha256'] = sha(proof_path)
bundle['no_product_imports_or_tests'] = 'Current sourcev3/testv6 firstcasePASS1; full146 running. v7 additional helper early/late controls unexecuted.'
out = HERE / 'candidate-bundle-sourcev3-testv7.json'
assert not out.exists()
out.write_text(json.dumps(bundle, indent=2) + '\n')
print(json.dumps({'bundle_sha256': sha(out), 'test_v7_sha256': proof['new_v7_test_sha256'], 'proof_sha256': sha(proof_path), 'new_cases': 38, 'full_modules': 148, 'added_controls': 2}))
