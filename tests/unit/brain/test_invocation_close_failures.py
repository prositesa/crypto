"""Original receive/work/close lifetimes with boundary faults; no peer or ACK proof."""

from __future__ import annotations

import asyncio
import dataclasses
from typing import TYPE_CHECKING, Literal, NoReturn, TypedDict, Unpack, cast

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.brain.test_invocation_session import (
    _assert_retired_handles,
    _RetirementBackend,
    session,
)
from tests.unit.brain.test_invocation_wire import invocation
from tests.unit.brain.test_wire import STARTED_NS
from trader_harness.supervisor.invocation import InvocationSession, _Active
from trader_harness.supervisor.runner import BrainRunner

if TYPE_CHECKING:
    from collections.abc import Iterable
    from pathlib import Path

    from trader_domain.brain_wire import LinkFrame

_SECONDS = FUNCTIONAL_JOURNAL_WAIT_MS / 1000


def _receiver() -> InvocationSession:
    receiver = session()
    receiver._transport = dataclasses.replace(
        receiver._transport, cancel_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
    )
    return receiver


class _WaitOptions(TypedDict, total=False):
    timeout: float | None
    return_when: Literal["FIRST_COMPLETED", "FIRST_EXCEPTION", "ALL_COMPLETED"]


class _CompletedFailure:
    def __init__(self, monkeypatch: pytest.MonkeyPatch, failure_kind: str) -> None:
        self.monkeypatch, self.kind = monkeypatch, failure_kind
        self.receiver = _receiver()
        self.original = OSError(5, "unit completed " + failure_kind)
        self.cause = ValueError("unit original transport cause")
        self.fault, self.pump_paused, self.pump_release = (
            asyncio.Event(),
            asyncio.Event(),
            asyncio.Event(),
        )
        self.receiving, self.working = asyncio.Event(), asyncio.Event()
        self.receive_finished, self.work_finished = asyncio.Event(), asyncio.Event()
        self.link_closed = asyncio.Event()
        self.close_calls: list[str] = []
        self.original_wait = asyncio.wait
        self.pump: asyncio.Task[None] | None = None
        self.backend: _RetirementBackend | None = None
        self.owned: list[asyncio.Task[object]] = []

    async def receive(self) -> LinkFrame:
        try:
            self.receiving.set()
            if self.kind == "receive":
                await self.fault.wait()
                raise self.original from self.cause
            await asyncio.Event().wait()
            raise AssertionError("receive must finish through close cancellation")
        finally:
            self.receive_finished.set()

    async def work(self, _runner: BrainRunner, _request: object, *, run_dir: Path) -> NoReturn:
        assert run_dir.name == invocation().context.call_id
        try:
            self.working.set()
            if self.kind == "work":
                await self.fault.wait()
                raise self.original from self.cause
            await asyncio.Event().wait()
            raise AssertionError("work must finish through close cancellation")
        finally:
            self.work_finished.set()

    async def close_link(self) -> None:
        assert self.receive_finished.is_set()
        assert self.work_finished.is_set()
        self.close_calls.append("link")
        self.link_closed.set()

    async def wait(
        self,
        tasks: Iterable[asyncio.Task[object]],
        **options: Unpack[_WaitOptions],
    ) -> tuple[set[asyncio.Task[object]], set[asyncio.Task[object]]]:
        completed = await self.original_wait(tasks, **options)
        if (
            asyncio.current_task() is self.pump
            and options.get("return_when") == asyncio.FIRST_COMPLETED
        ):
            self.pump_paused.set()
            await self.pump_release.wait()
        return completed

    def start(self) -> tuple[asyncio.Task[None], asyncio.Task[None], _RetirementBackend]:
        receiver = self.receiver
        self.monkeypatch.setattr(receiver._link, "receive", self.receive)
        self.monkeypatch.setattr(receiver._link, "aclose", self.close_link)
        work = self.work

        async def boundary(runner: BrainRunner, request: object, *, run_dir: Path) -> NoReturn:
            await work(runner, request, run_dir=run_dir)

        self.monkeypatch.setattr(BrainRunner, "run", boundary)
        # Lifetime startup only: no HELLO, peer or invocation ACK is manufactured.
        receiver._connected = True
        assert not receiver._link.acknowledged
        native = invocation()
        active = asyncio.create_task(receiver._work(native, (STARTED_NS, 0)))
        receiver._active = _Active(native, active, (STARTED_NS, 0))
        backend = _RetirementBackend(active)
        backend.release.clear()
        self.backend = backend
        self.monkeypatch.setattr(receiver, "_local_backend", backend)
        self.monkeypatch.setattr(asyncio, "wait", self.wait)
        pump = asyncio.create_task(receiver.run())
        self.pump = pump
        self.owned.append(pump)
        return active, pump, backend

    async def assert_waiter(self, waiter: asyncio.Task[object]) -> None:
        with pytest.raises(OSError, match="unit completed") as closed:
            await waiter
        assert closed.value is self.original
        assert closed.value.errno == 5
        assert closed.value.args == (5, "unit completed " + self.kind)
        assert closed.value.__cause__ is self.cause
        assert self.link_closed.is_set()

    async def assert_completed(
        self, pump: asyncio.Task[None], failed: asyncio.Task[object]
    ) -> None:
        receiver = self.receiver
        assert receiver._close_results[failed] is self.original
        _assert_retired_handles(receiver)
        self.pump_release.set()
        await self.assert_waiter(pump)
        with pytest.raises(OSError, match="unit completed") as repeated:
            await receiver.aclose()
        assert repeated.value is self.original
        assert self.close_calls == ["link"]
        assert self.backend is not None
        assert (self.backend.begun, self.backend.retired) == (1, 1)
        assert not receiver._link.acknowledged

    async def finish(self) -> None:
        self.fault.set()
        self.pump_release.set()
        if self.backend is not None:
            self.backend.release.set()
        outcomes = await asyncio.gather(*self.owned, return_exceptions=True)
        assert all(value is None or value is self.original for value in outcomes)

    async def exercise(self) -> None:
        active, pump, backend = self.start()
        receiver = self.receiver
        try:
            await self.working.wait()
            await self.receiving.wait()
            self.fault.set()
            await self.pump_paused.wait()
            failed = receiver._receive if self.kind == "receive" else active
            assert failed is not None
            assert failed.done()
            assert failed.exception() is self.original
            first = asyncio.create_task(receiver.aclose())
            self.owned.append(first)
            await backend.entered.wait()
            joined = asyncio.Event()

            async def follower() -> None:
                joined.set()
                await receiver.aclose()

            second = asyncio.create_task(follower())
            self.owned.append(second)
            await joined.wait()
            assert not first.done()
            assert not second.done()
            assert not pump.done()
            assert not self.link_closed.is_set()
            assert receiver._close_task is backend.owner
            assert (backend.begun, backend.retired) == (1, 1)
            backend.release.set()
            await self.assert_waiter(first)
            await self.assert_waiter(second)
            await self.assert_completed(pump, failed)
        finally:
            await self.finish()


@pytest.mark.parametrize("failure_kind", ["receive", "work"])
def test_genuine_completed_child_failure_reaches_owner_and_all_close_joiners_after_cleanup(
    monkeypatch: pytest.MonkeyPatch,
    failure_kind: str,
) -> None:
    async def exercise() -> None:
        async with asyncio.timeout(_SECONDS):
            await _CompletedFailure(monkeypatch, failure_kind).exercise()

    asyncio.run(exercise())


def test_pending_core_cancel_is_not_reissued_or_reclassified_by_external_close(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def exercise() -> None:
        async with asyncio.timeout(_SECONDS):
            receiver = _receiver()
            entered, cancelling, release = asyncio.Event(), asyncio.Event(), asyncio.Event()
            messages: list[tuple[object, ...]] = []

            async def work() -> None:
                entered.set()
                try:
                    await asyncio.Event().wait()
                except asyncio.CancelledError as error:
                    messages.append(error.args)
                    cancelling.set()
                    await release.wait()
                    raise

            active = asyncio.create_task(work())
            await entered.wait()
            native = invocation()
            receiver._active = _Active(native, active, (STARTED_NS, 0))
            backend = _RetirementBackend(active)
            monkeypatch.setattr(receiver, "_local_backend", backend)
            core = asyncio.create_task(receiver._cancel(native.request.request_id))
            await cancelling.wait()
            count = active.cancelling()
            close = asyncio.create_task(receiver.aclose())
            try:
                await asyncio.sleep(0)  # Scheduling only; no wall-clock budget or readiness claim.
                assert active.cancelling() == count
                release.set()
                assert await core is True
                await close
                assert active.cancelled()
                assert active.cancelling() == count
                assert receiver._close_error is None
                _assert_retired_handles(receiver)
                assert messages == [()]
                assert backend.retired == 1
            finally:
                release.set()
                outcomes = await asyncio.gather(core, close, return_exceptions=True)
                assert tuple(outcomes) == (True, None)

    asyncio.run(exercise())


@pytest.mark.parametrize("known_core", [False, True])
def test_preexisting_cancel_has_no_close_token_and_unknown_cancel_remains_visible(
    monkeypatch: pytest.MonkeyPatch,
    *,
    known_core: bool,
) -> None:
    async def exercise() -> None:
        async with asyncio.timeout(_SECONDS):
            receiver = _receiver()
            entered = asyncio.Event()

            async def work() -> None:
                entered.set()
                await asyncio.Event().wait()

            active = asyncio.create_task(work())
            await entered.wait()
            native = invocation()
            receiver._active = _Active(native, active, (STARTED_NS, 0))
            if known_core:
                # Original issuer; do not fabricate a cancellation receipt or fill results.
                await receiver._stop(active)
            else:
                active.cancel("unit external cancellation")
                with pytest.raises(asyncio.CancelledError):
                    await active
            backend = _RetirementBackend(active)
            monkeypatch.setattr(receiver, "_local_backend", backend)
            if known_core:
                await receiver.aclose()
                assert receiver._close_error is None
            else:
                with pytest.raises(asyncio.CancelledError) as unknown:
                    await receiver.aclose()
                assert unknown.value.args == ("unit external cancellation",)
                assert backend.retired == 1
                with pytest.raises(asyncio.CancelledError) as repeated:
                    await receiver.aclose()
                assert repeated.value.args == ("unit external cancellation",)
            _assert_retired_handles(receiver)
            retained = cast("BaseException", receiver._close_results[active])
            assert retained.args == (() if known_core else ("unit external cancellation",))

    asyncio.run(exercise())


def test_a_second_real_child_cancel_is_not_ownership_proof_even_with_the_same_message(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def exercise() -> None:
        async with asyncio.timeout(_SECONDS):
            receiver = _receiver()
            entered = asyncio.Event()
            accepted: list[bool] = []

            async def work() -> None:
                entered.set()
                try:
                    await asyncio.Event().wait()
                except asyncio.CancelledError as first:
                    current = asyncio.current_task()
                    assert current is not None
                    accepted.append(current.cancel(first.args[0]))
                    await asyncio.Event().wait()

            active = asyncio.create_task(work())
            await entered.wait()
            receiver._active = _Active(invocation(), active, (STARTED_NS, 0))
            backend = _RetirementBackend(active)
            monkeypatch.setattr(receiver, "_local_backend", backend)
            with pytest.raises(asyncio.CancelledError) as unexpected:
                await receiver.aclose()
            assert unexpected.value.args == (receiver._close_cancel_token,)
            assert active.cancelling() == 2
            assert accepted == [True]
            assert backend.retired == 1
            assert receiver._close_error is receiver._close_results[active]

    asyncio.run(exercise())
