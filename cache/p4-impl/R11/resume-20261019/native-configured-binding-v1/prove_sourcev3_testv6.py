from pathlib import Path
from collections import Counter
import ast
import copy
import hashlib
import json

HERE = Path(__file__).resolve().parent
ROOT = Path('C:/Users/NSDAA/CRYPTO')
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
dump = lambda node: ast.dump(node, include_attributes=False)
names = ('src/trader/risk/paper_config.py', 'src/trader/risk/memory_store.py', 'src/trader/admin/ctl/virtual_account.py')
proof = {'schema': 'configured-native-binding-sourcev3-testv6-canonical-value-repair-ast-proof', 'source_v2_proof_sha256': sha(HERE / 'source-ast-proof-v2.json'), 'paths': {}, 'actual_source_edits': False}
for name in names:
    old, candidate = [ast.parse(p.read_bytes()) for p in (HERE / 'candidates-v2' / name, HERE / 'candidates-v3' / name)]
    normalized = copy.deepcopy(candidate)
    if name.endswith('paper_config.py'):
        normalized.body = [n for n in normalized.body if not isinstance(n, ast.FunctionDef) or n.name != '_same_context_risk_value']
        class Normalize(ast.NodeTransformer):
            def visit_Tuple(self, node):
                node.elts = [n for n in node.elts if not isinstance(n, ast.Constant) or n.value != '_same_context_risk_value']
                return self.generic_visit(node)
        Normalize().visit(normalized)
        owner = next(n for n in normalized.body if isinstance(n, ast.ClassDef) and n.name == 'PaperConfigurationOwner')
        matcher = next(n for n in owner.body if isinstance(n, ast.FunctionDef) and n.name == '_check_risk_model')
        calls = 0
        for node in ast.walk(matcher):
            if isinstance(node, ast.Name) and node.id == '_same_context_risk_value':
                node.id = '_same_risk_native'
                calls += 1
        assert calls == 3
        details = {'only_new_context_helper_and_three_declared_operand_comparisons_and_helper_identity_inventory': True, 'original_source_selection_provenance_and_final_CAS_guards_AST_exact': True}
    elif name.endswith('virtual_account.py'):
        class Normalize(ast.NodeTransformer):
            def visit_Tuple(self, node):
                node.elts = [n for n in node.elts if not isinstance(n, ast.Constant) or n.value != '_same_context_risk_value']
                return self.generic_visit(node)
        Normalize().visit(normalized)
        details = {'only_one_new_context_helper_module_identity_inventory_name': True}
    else:
        assert sha(HERE / 'candidates-v3' / name) == sha(HERE / 'candidates-v2' / name)
        details = {'entire_memory_repository_candidate_byte_exact_v2': True}
    assert dump(normalized) == dump(old)
    proof['paths'][name] = {'actual_preimage_sha256': sha(ROOT / name), 'candidate_sha256': sha(HERE / 'candidates-v3' / name), **details}
fee = 'tests/unit/ctl/test_paper_fee_wiring.py'
new = 'tests/unit/ctl/test_native_risk_policy_binding.py'
assert sha(HERE / 'test-candidates-v6' / fee) == sha(HERE / 'test-candidates-v4' / fee) == '8bdf54ecfddcdc0ef88ef2ac1ef6e7858ab5b6176398d104d487f17adb2635d9'
proof['fee_current_proof_sha256'] = sha(HERE / 'fee-fixture-migration-proof-v4.json')
old_test, new_test = [ast.parse(p.read_bytes()) for p in (HERE / 'test-candidates-v4' / new, HERE / 'test-candidates-v6' / new)]
old_asserts = Counter(dump(n) for n in ast.walk(old_test) if isinstance(n, ast.Assert))
new_asserts = Counter(dump(n) for n in ast.walk(new_test) if isinstance(n, ast.Assert))
assert not old_asserts - new_asserts
proof['new_test'] = {'candidate_sha256': sha(HERE / 'test-candidates-v6' / new), 'all_v4_prior_asserts_retained_ast': True, 'v4_assert_count': sum(old_asserts.values()), 'v6_assert_count': sum(new_asserts.values()), 'new_case_total': 36, 'full_four_module_expected_cases': 146, 'new_changes': 'One independently approved different Decimal hard-limit case plus8 exact precision/finite/type comparison controls. All prior SIM, economic, stale, closed and donation assertions remain.'}
proof['source_statics_sha256'] = sha(HERE / 'static-v3/receipt.json')
proof['test_statics_sha256'] = sha(HERE / 'test-statics-v6/receipt.json')
proof['preserved_static_v5_finding'] = 'PLR0911 seven returns in fixture helper; v6 combines two limit branches without changing assertions; original receipt retained.'
proof['runtime_status'] = 'New sourcev3/testv6 UNEXECUTED; prior sourcev2/testv4 RED preserved.'
out = HERE / 'sourcev3-testv6-ast-proof.json'
assert not out.exists()
out.write_text(json.dumps(proof, indent=2) + '\n')
history = {}
for label, run in (('R11-CONFIGURED-BINDING-PROTOTYPE', 'run-0001'), ('R11-CONFIGURED-BINDING-DIAGNOSTIC', 'run-0001'), ('R11-CONFIGURED-BINDING-DIAGNOSTIC', 'run-0002'), ('R11-CONFIGURED-BINDING-FINITE-PROBE', 'run-0001')):
    p = ROOT / '.cache/linux-gate' / label / run
    raw = (p / 'run.log').read_text(encoding='utf-8')
    markers = [line.removeprefix('CONFIGURED-BINDING-PROTOTYPE-RESULT ') for line in raw.splitlines() if line.startswith('CONFIGURED-BINDING-PROTOTYPE-RESULT ')]
    assert len(markers) == 1
    outer = json.loads(markers[0])
    receipt = outer['receipt']
    history[label + '/' + run] = {'raw_sha256': sha(p / 'run.log'), 'summary_sha256': sha(p / 'summary.json'), 'process_exit': receipt['pytest_exit'], 'pytest_report': receipt['pytest_report'], 'inner_receipt_sha256': outer['receipt_sha256'], 'actual_source967_and_overlay968_exact_after': receipt['readonly_source967_exact_after'] and receipt['work_overlay968_exact_after'], 'classification': 'Finite original getter/context probe only; no commit or pytest cases' if 'FINITE-PROBE' in label else ('SIGKILL/no pytest result, RED preserved' if receipt['pytest_report'] is None else 'Actual positive case RED; no guard bypass or assertion weakening')}
    if 'FINITE-PROBE' in label:
        values = [json.loads(line.removeprefix('FINITE-CONTEXT-COMPARISON ')) for line in raw.splitlines() if line.startswith('FINITE-CONTEXT-COMPARISON ')]
        assert len(values) == 1
        observed = values[0]
        assert observed['financial_approval'] and observed['no_commit']
        assert observed['pairs'] == {'active_vs_owned': True, 'original_vs_owned': True, 'context_limits_vs_owned': False, 'context_method_vs_owned': False}
        assert all(d['left_type'] == d['right_type'] == 'Decimal' and d['numeric_equal'] and d['both_finite'] for d in observed['differences'])
        history['measured_cause'] = observed
history['new_ast_proof_sha256'] = sha(out)
diagnostic = HERE / 'context-canonical-scale-RED-diagnosis-v1.json'
assert not diagnostic.exists()
diagnostic.write_text(json.dumps(history, indent=2) + '\n')
print(json.dumps({'ast_proof_sha256': sha(out), 'RED_diagnosis_sha256': sha(diagnostic), 'source_statics_sha256': proof['source_statics_sha256'], 'test_statics_sha256': proof['test_statics_sha256'], 'new_test': proof['new_test']}))
