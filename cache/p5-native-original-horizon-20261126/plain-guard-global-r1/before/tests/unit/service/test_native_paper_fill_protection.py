"""Real delayed-fill normal protection and durable reducing-wire assertions."""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING, Any

import pytest

from tests.unit.service import test_native_paper_market_delivery as delivery
from trader.execution import protection as protection_module
from trader.risk.memory_store import InvalidCommit
from trader.sys.service import paper_protection_records as records_module
from trader.sys.service import paper_protection_source as source_module
from trader_domain.canonical_json import loads_strict
from trader_domain.exec_ids import DispatchPurpose
from trader_domain.exec_journal import DispatchRecord
from trader_domain.exec_plan import ProtectionPlan, plan_protection
from trader_domain.outcomes import OutcomeClass
from trader_domain.risk_money import LiquidationStatus
from trader_domain.venue_models import AlgoRequest, OrderRequest

if TYPE_CHECKING:
    from tests.unit.service.test_native_paper_initial_state import InitialInputs
    from trader.store.repos.paper_protection import PaperProtectionOrigin

initial_inputs = delivery.initial_inputs
crossing_peer = delivery.crossing_peer
__all__ = ["crossing_peer", "initial_inputs"]


@pytest.fixture
def protection_cause(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    """Retain only the real plan and submit DATA used by the assertions below."""
    rows: list[dict[str, Any]] = []
    plan = plan_protection
    submit = source_module.submit_protection
    payload = source_module.outcome_payload

    def captured_payload(records: Any, proof: Any, *, deadline_ns: int) -> str:
        # An actual retained FULL cannot authorize recording beyond that request's
        # own deadline; the real captured report budget still records its truth.
        expired = records_module._cleanup_owned(records).clock.monotonic_ns()
        with pytest.raises(InvalidCommit, match=r"^PAPER_PROTECTION_STAGE_HORIZON_EXPIRED$"):
            payload(records, proof, deadline_ns=expired)
        return payload(records, proof, deadline_ns=deadline_ns)

    def captured_plan(context: Any, fills: Any, capabilities: Any) -> Any:
        result = plan(context, fills, capabilities)
        rows.append({"kind": "plan", "context": context, "result": result})
        return result

    async def captured_submit(
        source: Any, venue: Any, token: Any, request: Any, **kwargs: Any
    ) -> Any:
        task = asyncio.current_task()
        binding = source_module._BINDINGS.get(source, {}).get(venue.scope)
        stage = None if binding is None or task is None else binding.stages.get(task)
        row: dict[str, Any] = {
            "kind": "submit",
            "purpose": request.dispatch_key.purpose,
            "_request": request,
        }
        if stage is not None:
            row.update(
                _machine=stage.binding.records._owner.repository._machine_snapshot,
                _origin=stage.origin,
            )
        rows.append(row)
        result = await submit(source, venue, token, request, **kwargs)
        row["_result"] = result
        return result

    monkeypatch.setattr(protection_module, "plan_protection", captured_plan)
    monkeypatch.setattr(source_module, "submit_protection", captured_submit)
    monkeypatch.setattr(source_module, "outcome_payload", captured_payload)
    return rows


def _wrong_money_request(
    request: AlgoRequest | OrderRequest, origin: PaperProtectionOrigin
) -> AlgoRequest | OrderRequest:
    data = dict(request)
    if isinstance(request, OrderRequest):
        data["quantity"] = request.quantity + request.quantity
        return OrderRequest.model_validate(data, strict=True)
    assert request.trigger_price is not None
    data["trigger_price"] = request.trigger_price + origin.spec.tick
    return AlgoRequest.model_validate(data, strict=True)


def _assert_durable_reducing_bindings(rows: list[dict[str, Any]]) -> None:
    checked = 0
    accepted = 0
    for row in rows:
        if row["kind"] != "submit" or not isinstance(row["_request"], (AlgoRequest, OrderRequest)):
            continue
        request = row["_request"]
        machine = row["_machine"]
        origin = row["_origin"]
        assert machine is not None
        assert dict(machine.dispatch_states).get(request.dispatch_key) == "SENT"
        body = dict(machine.dispatches).get(request.dispatch_key)
        assert body is not None
        record = DispatchRecord.from_body(loads_strict(body.encode("ascii")))
        result = row.get("_result")
        accepted += int(
            result is not None and result.outcome.outcome_class is OutcomeClass.ACCEPTED
        )
        # This exact real TX2 row permits its actual request, including a rebuilt bound DTO.
        records_module.check_reducing_dispatch(record, request, origin)
        # A valid external request with different money is not the command this FULL stored.
        wrong_money = _wrong_money_request(request, origin)
        with pytest.raises(InvalidCommit, match="PAPER_PROTECTION_IMMUTABLE_WIRE_CHANGED"):
            records_module.check_reducing_dispatch(record, wrong_money, origin)
        # The opening trade's genuine PRIMARY row cannot serve as a reducing SYSTEM row.
        with pytest.raises(
            InvalidCommit, match="PAPER_PROTECTION_ORIGINAL_REDUCING_SCOPE_REQUIRED"
        ):
            records_module.check_reducing_dispatch(origin.dispatch, request, origin)
        checked += 1
    assert checked > 0
    assert accepted > 0, "the real safety write must complete its original paired economic commit"


def _assert_normal_cover(rows: list[dict[str, Any]]) -> None:
    plans = [row for row in rows if row["kind"] == "plan"]
    assert plans
    assert isinstance(plans[0]["result"], ProtectionPlan)
    assert plans[0]["context"].position.liquidation_price is None
    assert plans[0]["context"].liquidation_status is LiquidationStatus.NONE
    assert all(
        row["kind"] != "submit" or row["purpose"] is not DispatchPurpose.EMERGENCY for row in rows
    ), "this normal-cover control must not pass through an emergency flattening"
    assert any(
        row["kind"] == "submit"
        and row["purpose"] is DispatchPurpose.PROTECT_STOP
        and row.get("_result") is not None
        and row["_result"].outcome.outcome_class is OutcomeClass.ACCEPTED
        for row in rows
    )


def test_delayed_fill_reaches_durable_cover_or_flat(
    initial_inputs: InitialInputs,
    monkeypatch: pytest.MonkeyPatch,
    crossing_peer: delivery._CrossingPeer,
    protection_cause: list[dict[str, Any]],
) -> None:
    # Reuse the exact genuine ENTRY/peer crossing/FULL/debt assertions, with no fake state.
    delivery.test_delayed_primary_fill_is_observed_and_protected_before_market_ack(
        initial_inputs, monkeypatch, crossing_peer
    )
    _assert_normal_cover(protection_cause)
    _assert_durable_reducing_bindings(protection_cause)
