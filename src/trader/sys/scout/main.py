"""Finite control-only Scout owner, not an installed process or market transport.

P6 supplies the actual keyless public source and one-way sink. This owner uses
the original Clock/Waiter ports, emits at most one snapshot per one-second slot,
and forwards an original surge alarm immediately after its actual source push.
It owns no socket, tape, provider, account, order or subscription.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol

from trader.sys.scout.engine import ScoutPush, ScoutState, exchange_ms
from trader.sys.scout.link import (
    AlarmBody,
    FrameKind,
    FrameLimits,
    HealthBody,
    ScoutFrame,
    SnapshotBody,
    encode_frame,
)
from trader_domain.clock import NS_PER_S

if TYPE_CHECKING:
    from collections.abc import Awaitable, Mapping

    from trader.marketdata.state import Receipt
    from trader.sys.scout.engine import ScanInputs, ScoutCoordinates
    from trader_domain.clock import Clock, ClockOffsetSnapshot
    from trader_domain.market_ports import KlineEvent, Waiter
    from trader_domain.surge import SurgeContext
    from trader_domain.venues import InstrumentKey


@dataclass(frozen=True, slots=True, kw_only=True)
class KlineInput:
    key: InstrumentKey
    event: KlineEvent
    receipt: Receipt
    clock: ClockOffsetSnapshot
    surge_context: SurgeContext | None
    warmup: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class ContinuityLost:
    """An actual source-owner loss, never a skipped/coalesced display frame."""

    keys: frozenset[InstrumentKey]


class ScoutSource(Protocol):
    """Original public source attachment; receive and close obey supplied deadlines."""

    async def receive(self, *, deadline_ns: int) -> KlineInput | ContinuityLost | None: ...

    def coordinates(self) -> ScoutCoordinates:
        """Copy actual per-venue and publication clock observations, without I/O."""
        ...

    def inputs(self) -> Mapping[InstrumentKey, ScanInputs]:
        """Copy actual optional ticker/mark/OI producers, never invented fallbacks."""
        ...

    async def close(self, *, deadline_ns: int) -> None: ...


class ScoutSink(Protocol):
    """The single serving transport; completion is a real bounded send or an error."""

    async def publish(self, data: bytes, *, deadline_ns: int) -> None: ...

    async def close(self, *, deadline_ns: int) -> None: ...


@dataclass(frozen=True, slots=True, kw_only=True)
class PublicationResult:
    published: int
    snapshots: int
    alarms: int


class ScoutPublisher:
    """One finite owner; no renewal, lock across I/O, background queue or retry."""

    def __init__(
        self,
        *,
        state: ScoutState,
        source: ScoutSource,
        sink: ScoutSink,
        clock: Clock,
        waiter: Waiter,
        limits: FrameLimits,
        first_seq: int,
    ) -> None:
        if type(first_seq) is not int or first_seq < 0:
            raise ValueError("first_seq must be nonnegative")
        self._state = state
        self._source = source
        self._sink = sink
        self._clock = clock
        self._waiter = waiter
        self._limits = limits
        self._seq = first_seq
        self._started = False
        self._closing: asyncio.Task[None] | None = None
        self._published = 0
        self._snapshots = 0
        self._alarms = 0

    @property
    def completed(self) -> PublicationResult:
        """Completed sends survive a later cancellation, send error or cleanup error."""

        return PublicationResult(
            published=self._published, snapshots=self._snapshots, alarms=self._alarms
        )

    async def _within[T](self, operation: Awaitable[T], *, deadline_ns: int) -> T:
        remaining = max(0, deadline_ns - self._clock.monotonic_ns()) / NS_PER_S
        async with asyncio.timeout(remaining):
            return await operation

    async def _send(
        self,
        *,
        kind: FrameKind,
        as_of_exch_ms: int | None,
        body: AlarmBody | HealthBody | SnapshotBody,
        deadline_ns: int,
    ) -> None:
        # The closed constructor validates the body's actual variant.
        frame = ScoutFrame(kind=kind, seq=self._seq, as_of_exch_ms=as_of_exch_ms, body=body)
        data = encode_frame(frame, limits=self._limits)
        self._seq += 1
        caller = asyncio.current_task()
        cancellation_before_send = 0 if caller is None else caller.cancelling()
        await self._within(
            self._sink.publish(data, deadline_ns=deadline_ns), deadline_ns=deadline_ns
        )
        self._published += 1
        if kind is FrameKind.SURGE_ALARM:
            self._alarms += 1
        elif kind is FrameKind.SCAN_SNAPSHOT:
            self._snapshots += 1
        if caller is not None and caller.cancelling() > cancellation_before_send:
            # Retain a genuine send completion, then stop on only the new cancellation.
            raise asyncio.CancelledError

    async def _tick(self, *, deadline_ns: int) -> None:
        coordinates = self._source.coordinates()
        body = self._state.snapshot(coordinates, inputs=self._source.inputs())
        await self._send(
            kind=FrameKind.HEALTH if isinstance(body, HealthBody) else FrameKind.SCAN_SNAPSHOT,
            as_of_exch_ms=exchange_ms(coordinates.publication),
            body=body,
            deadline_ns=deadline_ns,
        )

    def _apply(self, incoming: KlineInput | ContinuityLost) -> ScoutPush | None:
        if isinstance(incoming, ContinuityLost):
            self._state.invalidate(incoming.keys)
            return None
        if incoming.warmup:
            self._state.seed(incoming.key, incoming.event, incoming.receipt, incoming.clock)
            return None
        return self._state.push(
            incoming.key,
            incoming.event,
            incoming.receipt,
            incoming.clock,
            surge_context=incoming.surge_context,
        )

    async def _close_ports(self, *, deadline_ns: int) -> None:
        errors: list[BaseException] = []
        for port in (self._source, self._sink):
            try:
                await self._within(port.close(deadline_ns=deadline_ns), deadline_ns=deadline_ns)
            except BaseException as error:  # noqa: BLE001 - retain every error and close the other port.
                errors.append(error)
        if errors:
            raise BaseExceptionGroup("Scout source/sink cleanup failed", errors)

    async def _finish_cleanup(self, *, deadline_ns: int) -> None:
        if self._closing is None:
            self._closing = asyncio.create_task(self._close_ports(deadline_ns=deadline_ns))
        cancelled = False
        while not self._closing.done():
            try:
                await asyncio.shield(self._closing)
            except asyncio.CancelledError:
                cancelled = True
        self._closing.result()
        if cancelled:
            raise asyncio.CancelledError

    async def _receive(self, *, deadline_ns: int) -> KlineInput | ContinuityLost | None:
        try:
            return await self._within(
                self._source.receive(deadline_ns=deadline_ns), deadline_ns=deadline_ns
            )
        except TimeoutError:
            if self._clock.monotonic_ns() < deadline_ns:
                raise
            # Inactivity at the original read bound is not a transport write success.
            return None

    async def _idle(self, *, until_ns: int, deadline_ns: int) -> None:
        try:
            await self._within(self._waiter.wait_until(until_ns), deadline_ns=deadline_ns)
        except TimeoutError:
            if self._clock.monotonic_ns() < deadline_ns:
                raise

    async def run(self, *, deadline_ns: int, cleanup_deadline_ns: int) -> PublicationResult:
        """Run once until the original processing deadline, then own cleanup to terminal."""

        if (
            type(deadline_ns) is not int
            or type(cleanup_deadline_ns) is not int
            or deadline_ns < 0
            or cleanup_deadline_ns < deadline_ns
        ):
            raise ValueError("original processing/cleanup deadlines are required in order")
        if self._started:
            raise RuntimeError("Scout publication lifetime cannot be renewed")
        self._started = True
        started = self._clock.monotonic_ns()
        next_tick = started
        failure: BaseException | None = None
        try:
            while self._clock.monotonic_ns() < deadline_ns:
                now = self._clock.monotonic_ns()
                if now >= next_tick:
                    await self._tick(deadline_ns=deadline_ns)
                    elapsed = max(0, self._clock.monotonic_ns() - started)
                    next_tick = started + (elapsed // NS_PER_S + 1) * NS_PER_S
                wait_deadline = min(next_tick, deadline_ns)
                incoming = await self._receive(deadline_ns=wait_deadline)
                if self._clock.monotonic_ns() >= deadline_ns:
                    break
                if incoming is None:
                    await self._idle(until_ns=wait_deadline, deadline_ns=deadline_ns)
                else:
                    pushed = self._apply(incoming)
                    if pushed is not None and pushed.alarm is not None:
                        await self._send(
                            kind=FrameKind.SURGE_ALARM,
                            as_of_exch_ms=pushed.alarm.event_ms,
                            body=pushed.alarm,
                            deadline_ns=deadline_ns,
                        )
                    # Original Waiter always yields, including for an elapsed coordinate.
                    await self._within(
                        self._waiter.wait_until(self._clock.monotonic_ns()),
                        deadline_ns=deadline_ns,
                    )
        except BaseException as error:  # noqa: BLE001 - re-raise after mandatory terminal cleanup.
            failure = error
        try:
            await self._finish_cleanup(deadline_ns=cleanup_deadline_ns)
        except BaseException as error:
            if failure is not None:
                raise BaseExceptionGroup(
                    "Scout publication and cleanup failed", [failure, error]
                ) from error
            raise
        if failure is not None:
            raise failure
        return self.completed
