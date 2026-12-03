"""Original native plan DTO fixture slice for the ENTRY source controls.

Only the original shared constructors are composed; no future V3 test helper,
financial producer, Store custody or admitted native order is supplied here.
"""

from typing import NamedTuple

from pydantic import TypeAdapter

from tests.unit.execution import test_plan as plan_cases
from tests.unit.execution.test_journal_model import make_record
from tests.unit.risk.input_support import make_spec
from trader.adapters.binance.trade_endpoints import row_for
from trader_domain.binance_write import build_write_request, frame_sha256
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.exchange_models import OrderKind
from trader_domain.exec_journal import DispatchRecord
from trader_domain.exec_plan import DispatchPlan, PlanFacts, plan_dispatch
from trader_domain.guard_wire import GateOrigin, encode
from trader_domain.plan_fire import ORIGIN_V1
from trader_domain.risk_inputs import InstrumentRiskSpec
from trader_domain.risk_verdict import ApprovedOrderIntent
from trader_domain.venue_models import OrderRequest
from trader_domain.venue_write_binding import WriteOperation


class OriginalInputs(NamedTuple):
    approval: ApprovedOrderIntent
    spec: InstrumentRiskSpec
    facts: PlanFacts
    request: OrderRequest
    dispatch: DispatchRecord
    origin: dict[str, object]


def encoded(value: object) -> str:
    return canonical_bytes(
        loads_strict(TypeAdapter(type(value)).dump_json(value, warnings="error"))
    ).decode("ascii")


def inputs() -> OriginalInputs:
    """Reuse sealed E2 operands and the original request/frame/record constructors."""
    approval = plan_cases.approval()
    spec, facts = make_spec(), plan_cases.facts(approval)
    planned = plan_dispatch(approval, spec, facts)
    assert isinstance(planned, DispatchPlan)
    request = planned.request
    wire = build_write_request(
        WriteOperation.ORDER_NEW,
        request,
        endpoint_id=row_for(request.scope.segment, WriteOperation.ORDER_NEW).endpoint_id,
        request_id="controlled-entry-models-data",
        client_id=request.client_id,
        envelope=request.envelope,
    )
    raw = encode(wire)
    dispatch = make_record(
        key=request.dispatch_key,
        scope=request.scope,
        instrument=request.key,
        family=approval.family,
        kind=OrderKind.ORDER,
        client_id=request.client_id,
        canonical_request=raw,
        request_hash=frame_sha256(wire),
        gate_request_sha256=frame_sha256(wire),
        side=request.side,
        quantity=request.quantity,
        reduce_only=request.reduce_only,
        origin=GateOrigin.MANUAL,
    )
    origin: dict[str, object] = {
        "format": ORIGIN_V1,
        "approval_json": encoded(approval),
        "spec_json": encoded(spec),
        "facts_json": encoded(facts),
        "request_json": encoded(request),
        "record_json": canonical_bytes(dispatch.body()).decode("ascii"),
    }
    return OriginalInputs(approval, spec, facts, request, dispatch, origin)
