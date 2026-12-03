"""One parent-reserved PAPER metadata channel on the original private Core endpoint.

Scalar reads keep their own existing busy slot. This child owns one extra Unix
connection, uses the original path/peer helpers, and retains failed cleanup debt.
It carries no financial values, provider authority, Clock, reconnect or timer policy.
"""

from __future__ import annotations

import asyncio
import os
from typing import TYPE_CHECKING

from trader_dash import core
from trader_dash.core import PortalCoreRefusedError, _close_exchange, _Endpoint, _peer, _require
from trader_domain import admin_wire, health_wire
from trader_domain import portal_paper_events_wire as wire

if TYPE_CHECKING:
    from types import TracebackType
    from typing import Self

    from trader_domain.venue_models import VenueScope


class PaperAccountChannel:
    """One gapless metadata subscription; the parent releases its slot only after close."""

    def __init__(self, parent: core.PortalCoreClient, scope: VenueScope) -> None:
        _require(condition=not parent._closed)  # noqa: SLF001 -- Same original parent lifetime.
        self._parent = parent
        self._path = parent._path  # noqa: SLF001 -- Only the existing configured protected endpoint.
        self._request = wire.PaperAccountSubscribeV2(
            v=2,
            request_id=os.urandom(16).hex(),
            verb="account.subscribe",
            book="PAPER",
            scope=scope,
        )
        self._frame = wire.encode_paper_subscribe(self._request)
        self._endpoint = _Endpoint(self._path)
        self._writer: asyncio.StreamWriter | None = None
        self._reader: asyncio.StreamReader | None = None
        self._identity: tuple[object, ...] | None = None
        self._operation: asyncio.Task[bytes | None] | None = None
        self._cleanup: asyncio.Task[None] | None = None
        self._ack: admin_wire.AccountUpdate | None = None
        self._expected_seq = 0
        self._entered = self._closed = False

    def _current(self) -> None:
        _require(
            condition=not self._closed
            and not self._parent._closed  # noqa: SLF001 -- The original parent owns this reservation.
            and self._parent._paper_channel is self  # noqa: SLF001 -- Exactly one bounded PAPER child.
            and self._parent._path == self._path  # noqa: SLF001 -- Same original configured endpoint.
            and self._endpoint.path == self._path
            and os.geteuid() == core._PORTAL_UID  # noqa: SLF001 -- Original native portal role, not a copied identity.
        )
        if self._writer is not None:
            _require(condition=_peer(self._writer, self._endpoint) == self._identity)

    async def _frame_read(self) -> bytes | None:
        self._current()
        reader = self._reader
        if reader is None:
            raise PortalCoreRefusedError
        # An idle channel has no invented timer. Its actual HTTP owner watches
        # device lifetime/disconnect; only an in-progress native frame is timed.
        first = await reader.read(1)
        self._current()
        if not first:
            return None
        async with asyncio.timeout(core._TIMEOUT_S):  # noqa: SLF001 -- Same original partial-frame deadline.
            header = first + await reader.readexactly(health_wire.FRAME_HEADER_BYTES - 1)
            self._current()
            body = await reader.readexactly(health_wire.frame_length(header))
            self._current()
        return header + body

    async def _open(self) -> bytes | None:
        self._current()
        async with asyncio.timeout(core._TIMEOUT_S):  # noqa: SLF001 -- Original bounded connect/request/ACK wait.
            self._endpoint.open()
            self._reader, self._writer = await asyncio.open_unix_connection(
                self._path, limit=health_wire.MAX_FRAME_BYTES + health_wire.FRAME_HEADER_BYTES
            )
            self._identity = _peer(self._writer, self._endpoint)
            self._current()
            self._writer.write(self._frame)
            await self._writer.drain()
            self._current()
            frame = await self._frame_read()
            if frame is None:
                raise PortalCoreRefusedError
            self._ack = wire.decode_paper_update(frame, self._request, expected_seq=0)
            self._expected_seq = 1
            self._current()
        return None

    @property
    def acknowledgement(self) -> admin_wire.AccountUpdate:
        self._current()
        if self._ack is None:
            raise PortalCoreRefusedError
        return self._ack

    async def __aenter__(self) -> Self:
        self._current()
        _require(condition=not self._entered and self._operation is None)
        self._entered = True
        task = self._operation = asyncio.create_task(self._open())
        refused = PortalCoreRefusedError()
        try:
            await task
            self._current()
        except (
            OSError,
            TimeoutError,
            health_wire.WireError,
            ValueError,
            asyncio.IncompleteReadError,
        ):
            try:
                await self.close()
            except BaseException as secondary:
                raise refused from secondary
            raise refused from None
        except BaseException as primary:
            try:
                await self.close()
            except BaseException as secondary:
                raise primary from secondary
            raise
        finally:
            if task.done():
                self._operation = None
        return self

    async def __aexit__(
        self,
        _kind: type[BaseException] | None,
        primary: BaseException | None,
        _traceback: TracebackType | None,
    ) -> None:
        try:
            await self.close()
        except BaseException as secondary:
            if primary is not None:
                raise primary from secondary
            raise

    async def next(self) -> admin_wire.AccountUpdate:
        _require(condition=self._entered and self._operation is None)
        task: asyncio.Task[bytes | None] | None = None
        refused = PortalCoreRefusedError()
        update: admin_wire.AccountUpdate | None = None
        try:
            self._current()
            task = self._operation = asyncio.create_task(self._frame_read())
            frame = await task
            self._current()
            if frame is not None:
                update = wire.decode_paper_update(
                    frame, self._request, expected_seq=self._expected_seq
                )
                self._expected_seq += 1
                self._current()
        except (
            OSError,
            TimeoutError,
            health_wire.WireError,
            ValueError,
            asyncio.IncompleteReadError,
        ):
            try:
                await self.close()
            except BaseException as secondary:
                raise refused from secondary
            raise refused from None
        except BaseException as primary:
            try:
                await self.close()
            except BaseException as secondary:
                raise primary from secondary
            raise
        else:
            if update is None:
                await self.close()
                raise StopAsyncIteration
            return update
        finally:
            if task is not None and task.done():
                self._operation = None

    async def _retire(self) -> None:
        operation = self._operation
        primary: BaseException | None = None
        if operation is not None and operation is not asyncio.current_task():
            operation.cancel()
            results = await asyncio.gather(operation, return_exceptions=True)
            result = results[0]
            if isinstance(result, BaseException) and not isinstance(result, asyncio.CancelledError):
                primary = result
        try:
            await _close_exchange(self._writer, self._endpoint)
        except BaseException as secondary:
            if primary is not None:
                raise primary from secondary
            raise
        self._writer = self._reader = None
        self._operation = None
        self._cleanup = None
        if self._parent._paper_channel is self:  # noqa: SLF001 -- Release only after original physical retirement.
            self._parent._paper_channel = None  # noqa: SLF001
        if primary is not None:
            raise primary

    async def close(self) -> None:
        if self._closed and self._cleanup is None and self._parent._paper_channel is not self:  # noqa: SLF001 -- The original slot has already retired.
            return
        self._closed = True
        if self._cleanup is None:
            self._cleanup = asyncio.create_task(self._retire())
        cleanup = self._cleanup
        cancelled: asyncio.CancelledError | None = None
        while not cleanup.done():
            try:
                await asyncio.shield(cleanup)
            except asyncio.CancelledError as error:
                if cancelled is None:
                    cancelled = error
            except BaseException as error:
                if cancelled is not None:
                    raise cancelled from error
                raise
        try:
            cleanup.result()
        except BaseException as error:
            if cancelled is not None and cancelled is not error:
                raise cancelled from error
            raise
        if cancelled is not None:
            raise cancelled
