"""RC9.1/AMEND5 scheduled faults preserve sent/unknown/refused distinctions."""

import asyncio
from decimal import Decimal

import pytest

from tests.unit.sim import NOW, frame, order, simulation
from trader.adapters.sim.exchange import SimExchange, SimWriteStatus
from trader.adapters.sim.scripts import AFTER_EXECUTION, Fault, FaultKind
from trader_domain.exchange_models import AlgoStatus, Side, TimeInForce
from trader_domain.guard_wire import GuardCode, NotReadyReason, RefusalKind
from trader_domain.outcomes import ClassifiedWriteOutcome, OutcomeClass
from trader_domain.risk_codes import RiskCode
from trader_domain.user_events import AlgoEvent, ListenKeyExpired, StreamState
from trader_domain.venue_models import AlgoRequest, AlgoType, RespType, StpMode, WorkingType
from trader_domain.venue_ports import DispatchToken

D = Decimal
DEADLINE = 10**15


@pytest.mark.parametrize("kind", sorted(AFTER_EXECUTION, key=str))
def test_sent_unknown_fault_keeps_exact_native_fill_and_never_retries(kind: FaultKind) -> None:
    async def scenario() -> None:
        exchange, p = simulation(faults=(Fault(kind, "submit_order", 0, None),))
        req = order(p)
        answer = await exchange.submit_order(
            DispatchToken(req.dispatch_key), req, deadline_ns=DEADLINE
        )
        assert answer.outcome.outcome_class is OutcomeClass.INDETERMINATE
        assert answer.snapshot is None
        assert len(exchange.cores[p.key].fills) == 1
        found = await exchange.order_by_client_id(p.key, req.client_id, deadline_ns=DEADLINE)
        assert found.snapshot is not None
        assert found.snapshot.executed_quantity == 1
        assert len(exchange.log) == 1
        assert exchange.log[0].executed

    asyncio.run(scenario())


@pytest.mark.parametrize(
    ("kind", "expected"),
    [
        (FaultKind.CONNECT_FAIL, OutcomeClass.NOT_SENT),
        (FaultKind.REFUSE_503, OutcomeClass.RETRYABLE_FAILURE),
        (FaultKind.REFUSE_1008, OutcomeClass.RETRYABLE_FAILURE),
        (FaultKind.REFUSE_1001, OutcomeClass.RETRYABLE_FAILURE),
        (FaultKind.RATE_429, OutcomeClass.RATE_LIMITED),
        (FaultKind.BAN_418, OutcomeClass.RATE_LIMITED),
        (FaultKind.SYMBOL_RESTRICT, OutcomeClass.REJECTED),
        (FaultKind.PERMISSION_FLIP, OutcomeClass.AUTH_OR_CLOCK),
        (FaultKind.GATE_DOWN, OutcomeClass.NOT_SENT),
        (FaultKind.CLOCK_SKEW, OutcomeClass.AUTH_OR_CLOCK),
        (FaultKind.NOT_READY_CLOCK, OutcomeClass.NOT_SENT),
    ],
)
def test_unsent_fault_has_no_native_order_or_fill(kind: FaultKind, expected: OutcomeClass) -> None:
    async def scenario() -> None:
        exchange, p = simulation(faults=(Fault(kind, "submit_order", 125, None),))
        req = order(p)
        answer = await exchange.submit_order(
            DispatchToken(req.dispatch_key), req, deadline_ns=DEADLINE
        )
        assert answer.outcome.outcome_class is expected
        assert answer.snapshot is None
        assert not exchange.cores[p.key].orders
        assert not exchange.cores[p.key].fills
        assert not exchange.log[0].executed
        if kind is FaultKind.NOT_READY_CLOCK:
            assert isinstance(answer.outcome, ClassifiedWriteOutcome)
            assert answer.outcome.not_ready is NotReadyReason.CLOCK
            assert answer.outcome.reason_code is None
            assert not answer.outcome.clock_resync_required
        elif kind is FaultKind.CLOCK_SKEW:
            assert isinstance(answer.outcome, ClassifiedWriteOutcome)
            assert answer.outcome.exchange_code == -1021
            assert answer.outcome.not_ready is None
            assert answer.outcome.clock_resync_required

    asyncio.run(scenario())


def test_gate_refusal_retains_exact_public_code_and_kind() -> None:
    async def scenario() -> None:
        exchange, p = simulation(
            faults=(Fault(FaultKind.GATE_REFUSED, "submit_order", 0, GuardCode.LEVERAGE),)
        )
        req = order(p)
        answer = await exchange.submit_order(
            DispatchToken(req.dispatch_key), req, deadline_ns=DEADLINE
        )
        assert isinstance(answer.outcome, ClassifiedWriteOutcome)
        assert answer.outcome.guard_code is GuardCode.LEVERAGE
        assert answer.outcome.refusal_kind is RefusalKind.CATEGORICAL
        assert not exchange.cores[p.key].orders

    asyncio.run(scenario())


@pytest.mark.parametrize(
    "kind",
    [
        FaultKind.STREAM_DROP,
        FaultKind.STREAM_DUP,
        FaultKind.STREAM_REORDER,
        FaultKind.STREAM_DELAY,
        FaultKind.LISTENKEY_EXPIRE,
        FaultKind.DISCONNECT_24H,
    ],
)
def test_stream_fault_changes_only_observation_not_exchange_history(kind: FaultKind) -> None:
    async def scenario() -> None:
        exchange, p = simulation(faults=(Fault(kind, "events", 10, None),))
        req = order(p)
        await exchange.submit_order(DispatchToken(req.dispatch_key), req, deadline_ns=DEADLINE)
        events = [event async for event in exchange.events()]
        if kind in {FaultKind.STREAM_DROP, FaultKind.STREAM_DELAY}:
            assert events == []
        elif kind is FaultKind.LISTENKEY_EXPIRE:
            assert len(events) == 1
            assert isinstance(events[0], ListenKeyExpired)
        elif kind is FaultKind.DISCONNECT_24H:
            assert len(events) == 1
            assert isinstance(events[0], StreamState)
            assert not events[0].connected
        elif kind is FaultKind.STREAM_DUP:
            assert events
            assert all(events[index] == events[index + 1] for index in range(0, len(events), 2))
        else:
            assert events
            assert events[-1].kind == "ORDER_TRADE_UPDATE"
        assert len(exchange.cores[p.key].fills) == 1
        if kind is FaultKind.STREAM_DELAY:
            exchange.clock.advance_ns(10)
            assert [event async for event in exchange.events()]

    asyncio.run(scenario())


def test_query_lag_is_absence_observation_and_not_exchange_deletion() -> None:
    async def scenario() -> None:
        exchange, p = simulation(
            faults=(Fault(FaultKind.QUERY_LAG, "order_by_client_id", 0, None),)
        )
        req = order(p)
        await exchange.submit_order(DispatchToken(req.dispatch_key), req, deadline_ns=DEADLINE)
        lag = await exchange.order_by_client_id(p.key, req.client_id, deadline_ns=DEADLINE)
        assert lag.snapshot is None
        # Binance -2013 "Order does not exist" is E1 STATE_CONFLICT, the not-found form.
        assert lag.outcome.outcome_class is OutcomeClass.STATE_CONFLICT
        assert lag.outcome.exchange_code == -2013
        visible = await exchange.order_by_client_id(p.key, req.client_id, deadline_ns=DEADLINE)
        assert visible.snapshot is not None
        assert visible.snapshot.executed_quantity == 1
        assert len(exchange.cores[p.key].fills) == 1

    asyncio.run(scenario())


def test_lost_response_does_not_reveal_even_an_actual_matching_refusal() -> None:
    async def scenario() -> None:
        exchange, p = simulation(faults=(Fault(FaultKind.DROP_RESPONSE, "submit_order", 0, None),))
        req = order(p, price="101", tif=TimeInForce.GTX)
        answer = await exchange.submit_order(
            DispatchToken(req.dispatch_key), req, deadline_ns=DEADLINE
        )
        assert answer.outcome.outcome_class is OutcomeClass.INDETERMINATE
        assert answer.snapshot is None
        assert not exchange.log[0].executed
        assert not exchange.cores[p.key].fills

    asyncio.run(scenario())


async def _submit(faults: tuple[Fault, ...]) -> tuple[ClassifiedWriteOutcome, SimExchange, str]:
    exchange, p = simulation(faults=faults)
    req = order(p)
    answer = await exchange.submit_order(DispatchToken(req.dispatch_key), req, deadline_ns=DEADLINE)
    assert isinstance(answer.outcome, ClassifiedWriteOutcome)
    assert answer.snapshot is None
    return answer.outcome, exchange, req.client_id


def test_gate_race_refusal_is_e1_gate_race_with_its_retry_delay() -> None:
    async def scenario() -> None:
        outcome, exchange, _ = await _submit(
            (Fault(FaultKind.GATE_REFUSED, "submit_order", 1500, GuardCode.RATE),)
        )
        # AMEND5/E1: REFUSED(GUARD.RATE) is NOT_SENT, rule write:gate_race, no catalogue
        # reason, and carries retry_after_ms so E11 can retry a PROTECT/CLOSE once.
        assert outcome.outcome_class is OutcomeClass.NOT_SENT
        assert outcome.rule == "write:gate_race"
        assert outcome.reason_code is None
        assert outcome.guard_code is GuardCode.RATE
        assert outcome.refusal_kind is RefusalKind.RACE
        assert outcome.retry_after_ms == 1500
        assert outcome.retry_after_s is None
        assert not exchange.cores[exchange.settings.profiles[0].key].orders

    asyncio.run(scenario())


def test_categorical_gate_refusal_is_e1_gate_refused_and_has_no_delay() -> None:
    async def scenario() -> None:
        outcome, _, _ = await _submit(
            (Fault(FaultKind.GATE_REFUSED, "submit_order", 0, GuardCode.LEVERAGE),)
        )
        assert outcome.outcome_class is OutcomeClass.NOT_SENT
        assert outcome.rule == "write:gate_refused"
        assert outcome.reason_code is RiskCode.GATE_REFUSED
        assert outcome.retry_after_ms is None

    asyncio.run(scenario())
    with pytest.raises(ValueError, match="categorical"):
        Fault(FaultKind.GATE_REFUSED, "submit_order", 1, GuardCode.LEVERAGE)


@pytest.mark.parametrize(("kind", "status"), [(FaultKind.RATE_429, 429), (FaultKind.BAN_418, 418)])
def test_rate_answers_carry_retry_after_seconds_for_the_rate_governor(
    kind: FaultKind, status: int
) -> None:
    async def scenario() -> None:
        outcome, _, _ = await _submit((Fault(kind, "submit_order", 7, None),))
        assert outcome.outcome_class is OutcomeClass.RATE_LIMITED
        assert outcome.rule == "write:rate_limited"
        assert outcome.http_status == status
        assert outcome.exchange_code == -1003
        assert outcome.retry_after_s == 7
        assert outcome.retry_after_ms is None
        assert outcome.stop_all_requests is (status == 418)
        exchange, p = simulation(faults=(Fault(kind, "positions", 9, None),))
        read = await exchange.positions(p.key, deadline_ns=DEADLINE)
        assert read.outcome.outcome_class is OutcomeClass.RATE_LIMITED
        assert read.outcome.retry_after_s == 9

    asyncio.run(scenario())


def test_connect_fault_is_e1_not_sent() -> None:
    async def scenario() -> None:
        outcome, _, _ = await _submit((Fault(FaultKind.CONNECT_FAIL, "submit_order", 0, None),))
        assert outcome.outcome_class is OutcomeClass.NOT_SENT
        assert outcome.rule == "write:connect"

    asyncio.run(scenario())


@pytest.mark.parametrize(
    ("kind", "expected"),
    [
        (FaultKind.GATE_REFUSED, SimWriteStatus.NEVER_SENT),
        (FaultKind.GATE_DOWN, SimWriteStatus.NEVER_SENT),
        (FaultKind.NOT_READY_CLOCK, SimWriteStatus.NEVER_SENT),
        (FaultKind.CONNECT_FAIL, SimWriteStatus.NEVER_SENT),
        (FaultKind.RATE_429, SimWriteStatus.SENT),
        (FaultKind.DROP_RESPONSE, SimWriteStatus.SENT),
        (FaultKind.WRITE_UNKNOWN, SimWriteStatus.SENT),
        (None, SimWriteStatus.SENT),
    ],
)
def test_write_status_answers_never_sent_sent_and_unknown(
    kind: FaultKind | None, expected: SimWriteStatus
) -> None:
    async def scenario() -> None:
        faults: tuple[Fault, ...] = ()
        if kind is not None:
            guard = GuardCode.LEVERAGE if kind is FaultKind.GATE_REFUSED else None
            faults = (Fault(kind, "submit_order", 0, guard),)
        faults = (*faults, Fault(FaultKind.WRITE_UNKNOWN, "write_status", 0, None))
        exchange, p = simulation(faults=faults)
        req = order(p)
        # The scheduled write.status fault answers UNKNOWN once, for any client id.
        assert exchange.write_status(req.client_id) is SimWriteStatus.UNKNOWN
        assert exchange.write_status(req.client_id) is SimWriteStatus.NEVER_SENT
        answer = await exchange.submit_order(
            DispatchToken(req.dispatch_key), req, deadline_ns=DEADLINE
        )
        assert exchange.write_status(req.client_id) is expected
        if answer.outcome.outcome_class is OutcomeClass.INDETERMINATE:
            # SENT resolves an INDETERMINATE write by classifying the venue's own record.
            found = await exchange.order_by_client_id(p.key, req.client_id, deadline_ns=DEADLINE)
            assert found.snapshot is not None
        if expected is SimWriteStatus.NEVER_SENT:
            assert answer.outcome.outcome_class is OutcomeClass.NOT_SENT
            assert not exchange.cores[p.key].orders
        assert exchange.write_status(order(p, serial=2).client_id) is SimWriteStatus.NEVER_SENT

    asyncio.run(scenario())


def test_fault_script_refuses_misplaced_algo_reject_and_write_status_faults() -> None:
    with pytest.raises(ValueError, match="ALGO_REJECT"):
        Fault(FaultKind.ALGO_REJECT, "submit_order", 0, None)
    with pytest.raises(ValueError, match=r"write\.status"):
        Fault(FaultKind.DROP_RESPONSE, "write_status", 0, None)


def test_algo_reject_is_accepted_then_rejected_at_its_trigger() -> None:
    async def scenario() -> None:
        exchange, p = simulation(faults=(Fault(FaultKind.ALGO_REJECT, "submit_algo", 0, None),))
        entry = order(p)
        await exchange.submit_order(DispatchToken(entry.dispatch_key), entry, deadline_ns=DEADLINE)
        base = order(p, serial=2)
        stop = AlgoRequest(
            scope=base.scope,
            key=p.key,
            dispatch_key=base.dispatch_key,
            envelope=None,
            client_id=base.client_id,
            side=Side.SELL,
            stp=StpMode.NONE,
            resp_type=RespType.RESULT,
            algo_type=AlgoType.STOP_MARKET,
            quantity=None,
            trigger_price=D(95),
            limit_price=None,
            tif=None,
            good_till_date_ms=None,
            working_type=WorkingType.MARK_PRICE,
            reduce_only=False,
            close_position=True,
            price_protect=False,
            callback_rate=None,
            activation_price=None,
        )
        placed = await exchange.submit_algo(
            DispatchToken(stop.dispatch_key), stop, deadline_ns=DEADLINE
        )
        # FakeBinance ALGO_REJECT: the placement is accepted; the trigger is refused.
        assert placed.outcome.outcome_class is OutcomeClass.ACCEPTED
        assert placed.snapshot is not None
        assert placed.snapshot.status is AlgoStatus.NEW
        exchange.observe(
            p.key,
            frame(sequence=2, now=NOW + 1, mark="94", contract="94", bids=(("93", "9"),)),
        )
        found = await exchange.algo_by_client_id(p.key, stop.client_id, deadline_ns=DEADLINE)
        assert found.snapshot is not None
        assert found.snapshot.status is AlgoStatus.REJECTED
        assert found.snapshot.child_order_id is None
        assert exchange.cores[p.key].quantity == 1
        events = [event async for event in exchange.events() if isinstance(event, AlgoEvent)]
        assert [event.status for event in events] == [AlgoStatus.NEW, AlgoStatus.REJECTED]

    asyncio.run(scenario())
