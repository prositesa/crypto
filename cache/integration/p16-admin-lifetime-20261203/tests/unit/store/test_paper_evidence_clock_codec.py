"""Native QUERY notes keep their existing schema and separate receipt DATA."""

from typing import Any

import pytest
from pydantic import TypeAdapter, ValidationError

from tests.unit.service.test_native_paper_primary_observed import _model_sent_prefix
from tests.unit.store import test_paper_primary_effect_completion_v2 as query_cases
from trader.store.repos.paper_risk import PaperRiskEvent
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.exec_machine import Evidence, OrderEvidence
from trader_domain.guard_wire import GateOutcome, GateOutcomeKind, NotReadyReason
from trader_domain.venue_models import VenueReadClockReceipt, VenueResult
from trader_domain.venues import VenueId


def test_query_note_keeps_original_bytes_with_current_receipt(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Supplemental receipt DATA stays on its original result, outside durable note bytes."""
    model = _model_sent_prefix()
    _calculated, legacy, _index = query_cases._query(model, 1)
    gate = GateOutcome(
        request_id="SYNTHETIC_READ",
        outcome=GateOutcomeKind.NOT_READY,
        sent=None,
        refusal=None,
        not_ready=NotReadyReason.CLOCK,
        fault_phase=None,
    )
    receipt = VenueReadClockReceipt(
        "SYNTHETIC_READ", VenueId.BINANCE, "USD_M", "SYNTHETIC_READ", (), gate, None, 1
    )
    originals: list[VenueResult[Any]] = []

    def result(outcome: Any, snapshot: Any) -> VenueResult[Any]:
        current = VenueResult(outcome, snapshot, clock_receipts=(receipt,))
        originals.append(current)
        return current

    monkeypatch.setattr(query_cases, "VenueResult", result)
    _calculated, current, _index = query_cases._query(model, 1)
    assert current.order_evidence_json == legacy.order_evidence_json
    text = current.order_evidence_json
    assert text is not None
    raw = loads_strict(text.encode("ascii"))
    assert isinstance(raw, dict)
    assert isinstance(raw["result"], dict)
    assert set(raw["result"]) == {"outcome", "snapshot", "native_code"}
    assert originals[0].clock_receipts == (receipt,)
    assert originals[0].clock_receipts[0].observation is None
    decoded: Evidence = TypeAdapter(Evidence).validate_json(text, strict=True)
    assert isinstance(decoded, OrderEvidence)
    assert decoded.result is not None
    assert decoded.result.clock_receipts == ()
    assert PaperRiskEvent.from_bytes(current.to_bytes()).to_bytes() == current.to_bytes()


@pytest.mark.parametrize("damage", ["unknown_field", "foreign_dispatch", "changed_financial"])
def test_query_original_note_refuses_schema_or_binding_changes(damage: str) -> None:
    _calculated, event, _index = query_cases._query(_model_sent_prefix(), 1)
    values = event.model_dump(mode="python")
    evidence = loads_strict(values["order_evidence_json"].encode("ascii"))
    assert isinstance(evidence, dict)
    if damage == "unknown_field":
        evidence["unrecognized"] = True
    elif damage == "foreign_dispatch":
        dispatch = loads_strict(values["dispatch_json"].encode("ascii"))
        assert isinstance(dispatch, dict)
        dispatch["client_id"] = "SYNTHETIC_FOREIGN_CLIENT"
        values["dispatch_json"] = canonical_bytes(dispatch).decode("ascii")
    else:
        evidence["result"]["snapshot"]["executed_quantity"] = "999"
    if damage != "foreign_dispatch":
        values["order_evidence_json"] = canonical_bytes(evidence).decode("ascii")
    with pytest.raises((ValidationError, ValueError)):
        PaperRiskEvent.model_validate(values, strict=True)
