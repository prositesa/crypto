"""Typed detached RiskState DATA only, with real Store no-write controls; no engine proof."""

import asyncio
from decimal import Decimal
from typing import cast

import pytest

from tests.unit.store.conftest import clock as clock  # noqa: PLC0414 - fixture registration
from tests.unit.store.conftest import data_dir as data_dir  # noqa: PLC0414 - fixture registration
from tests.unit.store.e4_support import owner as owner  # noqa: PLC0414 - fixture registration
from trader.store.audit_db import AuditLog
from trader.store.writer_thread import WriterThread
from trader.sys.service.admin_reads import StoreAdminReads
from trader_domain.admin_wire import MAX_ROWS, RiskStatusRequest
from trader_domain.risk_book import RiskScope
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_state import RiskState
from trader_domain.venues import VenueId


class ActualStates:
    """Typed state DATA; never inferred from Store or a default health flag."""

    def __init__(self, states: tuple[RiskState, ...] | None) -> None:
        self.current = states

    def states(self) -> tuple[RiskState, ...] | None:
        return self.current


def _message() -> RiskStatusRequest:
    return RiskStatusRequest(v=1, request_id="risk-DATA", verb="risk.status")


def _changes(owner: WriterThread) -> tuple[object, ...]:
    return owner.call(
        lambda writer: (
            writer.query("SELECT total_changes()"),
            AuditLog(writer, owner.clock).head(),
            writer.query("SELECT COUNT(*) FROM event_outbox"),
        )
    )


def _state(owner: WriterThread, scope: RiskScope | None = None) -> RiskState:
    return RiskState.start(
        book=RiskBook.LIVE,
        scope=RiskScope.aggregate() if scope is None else scope,
        equity=Decimal(100),
        durable=True,
        now_ns=owner.clock.now_utc_ns(),
    )


def test_actual_unrestored_facts_are_not_rebuilt_or_claimed_ready(owner: WriterThread) -> None:
    state = _state(owner)
    source = ActualStates((state,))
    adapter = StoreAdminReads(owner, timeout_ms=500, risk=source)
    before = _changes(owner)
    working = state.working
    result = asyncio.run(adapter.read(_message()))
    assert result is not None
    assert result.as_of_utc_ns == owner.clock.now_utc_ns()
    assert dict(result.rows[0]) == {
        "book": "LIVE",
        "scope": "AGGREGATE",
        "venue_id": None,
        "durable": True,
        "status": "UNRESTORED",
        "day_latched": False,
        "trip_count": 0,
        "last_observed_ns": state.last_observed_ns,
    }
    assert state.working is working
    assert _changes(owner) == before
    source.current = None
    assert asyncio.run(adapter.read(_message())) is None
    assert asyncio.run(StoreAdminReads(owner, timeout_ms=500).read(_message())) is None
    assert _changes(owner) == before


def test_distinct_native_scopes_survive_and_duplicate_scope_refuses(owner: WriterThread) -> None:
    aggregate = _state(owner)
    venue = _state(owner, RiskScope.of_venue(VenueId.BINANCE))
    source = ActualStates((aggregate, venue))
    before = _changes(owner)
    adapter = StoreAdminReads(owner, timeout_ms=500, risk=source)
    result = asyncio.run(adapter.read(_message()))
    assert result is not None
    assert [(dict(row)["scope"], dict(row)["venue_id"]) for row in result.rows] == [
        ("AGGREGATE", None),
        ("VENUE", "BINANCE"),
    ]
    source.current = (aggregate, aggregate)
    assert asyncio.run(adapter.read(_message())) is None
    assert _changes(owner) == before


@pytest.mark.parametrize("kind", ["empty", "over-bound", "list"])
def test_unknown_or_unbounded_collection_is_unavailable(owner: WriterThread, kind: str) -> None:
    state = _state(owner)
    values: object = () if kind == "empty" else (state,) * (MAX_ROWS + 1)
    if kind == "list":
        values = [state]
    source = ActualStates(cast("tuple[RiskState, ...]", values))
    before = _changes(owner)
    assert asyncio.run(StoreAdminReads(owner, timeout_ms=500, risk=source).read(_message())) is None
    assert _changes(owner) == before


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("book", "LIVE"),
        ("scope", "AGGREGATE"),
        ("durable", "false"),
        ("status", "UNRESTORED"),
        ("day", "day"),
        ("trips", []),
        ("trips", (True,)),
        ("last_observed_ns", True),
        ("last_observed_ns", -1),
    ],
)
def test_unsafe_exposed_fact_refuses_without_rebuilding_working_limits(
    owner: WriterThread,
    field: str,
    value: object,
) -> None:
    unsafe = _state(owner).model_copy(update={field: value})
    working = unsafe.working
    before = _changes(owner)
    adapter = StoreAdminReads(owner, timeout_ms=500, risk=ActualStates((unsafe,)))
    assert asyncio.run(adapter.read(_message())) is None
    assert unsafe.working is working
    assert _changes(owner) == before


@pytest.mark.parametrize(
    "field",
    [
        "book",
        "scope",
        "durable",
        "status",
        "day",
        "trips",
        "last_observed_ns",
    ],
)
def test_missing_native_fact_is_unavailable_without_raw_error(
    owner: WriterThread,
    field: str,
) -> None:
    unsafe = _state(owner).model_copy()
    del unsafe.__dict__[field]  # Invalid detached DATA, outside every product writer.
    before = _changes(owner)
    adapter = StoreAdminReads(owner, timeout_ms=500, risk=ActualStates((unsafe,)))
    assert asyncio.run(adapter.read(_message())) is None
    assert _changes(owner) == before
