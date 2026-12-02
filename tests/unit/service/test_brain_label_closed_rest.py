"""Closing the actual label owner forbids later REST reads and score publication."""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

import pytest

from tests.unit.binance_read.scripted import response
from tests.unit.service.test_brain_label_publication import WAIT_S, labelled_world, mature
from trader_domain.brain_records import OutcomeLabelRecordV2

if TYPE_CHECKING:
    from pathlib import Path

    from trader.adapters.base.transport import HttpRequest, HttpResponse


@pytest.mark.parametrize("completed", [0, 3])
def test_close_during_typed_rest_failure_does_not_read_or_publish_after_close(
    tmp_path: Path, completed: int
) -> None:
    async def run() -> None:
        async with labelled_world(tmp_path) as source:
            await mature(source)
            release, armed = asyncio.Event(), asyncio.Event()
            handler = source.world.http.handlers["/fapi/v1/klines"]
            calls = 0

            def answer(request: HttpRequest) -> HttpResponse:
                nonlocal calls
                index = calls
                calls += 1
                if index == completed:
                    return response({"code": -1000, "msg": "synthetic REST fault"}, status=500)
                result = handler(request)
                assert not isinstance(result, Exception)
                if calls == completed:
                    source.world.http.arrived.clear()
                    source.world.http.hold = release
                    armed.set()
                return result

            source.world.http.on("/fapi/v1/klines", answer)
            initial_requests = len(source.world.http.requests)
            if completed == 0:
                source.world.http.arrived.clear()
                source.world.http.hold = release
                armed.set()
            task = asyncio.create_task(source.owner.advance())
            try:
                await asyncio.wait_for(armed.wait(), WAIT_S)
                await asyncio.wait_for(source.world.http.arrived.wait(), WAIT_S)
                prefix = source.journal.replay()
                saved = tuple(
                    entry.record_hash
                    for entry in prefix
                    if isinstance(entry.record, OutcomeLabelRecordV2)
                )
                assert len(saved) == completed
                source.owner.close()
                release.set()
                result = await asyncio.wait_for(task, WAIT_S)
                assert len(source.world.http.requests) - initial_requests == completed + 1
                after = source.journal.replay()
                assert after[: len(prefix)] == prefix
                assert tuple(entry.record.kind for entry in after[len(prefix) :]) == ()
                assert result.record_hashes == saved
                assert result.reason == "LABEL_OWNER_CLOSED"
            finally:
                release.set()
                source.world.http.hold = None
                if not task.done():
                    task.cancel()
                await asyncio.gather(task, return_exceptions=True)

    asyncio.run(run())
