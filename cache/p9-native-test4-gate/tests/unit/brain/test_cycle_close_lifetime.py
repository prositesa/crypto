"""Retained Cycle.close joins real charged work despite caller cancellation.

Actual STATUS, Core debit, Cycle task and runtime cancellation use the existing
unit DATA rig. The gate delays ORIGINAL runtime.cancel; it grants no provider,
clock, native, trading or fixture-owned replacement authority.
"""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING, Literal

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.brain import pack_builders as packs
from tests.unit.brain.test_budget import P
from tests.unit.brain.test_cycle_repair import rig
from trader_domain.brain_records import (
    AiDispatchRecord,
    CycleFinishedRecord,
    CycleFinishState,
    CycleRequestState,
    PredictionRecord,
)
from trader_domain.brain_wire import BrainCallRequest

if TYPE_CHECKING:
    from pathlib import Path

WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000


@pytest.mark.parametrize("cancel_caller", ["none", "initiator", "joiner"])
def test_concurrent_close_waits_for_original_runtime_cancel_and_retains_uncertainty(  # noqa: PLR0915 -- One actual close/cancel/join lifetime witness.
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    cancel_caller: Literal["none", "initiator", "joiner"],
) -> None:
    async def run() -> None:  # noqa: PLR0915 -- Keep the same charged request and unconditional retirement in one scope.
        async with rig(tmp_path, "normal") as current:
            cycle = asyncio.create_task(current.engine.run_boundary(packs.AS_OF_MS))
            entered, release, joiner_started = asyncio.Event(), asyncio.Event(), asyncio.Event()
            called: list[str] = []
            completed: list[str] = []
            interrupted: list[str] = []
            closes: list[asyncio.Task[None]] = []
            original_cancel = current.runtime.cancel

            async def gated_cancel(request_id: str) -> None:
                called.append(request_id)
                entered.set()
                try:
                    await asyncio.wait_for(release.wait(), WAIT_S)
                    await original_cancel(request_id)
                except asyncio.CancelledError:
                    interrupted.append(request_id)
                    raise
                completed.append(request_id)

            async def join_close() -> None:
                joiner_started.set()
                await current.engine.close()

            try:
                frame = await asyncio.wait_for(current.channel.sent.get(), WAIT_S)
                assert isinstance(frame.body, BrainCallRequest)
                request_id = frame.body.request_id
                charged = tuple(
                    e
                    for e in current.journal.replay()
                    if isinstance(e.record, AiDispatchRecord) and e.record.request_id == request_id
                )
                assert len(charged) == 1
                assert current.runtime.budget.view(P).hour == 2
                monkeypatch.setattr(current.runtime, "cancel", gated_cancel)
                initiator = asyncio.create_task(current.engine.close())
                closes.append(initiator)
                await asyncio.wait_for(entered.wait(), WAIT_S)
                joiner = asyncio.create_task(join_close())
                closes.append(joiner)
                await asyncio.wait_for(joiner_started.wait(), WAIT_S)
                if cancel_caller != "none":
                    (initiator if cancel_caller == "initiator" else joiner).cancel()
                # One actual event-loop checkpoint lets cancellation reach its
                # waiter without guessing a wall-time delay or spinning.
                turn: asyncio.Future[None] = asyncio.get_running_loop().create_future()
                asyncio.get_running_loop().call_soon(turn.set_result, None)
                await asyncio.wait_for(turn, WAIT_S)
                assert not initiator.done()
                assert not joiner.done()
                assert called == [request_id]
                assert completed == []
                assert interrupted == []
                assert not any(
                    isinstance(e.record, CycleFinishedRecord) for e in current.journal.replay()
                )
                release.set()
                results = await asyncio.wait_for(
                    asyncio.gather(initiator, joiner, return_exceptions=True), WAIT_S
                )
                for name, result in zip(("initiator", "joiner"), results, strict=True):
                    if name == cancel_caller:
                        assert isinstance(result, asyncio.CancelledError)
                    else:
                        assert result is None
                with pytest.raises(asyncio.CancelledError):
                    await asyncio.wait_for(cycle, WAIT_S)
                await asyncio.wait_for(current.engine.close(), WAIT_S)
                assert called == completed == [request_id]
                assert interrupted == []
                terminal_rows = tuple(
                    e.record
                    for e in current.journal.replay()
                    if isinstance(e.record, CycleFinishedRecord)
                )
                assert len(terminal_rows) == 1
                terminal = terminal_rows[0]
                assert terminal.state is CycleFinishState.INCOMPLETE
                assert len(terminal.requests) == 1
                assert terminal.requests[0].request_id == request_id
                assert terminal.requests[0].state is CycleRequestState.DELIVERY_UNKNOWN
                assert terminal.prediction_ids == ()
                assert not any(
                    isinstance(e.record, PredictionRecord) for e in current.journal.replay()
                )
                assert current.runtime.budget.view(P).hour == 2
                assert (
                    tuple(
                        e
                        for e in current.journal.replay()
                        if isinstance(e.record, AiDispatchRecord)
                        and e.record.request_id == request_id
                    )
                    == charged
                )
            finally:
                release.set()
                failures: list[BaseException] = []
                try:
                    if closes:
                        retired = await asyncio.wait_for(
                            asyncio.gather(*closes, return_exceptions=True), WAIT_S
                        )
                        failures = [
                            error
                            for error in retired
                            if isinstance(error, BaseException)
                            and not isinstance(error, asyncio.CancelledError)
                        ]
                finally:
                    if not cycle.done():
                        cycle.cancel()
                    (cycle_result,) = await asyncio.wait_for(
                        asyncio.gather(cycle, return_exceptions=True), WAIT_S
                    )
                    if isinstance(cycle_result, BaseException) and not isinstance(
                        cycle_result, asyncio.CancelledError
                    ):
                        failures.append(cycle_result)
                if failures:
                    raise BaseExceptionGroup("cycle close cleanup failed", failures)

    asyncio.run(run())
