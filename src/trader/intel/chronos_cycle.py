"""Bounded numeric per-cycle Chronos consumer over injected original source/serving ports.

This is DATA only. The source must supply full actual candles with their original
receive timestamps. A missing source/serving port is explicitly unavailable.
Core never substitutes bar close/now for a receipt or derives a mono deadline
from a UTC cutoff. The same client owns late responses and real Root retirement.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING, Protocol

from trader_domain.candles import Timeframe
from trader_domain.chronos_forecast import (
    MAX_CONTEXT,
    MAX_HORIZON,
    ChronosObservation,
    ChronosRequest,
    ChronosResultAudit,
    closed_context,
    nonnegative_int,
)
from trader_domain.clock import NS_PER_S
from trader_domain.contract_family import ContractFamily
from trader_domain.venues import InstrumentKey

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

    from trader.intel.chronos_client import ChronosClient
    from trader_domain.clock import Clock


@dataclass(frozen=True, slots=True, kw_only=True)
class ChronosSeries:
    key: InstrumentKey
    family: ContractFamily
    timeframe: Timeframe
    context_length: int
    horizon: int

    def __post_init__(self) -> None:
        if (
            type(self.key) is not InstrumentKey
            or type(self.family) is not ContractFamily
            or type(self.timeframe) is not Timeframe
        ):
            raise TypeError("series requires original instrument/family/timeframe types")
        if type(self.context_length) is not int or not 1 <= self.context_length <= MAX_CONTEXT:
            raise ValueError("explicit context length must lie in the model bounds")
        if type(self.horizon) is not int or not 1 <= self.horizon <= MAX_HORIZON:
            raise ValueError("explicit horizon must lie in the model bounds")


@dataclass(frozen=True, slots=True, kw_only=True)
class ChronosCycleBudget:
    max_series: int
    max_source_observations: int
    retained_cycles: int

    def __post_init__(self) -> None:
        for value in (self.max_series, self.max_source_observations, self.retained_cycles):
            if type(value) is not int or value <= 0:
                raise ValueError(
                    "cycle/source/retention allocations must be explicit positive integers"
                )


class ChronosObservationSource(Protocol):
    async def observations(
        self,
        series: ChronosSeries,
        *,
        as_of_exch_ms: int,
        cutoff_utc_ns: int,
        deadline_ns: int,
        max_observations: int,
    ) -> tuple[ChronosObservation, ...] | None:
        """Return bounded original revisions; None means unavailable, never synthetic bars."""
        ...


class ChronosConnectionSource(Protocol):
    async def connect(self, *, deadline_ns: int, cleanup_deadline_ns: int) -> ChronosClient:
        """Supply an unstarted client bound to actual Root PID/UID/FDs and retire callback.

        The original serving owner retains/finishes any partial open on failure or
        cancellation. This method cannot return a guessed PID or a fake retire ACK.
        """
        ...


class ChronosUnavailable(StrEnum):
    SOURCE = "SOURCE_UNAVAILABLE"
    WORKER = "WORKER_UNAVAILABLE"
    CONTEXT = "INSUFFICIENT_CONTEXT"


@dataclass(frozen=True, slots=True, kw_only=True)
class UnavailableSeries:
    series: ChronosSeries
    reason: ChronosUnavailable


@dataclass(frozen=True, slots=True, kw_only=True)
class RetainedChronosCycle:
    cycle_ref: str
    as_of_exch_ms: int
    cutoff_utc_ns: int
    deadline_ns: int
    cleanup_deadline_ns: int
    requests: tuple[ChronosRequest, ...]
    completed: tuple[ChronosResultAudit, ...]
    unavailable: tuple[UnavailableSeries, ...]
    error: BaseException | None
    cleanup_error: BaseException | None
    connected: bool
    worker_retired: bool

    @property
    def current(self) -> tuple[ChronosResultAudit, ...]:
        """Only actual on-time numeric DATA may be considered by the caller's pack binding."""
        if self.error is not None or self.cleanup_error is not None:
            return ()
        return tuple(audit for audit in self.completed if audit.current)


@dataclass(frozen=True, slots=True)
class _CycleCancellation:
    owner: asyncio.Task[object]
    baseline: int

    @property
    def requested(self) -> bool:
        return self.owner.cancelling() > self.baseline

    def check(self) -> None:
        # The shared transport deliberately returns a response already completed
        # in the cancellation quantum. Preserve it without admitting later work.
        if self.requested:
            raise asyncio.CancelledError


class ChronosCycle:
    """One cycle at a time; mandatory retention precedes release of completed responses."""

    def __init__(
        self,
        source: ChronosObservationSource | None,
        connection: ChronosConnectionSource | None,
        clock: Clock,
        *,
        budget: ChronosCycleBudget,
        retain: Callable[[RetainedChronosCycle], Awaitable[None]],
    ) -> None:
        self._source, self._connection, self._clock = source, connection, clock
        self._budget, self._retain = budget, retain
        self._active = False
        self._client: ChronosClient | None = None
        self._cleanup: asyncio.Task[RetainedChronosCycle] | None = None
        self._records: dict[str, RetainedChronosCycle] = {}
        self._retained: set[str] = set()

    def retained(self, cycle_ref: str) -> RetainedChronosCycle | None:
        return self._records.get(cycle_ref)

    async def quiesce(self) -> RetainedChronosCycle | None:
        """Observe the existing finish task without starting, cancelling or acknowledging work.

        None means no finish task exists; it is not a disposal proof while a
        process/collect call remains active. The owner must settle that call first.
        """
        task = self._cleanup
        return None if task is None else await asyncio.shield(task)

    def acknowledge(self, cycle_ref: str) -> None:
        if cycle_ref not in self._retained:
            raise RuntimeError("cycle retention/physical cleanup is not complete")
        del self._records[cycle_ref]
        self._retained.remove(cycle_ref)

    def _remaining(self, deadline_ns: int) -> float:
        remaining = deadline_ns - self._clock.monotonic_ns()
        if remaining <= 0:
            raise TimeoutError("original Chronos cycle deadline expired")
        return remaining / NS_PER_S

    async def _collect(  # noqa: PLR0913 -- Preserve all original cut coordinates and caller allocations.
        self,
        series: tuple[ChronosSeries, ...],
        requests: list[ChronosRequest],
        unavailable: list[UnavailableSeries],
        cancellation: _CycleCancellation,
        *,
        cycle_ref: str,
        as_of_exch_ms: int,
        cutoff_utc_ns: int,
        deadline_ns: int,
        cleanup_deadline_ns: int,
    ) -> ChronosClient | None:
        reason = (
            ChronosUnavailable.SOURCE
            if self._source is None
            else ChronosUnavailable.WORKER
            if self._connection is None
            else None
        )
        if reason is not None:
            unavailable.extend(UnavailableSeries(series=row, reason=reason) for row in series)
            return None
        source, connection = self._source, self._connection
        if source is None or connection is None:
            raise RuntimeError("required original ports are absent")
        # Connect ownership is retained by the original serving port if open fails.
        # Store the returned client before any readiness/source/request await.
        async with asyncio.timeout(self._remaining(deadline_ns)):
            client = await connection.connect(
                deadline_ns=deadline_ns, cleanup_deadline_ns=cleanup_deadline_ns
            )
        self._client = client
        await client.start(deadline_ns=deadline_ns)
        cancellation.check()
        for row in series:
            cancellation.check()
            async with asyncio.timeout(self._remaining(deadline_ns)):
                observations = await source.observations(
                    row,
                    as_of_exch_ms=as_of_exch_ms,
                    cutoff_utc_ns=cutoff_utc_ns,
                    deadline_ns=deadline_ns,
                    max_observations=self._budget.max_source_observations,
                )
            cancellation.check()
            if observations is None:
                unavailable.append(UnavailableSeries(series=row, reason=ChronosUnavailable.SOURCE))
                continue
            if (
                type(observations) is not tuple
                or len(observations) > self._budget.max_source_observations
            ):
                raise ValueError("source exceeded its explicit original-observation bound")
            context = closed_context(
                row.key,
                row.timeframe,
                observations,
                as_of_exch_ms=as_of_exch_ms,
                cutoff_utc_ns=cutoff_utc_ns,
                context_length=row.context_length,
            )
            if len(context) != row.context_length:
                unavailable.append(UnavailableSeries(series=row, reason=ChronosUnavailable.CONTEXT))
                continue
            request = ChronosRequest(
                key=row.key,
                family=row.family,
                timeframe=row.timeframe,
                cycle_ref=cycle_ref,
                as_of_exch_ms=as_of_exch_ms,
                cutoff_utc_ns=cutoff_utc_ns,
                deadline_monotonic_ns=deadline_ns,
                horizon=row.horizon,
                context=context,
            )
            if any(item.input_sha256 == request.input_sha256 for item in requests):
                raise ValueError("cycle repeats the same original numeric request")
            requests.append(request)
            await client.forecast(request)
            cancellation.check()
            await client.retire(request.input_sha256, deadline_ns=cleanup_deadline_ns)
        return client

    async def _finish(  # noqa: PLR0913 -- Retain original request coordinates, actual completion and cleanup failures together.
        self,
        client: ChronosClient | None,
        requests: list[ChronosRequest],
        unavailable: list[UnavailableSeries],
        error: BaseException | None,
        cancellation: _CycleCancellation,
        *,
        cycle_ref: str,
        as_of_exch_ms: int,
        cutoff_utc_ns: int,
        deadline_ns: int,
        cleanup_deadline_ns: int,
    ) -> RetainedChronosCycle:
        cleanup_error = None
        if client is not None:
            try:
                await client.close(deadline_ns=cleanup_deadline_ns)
            except BaseException as failure:  # noqa: BLE001 -- Physical debt is retained, never converted into success.
                cleanup_error = failure
        completed = tuple(
            audit
            for request in requests
            if client is not None and (audit := client.completed(request.input_sha256)) is not None
        )
        if error is None and cancellation.requested:
            error = asyncio.CancelledError()
        record = RetainedChronosCycle(
            cycle_ref=cycle_ref,
            as_of_exch_ms=as_of_exch_ms,
            cutoff_utc_ns=cutoff_utc_ns,
            deadline_ns=deadline_ns,
            cleanup_deadline_ns=cleanup_deadline_ns,
            requests=tuple(requests),
            completed=completed,
            unavailable=tuple(unavailable),
            error=error,
            cleanup_error=cleanup_error,
            connected=client is not None,
            worker_retired=client is not None and client.worker_retired,
        )
        self._records[cycle_ref] = record
        async with asyncio.timeout(self._remaining(cleanup_deadline_ns)):
            await self._retain(record)
        if cleanup_error is not None:
            raise cleanup_error
        if client is not None:
            for request in requests:
                if request.input_sha256 in client.retained_request_refs:
                    client.acknowledge(request.input_sha256)
        self._retained.add(cycle_ref)
        return record

    def _validate(
        self,
        series: tuple[ChronosSeries, ...],
        *,
        cycle_ref: str,
        as_of_exch_ms: int,
        cutoff_utc_ns: int,
        deadline_ns: int,
        cleanup_deadline_ns: int,
    ) -> None:
        if (
            self._cleanup is not None
            and self._cleanup.done()
            and self._cleanup.exception() is not None
        ):
            raise RuntimeError("previous cycle retains unresolved cleanup or retention debt")
        if self._active or (self._cleanup is not None and not self._cleanup.done()):
            raise RuntimeError("previous numeric cycle still owns work or cleanup")
        if not cycle_ref or type(cycle_ref) is not str:
            raise ValueError("an original cycle reference is required")
        for name, value in (
            ("as_of_exch_ms", as_of_exch_ms),
            ("cutoff_utc_ns", cutoff_utc_ns),
            ("deadline_ns", deadline_ns),
            ("cleanup_deadline_ns", cleanup_deadline_ns),
        ):
            nonnegative_int(value, name)
        if cleanup_deadline_ns < deadline_ns:
            raise ValueError("cleanup deadline precedes the original processing deadline")
        if type(series) is not tuple or not 1 <= len(series) <= self._budget.max_series:
            raise ValueError("cycle requires a bounded nonempty immutable series selection")
        if not all(type(row) is ChronosSeries for row in series):
            raise TypeError("cycle selection must contain typed series")
        if cycle_ref in self._records or len(self._records) >= self._budget.retained_cycles:
            raise RuntimeError("cycle records require caller acknowledgement")
        if any(row.context_length > self._budget.max_source_observations for row in series):
            raise ValueError("source allocation cannot hold the requested context")

    async def process(
        self,
        series: tuple[ChronosSeries, ...],
        *,
        cycle_ref: str,
        as_of_exch_ms: int,
        cutoff_utc_ns: int,
        deadline_ns: int,
        cleanup_deadline_ns: int,
    ) -> RetainedChronosCycle:
        self._validate(
            series,
            cycle_ref=cycle_ref,
            as_of_exch_ms=as_of_exch_ms,
            cutoff_utc_ns=cutoff_utc_ns,
            deadline_ns=deadline_ns,
            cleanup_deadline_ns=cleanup_deadline_ns,
        )
        owner = asyncio.current_task()
        if owner is None:
            raise RuntimeError("numeric cycle requires its actual owning task")
        cancellation = _CycleCancellation(owner, owner.cancelling())
        self._active = True
        self._client = None
        requests: list[ChronosRequest] = []
        unavailable: list[UnavailableSeries] = []
        error = None
        try:
            await self._collect(
                series,
                requests,
                unavailable,
                cancellation,
                cycle_ref=cycle_ref,
                as_of_exch_ms=as_of_exch_ms,
                cutoff_utc_ns=cutoff_utc_ns,
                deadline_ns=deadline_ns,
                cleanup_deadline_ns=cleanup_deadline_ns,
            )
            cancellation.check()
        except BaseException as failure:  # noqa: BLE001 -- Finish/retain actual completed DATA even after cancellation.
            error = failure
        self._cleanup = asyncio.create_task(
            self._finish(
                self._client,
                requests,
                unavailable,
                error,
                cancellation,
                cycle_ref=cycle_ref,
                as_of_exch_ms=as_of_exch_ms,
                cutoff_utc_ns=cutoff_utc_ns,
                deadline_ns=deadline_ns,
                cleanup_deadline_ns=cleanup_deadline_ns,
            )
        )
        self._cleanup.add_done_callback(self._observe_cleanup)
        try:
            async with asyncio.timeout(self._remaining(cleanup_deadline_ns)):
                record = await asyncio.shield(self._cleanup)
        except BaseException as cleanup:
            if error is not None and cleanup is not error:
                raise BaseExceptionGroup(
                    "numeric cycle and cleanup failed", [error, cleanup]
                ) from None
            raise
        finally:
            self._active = False
        if error is not None:
            raise error
        cancellation.check()
        return record

    @staticmethod
    def _observe_cleanup(task: asyncio.Task[RetainedChronosCycle]) -> None:
        if not task.cancelled():
            # Keep the actual cleanup failure observable after waiter cancellation.
            task.exception()
