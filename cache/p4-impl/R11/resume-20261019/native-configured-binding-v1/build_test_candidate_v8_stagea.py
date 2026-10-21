"""Cache-only migration of one legacy StageA reservation fixture; no oracle edits."""
from pathlib import Path
import ast
import json
import hashlib

ROOT = Path('C:/Users/NSDAA/CRYPTO')
HERE = Path(__file__).resolve().parent
names = ('tests/unit/ctl/test_paper_fee_wiring.py', 'tests/unit/ctl/test_native_risk_policy_binding.py')
for name in names:
    target = HERE / 'test-candidates-v8' / name
    assert not target.exists()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes((HERE / 'test-candidates-v7' / name).read_bytes())
name = 'tests/unit/ctl/test_stage_a_wiring.py'
target = HERE / 'test-candidates-v8' / name
assert not target.exists()
source = (ROOT / name).read_text()
start = source.index('def test_native_stage_a_collects_candidate_and_genuine_retained_reservation_keys()')
end = source.index('\n\ndef ', start)
original = source[start:end]
changed = original
anchor = '    assert case[5].gate_policy is not None\n    policy = replace('
assert changed.count(anchor) == 1
changed = changed.replace(anchor, '''    risk_selected = configuration.risk_selection()
    assert risk_selected is not None
    # Retain these explicit synthetic derived economics only after proving the
    # actual selected registry method and configured limits equal their inputs.
    assert risk_selected.method == case[5].method
    assert risk_selected.method.ewma_lambda.hex() == case[5].method.ewma_lambda.hex()
    assert risk_selected.configured_limits == case[2]
    controls = risk_selected.controls
    assert case[5].gate_policy is not None
    policy = replace(''')
anchor = '        case[5],\n        paper_fee_selection='
assert changed.count(anchor) == 1
changed = changed.replace(anchor, '''        case[5],
        book_terms=replace(case[5].book_terms, max_account_age_ns=controls.account_max_age_ns),
        intent_ttl_ns=controls.intent_ttl_ns,
        verdict_max_age_ns=controls.execution_verdict_max_age_ns,
        max_guard_age_ns=controls.facts_max_age_ns,
        authority_margin_ns=controls.authority_margin_ns,
        fence_margin=controls.fence_margin,
        funding_intervals=risk_selected.method.funding_intervals,
        paper_fee_selection=''')
anchor = '        gate_policy=replace(case[5].gate_policy, fee_max_age_ns=None),'
assert changed.count(anchor) == 1
changed = changed.replace(anchor, '''        gate_policy=replace(
            case[5].gate_policy,
            fee_max_age_ns=None,
            instrument_max_age_ns=controls.instrument_max_age_ns,
            depth_snapshot_max_age_ns=controls.depth_snapshot_max_age_ns,
        ),''')
anchor = '        case[2],\n        state,'
assert changed.count(anchor) == 1
changed = changed.replace(anchor, '        risk_selected.configured_limits,\n        state,')
source = source[:start] + changed + source[end:]
ast.parse(source)
target.write_text(source, newline='\n')
print(json.dumps({'stagea_candidate_sha256': hashlib.sha256(target.read_bytes()).hexdigest(), 'actual_source_edits': False, 'source_three_changes': False, 'new_test_cases': False}))
