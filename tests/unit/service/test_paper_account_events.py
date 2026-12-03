"""Actual notification owner/Clock/thread lifetimes; no Store or financial facts.

UID arguments exercise the existing rule as DATA, not an installed peer witness.
All timing/RAM values are explicit functional-test allocations, not product policy.
"""

from __future__ import annotations

import asyncio
import threading
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from trader.sys.service.paper_account_changes import (
    PaperAccountChanges,
    PaperAccountChangesClosedError,
    PaperAccountChangesFailedError,
)
from trader.sys.service.paper_account_events import (
    PaperAccountEvents,
    PaperAccountEventsUnavailableError,
    PaperAccountEventsUnknownScopeError,
)
from trader_domain.clock import NS_PER_MS, ManualClock, SystemClock
from trader_domain.contract_family import ContractVenue
from trader_domain.portal_paper_events_wire import PaperAccountSubscribeV2
from trader_domain.risk_intent import RiskBook
from trader_domain.venue_models import VenueScope
from trader_domain.venues import VenueId

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader.sys.service.paper_account_events import PaperAccountEventStream
    from trader_domain.admin_wire import AccountUpdate
    from trader_domain.clock import Clock

_WAIT_NS = FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
_WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
_SCOPE = VenueScope(book=RiskBook.PAPER, venue_id=VenueId.BINANCE, segment=ContractVenue.USD_M)
_OTHER = VenueScope(book=RiskBook.PAPER, venue_id=VenueId.BYBIT, segment=ContractVenue.BYBIT_LINEAR)
_LIVE = VenueScope(book=RiskBook.LIVE, venue_id=VenueId.BINANCE, segment=ContractVenue.USD_M)


def request() -> PaperAccountSubscribeV2:
    return PaperAccountSubscribeV2(
        v=2, request_id="paper-events-unit", verb="account.subscribe", book="PAPER", scope=_SCOPE
    )


def horizon(clock: Clock) -> int:
    return clock.monotonic_ns() + _WAIT_NS


def owners(
    clock: Clock,
    *,
    current: Callable[[], bool],
    scopes: tuple[VenueScope, ...],
) -> tuple[PaperAccountChanges, PaperAccountEvents, list[int]]:
    changes = PaperAccountChanges(
        clock, loop=asyncio.get_running_loop(), max_scopes=2, max_subscribers=2
    )
    calls: list[int] = []

    async def admitted(deadline_ns: int) -> tuple[VenueScope, ...]:
        calls.append(deadline_ns)
        return scopes

    events = PaperAccountEvents(
        changes,
        clock,
        current=current,
        admitted_scopes=admitted,
        request_wait_ns=_WAIT_NS,
        heartbeat_ns=_WAIT_NS,
        max_scopes=2,
    )
    return changes, events, calls


async def next_entered(stream: PaperAccountEventStream, entered: asyncio.Event) -> AccountUpdate:
    entered.set()
    return await stream.next()


def test_watch_precedes_ack_and_cross_thread_dirty_changes_coalesce_without_scope_reads() -> None:
    async def scenario() -> None:
        clock = ManualClock(71, 1)
        changes, events, calls = owners(clock, current=lambda: True, scopes=(_SCOPE,))
        async with events.open(1002, request(), deadline_ns=horizon(clock)) as stream:

            def changed_many() -> None:
                for _ in range(8):
                    changes.changed(_SCOPE)

            worker = threading.Thread(target=changed_many)
            worker.start()
            worker.join(_WAIT_S)
            assert not worker.is_alive()
            ack = await stream.next()
            assert (ack.v, ack.seq, ack.request_id, ack.as_of_utc_ns) == (
                1,
                0,
                "paper-events-unit",
                71,
            )
            assert ack.rows == (
                (
                    ("book", "PAPER"),
                    ("venue_id", "BINANCE"),
                    ("segment", "USD_M"),
                    ("generation", 0),
                ),
            )
            clock.advance_ns(1)
            update = await stream.next()
            assert (update.seq, update.as_of_utc_ns) == (1, 72)
            assert dict(update.rows[0]) == {
                "book": "PAPER",
                "venue_id": "BINANCE",
                "segment": "USD_M",
                "generation": 8,
            }
            assert len(calls) == 1
        await events.aclose()
        # Individual feed shutdown never closes the borrowed manager.
        with changes.subscribe(_OTHER) as other:
            assert other.initial_generation == 0
        changes.close()
        await asyncio.sleep(0)

    asyncio.run(scenario())


def test_actual_timeout_is_only_empty_heartbeat_and_never_requeries_a_scope() -> None:
    async def scenario() -> None:
        clock = SystemClock()
        changes, events, calls = owners(clock, current=lambda: True, scopes=(_SCOPE,))
        async with events.open(0, request(), deadline_ns=horizon(clock)) as stream:
            await stream.next()
            beat = await stream.next()
            assert (beat.seq, beat.rows, beat.verb) == (1, (), "account.update")
            assert type(beat.as_of_utc_ns) is int
            assert beat.as_of_utc_ns >= 0
            assert len(calls) == 1
        await events.aclose()
        changes.close()
        await asyncio.sleep(0)

    asyncio.run(scenario())


def test_cancelled_wait_does_not_consume_change_or_sequence_and_concurrent_next_refuses() -> None:
    async def scenario() -> None:
        clock = SystemClock()
        changes, events, _calls = owners(clock, current=lambda: True, scopes=(_SCOPE,))
        async with events.open(0, request(), deadline_ns=horizon(clock)) as stream:
            await stream.next()
            entered = asyncio.Event()
            pending = asyncio.create_task(next_entered(stream, entered))
            await asyncio.wait_for(entered.wait(), _WAIT_S)
            with pytest.raises(RuntimeError, match="NEXT_ALREADY_ACTIVE"):
                await stream.next()
            pending.cancel()
            with pytest.raises(asyncio.CancelledError):
                await pending
            changes.changed(_SCOPE)
            update = await stream.next()
            assert update.seq == 1
            assert dict(update.rows[0])["generation"] == 1
        await events.aclose()
        changes.close()
        await asyncio.sleep(0)

    asyncio.run(scenario())


@pytest.mark.parametrize("uid", [-1, 1000, 1003, False])
def test_only_original_native_read_peers_reach_scope_admission(uid: int) -> None:
    async def scenario() -> None:
        clock = SystemClock()
        changes, events, calls = owners(clock, current=lambda: True, scopes=(_SCOPE,))
        with pytest.raises(PermissionError, match="PEER_REFUSED"):
            async with events.open(uid, request(), deadline_ns=horizon(clock)):
                raise AssertionError("refused peer entered stream")
        assert calls == []
        assert changes._subscribers == 0
        await events.aclose()
        changes.close()
        await asyncio.sleep(0)

    asyncio.run(scenario())


@pytest.mark.parametrize(
    ("scopes", "error"),
    [
        ((), PaperAccountEventsUnknownScopeError),
        ((_OTHER,), PaperAccountEventsUnknownScopeError),
        ((_SCOPE, _SCOPE), ValueError),
        ((_LIVE,), ValueError),
    ],
)
def test_unknown_duplicate_or_nonpaper_scope_never_creates_a_watch(
    scopes: tuple[VenueScope, ...],
    error: type[ValueError],
) -> None:
    async def scenario() -> None:
        clock = SystemClock()
        changes, events, calls = owners(clock, current=lambda: True, scopes=scopes)
        with pytest.raises(error, match=r"SCOPES_REQUIRED|SCOPE_UNAVAILABLE"):
            async with events.open(0, request(), deadline_ns=horizon(clock)):
                raise AssertionError("unadmitted scope entered stream")
        assert len(calls) == 1
        assert changes._subscribers == 0
        await events.aclose()
        changes.close()
        await asyncio.sleep(0)

    asyncio.run(scenario())


def test_current_false_before_ack_and_manager_close_before_ack_emit_nothing() -> None:
    async def scenario() -> None:
        clock = SystemClock()
        current = [True]
        changes, events, _calls = owners(clock, current=lambda: current[0], scopes=(_SCOPE,))
        async with events.open(0, request(), deadline_ns=horizon(clock)) as stream:
            current[0] = False
            with pytest.raises(PaperAccountEventsUnavailableError):
                await stream.next()
        assert changes._subscribers == 0
        await events.aclose()
        changes.close()
        await asyncio.sleep(0)
        changes2, events2, _calls2 = owners(clock, current=lambda: True, scopes=(_SCOPE,))
        async with events2.open(0, request(), deadline_ns=horizon(clock)) as stream:
            changes2.close()
            with pytest.raises(PaperAccountChangesClosedError):
                await stream.next()
        await events2.aclose()
        await asyncio.sleep(0)

    asyncio.run(scenario())


def test_lifetime_revoked_during_wait_is_visible_and_not_a_heartbeat() -> None:
    async def scenario() -> None:
        clock = SystemClock()
        current = [True]
        changes, events, _calls = owners(clock, current=lambda: current[0], scopes=(_SCOPE,))
        async with events.open(0, request(), deadline_ns=horizon(clock)) as stream:
            await stream.next()
            entered = asyncio.Event()
            pending = asyncio.create_task(next_entered(stream, entered))
            await asyncio.wait_for(entered.wait(), _WAIT_S)
            current[0] = False
            changes.changed(_SCOPE)
            with pytest.raises(PaperAccountEventsUnavailableError):
                await pending
        assert changes._subscribers == 0
        await events.aclose()
        changes.close()
        await asyncio.sleep(0)

    asyncio.run(scenario())


def test_original_caller_h_is_not_reset_after_async_scope_read() -> None:
    async def scenario() -> None:
        clock = ManualClock(1, 1)
        changes = PaperAccountChanges(
            clock, loop=asyncio.get_running_loop(), max_scopes=1, max_subscribers=1
        )
        seen: list[int] = []

        async def late(deadline_ns: int) -> tuple[VenueScope, ...]:
            seen.append(deadline_ns)
            clock.advance_ns(deadline_ns - clock.monotonic_ns())
            return (_SCOPE,)

        events = PaperAccountEvents(
            changes,
            clock,
            current=lambda: True,
            admitted_scopes=late,
            request_wait_ns=_WAIT_NS,
            heartbeat_ns=_WAIT_NS,
            max_scopes=1,
        )
        cutoff = horizon(clock)
        with pytest.raises(TimeoutError):
            async with events.open(0, request(), deadline_ns=cutoff):
                raise AssertionError("expired read entered stream")
        assert seen == [cutoff]
        assert changes._subscribers == 0
        with pytest.raises(TimeoutError):
            async with events.open(0, request(), deadline_ns=cutoff):
                raise AssertionError("expired admission reached source")
        assert seen == [cutoff]
        await events.aclose()
        changes.close()
        await asyncio.sleep(0)

    asyncio.run(scenario())


def test_shutdown_retains_pending_scope_admission_until_its_actual_retirement() -> None:
    async def scenario() -> None:
        clock = SystemClock()
        changes = PaperAccountChanges(
            clock, loop=asyncio.get_running_loop(), max_scopes=1, max_subscribers=1
        )
        entered, release = asyncio.Event(), asyncio.Event()

        async def admitted(_deadline_ns: int) -> tuple[VenueScope, ...]:
            entered.set()
            await release.wait()
            return (_SCOPE,)

        events = PaperAccountEvents(
            changes,
            clock,
            current=lambda: True,
            admitted_scopes=admitted,
            request_wait_ns=_WAIT_NS,
            heartbeat_ns=_WAIT_NS,
            max_scopes=1,
        )

        async def opening() -> None:
            async with events.open(0, request(), deadline_ns=horizon(clock)):
                raise AssertionError("closed admission entered stream")

        pending = asyncio.create_task(opening())
        await asyncio.wait_for(entered.wait(), _WAIT_S)
        closing = asyncio.create_task(events.aclose())
        await asyncio.sleep(0)
        assert not closing.done()
        release.set()
        with pytest.raises(PaperAccountEventsUnavailableError):
            await pending
        await asyncio.wait_for(closing, _WAIT_S)
        assert changes._subscribers == 0
        changes.close()
        await asyncio.sleep(0)

    asyncio.run(scenario())


def test_shutdown_wakes_pending_next_and_waits_for_context_cleanup() -> None:
    async def scenario() -> None:
        clock = SystemClock()
        changes, events, _calls = owners(clock, current=lambda: True, scopes=(_SCOPE,))
        async with events.open(0, request(), deadline_ns=horizon(clock)) as stream:
            await stream.next()
            entered = asyncio.Event()
            pending = asyncio.create_task(next_entered(stream, entered))
            await asyncio.wait_for(entered.wait(), _WAIT_S)
            closing = asyncio.create_task(events.aclose())
            with pytest.raises(PaperAccountChangesClosedError):
                await pending
            assert not closing.done()
        await asyncio.wait_for(closing, _WAIT_S)
        assert changes._subscribers == 0
        changes.close()
        await asyncio.sleep(0)

    asyncio.run(scenario())


@pytest.mark.parametrize(
    ("wait", "heartbeat", "scopes"), [(0, 1, 1), (1, 0, 1), (1, 1, 0), (True, 1, 1)]
)
def test_explicit_positive_inputs_and_same_original_clock_are_required(
    wait: int, heartbeat: int, scopes: int
) -> None:
    async def scenario() -> None:
        clock = SystemClock()
        changes = PaperAccountChanges(
            clock, loop=asyncio.get_running_loop(), max_scopes=1, max_subscribers=1
        )

        async def admitted(_deadline_ns: int) -> tuple[VenueScope, ...]:
            return (_SCOPE,)

        with pytest.raises(ValueError, match="POSITIVE_INPUTS"):
            PaperAccountEvents(
                changes,
                clock,
                current=lambda: True,
                admitted_scopes=admitted,
                request_wait_ns=wait,
                heartbeat_ns=heartbeat,
                max_scopes=scopes,
            )
        with pytest.raises(ValueError, match="ORIGINAL_OWNER"):
            PaperAccountEvents(
                changes,
                SystemClock(),
                current=lambda: True,
                admitted_scopes=admitted,
                request_wait_ns=_WAIT_NS,
                heartbeat_ns=_WAIT_NS,
                max_scopes=1,
            )
        changes.close()
        await asyncio.sleep(0)

    asyncio.run(scenario())


def test_original_continuity_failure_keeps_its_cause_instead_of_empty_update(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def scenario() -> None:
        clock = SystemClock()
        changes, events, _calls = owners(clock, current=lambda: True, scopes=(_SCOPE,))
        async with events.open(0, request(), deadline_ns=horizon(clock)) as stream:
            await stream.next()
            loop = asyncio.get_running_loop()
            actual = loop.call_soon_threadsafe
            failure = OSError("unit scheduling failure")

            def refused(*_args: object, **_kwargs: object) -> asyncio.Handle:
                raise failure

            monkeypatch.setattr(loop, "call_soon_threadsafe", refused)
            changes.changed(_SCOPE)
            with pytest.raises(PaperAccountChangesFailedError) as observed:
                await stream.next()
            assert observed.value.__cause__ is failure
            monkeypatch.setattr(loop, "call_soon_threadsafe", actual)
        await events.aclose()
        changes.close()
        await asyncio.sleep(0)

    asyncio.run(scenario())
