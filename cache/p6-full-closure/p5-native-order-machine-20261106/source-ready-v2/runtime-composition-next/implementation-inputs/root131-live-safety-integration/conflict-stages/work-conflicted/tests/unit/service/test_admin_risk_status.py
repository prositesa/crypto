<<<<<<< HEAD
"""Typed detached RiskState DATA only, with real Store no-write controls; no engine proof.

Ported from PR97 (head b8d3827ad503f953f129b3a42e1ff7b34f690a8e; same projection in PR83
f194f8482). The source port is asynchronous: a synchronous source would wait on the Core
event loop where the read's own wait cannot end it (PR87/PR97 review).
"""
=======
"""Typed detached RiskState DATA only, with real Store no-write controls; no engine proof."""
>>>>>>> 8bc0a96ed397ee34605542d6b701c1c892122429

import asyncio
from decimal import Decimal
from typing import cast

import pytest

<<<<<<< HEAD
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.store.conftest import clock as clock  # noqa: PLC0414 - fixture registration
from tests.unit.store.conftest import data_dir as data_dir  # noqa: PLC0414 - fixture registration
from tests.unit.store.e4_support import owner as owner  # noqa: PLC0414 - fixture registration
from tests.unit.store.support import timeout_s
from trader.store.audit_db import AuditIntegrityError, AuditLog
from trader.store.repos.admin import AdminReadError
from trader.store.writer_thread import WriterThread
from trader.sys.service.admin_reads import RiskReadPort, StoreAdminReads
=======
from tests.unit.store.conftest import clock as clock  # noqa: PLC0414 - fixture registration
from tests.unit.store.conftest import data_dir as data_dir  # noqa: PLC0414 - fixture registration
from tests.unit.store.e4_support import owner as owner  # noqa: PLC0414 - fixture registration
from trader.store.audit_db import AuditLog
from trader.store.writer_thread import WriterThread
from trader.sys.service.admin_reads import StoreAdminReads
>>>>>>> 8bc0a96ed397ee34605542d6b701c1c892122429
from trader_domain.admin_wire import MAX_ROWS, RiskStatusRequest
from trader_domain.risk_book import RiskScope
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_state import RiskState
from trader_domain.venues import VenueId

<<<<<<< HEAD
WAIT_MS = FUNCTIONAL_JOURNAL_WAIT_MS  # Functional rigs: the read wait is not the subject.

=======
>>>>>>> 8bc0a96ed397ee34605542d6b701c1c892122429

class ActualStates:
    """Typed state DATA; never inferred from Store or a default health flag."""

    def __init__(self, states: tuple[RiskState, ...] | None) -> None:
        self.current = states

<<<<<<< HEAD
    async def states(self) -> tuple[RiskState, ...] | None:
=======
    def states(self) -> tuple[RiskState, ...] | None:
>>>>>>> 8bc0a96ed397ee34605542d6b701c1c892122429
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
<<<<<<< HEAD
    adapter = StoreAdminReads(owner, timeout_ms=WAIT_MS, risk=source)
=======
    adapter = StoreAdminReads(owner, timeout_ms=500, risk=source)
>>>>>>> 8bc0a96ed397ee34605542d6b701c1c892122429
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
<<<<<<< HEAD
    assert asyncio.run(StoreAdminReads(owner, timeout_ms=WAIT_MS).read(_message())) is None
=======
    assert asyncio.run(StoreAdminReads(owner, timeout_ms=500).read(_message())) is None
>>>>>>> 8bc0a96ed397ee34605542d6b701c1c892122429
    assert _changes(owner) == before


def test_distinct_native_scopes_survive_and_duplicate_scope_refuses(owner: WriterThread) -> None:
    aggregate = _state(owner)
    venue = _state(owner, RiskScope.of_venue(VenueId.BINANCE))
    source = ActualStates((aggregate, venue))
    before = _changes(owner)
<<<<<<< HEAD
    adapter = StoreAdminReads(owner, timeout_ms=WAIT_MS, risk=source)
=======
    adapter = StoreAdminReads(owner, timeout_ms=500, risk=source)
>>>>>>> 8bc0a96ed397ee34605542d6b701c1c892122429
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
<<<<<<< HEAD
    adapter = StoreAdminReads(owner, timeout_ms=WAIT_MS, risk=source)
    assert asyncio.run(adapter.read(_message())) is None
=======
    assert asyncio.run(StoreAdminReads(owner, timeout_ms=500, risk=source).read(_message())) is None
>>>>>>> 8bc0a96ed397ee34605542d6b701c1c892122429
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
<<<<<<< HEAD
    adapter = StoreAdminReads(owner, timeout_ms=WAIT_MS, risk=ActualStates((unsafe,)))
=======
    adapter = StoreAdminReads(owner, timeout_ms=500, risk=ActualStates((unsafe,)))
>>>>>>> 8bc0a96ed397ee34605542d6b701c1c892122429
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
<<<<<<< HEAD
    adapter = StoreAdminReads(owner, timeout_ms=WAIT_MS, risk=ActualStates((unsafe,)))
    assert asyncio.run(adapter.read(_message())) is None
    assert _changes(owner) == before


class SynchronousStates:
    """The pre-review port shape: its waits would run on the Core event loop."""

    def states(self) -> tuple[RiskState, ...] | None:
        raise AssertionError("a synchronous source is refused before any read")


@pytest.mark.parametrize("source", [SynchronousStates(), object()])
def test_synchronous_or_untyped_source_is_refused_at_composition(
    owner: WriterThread, source: object
) -> None:
    with pytest.raises(AdminReadError, match=r"^ADMIN_RISK_OWNER_REQUIRED$"):
        StoreAdminReads(owner, timeout_ms=WAIT_MS, risk=cast("RiskReadPort", source))


class StalledStates:
    """An owner that never answers; it only awaits (never blocks the loop thread)."""

    def __init__(self) -> None:
        self.entered = asyncio.Event()
        self.cancelled = False

    async def states(self) -> tuple[RiskState, ...] | None:
        self.entered.set()
        try:
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            self.cancelled = True
            raise
        raise AssertionError("never answered")


def test_read_wait_ends_a_stalled_source_while_the_loop_keeps_running(
    owner: WriterThread,
) -> None:
    source = StalledStates()
    # The read wait IS this test's subject: a small explicit budget, a deterministic stall.
    adapter = StoreAdminReads(owner, timeout_ms=50, risk=source)
    before = _changes(owner)

    async def scenario() -> int:
        pending = asyncio.create_task(adapter.read(_message()))
        ticks = 0
        async with asyncio.timeout(timeout_s()):
            await source.entered.wait()
            while not pending.done():
                ticks += 1  # Other loop work keeps running during the read's wait.
                await asyncio.sleep(0)
        assert await pending is None
        return ticks

    assert asyncio.run(scenario()) > 0
    assert source.cancelled is True
    assert _changes(owner) == before


class DamagedStates:
    async def states(self) -> tuple[RiskState, ...] | None:
        raise AuditIntegrityError("ADMIN_RISK_PUBLICATION_BYTES_CHANGED")


def test_integrity_failure_is_unavailable_and_reported_with_closed_verb(
    owner: WriterThread,
) -> None:
    seen: list[str] = []
    before = _changes(owner)
    adapter = StoreAdminReads(
        owner, timeout_ms=WAIT_MS, risk=DamagedStates(), integrity=seen.append
    )
    assert asyncio.run(adapter.read(_message())) is None
    assert seen == ["risk.status"]
    assert _changes(owner) == before
=======
    adapter = StoreAdminReads(owner, timeout_ms=500, risk=ActualStates((unsafe,)))
    assert asyncio.run(adapter.read(_message())) is None
    assert _changes(owner) == before
>>>>>>> 8bc0a96ed397ee34605542d6b701c1c892122429
