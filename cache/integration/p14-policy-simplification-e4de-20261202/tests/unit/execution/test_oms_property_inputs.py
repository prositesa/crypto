"""Independent native-input equality proof; intentionally outside the timed P-file."""

import pytest

from tests.unit.execution import oms_property_inputs as lean
from tests.unit.execution import test_intent_table as original
from trader_domain import exec_machine as machine
from trader_domain.risk_verdict import ApprovedOrderIntent, RiskVerdict
from trader_domain.venue_models import OrderRequest


@pytest.mark.parametrize("elapsed_ns", [0, 1, 4_000_000_000])
def test_op2_fresh_native_fixture_equals_original_and_is_independent(elapsed_ns: int) -> None:
    reference = original.approved()
    first, second = lean.approved(), lean.approved()
    assert type(first) is type(second) is type(reference) is machine.IntentRecord
    assert first == second == reference
    assert first is not second
    assert first is not reference
    assert isinstance(first.approval, ApprovedOrderIntent)
    assert isinstance(second.approval, ApprovedOrderIntent)
    assert isinstance(reference.approval, ApprovedOrderIntent)
    assert isinstance(first.verdict, RiskVerdict)
    assert isinstance(second.verdict, RiskVerdict)
    assert isinstance(reference.verdict, RiskVerdict)
    assert first.approval is not second.approval
    assert first.verdict is not second.verdict
    assert first.approval.model_dump_json() == reference.approval.model_dump_json()
    assert first.approval.approval_hash == reference.approval.approval_hash
    assert first.verdict.model_dump_json() == reference.verdict.model_dump_json()
    assert first.verdict.verdict_hash == reference.verdict.verdict_hash
    first.approval.verify()
    ApprovedOrderIntent.model_validate(first.approval.model_dump(), strict=True)
    RiskVerdict.model_validate(first.verdict.model_dump(), strict=True)
    expected = original.tx(reference, elapsed_ns=elapsed_ns)
    evidence, independent = (
        lean.tx(first, elapsed_ns=elapsed_ns),
        lean.tx(second, elapsed_ns=elapsed_ns),
    )
    assert type(evidence) is type(expected) is machine.IntentDispatchEvidence
    assert evidence == independent == expected
    assert evidence is not independent
    assert evidence is not expected
    assert isinstance(evidence.request, OrderRequest)
    assert isinstance(independent.request, OrderRequest)
    assert isinstance(expected.request, OrderRequest)
    assert evidence.request is not independent.request
    assert evidence.recheck is not independent.recheck
    assert evidence.request.model_dump_json() == expected.request.model_dump_json()
    OrderRequest.model_validate(evidence.request, strict=True)
    original_payload = second.approval.model_dump_json()
    revised = first.approval.model_copy(
        update={"quantity": first.approval.quantity + first.approval.quantity_step}
    ).sealed()
    assert revised.approval_hash != second.approval.approval_hash
    assert second.approval.model_dump_json() == original_payload
    machine.intent_step(first, evidence)
    assert first == second == reference
    assert lean.approved() == reference
