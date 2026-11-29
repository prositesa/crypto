"""Noninstalling native probe candidates, including real coroutine suspension.

These are await/read-order controls, not event-loop, network or source-owner proof.
The arithmetic oracle spells out the existing midpoint and quantization units.
"""

from asyncio import CancelledError
from collections.abc import Generator
from datetime import datetime
from typing import Any, cast

import pytest

from trader_domain.clock import (
    NS_PER_MS,
    SERVER_TIME_RESOLUTION_NS,
    ClockOffsetEstimator,
    ClockOffsetSnapshot,
    OffsetReason,
    OffsetSample,
    SampleRejectedError,
    TimeSourceError,
)

UTC = 1_700_000_000_000_000_000
MONO = 1_000_000_000
MARKER = object()


class ScriptedClock:
    """Exactly the two start and two finish reads; anything else fails visibly."""

    def __init__(self, *, rtt: int = 3, wall: int | None = None) -> None:
        self.rtt = rtt
        self.wall = rtt if wall is None else wall
        self.trace: list[str] = []
        self.readings = [
            ("M0", MONO),
            ("U0", UTC),
            ("U1", UTC + self.wall),
            ("M1", MONO + rtt),
        ]

    def _read(self, prefix: str) -> int:
        name, value = self.readings.pop(0)
        assert name.startswith(prefix)
        self.trace.append(name)
        return value

    def monotonic_ns(self) -> int:
        return self._read("M")

    def now_utc_ns(self) -> int:
        return self._read("U")

    def now_utc(self) -> datetime:
        raise AssertionError("probe must not use a datetime convenience reading")


class AnswerSource:
    """An explicit source answer or the original source failure object."""

    def __init__(
        self, clock: ScriptedClock, answer: object, error: BaseException | None = None
    ) -> None:
        self.clock = clock
        self.answer = answer
        self.error = error

    def server_time_ms(self) -> int:
        self.clock.trace.append("source")
        if self.error is not None:
            raise self.error
        return cast("int", self.answer)


class Checkpoint:
    """A real await checkpoint with no scheduler, sockets, sleeps or hidden clocks."""

    def __init__(self, value: int) -> None:
        self.value = value

    def __await__(self) -> Generator[object, None, int]:
        yield MARKER
        return self.value


class SuspendedSource:
    """The async source is genuinely suspended at one explicit await expression."""

    def __init__(self, clock: ScriptedClock, answer: int) -> None:
        self.clock = clock
        self.checkpoint = Checkpoint(answer)

    async def server_time_ms(self) -> int:
        self.clock.trace.append("source")
        return await self.checkpoint


def _held() -> OffsetSample:
    return OffsetSample(17, 2, NS_PER_MS, UTC - 100, MONO - 100, UTC // NS_PER_MS)


def _candidate(clock: ScriptedClock, server: int) -> OffsetSample:
    """Independent integer oracle: no estimator helper, ambient Decimal or clock call."""
    midpoint = UTC + clock.wall - clock.rtt // 2
    exchange = server * NS_PER_MS + SERVER_TIME_RESOLUTION_NS // 2
    width = clock.rtt + SERVER_TIME_RESOLUTION_NS
    return OffsetSample(
        offset_ns=exchange - midpoint,
        rtt_ns=clock.rtt,
        uncertainty_ns=-(-width // 2),
        anchor_utc_ns=UTC + clock.wall,
        anchor_mono_ns=MONO + clock.rtt,
        server_time_ms=server,
    )


def _estimator(clock: ScriptedClock, *, invalidated: bool = False) -> ClockOffsetEstimator:
    estimator = ClockOffsetEstimator(clock)
    estimator.record(_held())
    if invalidated:
        estimator.invalidate()
    return estimator


def _bomb(*args: object, **kwargs: object) -> Any:
    del args, kwargs
    raise AssertionError("candidate measurement must not install, project or roll back state")


@pytest.mark.parametrize(("rtt", "wall"), [(0, 0), (3, 3), (4, 4), (3, 4)])
@pytest.mark.parametrize("invalidated", [False, True])
def test_sync_probe_matches_independent_native_oracle_without_installing(
    rtt: int, wall: int, *, invalidated: bool
) -> None:
    clock = ScriptedClock(rtt=rtt, wall=wall)
    estimator = _estimator(clock, invalidated=invalidated)
    before = estimator.snapshot()
    server = UTC // NS_PER_MS + 2
    result = estimator.probe_once(AnswerSource(clock, server))
    assert result == _candidate(clock, server)
    assert estimator.snapshot() == before
    assert clock.trace == ["M0", "U0", "source", "U1", "M1"]
    assert clock.readings == []


def test_probe_and_old_measure_have_same_sample_but_only_old_measure_installs() -> None:
    new_clock, old_clock = ScriptedClock(rtt=5), ScriptedClock(rtt=5)
    new, old = _estimator(new_clock), _estimator(old_clock)
    server = UTC // NS_PER_MS - 3
    actual = new.probe_once(AnswerSource(new_clock, server))
    measured = old.measure_once(AnswerSource(old_clock, server))
    assert actual == measured == _candidate(new_clock, server)
    assert new.samples == (_held(),)
    assert old.samples == (_held(), measured)
    assert new_clock.trace == old_clock.trace


def test_probe_does_not_call_measure_then_undo_or_consult_estimate(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    clock = ScriptedClock()
    estimator = _estimator(clock)
    before = estimator.snapshot()
    for name in ("record", "invalidate", "estimate", "measure_once", "measure_once_async"):
        monkeypatch.setattr(estimator, name, _bomb)
    result = estimator.probe_once(AnswerSource(clock, UTC // NS_PER_MS))
    assert result == _candidate(clock, UTC // NS_PER_MS)
    assert estimator.snapshot() == before


@pytest.mark.parametrize("answer", [0, -1, True, "1700000000000", None])
def test_rejected_server_answer_preserves_actual_existing_state(answer: object) -> None:
    clock = ScriptedClock()
    estimator = _estimator(clock)
    before = estimator.snapshot()
    with pytest.raises(SampleRejectedError) as caught:
        estimator.probe_once(AnswerSource(clock, answer))
    assert caught.value.reason is OffsetReason.SERVER_TIME_INVALID
    assert estimator.snapshot() == before
    assert clock.trace == ["M0", "U0", "source", "U1", "M1"]


@pytest.mark.parametrize(
    ("rtt", "wall", "reason"),
    [(-1, 0, OffsetReason.RTT_NEGATIVE), (2, NS_PER_MS * 10_000, OffsetReason.CLOCK_STEPPED)],
)
def test_rejected_native_probe_preserves_exact_old_reason(
    rtt: int, wall: int, reason: OffsetReason
) -> None:
    clock = ScriptedClock(rtt=rtt, wall=wall)
    estimator = _estimator(clock, invalidated=True)
    before = estimator.snapshot()
    with pytest.raises(SampleRejectedError) as caught:
        estimator.probe_once(AnswerSource(clock, UTC // NS_PER_MS))
    assert caught.value.reason is reason
    assert estimator.snapshot() == before


def test_source_error_identity_stops_before_finish_and_installs_nothing() -> None:
    clock = ScriptedClock()
    estimator = _estimator(clock)
    before = estimator.snapshot()
    error = TimeSourceError("explicit source refusal", abort_round=True)
    with pytest.raises(TimeSourceError) as caught:
        estimator.probe_once(AnswerSource(clock, 0, error))
    assert caught.value is error
    assert caught.value.abort_round
    assert estimator.snapshot() == before
    assert clock.trace == ["M0", "U0", "source"]
    assert len(clock.readings) == 2


@pytest.mark.parametrize("during_await", ["none", "invalidate", "new-record"])
def test_actual_async_suspension_never_installs_or_overwrites_external_changes(
    during_await: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    clock = ScriptedClock(rtt=7)
    estimator = _estimator(clock)
    before = estimator.snapshot()
    server = UTC // NS_PER_MS + 1
    coroutine = estimator.probe_once_async(SuspendedSource(clock, server))
    try:
        assert coroutine.send(None) is MARKER
        assert estimator.snapshot() == before
        assert clock.trace == ["M0", "U0", "source"]
        if during_await == "invalidate":
            estimator.invalidate()
        elif during_await == "new-record":
            estimator.record(OffsetSample(91, 4, NS_PER_MS, UTC, MONO, UTC // NS_PER_MS))
        expected: ClockOffsetSnapshot = estimator.snapshot()
        monkeypatch.setattr(estimator, "record", _bomb)
        monkeypatch.setattr(estimator, "invalidate", _bomb)
        with pytest.raises(StopIteration) as completed:
            coroutine.send(None)
        assert completed.value.value == _candidate(clock, server)
        assert estimator.snapshot() == expected
        assert clock.trace == ["M0", "U0", "source", "U1", "M1"]
    finally:
        coroutine.close()


@pytest.mark.parametrize("mode", ["cancel", "source-error"])
def test_error_thrown_into_real_suspended_coroutine_preserves_identity_and_invalidation(
    mode: str,
) -> None:
    clock = ScriptedClock()
    estimator = _estimator(clock)
    coroutine = estimator.probe_once_async(SuspendedSource(clock, UTC // NS_PER_MS))
    error = CancelledError("explicit cancellation") if mode == "cancel" else TimeSourceError("down")
    try:
        assert coroutine.send(None) is MARKER
        estimator.invalidate()
        invalidated = estimator.snapshot()
        with pytest.raises(type(error)) as caught:
            coroutine.throw(error)
        assert caught.value is error
        assert estimator.snapshot() == invalidated
        assert estimator.samples == ()
        assert clock.trace == ["M0", "U0", "source"]
    finally:
        coroutine.close()


@pytest.mark.parametrize(
    ("rtt", "wall", "answer", "reason"),
    [
        (3, 3, True, OffsetReason.SERVER_TIME_INVALID),
        (-1, 0, UTC // NS_PER_MS, OffsetReason.RTT_NEGATIVE),
        (2, NS_PER_MS * 10_000, UTC // NS_PER_MS, OffsetReason.CLOCK_STEPPED),
    ],
)
def test_async_finish_rejection_preserves_original_state_and_exact_native_reason(
    rtt: int, wall: int, answer: int, reason: OffsetReason
) -> None:
    clock = ScriptedClock(rtt=rtt, wall=wall)
    estimator = _estimator(clock, invalidated=True)
    before = estimator.snapshot()
    coroutine = estimator.probe_once_async(SuspendedSource(clock, answer))
    try:
        assert coroutine.send(None) is MARKER
        assert estimator.snapshot() == before
        with pytest.raises(SampleRejectedError) as caught:
            coroutine.send(None)
        assert caught.value.reason is reason
        assert estimator.snapshot() == before
        assert clock.trace == ["M0", "U0", "source", "U1", "M1"]
    finally:
        coroutine.close()
