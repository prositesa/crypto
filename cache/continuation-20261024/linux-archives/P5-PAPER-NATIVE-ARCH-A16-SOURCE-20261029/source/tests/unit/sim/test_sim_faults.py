"""RC9.1/AMEND5 scheduled faults preserve sent/unknown/refused distinctions."""

import asyncio

import pytest

from tests.unit.sim import order, simulation
from trader.adapters.sim.scripts import AFTER_EXECUTION, Fault, FaultKind
from trader_domain.exchange_models import TimeInForce
from trader_domain.guard_wire import GuardCode, NotReadyReason, RefusalKind
from trader_domain.outcomes import ClassifiedWriteOutcome, OutcomeClass
from trader_domain.user_events import ListenKeyExpired, StreamState
from trader_domain.venue_ports import DispatchToken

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
        (FaultKind.CONNECT_FAIL, OutcomeClass.RETRYABLE_FAILURE),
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
        assert lag.outcome.outcome_class is OutcomeClass.REJECTED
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
