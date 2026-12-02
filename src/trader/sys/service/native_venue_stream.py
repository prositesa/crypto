"""The native S4 owner for Binance's existing relayed user streams.

One consumer per real book/segment feeds the Recon that owns that exact stream.
No event is evidence of a FULL read; S10 still releases each original epoch.
"""

from __future__ import annotations

import asyncio
from types import MappingProxyType
from typing import TYPE_CHECKING

from trader.adapters.binance.user_stream import BinanceUserStream
from trader.recon.recon import Recon
from trader_domain.user_events import StreamState, StreamStateCause
from trader_domain.venue_models import VenueScope
from trader_domain.venues import VenueId

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping


def _observe_task(task: asyncio.Task[None]) -> None:
    if not task.cancelled():
        task.exception()


class NativeVenueStreams:
    """One S4 lifetime over the existing relay and its native Recon consumers."""

    def __init__(
        self,
        streams: Mapping[VenueScope, BinanceUserStream],
        *,
        on_failure: Callable[[BaseException], None],
    ) -> None:
        rows = dict(streams)
        supplied_handler: object = on_failure
        if (
            not callable(supplied_handler)
            or not rows
            or any(
                type(scope) is not VenueScope
                or scope.venue_id is not VenueId.BINANCE
                or type(stream) is not BinanceUserStream
                or stream.scope != scope
                or stream.closed
                for scope, stream in rows.items()
            )
            or len({id(stream) for stream in rows.values()}) != len(rows)
            or len({id(stream._hub) for stream in rows.values()}) != 1  # noqa: SLF001 -- One original relay owner.
        ):
            raise ValueError("NATIVE_USER_STREAMS_REFUSED")
        self._on_failure = on_failure
        self._streams = MappingProxyType(rows)
        self._recons: dict[VenueScope, Recon] = {}
        self._tasks: dict[VenueScope, asyncio.Task[None]] = {}
        self._opened: set[VenueScope] = set()
        self._observed: dict[VenueScope, tuple[StreamState, object]] = {}
        self._changed = asyncio.Event()
        self._failure: BaseException | None = None
        self._started = False
        self._prebound = False
        self._open_called = False
        self._closed = False
        self._retirement: asyncio.Task[None] | None = None

    def bind(self, scope: VenueScope, recon: Recon) -> None:
        """Bind the exact Recon and stream used in its constructor before S4."""
        stream = self._streams.get(scope)
        if (
            self._open_called
            or self._closed
            or stream is None
            or scope in self._recons
            or type(recon) is not Recon
            or recon._book is not scope.book  # noqa: SLF001 -- Bind the constructed Recon scope.
            or recon._venue is not scope.venue_id  # noqa: SLF001 -- Bind the constructed Recon scope.
            or recon._clock is not stream._clock  # noqa: SLF001 -- The same native time owner.
            or recon._streams.get(scope.segment) is not stream  # noqa: SLF001 -- The actual epoch owner.
        ):
            raise ValueError("NATIVE_USER_STREAM_RECON_BINDING_REFUSED")
        self._recons[scope] = recon
        observed = self._observed.get(scope)
        if observed is not None:
            event, token = observed
            if stream.delivery_current(token):
                recon.on_event(event)
            else:
                recon.on_event(
                    stream._state(  # noqa: SLF001 -- The original delivery was invalidated.
                        connected=False, cause=StreamStateCause.DISCONNECTED
                    )
                )

    def current(self, scope: VenueScope) -> StreamState | None:
        """The original scoped observation only while its delivery remains current."""
        stream = self._streams.get(scope)
        observed = self._observed.get(scope)
        if stream is None or observed is None or not stream.delivery_current(observed[1]):
            return None
        return observed[0]

    def _start(self) -> None:
        self._started = True
        for scope, stream in self._streams.items():
            task = asyncio.create_task(self._run(scope, stream))
            task.add_done_callback(_observe_task)
            self._tasks[scope] = task

    async def observe(self) -> None:
        """Observe the original scoped session before binding Recon or issuing signed reads."""
        if self._closed or self._started or self._recons:
            raise ValueError("NATIVE_USER_STREAM_OBSERVATION_REFUSED")
        self._start()
        try:
            while True:
                self._changed.clear()
                if self._closed:
                    raise RuntimeError("NATIVE_USER_STREAM_CLOSED")  # noqa: TRY301 -- Same owned cleanup path.
                if self._failure is not None:
                    raise RuntimeError("NATIVE_USER_STREAM_FAILED") from self._failure  # noqa: TRY301 -- Preserve original source failure.
                if all(self.current(scope) is not None for scope in self._streams):
                    self._prebound = True
                    return
                await self._changed.wait()
        except BaseException as error:
            try:
                await self.close()
            except BaseException as cleanup:  # noqa: BLE001 -- Preserve original cancellation and cleanup.
                raise BaseExceptionGroup(
                    "NATIVE_USER_STREAM_OBSERVE_AND_CLOSE_FAILED", [error, cleanup]
                ) from error
            raise

    async def open(self) -> bool:
        """Wait for actual OPENED signals; VenueStart supplies the bounded S4 deadline."""
        if self._closed or self._open_called or self._recons.keys() != self._streams.keys():
            raise ValueError("NATIVE_USER_STREAM_BINDINGS_REQUIRED")
        self._open_called = True
        if not self._started:
            self._start()
        try:
            while True:
                self._changed.clear()
                if self._closed:
                    raise RuntimeError("NATIVE_USER_STREAM_CLOSED")  # noqa: TRY301 -- Same S4 cleanup path.
                if self._failure is not None:
                    raise RuntimeError("NATIVE_USER_STREAM_FAILED") from self._failure  # noqa: TRY301 -- Same S4 cleanup path.
                if len(self._opened) == len(self._streams):
                    self._opened.intersection_update(
                        scope
                        for scope, stream in self._streams.items()
                        if stream.delivery_current(stream.delivery_token)
                    )
                    if len(self._opened) == len(self._streams):
                        return True
                await self._changed.wait()
        except asyncio.CancelledError:
            if not self._prebound:
                await self.close()
            raise
        except Exception as error:
            try:
                await self.close()
            except Exception as cleanup:  # noqa: BLE001 -- Retain both actual failures.
                raise ExceptionGroup(
                    "NATIVE_USER_STREAM_OPEN_AND_CLOSE_FAILED", [error, cleanup]
                ) from error
            raise

    async def _run(self, scope: VenueScope, stream: BinanceUserStream) -> None:  # noqa: C901, PLR0912 -- One original stream lifetime before and after bind.
        try:
            async for event in stream.session_events():
                recon = self._recons.get(scope)
                token = stream.delivery_token
                if not stream.delivery_current(token):
                    # The original relay lifetime changed before delivery. Its old
                    # OPENED and buffered events cannot authorize S4 or readiness.
                    self._observed.pop(scope, None)
                    if recon is not None:
                        recon.on_event(
                            stream._state(  # noqa: SLF001 -- Original stream observation, not a venue fact.
                                connected=False, cause=StreamStateCause.DISCONNECTED
                            )
                        )
                    self._opened.discard(scope)
                else:
                    if isinstance(event, StreamState):
                        self._observed[scope] = (event, token)
                        if event.connected:
                            self._opened.add(scope)
                        else:
                            self._opened.discard(scope)
                    elif recon is None:
                        raise RuntimeError("NATIVE_USER_STREAM_EVENT_BEFORE_BIND")  # noqa: TRY301 -- A prebind must not discard events.
                    if recon is not None:
                        recon.on_event(event)
                self._changed.set()
            if not self._closed:
                raise RuntimeError("NATIVE_USER_STREAM_ENDED")  # noqa: TRY301 -- Retain the terminal cause below.
        except Exception as error:
            self._observed.pop(scope, None)
            self._opened.discard(scope)
            recon = self._recons.get(scope)
            if recon is not None:
                try:
                    recon.on_event(
                        stream._state(  # noqa: SLF001 -- Actual consumer stopped: readiness is stale.
                            connected=False, cause=StreamStateCause.DISCONNECTED
                        )
                    )
                except Exception as notice_error:  # noqa: BLE001 -- Preserve the original stream failure.
                    error.add_note(f"Recon could not receive the stream loss: {notice_error!r}")
            self._failure = error
            try:
                self._on_failure(error)
            except Exception as callback_error:  # noqa: BLE001 -- Preserve the actual stream failure.
                error.add_note(f"Runtime failure handler raised: {callback_error!r}")
            self._changed.set()
            raise

    async def _retire(self) -> None:
        self._closed = True
        self._changed.set()
        for stream in self._streams.values():
            stream.close()
        results = await asyncio.gather(*self._tasks.values(), return_exceptions=True)
        failures = [result for result in results if isinstance(result, BaseException)]
        if failures:
            raise BaseExceptionGroup("NATIVE_USER_STREAM_RETIREMENT_FAILED", failures)

    async def close(self) -> None:
        if self._retirement is None:
            self._retirement = asyncio.create_task(self._retire())
            self._retirement.add_done_callback(_observe_task)
        await asyncio.shield(self._retirement)

    @property
    def release_ready(self) -> bool:
        task = self._retirement
        return (
            self._closed
            and task is not None
            and task.done()
            and not task.cancelled()
            and task.exception() is None
        )
