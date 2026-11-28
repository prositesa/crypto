"""Compatibility obligations for the ScopeKind leaf and canonical approval hash."""

import pickle

import pytest

from tests.unit.execution import oms_property_inputs as fixtures
from trader_domain import risk_book, risk_scope
from trader_domain.risk_records import RecordIntegrityError, content_hash, plain_object
from trader_domain.risk_verdict import ApprovedOrderIntent, RiskVerdict


def test_scope_leaf_preserves_public_enum_pickle_and_verdict_schema() -> None:
    kind = risk_scope.ScopeKind
    assert risk_book.ScopeKind is kind
    assert kind.__module__ == "trader_domain.risk_book"
    assert kind.__qualname__ == "ScopeKind"
    assert [member.value for member in kind] == ["VENUE", "AGGREGATE"]
    for member in kind:
        assert pickle.loads(pickle.dumps(member)) is member  # noqa: S301 - local enum bytes only
    schema = RiskVerdict.model_json_schema()
    assert schema["$defs"]["ScopeKind"]["enum"] == ["VENUE", "AGGREGATE"]


@pytest.mark.parametrize("provenance_present", [False, True])
def test_approval_hash_matches_original_pipeline_with_and_without_provenance(
    provenance_present: bool,
) -> None:
    approval = fixtures._approval() if provenance_present else fixtures._approval_base()
    assert isinstance(approval, ApprovedOrderIntent)
    fields = approval.model_dump(exclude={"approval_hash"})
    if approval.provenance is None:
        del fields["provenance"]
    expected = content_hash(plain_object(fields))
    assert approval.approval_hash == expected
    assert approval.computed_hash() == expected
    approval.verify()
    changed = approval.model_copy(update={"quantity": approval.quantity + approval.quantity_step})
    with pytest.raises(RecordIntegrityError):
        changed.verify()
