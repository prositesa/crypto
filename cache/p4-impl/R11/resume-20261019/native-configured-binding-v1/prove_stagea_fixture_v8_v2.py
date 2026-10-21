from pathlib import Path
from collections import Counter
import ast
import copy
import hashlib
import json

HERE = Path(__file__).resolve().parent
ROOT = Path('C:/Users/NSDAA/CRYPTO')
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
dump = lambda n: ast.dump(n, include_attributes=False)
name = 'tests/unit/ctl/test_stage_a_wiring.py'
old, new = [ast.parse(p.read_bytes()) for p in (ROOT / name, HERE / 'test-candidates-v8' / name)]
normalized = copy.deepcopy(new)
target = 'test_native_stage_a_collects_candidate_and_genuine_retained_reservation_keys'
old_function = next(n for n in old.body if isinstance(n, ast.FunctionDef) and n.name == target)
function = next(n for n in normalized.body if isinstance(n, ast.FunctionDef) and n.name == target)
kept = []
removed = []
for node in function.body:
    if isinstance(node, (ast.Assign, ast.Assert)) and any(isinstance(n, ast.Name) and n.id == 'risk_selected' for n in ast.walk(node)) and not (isinstance(node, ast.Assign) and any(isinstance(n, ast.Name) and n.id == 'policy' for n in node.targets)):
        # Preserve the bound tuple assignment; normalize its single limits slot.
        if isinstance(node, ast.Assign) and any(isinstance(n, ast.Name) and n.id == 'bound' for n in node.targets):
            assert isinstance(node.value, ast.Tuple)
            node.value.elts[2] = ast.parse('case[2]', mode='eval').body
            kept.append(node)
        else:
            removed.append(ast.unparse(node))
        continue
    if isinstance(node, ast.Assign) and any(isinstance(n, ast.Name) and n.id == 'policy' for n in node.targets):
        assert isinstance(node.value, ast.Call)
        removed_keywords = {'book_terms', 'intent_ttl_ns', 'verdict_max_age_ns', 'max_guard_age_ns', 'authority_margin_ns', 'fence_margin', 'funding_intervals'}
        node.value.keywords = [k for k in node.value.keywords if k.arg not in removed_keywords]
        gate = next(k.value for k in node.value.keywords if k.arg == 'gate_policy')
        assert isinstance(gate, ast.Call)
        gate.keywords = [k for k in gate.keywords if k.arg not in {'instrument_max_age_ns', 'depth_snapshot_max_age_ns'}]
    kept.append(node)
function.body = kept
assert len(removed) == 6
assert dump(normalized) == dump(old)
old_asserts = Counter(dump(n) for n in ast.walk(old) if isinstance(n, ast.Assert))
new_asserts = Counter(dump(n) for n in ast.walk(new) if isinstance(n, ast.Assert))
assert not old_asserts - new_asserts
cases = 0
for f in new.body:
    if not isinstance(f, ast.FunctionDef) or not f.name.startswith('test_'):
        continue
    count = 1
    for dec in f.decorator_list:
        if isinstance(dec, ast.Call) and isinstance(dec.func, ast.Attribute) and dec.func.attr == 'parametrize':
            assert isinstance(dec.args[1], (ast.List, ast.Tuple))
            count *= len(dec.args[1].elts)
    cases += count
assert cases == 47
assert not any(isinstance(n, ast.Attribute) and n.attr in {'skip', 'skipif', 'xfail'} for n in ast.walk(new))
source_names = ('src/trader/risk/paper_config.py', 'src/trader/risk/memory_store.py', 'src/trader/admin/ctl/virtual_account.py')
test_names = ('tests/unit/ctl/test_paper_fee_wiring.py', 'tests/unit/ctl/test_native_risk_policy_binding.py')
for p in test_names:
    assert sha(HERE / 'test-candidates-v8' / p) == sha(HERE / 'test-candidates-v7' / p)
proof = {'schema': 'same-r11-native-configured-binding-stagea-one-fixture-migration-v8', 'actual_preimage_sha256': sha(ROOT / name), 'candidate_sha256': sha(HERE / 'test-candidates-v8' / name), 'only_changed_definition': target, 'all_original_module_AST_exact_after_precise_fixture_projection_normalization': True, 'all_original_assertions_retained_AST': True, 'original_assert_count': sum(old_asserts.values()), 'final_assert_count': sum(new_asserts.values()), 'added_precondition_and_source_read_statements': removed, 'known_projection_only': 'Selected existing limits after equal-original-limits prerequisite; unchanged original method/derived economics only after exact selected method and EWMAhex prerequisite; selected eight direct controls and method fundingintervals. Original native account/fees/T/actual state/unit/commit/reservation and all collection assertions unchanged.', 'case_total_unchanged': 47, 'source_three_candidates_unchanged': {p: sha(HERE / 'candidates-v3' / p) for p in source_names}, 'v7_other_two_test_candidates_byte_exact': {p: sha(HERE / 'test-candidates-v8' / p) for p in test_names}, 'static_v8_receipt_sha256': sha(HERE / 'test-statics-v8/receipt.json'), 'runtime_status': 'UNEXECUTED_CACHE_ONLY; actual SIX-path claim required before any adoption', 'preserved_RED': {'full146': 'SIGKILL(-9) no pytest report; no146PASS claim', 'stagea47_diagnostic': '11passed/1failed then maxfailstop; original controls not configured source', 'fingerprint': '643fe5a51d1f3f8f95f622edf0e8ef199311a8c7f950aab9dc33b9bc11e2b5f5'}}
out = HERE / 'stagea-fixture-migration-v8-ast-proof.json'
assert not out.exists()
out.write_text(json.dumps(proof, indent=2) + '\n')
print(json.dumps({'proof_sha256': sha(out), 'stagea_sha256': proof['candidate_sha256'], 'original_assert_count': proof['original_assert_count'], 'final_assert_count': proof['final_assert_count'], 'original_cases': cases, 'source_candidates_unchanged': True, 'other2tests_unchanged': True}))

