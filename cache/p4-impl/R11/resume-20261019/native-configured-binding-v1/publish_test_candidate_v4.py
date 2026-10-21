from pathlib import Path
from collections import Counter
import ast
import copy
import hashlib
import json
import subprocess

ROOT = Path('C:/Users/NSDAA/CRYPTO')
HERE = Path(__file__).resolve().parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
dump = lambda n: ast.dump(n, include_attributes=False)
fee = 'tests/unit/ctl/test_paper_fee_wiring.py'
new = 'tests/unit/ctl/test_native_risk_policy_binding.py'
original, candidate, draft = [ast.parse(p.read_bytes()) for p in (ROOT / fee, HERE / 'test-candidates-v4' / fee, HERE / 'candidates-v2' / fee)]
original_defs = {n.name: n for n in original.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
candidate_defs = {n.name: n for n in candidate.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
assert original_defs.keys() == candidate_defs.keys()
changed = [n for n in original_defs if dump(original_defs[n]) != dump(candidate_defs[n])]
assert changed == ['_configured_case']
oldasserts = Counter(dump(n) for n in ast.walk(original) if isinstance(n, ast.Assert))
newasserts = Counter(dump(n) for n in ast.walk(candidate) if isinstance(n, ast.Assert))
assert not (oldasserts - newasserts)
# Final differs from the preserved draft by exactly alpha-renaming the newly
# added risk selection local after the original fee loop. Original fee 'selected'
# remains unmodified. This resolves the typed local collision, not a logic change.
normalized = copy.deepcopy(candidate)
helper = next(n for n in normalized.body if isinstance(n, ast.FunctionDef) and n.name == '_configured_case')
class Rename(ast.NodeTransformer):
    def visit_Name(self, node):
        if node.id == 'risk_selected':
            node.id = 'selected'
        return node
for statement in helper.body:
    Rename().visit(statement)
assert dump(normalized) == dump(draft)
proof = {
    'schema': 'configured-risk-fee-fixture-only-current-cache-migration-v4',
    'preimage_sha256': sha(ROOT / fee),
    'candidate_sha256': sha(HERE / 'test-candidates-v4' / fee),
    'preserved_old_proof_sha256': sha(HERE / 'fee-fixture-migration-proof-v2.json'),
    'preserved_draft_candidate_sha256': sha(HERE / 'candidates-v2' / fee),
    'changed_definitions': changed,
    'all_other_original_test_helper_ast_exact': True,
    'all_original_assertions_retained_ast': True,
    'original_assert_count': sum(oldasserts.values()),
    'final_assert_count': sum(newasserts.values()),
    'draft_to_final_difference': 'Only new risk-selection local alpha rename selected -> risk_selected; full module AST exact after this single scoped normalization. Original fee-loop selected is unchanged.',
    'new_preconditions': 'Actual selected registry method equals original fixture method, EWMAhex equal, limits equal before retaining original derived economics.',
    'runtime_status': 'UNEXECUTED_CACHE_ONLY',
}
proof_path = HERE / 'fee-fixture-migration-proof-v4.json'
assert not proof_path.exists()
proof_path.write_text(json.dumps(proof, indent=2) + '\n')
bundle = json.loads((HERE / 'candidate-bundle-sourcev2-testv3.json').read_text())
for name in (fee, new):
    p = HERE / 'test-candidates-v4' / name
    bundle['paths'][name]['candidate'] = str(p)
    bundle['paths'][name]['candidate_sha256'] = sha(p)
bundle['schema'] = 'native-configured-binding-minimal-five-path-cache-candidate-sourcev2-testv4'
bundle['status'] = 'SOURCE_PEER_CLEAR_AND_STATICS_PASS_TEST_PEER_AND_ACTUAL_RUNTIME_PENDING'
bundle['new_test_cases']['test_native_simulation_selected_operands_publish_with_own_book_sources'] = 1
bundle['new_test_cases']['test_native_simulation_valid_math_cannot_replace_selected_configured_limit'] = 1
bundle['new_test_total_cases'] = 27
bundle['test_static_sha256'] = sha(HERE / 'test-statics-v4/receipt.json')
bundle['fee_current_ast_proof_sha256'] = sha(proof_path)
bundle['new_test_v3_to_v4'] = 'SIM own native account/state/config/fees/guard+origin two siblings; independent financial approval and verifier precondition before all three mutation/close/substitution groups. No original25 financial or rejection assertions removed.'
bundle['prototype_runtime_expected_cases'] = 137
freeze_path = HERE.parent / 'minimum-feasibility-v1/combined-before-01a16039.json'
assert sha(freeze_path) == bundle['fullgate_freeze_sha256']
freeze = json.loads(freeze_path.read_text())
assert len(freeze['pins']) == 967
assert all(sha(ROOT / p) == value for p, value in freeze['pins'].items())
assert all(sha(Path(p)) == value for p, value in freeze['shared_memory_pins'].items())
git = lambda *a: subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *a], cwd=ROOT).decode().strip()
assert git('rev-parse', 'HEAD') == git('rev-parse', 'origin/main') == freeze['head']
assert git('status', '--porcelain') == ''
bundle_path = HERE / 'candidate-bundle-sourcev2-testv4.json'
assert not bundle_path.exists()
bundle_path.write_text(json.dumps(bundle, indent=2) + '\n')
print(json.dumps({'bundle': str(bundle_path), 'sha256': sha(bundle_path), 'fee_current_ast_proof_sha256': sha(proof_path), 'paths': bundle['paths'], 'actual967_same2_unchanged': True, 'runtime': False}))
