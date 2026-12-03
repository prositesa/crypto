"""UNRUN real Core/fence/socket lifetime controls; no authenticated SETTINGS grant."""

from __future__ import annotations

import asyncio
import os
import socket
from typing import TYPE_CHECKING, Literal

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.service.test_server import FakePublicHub, health
from tests.unit.store.e4_support import owner as owner  # noqa: PLC0414 -- Original Core Writer/Clock fixture.
from trader.sys.service import server
from trader.sys.service.promotion_revocation import (
    PromotionDrainHeldError,
    PromotionRevocationFence,
)
from trader_domain.health_wire import (
    FRAME_HEADER_BYTES,
    Subscribed,
    SubscribeRequest,
    decode_reply,
    encode_request,
    frame_length,
)

if TYPE_CHECKING:
    from pathlib import Path

    from trader.store.writer_thread import WriterThread

Stage = Literal["dependent", "safety", "after"]


class _CoreCloseWitness:
    def __init__(self, owner: WriterThread, path: Path, fail: Stage | None = None) -> None:
        self.service = server.CoreServer(
            FakePublicHub(), health, path=path / "core.sock", socket_gid=os.getgid()
        )
        self.fence = PromotionRevocationFence(owner.clock)
        self.service.bind_promotion_revocations(self.fence)
        self.pairs = {stage: socket.socketpair() for stage in ("dependent", "safety", "after")}
        self.stages: list[str] = []
        self.fail = fail
        self.error = LookupError("actual cleanup callback fault")
        self.cause = ValueError("callback original cause")
        self.listener: asyncio.Server | None = None
        self.handlers: tuple[asyncio.Task[None], ...] = ()
        self.reader: asyncio.StreamReader | None = None
        self.writer: asyncio.StreamWriter | None = None
        self.service.before_disposal(self.dependent)
        self.service.own_shutdown(self.safety)
        self.service.after_quiescence(self.after)

    async def start(self) -> None:
        await self.service.start()
        self.listener = self.service._server
        self.reader, self.writer = await asyncio.open_unix_connection(str(self.service.path))
        self.writer.write(
            encode_request(
                SubscribeRequest(
                    v=1, request_id="close-witness", verb="market.subscribe", symbols=("BTCUSDT",)
                )
            )
        )
        await self.writer.drain()
        header = await self.reader.readexactly(FRAME_HEADER_BYTES)
        reply = decode_reply(header + await self.reader.readexactly(frame_length(header)))
        assert isinstance(reply, Subscribed)
        self.handlers = tuple(self.service._tasks)
        assert self.handlers

    def _retire(self, stage: Stage) -> None:
        self.stages.append(stage)
        if self.fail == stage:
            raise self.error from self.cause
        self.pairs[stage][0].close()

    async def dependent(self) -> None:
        assert self.listener is not None
        assert not self.listener.is_serving()
        assert self.handlers
        assert all(task.done() for task in self.handlers)
        assert not self.service.path.exists()
        assert self.reader is not None
        assert await self.reader.read(1) == b""
        self._retire("dependent")

    def safety(self) -> None:
        assert self.pairs["dependent"][0].fileno() == -1
        self._retire("safety")

    async def after(self) -> None:
        assert self.pairs["safety"][0].fileno() == -1
        self._retire("after")

    async def release(self) -> None:
        await asyncio.gather(self.service.close(), return_exceptions=True)
        if self.writer is not None:
            self.writer.close()
            await self.writer.wait_closed()
        for pair in self.pairs.values():
            for endpoint in pair:
                endpoint.close()


async def _effect(
    fence: PromotionRevocationFence,
    events: tuple[asyncio.Event, asyncio.Event, asyncio.Event],
    error: Exception,
    cause: Exception,
) -> None:
    entered, cancelled, release = events
    lease = fence.admit("d" * 64)
    try:
        entered.set()
        try:
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            cancelled.set()
            await release.wait()
            raise error from cause
    finally:
        lease.close()


async def _failed_close(
    world: _CoreCloseWitness, *, hold: bool = False
) -> tuple[BaseException, BaseException]:
    entered, cancelled, release = asyncio.Event(), asyncio.Event(), asyncio.Event()
    error, cause = (
        ValueError("actual effect failed after cancellation"),
        LookupError("effect cause"),
    )
    effect = asyncio.create_task(_effect(world.fence, (entered, cancelled, release), error, cause))
    first: asyncio.Task[None] | None = None
    try:
        await entered.wait()
        first = asyncio.create_task(world.service.close())
        await cancelled.wait()
        assert world.stages == []
        if hold:
            first.cancel("close observer cancelled before physical effect retirement")
            with pytest.raises(asyncio.CancelledError):
                await first
            assert not effect.done()
            assert world.service.shutdown_debt
            assert world.fence.debt
            assert world.service._promotion_revocations is world.fence
            assert world.service._before_disposal is not None
            assert all(pair[0].fileno() >= 0 for pair in world.pairs.values())
        release.set()
        outcomes = await asyncio.gather(
            world.service.close(), world.service.close(), return_exceptions=True
        )
        assert effect.done()
        assert not effect.cancelled()
        assert effect.exception() is error
        assert error.__cause__ is cause
        assert len(outcomes) == 2
        left, right = outcomes
        assert isinstance(left, BaseException)
        assert right is left
        if first is not None and not first.cancelled():
            observed = await asyncio.gather(first, return_exceptions=True)
            assert observed[0] is left
        return left, error
    finally:
        release.set()
        await asyncio.gather(effect, return_exceptions=True)
        if first is not None:
            await asyncio.gather(first, return_exceptions=True)


@pytest.mark.asyncio
@pytest.mark.parametrize("hold", [False, True])
async def test_terminal_shared_fault_retires_real_core_and_all_owned_callbacks(
    owner: WriterThread, tmp_path: Path, hold: bool
) -> None:
    world = _CoreCloseWitness(owner, tmp_path)
    try:
        async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
            await world.start()
            failure, cause = await _failed_close(world, hold=hold)
            assert isinstance(failure, PromotionDrainHeldError)
            assert failure.__cause__ is cause
            assert failure.args == ("PROMOTION_REVOCATION_DRAIN_HELD",)
            assert world.stages == ["dependent", "safety", "after"]
            assert all(pair[0].fileno() == -1 for pair in world.pairs.values())
            assert world.service._before_disposal is None
            assert world.service._owned_shutdown is None
            assert world.service._after_quiescence is None
            assert world.service._promotion_revocations is world.fence
            assert world.service.shutdown_debt
            assert world.fence.debt
            repeated = await asyncio.gather(world.service.close(), return_exceptions=True)
            assert repeated[0] is failure
            assert world.stages == ["dependent", "safety", "after"]
    finally:
        await world.release()


@pytest.mark.asyncio
@pytest.mark.parametrize("stage", ["dependent", "safety", "after"])
async def test_later_actual_barrier_fault_retains_handles_and_same_combined_failure(
    owner: WriterThread, tmp_path: Path, stage: Stage
) -> None:
    world = _CoreCloseWitness(owner, tmp_path, stage)
    order = ("dependent", "safety", "after")
    try:
        async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
            await world.start()
            failure, cause = await _failed_close(world)
            assert isinstance(failure, BaseExceptionGroup)
            retained, later = failure.exceptions
            assert isinstance(retained, PromotionDrainHeldError)
            assert retained.__cause__ is cause
            assert later is world.error
            assert later.__cause__ is world.cause
            assert world.stages == list(order[: order.index(stage) + 1])
            callbacks = (
                world.service._before_disposal,
                world.service._owned_shutdown,
                world.service._after_quiescence,
            )
            for index, name in enumerate(order):
                if index < order.index(stage):
                    assert world.pairs[name][0].fileno() == -1
                    assert callbacks[index] is None
                else:
                    assert world.pairs[name][0].fileno() >= 0
                    assert callbacks[index] is not None
            assert world.service.shutdown_debt
            repeated = await asyncio.gather(world.service.close(), return_exceptions=True)
            assert repeated[0] is failure
    finally:
        await world.release()
