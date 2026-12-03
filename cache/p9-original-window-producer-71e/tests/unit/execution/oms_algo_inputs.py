"""Exact native conditional-order fixture inputs; original field checks and payloads stay intact."""

from decimal import Decimal
from typing import cast

from trader_domain import exec_machine as machine
from trader_domain import user_events as ue
from trader_domain import venue_models as vm
from trader_domain.contract_family import ContractFamily, ContractVenue
from trader_domain.exchange_models import (
    AlgoStatus,
    OrderType,
    PositionSide,
    Side,
    TimeInForce,
    WorkingType,
)
from trader_domain.exec_ids import DispatchKey, DispatchPurpose, Ownership
from trader_domain.outcomes import classify_read_outcome
from trader_domain.risk_intent import RiskBook
from trader_domain.user_events import AlgoEvent, EventStamp
from trader_domain.venue_models import VenueScope
from trader_domain.venues import InstrumentKey, venue_of

D = Decimal
ZERO = D(0)
TWO = D(2)
TEN = D(10)
S = machine.AlgoState
E = machine.AlgoEffectKind
R = machine.EvidenceSource
NOW = 10 * machine.NS_PER_SECOND
DEADLINE = NOW + 5 * machine.NS_PER_SECOND
STALL = 3 * machine.NS_PER_SECOND
CID = "stpL00" + "0" * 26
ENTRY = "entL00" + "1" * 26
ALGO_ID = "000-algo"
CHILD_ID = "000-engine"


def stamp(segment: ContractVenue = ContractVenue.USD_M, *, local: bool = False) -> ue.EventStamp:
    return ue.EventStamp(
        scope=VenueScope(book=RiskBook.LIVE, venue_id=venue_of(segment), segment=segment),
        received_mono_ns=9_000_001,
        received_utc_ns=1_700_000_000_000_000_003,
        event_time_ms=None if local else 1568879465651,
        transaction_time_ms=None if local else 1568879465650,
    )


def algo_values() -> dict[str, object]:
    """UM documentation's conditional/child split; no CM delivery assertion."""
    return {
        "kind": "ALGO_UPDATE",
        "stamp": stamp(),
        "key": InstrumentKey(ContractVenue.USD_M, "BTCUSDT"),
        "algo_id": "00021487106",
        "client_algo_id": "documentation-algo",
        "status": AlgoStatus.NEW,
        "exchange_status": "NEW",
        "rejection_reason_raw": None,
        "algo_type_raw": "CONDITIONAL",
        "order_type": OrderType.STOP_MARKET,
        "side": Side.SELL,
        "position_side": PositionSide.BOTH,
        "tif": TimeInForce.GTC,
        "quantity": D("0.001"),
        "child_order_id": None,
        "actual_average_price": D("0"),
        "actual_quantity": D("0"),
        "actual_order_type_raw": None,
        "trigger_price": D("9000"),
        "order_price": D("0"),
        "working_type": WorkingType.MARK_PRICE,
        "reduce_only": False,
        "close_position": True,
        "price_protect": False,
        "activated": False,
        "trigger_time_ms": None,
        "good_till_date_ms": 0,
        "stp_raw": "EXPIRE_MAKER",
        "price_match_raw": "NONE",
    }


def record(
    state: machine.AlgoState | None = S.SENT,
    *,
    segment: ContractVenue = ContractVenue.USD_M,
    whole: bool = True,
    **changes: object,
) -> machine.AlgoRecord:
    scope = vm.VenueScope(book=RiskBook.LIVE, venue_id=venue_of(segment), segment=segment)
    request = vm.AlgoRequest(
        scope=scope,
        key=InstrumentKey(segment, "BTCUSDT"),
        dispatch_key=DispatchKey("ti_" + "0" * 26, DispatchPurpose.PROTECT_STOP, 0, 0),
        envelope=None,
        client_id=CID,
        side=Side.SELL,
        stp=vm.StpMode.EXPIRE_MAKER,
        resp_type=vm.RespType.ACK,
        algo_type=vm.AlgoType.STOP_MARKET,
        quantity=None if whole else D(2),
        trigger_price=D(90),
        limit_price=None,
        tif=None,
        good_till_date_ms=None,
        working_type=vm.WorkingType.MARK_PRICE,
        reduce_only=not whole,
        close_position=whole,
        price_protect=False,
        callback_rate=None,
        activation_price=None,
    )
    original = machine.AlgoRecord(
        request=request,
        family=ContractFamily.CRYPTO_PERPETUAL,
        protection_deadline_mono_ns=DEADLINE,
        trigger_stall_ns=STALL,
        settle_window_ns=machine.NS_PER_SECOND,
        entry_client_id=ENTRY,
        state=state,
        algo_id=ALGO_ID if state in {S.ACKED, S.TRIGGERED} else None,
        child_order_id=CHILD_ID if state is S.TRIGGERED else None,
        sent_mono_ns=NOW - 1 if state not in {None, S.CREATED} else None,
    )
    return _record_with(original, changes)


def _record_with(own: machine.AlgoRecord, changes: dict[str, object]) -> machine.AlgoRecord:
    values: dict[str, object] = {name: getattr(own, name) for name in own.__dataclass_fields__}
    values.update(changes)
    return machine.AlgoRecord(
        request=cast("vm.AlgoRequest", values["request"]),
        family=cast("ContractFamily", values["family"]),
        protection_deadline_mono_ns=cast("int", values["protection_deadline_mono_ns"]),
        trigger_stall_ns=cast("int", values["trigger_stall_ns"]),
        settle_window_ns=cast("int", values["settle_window_ns"]),
        entry_client_id=cast("str | None", values["entry_client_id"]),
        state=cast("machine.AlgoState | None", values["state"]),
        algo_id=cast("str | None", values["algo_id"]),
        child_order_id=cast("str | None", values["child_order_id"]),
        pending_op=cast("machine.PendingOp", values["pending_op"]),
        sent_mono_ns=cast("int | None", values["sent_mono_ns"]),
        last_source=cast("machine.EvidenceSource | None", values["last_source"]),
        last_timed_source=cast("machine.EvidenceSource | None", values["last_timed_source"]),
        last_exchange_ms=cast("int | None", values["last_exchange_ms"]),
        last_observed_mono_ns=cast("int | None", values["last_observed_mono_ns"]),
        verification_due_mono_ns=cast("int | None", values["verification_due_mono_ns"]),
        triggering_since_mono_ns=cast("int | None", values["triggering_since_mono_ns"]),
        cancel_read_due_mono_ns=cast("int | None", values["cancel_read_due_mono_ns"]),
        expired_observed_mono_ns=cast("int | None", values["expired_observed_mono_ns"]),
        rejection_reason_raw=cast("str | None", values["rejection_reason_raw"]),
        engine_cumulative_quantity=cast("Decimal", values["engine_cumulative_quantity"]),
        engine_last_source=cast("machine.EvidenceSource | None", values["engine_last_source"]),
        engine_last_exchange_ms=cast("int | None", values["engine_last_exchange_ms"]),
        engine_last_observed_mono_ns=cast("int | None", values["engine_last_observed_mono_ns"]),
        position=cast("vm.VenuePosition | None", values["position"]),
        position_observed_mono_ns=cast("int | None", values["position_observed_mono_ns"]),
    )


def observation(
    own: machine.AlgoRecord,
    status: AlgoStatus = AlgoStatus.NEW,
    *,
    source: machine.EvidenceSource = R.QUERY,
    observed: int = NOW,
    child: str | None = None,
    update_ms: int | None = 1000,
    position: machine.ReadObservation[vm.VenuePosition] | None = None,
) -> machine.AlgoEvidence:
    common = (source, own.scope, own.key, own.family, own.client_id, observed)
    if source is R.STREAM:
        stamp = EventStamp(
            scope=own.scope,
            received_mono_ns=observed,
            received_utc_ns=0,
            event_time_ms=999_999,
            transaction_time_ms=888_888,
        )
        event = AlgoEvent.model_validate(
            {
                **algo_values(),
                "stamp": stamp,
                "key": own.key,
                "algo_id": ALGO_ID,
                "client_algo_id": own.client_id,
                "status": status,
                "exchange_status": status.value,
                "child_order_id": child,
                "trigger_time_ms": 777_777,
                "rejection_reason_raw": None,
            }
        )
        return machine.AlgoEvidence(*common, event=event, position=position)
    row = vm.VenueAlgo(
        scope=own.scope,
        key=own.key,
        family=own.family,
        algo_id=ALGO_ID,
        client_id=own.client_id,
        child_order_id=child,
        side=Side.SELL,
        algo_type=vm.AlgoType.STOP_MARKET,
        status=status,
        quantity=own.request.quantity,
        trigger_price=D(90),
        limit_price=None,
        tif=None,
        good_till_date_ms=None,
        working_type=WorkingType.MARK_PRICE,
        reduce_only=own.request.reduce_only,
        close_position=own.request.close_position,
        update_time_ms=update_ms,
        ownership=Ownership.OWN,
    )
    return machine.AlgoEvidence(
        *common,
        result=vm.VenueResult(classify_read_outcome(http_status=200), row),
        position=position,
    )
