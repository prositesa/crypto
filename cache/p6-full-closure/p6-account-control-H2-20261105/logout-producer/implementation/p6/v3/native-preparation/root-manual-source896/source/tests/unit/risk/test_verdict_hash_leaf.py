"""Hash compatibility for the already-plain verdict record."""

import pytest

from tests.unit.execution import oms_property_inputs as fixtures
from trader_domain.risk_records import content_hash
from trader_domain.risk_scope import ScopeKind


@pytest.mark.parametrize("scope", [None, ScopeKind.VENUE])
def test_verdict_hash_matches_original_pipeline(scope: ScopeKind | None) -> None:
    verdict = fixtures._verdict().model_copy(update={"binding_scope": scope})
    assert verdict.verdict_hash == content_hash(verdict.to_record())
    assert verdict.to_record().get("binding_scope") == (None if scope is None else scope.value)
