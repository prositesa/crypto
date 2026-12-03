"""Finite 1Hz publication, immediate original alarms and owned cleanup."""

import asyncio
from collections.abc import Mapping
from dataclasses import replace

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.intel.test_scan_projection import MINUTE, MONO, T0, event, offset, receipt
from tests.unit.scout.test_engine import BINANCE, state, warm
from trader.sys.scout.engine import ScanInputs, ScoutCoordinates
from trader.sys.scout.link import FrameKind, FrameLimits, ScoutFrame, SnapshotBody, decode_frame
from trader.sys.scout.main import ContinuityLost, KlineInput, ScoutPublisher
from trader_domain.clock import NS_PER_MS, NS_PER_S, ManualClock
from trader_domain.scan_vocab import Tier
from trader_domain.surge import SurgeContext
from trader_domain.venues import InstrumentKey

FUNCTIONAL_SECONDS = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
LIMITS = FrameLimits(max_frame_bytes=1_000_000, max_symbols=100)


class Wait:
    def __init__(self, clock: ManualClock) -> None:
        self.clock = clock
        self.calls: list[int] = []

    async def wait_until(self, deadline_mono_ns: int) -> None:
        self.calls.append(deadline_mono_ns)
        self.clock.advance_ns(max(0, deadline_mono_ns - self.clock.monotonic_ns()))
        await asyncio.sleep(0)


class Source:
    def __init__(self, clock: ManualClock) -> None:
        self.clock = clock
        self.events: list[tuple[int, KlineInput | ContinuityLost]] = []
        self.received_deadlines: list[int] = []
        self.close_deadlines: list[int] = []
        self.closed = False
        self.block_receive = False
        self.entered = asyncio.Event()
        self.closing = asyncio.Event()
        self.allow_close: asyncio.Event | None = None
        self.close_error: Exception | None = None

    async def receive(self, *, deadline_ns: int) -> KlineInput | ContinuityLost | None:
        self.received_deadlines.append(deadline_ns)
        if self.block_receive:
            self.entered.set()
            await asyncio.Event().wait()
        if self.events and self.events[0][0] <= deadline_ns:
            at, incoming = self.events.pop(0)
            self.clock.advance_ns(max(0, at - self.clock.monotonic_ns()))
            return incoming
        self.clock.advance_ns(max(0, deadline_ns - self.clock.monotonic_ns()))
        return None

    def coordinates(self) -> ScoutCoordinates:
        actual = offset().project(
            host_utc_ns=self.clock.now_utc_ns(), monotonic_ns=self.clock.monotonic_ns()
        )
        return ScoutCoordinates(publication=actual, venues={BINANCE.segment: actual})

    def inputs(self) -> Mapping[InstrumentKey, ScanInputs]:
        return {}

    async def close(self, *, deadline_ns: int) -> None:
        self.close_deadlines.append(deadline_ns)
        self.closing.set()
        if self.allow_close is not None:
            await self.allow_close.wait()
        self.closed = True
        if self.close_error is not None:
            raise self.close_error


class Sink:
    def __init__(self) -> None:
        self.frames: list[ScoutFrame] = []
        self.deadlines: list[int] = []
        self.closed = False
        self.close_deadlines: list[int] = []
        self.fail_after: int | None = None
        self.close_error: Exception | None = None

    async def publish(self, data: bytes, *, deadline_ns: int) -> None:
        if self.fail_after is not None and len(self.frames) >= self.fail_after:
            raise BrokenPipeError("actual transport write failed")
        self.frames.append(decode_frame(data, limits=LIMITS))
        self.deadlines.append(deadline_ns)

    async def close(self, *, deadline_ns: int) -> None:
        self.close_deadlines.append(deadline_ns)
        self.closed = True
        if self.close_error is not None:
            raise self.close_error


def owner(
    *, source: Source | None = None, sink: Sink | None = None
) -> tuple[ScoutPublisher, Source, Sink, Wait]:
    clock = ManualClock(start_utc_ns=T0 * NS_PER_MS, start_monotonic_ns=MONO)
    actual_source = Source(clock) if source is None else source
    actual_sink = Sink() if sink is None else sink
    wait = Wait(actual_source.clock)
    return (
        ScoutPublisher(
            state=state(),
            source=actual_source,
            sink=actual_sink,
            clock=actual_source.clock,
            waiter=wait,
            limits=LIMITS,
            first_seq=10,
        ),
        actual_source,
        actual_sink,
        wait,
    )


def test_one_finite_one_hz_lifetime_preserves_deadlines_and_real_frames() -> None:
    async def _run_case() -> None:
        publisher, source, sink, wait = owner()
        source.events.append(
            (
                MONO,
                KlineInput(
                    key=BINANCE,
                    event=event(),
                    receipt=receipt(),
                    clock=offset(),
                    surge_context=None,
                    warmup=False,
                ),
            )
        )
        deadline = MONO + 2 * NS_PER_S + NS_PER_S // 2
        cleanup = deadline + NS_PER_S
        result = await publisher.run(deadline_ns=deadline, cleanup_deadline_ns=cleanup)
        assert result.published == result.snapshots == 3
        assert result.alarms == 0
        assert [frame.seq for frame in sink.frames] == [10, 11, 12]
        assert [frame.as_of_exch_ms for frame in sink.frames] == [T0, T0 + 1000, T0 + 2000]
        assert set(sink.deadlines) == {deadline}
        assert all(bound <= deadline for bound in source.received_deadlines)
        assert source.close_deadlines == sink.close_deadlines == [cleanup]
        assert source.closed
        assert sink.closed
        assert wait.calls
        assert isinstance(sink.frames[1].body, SnapshotBody)
        assert len(sink.frames[1].body.rows) == 1
        assert isinstance(sink.frames[2].body, SnapshotBody)
        assert not sink.frames[2].body.rows
        with pytest.raises(RuntimeError, match="renewed"):
            await publisher.run(
                deadline_ns=deadline + NS_PER_S, cleanup_deadline_ns=cleanup + NS_PER_S
            )

    asyncio.run(_run_case())


def test_original_surge_is_sent_before_the_next_snapshot_without_a_second_cadence() -> None:
    async def _run_case() -> None:
        publisher, source, sink, _ = owner()
        # Same original warmup supplier, not a synthetic replacement KlineFeatures.
        scout = state()
        warm(scout)
        publisher = ScoutPublisher(
            state=scout,
            source=source,
            sink=sink,
            clock=source.clock,
            waiter=Wait(source.clock),
            limits=LIMITS,
            first_seq=0,
        )
        source.events.append(
            (
                MONO,
                KlineInput(
                    key=BINANCE,
                    event=event(),
                    receipt=receipt(),
                    clock=offset(),
                    surge_context=None,
                    warmup=False,
                ),
            )
        )
        at = T0 + MINUTE
        original = event(at_ms=at, open_ms=at, quote="600")
        price = original.bar.close * 102 / 100
        original = replace(
            original,
            bar=replace(original.bar, open=price, high=price, low=price, close=price),
        )
        source.events.append(
            (
                MONO + 60 * NS_PER_S,
                KlineInput(
                    key=BINANCE,
                    event=original,
                    receipt=receipt(at),
                    clock=offset(),
                    surge_context=SurgeContext(
                        tier=Tier.UNIVERSE,
                        round_trip_cost_fraction=price / 1020,
                        receipt_ms=at,
                        offset_uncertainty_ms=1,
                        detect_ms=at,
                    ),
                    warmup=False,
                ),
            )
        )
        result = await publisher.run(
            deadline_ns=MONO + 61 * NS_PER_S, cleanup_deadline_ns=MONO + 62 * NS_PER_S
        )
        alarms = [
            index for index, frame in enumerate(sink.frames) if frame.kind is FrameKind.SURGE_ALARM
        ]
        assert result.alarms == 1
        assert len(alarms) == 1
        index = alarms[0]
        assert sink.frames[index].as_of_exch_ms == at
        assert sink.frames[index + 1].kind is FrameKind.SCAN_SNAPSHOT
        assert sink.frames[index + 1].as_of_exch_ms == at

    asyncio.run(_run_case())


def test_send_failure_preserves_completed_frames_and_closes_both_ports() -> None:
    async def _run_case() -> None:
        publisher, source, sink, _ = owner()
        sink.fail_after = 1
        with pytest.raises(BrokenPipeError, match="transport write"):
            await publisher.run(
                deadline_ns=MONO + 3 * NS_PER_S, cleanup_deadline_ns=MONO + 4 * NS_PER_S
            )
        assert publisher.completed.published == 1
        assert len(sink.frames) == 1
        assert source.closed
        assert sink.closed

    asyncio.run(_run_case())


def test_cancellation_retains_completed_send_and_owns_repeated_cancel_cleanup() -> None:
    async def _run_case() -> None:
        publisher, source, sink, _ = owner()
        source.block_receive = True
        source.allow_close = asyncio.Event()
        duration = FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
        task = asyncio.create_task(
            publisher.run(deadline_ns=MONO + duration, cleanup_deadline_ns=MONO + 2 * duration)
        )
        await asyncio.wait_for(source.entered.wait(), timeout=FUNCTIONAL_SECONDS)
        task.cancel()
        await asyncio.wait_for(source.closing.wait(), timeout=FUNCTIONAL_SECONDS)
        task.cancel()
        await asyncio.sleep(0)
        assert not task.done()
        source.allow_close.set()
        with pytest.raises(asyncio.CancelledError):
            await asyncio.wait_for(task, timeout=FUNCTIONAL_SECONDS)
        assert source.closed
        assert sink.closed
        assert publisher.completed.published == len(sink.frames) == 1

    asyncio.run(_run_case())


def test_publication_and_both_cleanup_errors_stay_visible_together() -> None:
    async def _run_case() -> None:
        publisher, source, sink, _ = owner()
        sink.fail_after = 0
        source.close_error = ValueError("source close failed")
        sink.close_error = OSError("sink close failed")
        with pytest.raises(BaseExceptionGroup) as caught:
            await publisher.run(
                deadline_ns=MONO + NS_PER_S, cleanup_deadline_ns=MONO + 2 * NS_PER_S
            )
        text = repr(caught.value)
        assert "actual transport write failed" in text
        assert "source close failed" in text
        assert "sink close failed" in text
        assert source.closed
        assert sink.closed

    asyncio.run(_run_case())


def test_actual_continuity_loss_is_applied_without_inventing_a_feed_gap() -> None:
    async def _run_case() -> None:
        publisher, source, sink, _ = owner()
        source.events.extend(
            [
                (
                    MONO,
                    KlineInput(
                        key=BINANCE,
                        event=event(),
                        receipt=receipt(),
                        clock=offset(),
                        surge_context=None,
                        warmup=False,
                    ),
                ),
                (MONO + NS_PER_S, ContinuityLost(keys=frozenset({BINANCE}))),
            ]
        )
        await publisher.run(
            deadline_ns=MONO + 2 * NS_PER_S, cleanup_deadline_ns=MONO + 3 * NS_PER_S
        )
        assert isinstance(sink.frames[1].body, SnapshotBody)
        assert not sink.frames[1].body.rows

    asyncio.run(_run_case())


@pytest.mark.parametrize(("deadline", "cleanup"), [(-1, 0), (2, 1), (True, 3)])
def test_original_deadline_order_is_required(deadline: int, cleanup: int) -> None:
    async def _run_case() -> None:
        publisher, _, _, _ = owner()
        with pytest.raises(ValueError, match="deadlines"):
            await publisher.run(deadline_ns=deadline, cleanup_deadline_ns=cleanup)

    asyncio.run(_run_case())


class CompletedSendDuringCancel(Sink):
    """A controlled transport completion whose caller cancellation raced the await."""

    def __init__(self) -> None:
        super().__init__()
        self.sending = asyncio.Event()
        self.release = asyncio.Event()

    async def publish(self, data: bytes, *, deadline_ns: int) -> None:
        self.sending.set()
        try:
            await self.release.wait()
        except asyncio.CancelledError:
            # The actual transport completed its original send during cancellation.
            await super().publish(data, deadline_ns=deadline_ns)


def test_new_cancel_racing_a_completed_send_retains_it_then_stops_before_read() -> None:
    async def _run_case() -> None:
        transport = CompletedSendDuringCancel()
        publisher, source, sink, _ = owner(sink=transport)
        source.events.append(
            (
                MONO,
                KlineInput(
                    key=BINANCE,
                    event=event(),
                    receipt=receipt(),
                    clock=offset(),
                    surge_context=None,
                    warmup=False,
                ),
            )
        )
        duration = FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
        processing = MONO + duration
        cleanup = MONO + 2 * duration
        task = asyncio.create_task(
            publisher.run(deadline_ns=processing, cleanup_deadline_ns=cleanup)
        )
        await asyncio.wait_for(transport.sending.wait(), timeout=FUNCTIONAL_SECONDS)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await asyncio.wait_for(task, timeout=FUNCTIONAL_SECONDS)
        assert publisher.completed.published == 1
        assert publisher.completed.snapshots == 1
        assert publisher.completed.alarms == 0
        assert len(sink.frames) == 1
        assert sink.deadlines == [processing]
        assert source.received_deadlines == []
        assert len(source.events) == 1
        assert source.clock.monotonic_ns() == MONO
        assert source.closed
        assert sink.closed
        assert source.close_deadlines == [cleanup]
        assert sink.close_deadlines == [cleanup]

    asyncio.run(_run_case())


def test_prehandled_cancel_baseline_does_not_refuse_a_new_valid_lifetime() -> None:
    async def _run_case() -> None:
        publisher, source, sink, _ = owner()

        async def previously_cancelled_caller() -> int:
            current = asyncio.current_task()
            assert current is not None
            current.cancel()
            with pytest.raises(asyncio.CancelledError):
                await asyncio.sleep(0)
            original_count = current.cancelling()
            assert original_count == 1
            result = await publisher.run(
                deadline_ns=MONO + NS_PER_S, cleanup_deadline_ns=MONO + 2 * NS_PER_S
            )
            assert current.cancelling() == original_count
            return result.published

        task = asyncio.create_task(previously_cancelled_caller())
        assert await asyncio.wait_for(task, timeout=FUNCTIONAL_SECONDS) == 1
        assert not task.cancelled()
        assert publisher.completed.published == 1
        assert source.closed
        assert sink.closed

    asyncio.run(_run_case())
