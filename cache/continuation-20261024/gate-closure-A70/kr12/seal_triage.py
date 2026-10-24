"""Read-only four-failure KR12 triage: native logs and source AST/data only."""
import hashlib
import json
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO')
BASE = ROOT / '.cache/continuation-20261024'
OLD = BASE / 'linux-archives/P4-INTEGRATED-A70/source'
FINAL = BASE / 'linux-archives/P4-R12-FINAL/source'
HERE = Path(__file__).parent
RUN = OLD / '.cache/linux-gate/P4-H4-V1/run-0001'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


paths = ['src/trader_domain/risk_replay.py',
         'tests/unit/risk/test_r10_replay_context.py',
         'tests/unit/risk/test_r11_context_v2.py',
         'tests/unit/risk/test_inputs.py',
         'tests/unit/risk/test_risk_aggregate.py',
         'src/trader_domain/risk_inputs.py', 'src/trader_domain/risk_aggregate.py',
         'src/trader/risk/engine.py']
pins = {}
for path in paths:
    assert (OLD / path).read_bytes() == (FINAL / path).read_bytes(), path
    pins[path] = sha(OLD / path)
failures = [
    {
        'node': 'tests/unit/risk/test_inputs.py::test_no_input_field_has_a_default_or_a_float',
        'native_B_trace_lines': [1259, 1282],
        'actual': 'AssertionError AccountState.settlement_pool; info.required=False, defaultNone, exclude_if=_absent.',
        'classification': 'EXACT_OPTIONAL_NONE_INVENTORY_EXCEPTION_MISSING',
        'repair': 'Add only (AccountState,settlement_pool) and (RiskInputs,settlement_history) to exact LEGACY_NONE_FIELDS; existing assert defaultNone/exclude_if(None)=True/presentFalse/tuple/object=False and strict frozen/no-float checks stay unchanged.',
        'product_basis': 'KR12 MVP7/KR plan1563 and P4AMEND10:1907 require noUSD legacy bytes unchanged; absence is not a safe synthesized component/history. Existing KR12 incomplete-component/history controls refuse actualUSD cases.',
    },
    {
        'node': 'tests/unit/risk/test_inputs.py::test_the_input_fields_of_the_example_cover_every_field_of_the_inputs',
        'native_B_trace_lines': [1283, 1314],
        'actual': 'Field census includes settlement_history on the RHS but the explicit legacy input_fields fixture omits the None-excluded extension.',
        'classification': 'SAME_EXACT_OPTIONAL_NONE_INVENTORY_EXCEPTION_MISSING',
        'repair': 'The same named two-field exception repair makes the default-field census honest without dropping any original required field or weakening present-value validation.',
    },
    {
        'node': 'tests/unit/risk/test_r10_replay_context.py::test_all_policy_and_quantized_derived_fields_survive_typed_reconstruction',
        'native_B_trace_lines': [1315, 1377],
        'actual': 'Policy-field census missing settlement_limits and settlement_total_loss_fraction. Default fixture hashes/reconstruction already passed before the census assertion.',
        'classification': 'GENUINE_PRODUCTION_CONTEXT_INTEGRATION_GAP_NOT_TEST_ONLY',
        'source_cause': 'risk_replay._Policy.of/restore178-274 omit both fields. V2.capture721 invokes V1.capture; evaluation_policy777-787 restores only paper fees. A configured KR12 policy therefore loses operands/hash at storage. V2._checked_answer795-809 recomputes with the wrong policy; engine._record1355-1392 cannot publish executable answers without complete matching V2 context.',
        'minimal_repair': 'Keep V1 _Policy/of/restore and serialized None schema exact. Direct V1.capture explicitly refuses any nonNone KR12 policy metadata. Add two optionalNone-excluded typed V2 outer fields (SettlementLimits and ExactDecimal total-loss fraction). V2.capture passes a metadata-stripped policy to frozen V1 originals and stores original operands; evaluation_policy independently restores both before _checked_answer, including when paper fees are absent.',
        'controls_required': ['Genuine before/after configured-policy V2 capture/replay/hash roundtrip (legacy fixture with nonNone metadata isolates this dependency).', 'Real Kraken/USD mixed-aggregate context roundtrip using existing settlement_case and native expected answer.', 'Direct V1 nonNone-policy capture refusal and unchangedNone legacy canonical bytes.', 'Removed/changed/resealed metadata cannot preserve an original expected answer; no weakening of external hashes or actual _checked_answer equality.'],
        'do_not': 'Do not merely expand v2_only_fields in the census and leave production context loss. Do not add a new mandatory both-or-neither operand rule unless the existing EvaluationPolicy contract actually requires it.',
    },
    {
        'node': 'tests/unit/risk/test_risk_aggregate.py::test_the_layer_never_sizes_on_the_aggregate_equity',
        'native_B_trace_lines': [1378, 1418],
        'actual': 'Static scanner flags settlement module/9 exact members and risk_money.MONEY_QUANTUM; no numerical sizing assertion failed.',
        'classification': 'AMENDMENT_AUTHORIZED_DEPENDENCY_REQUIRES_NARROW_STATIC_POLICY',
        'product_basis': 'P4AMEND10:1866 and KR12:1553 explicitly require trader_domain.settlement.to_aggregate_unit for aggregate sums. MONEY_QUANTUM only supports representational flow-value rounding at risk_aggregate183/187; no sizing/cash/decision function is imported.',
        'minimal_repair': 'Permit exact absolute ImportFrom settlement members already used and exact MONEY_QUANTUM constant only, with matching static source purity proof and negative wrong-member/module/wildcard/relative spellings. Keep risk_sizing, risk_cash, risk_money computational functions and risk_evaluate forbidden, and preserve no exported size/quantity checks.',
        'exact_settlement_members': ['BasisReading', 'FxRole', 'SettlementAsset', 'SettlementLimits', 'SettlementQuote', 'basis_state', 'fx_factor', 'quote_is_fresh', 'to_aggregate_unit'],
        'do_not': 'Do not blanket-add trader_domain.risk_money or every child of that module to ALLOWED_DOMAIN_IMPORTS.',
    },
]
for leg in ('A', 'B'):
    log = (RUN / f'pytest-{leg}.log').read_text(encoding='utf-8')
    for item in failures:
        assert 'FAILED ' + item['node'] in log, (leg, item['node'])
log_lines = (RUN / 'pytest-B.log').read_text(encoding='utf-8').splitlines(True)
(HERE / 'four-native-B-traces.txt').write_text(''.join(log_lines[1258:1418]), encoding='utf-8')
result = {
    'status': 'READ_ONLY_FOUR_KR12_FAILURES_TRIAGED_SOURCE_CLAIM_REQUIRED',
    'applicability': 'All eight inspected source/test files byte-identical A70 to finalddd; both native legs contain the same four failed nodes. No import/fixture error donated as a finding.',
    'source_test_pins_equal_A70_and_FINAL': pins,
    'failures': failures,
    'proposed_claim_paths': paths[:5],
    'no_engine_store_or_financial_kernel_edit_required_by_minimal_proposal': True,
    'raw_pins': {str(p.relative_to(ROOT)): sha(p) for p in (
        RUN / 'pytest-A.log', RUN / 'pytest-B.log', RUN / 'failures.json',
        RUN / 'observed-ledger.json', RUN / 'summary.json',
        HERE / 'four-native-B-traces.txt')},
    'execution': {'tests': 0, 'project_imports': 0, 'network': 0, 'Git': 0, 'tracked_writes': 0},
    'remaining': 'Root claim+sync before any tracked edits or genuine new configured-policy regression baseline. No completed1005 or whole financial cohort replay implied.',
    'helper_sha256': sha(Path(__file__)),
}
out = HERE / 'triage.json'
out.write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'status': result['status'], 'sha256': sha(out), 'failures': len(failures),
                  'all_target_pins_exact_on_final': True}))
