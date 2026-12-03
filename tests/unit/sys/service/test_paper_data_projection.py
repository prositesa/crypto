"""Destination-kind refusal on an actual native PAPER protection stage.

The original delayed-fill pipeline issues the stop, stage, token and canonical
request. No require check, stage, grant, financial effect or receipt is replaced.
The symmetric emergency-order stage remains a separate native coverage need.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, cast

import pytest
from pydantic import ValidationError

from tests.unit.service import test_native_paper_fill_protection as native
from trader.sys.service import paper_financial_source, paper_protection_source
from trader_domain.venue_models import AlgoRequest

if TYPE_CHECKING:
    from tests.unit.service.native_paper_market_peer import _CrossingPeer
    from tests.unit.service.test_native_paper_initial_state import InitialInputs
    from trader.adapters.paper.venue import PaperVenue
    from trader.sys.service.paper_financial_source import NativePaperFinancialSource
    from trader_domain.venue_models import OrderRequest
    from trader_domain.venue_ports import DispatchToken

initial_inputs = native.initial_inputs
crossing_peer = native.crossing_peer
protection_cause = native.protection_cause
__all__ = ["crossing_peer", "initial_inputs", "protection_cause"]


def test_actual_owned_stop_refuses_the_order_port_before_returning_core_data(
    initial_inputs: InitialInputs,
    monkeypatch: pytest.MonkeyPatch,
    crossing_peer: _CrossingPeer,
    protection_cause: list[dict[str, Any]],
) -> None:
    original_algo = paper_protection_source.protection_algo_data
    witnessed: list[tuple[str, bytes]] = []

    def observed_algo(
        source: NativePaperFinancialSource,
        venue: PaperVenue,
        token: DispatchToken,
        request: AlgoRequest,
        deadline_ns: int,
    ) -> AlgoRequest:
        operation = paper_financial_source._economic_operation_current(source, venue)
        authoritative = request.model_dump_json(warnings="error")
        operation_bytes = operation.request_bytes
        assert request.envelope is not None
        # The same real stage and token pass the original shared authority check;
        # the wrong destination must still reject this genuine ALGO request.
        with pytest.raises(ValidationError):
            paper_protection_source.protection_order_data(
                source, venue, token, cast("OrderRequest", request), deadline_ns
            )
        projected = original_algo(source, venue, token, request, deadline_ns)
        assert type(projected) is AlgoRequest
        assert projected.envelope is None
        assert projected.dispatch_key == request.dispatch_key
        assert projected.trigger_price == request.trigger_price
        assert projected.quantity == request.quantity
        assert request.model_dump_json(warnings="error") == authoritative
        assert request.envelope is not None
        assert operation.request_bytes == operation_bytes
        witnessed.append((authoritative, operation_bytes))
        return projected

    monkeypatch.setattr(paper_protection_source, "protection_algo_data", observed_algo)
    native.test_delayed_fill_reaches_durable_cover_or_flat(
        initial_inputs, monkeypatch, crossing_peer, protection_cause
    )
    assert witnessed, "the original native stop-stage projection was not reached"
