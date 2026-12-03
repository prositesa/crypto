"""Actual public owner reconnect/audit over declared unit DATA, not native authentication."""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

from tests.unit.brain import test_original_timing_runtime as timing_data
from tests.unit.brain import test_work_pipeline as work_data
from tests.unit.brain.test_budget import P
from tests.unit.brain.test_management_completion_receipt import BracketClockData
from tests.unit.brain.test_original_timing_runtime import WAIT_S, Channel
from tests.unit.service.brain_status_fixture import owned_status_files as owned_status_files  # noqa: PLC0414 -- Existing explicit test-file custody DATA, no native grant.
from trader_domain.brain_outputs import Abstain
from trader_domain.brain_records import AiCallRecordV5, CheckStatus, WorkCheckedCompletionV1
from trader_domain.brain_wire import BrainReason

if TYPE_CHECKING:
    from pathlib import Path

    import pytest


def test_reconnected_original_nonce_records_terminal_data_without_reusing_old_semantic_owner(
    tmp_path: Path, owned_status_files: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(timing_data, "ManualClock", BracketClockData)

    async def run() -> None:
        async with timing_data.ready(tmp_path, owned_status_files, native_invocations=True) as rig:
            declared = work_data.declare(rig)
            future, frame = await work_data.issued(rig, declared, declared.requests[0])
            native = work_data.answer(rig, frame, declared.pack)
            publication = rig.runtime._pending[native.request_id].publication
            assert publication is not None
            before = rig.runtime.budget.view(P)
            original_session = rig.connected.session
            rig.runtime.detach(original_session)
            channel = Channel(rig.journal)
            current = rig.runtime.attach(original_session.peer_uid, original_session.hello, channel)
            assert current is not original_session
            assert current.hello.start_nonce == frame.context.start_nonce
            assert rig.runtime.forecast_routes() == ()
            receipt = await rig.runtime.receive_completion(current, native)
            assert receipt is not None
            assert receipt is await asyncio.wait_for(future, WAIT_S)
            assert isinstance(receipt.parsed, Abstain)
            assert receipt.parsed.reason is BrainReason.STALE_RESPONSE
            completed = next(
                e.record for e in rig.journal.replay() if e.record_hash == receipt.journal_hash
            )
            assert isinstance(completed, AiCallRecordV5)
            assert isinstance(completed.completion, WorkCheckedCompletionV1)
            assert completed.completion.check is CheckStatus.ABSTAIN
            assert completed.completion.result.context == frame.context
            assert completed.completion_receipt.publication == publication
            assert native.request_id not in rig.runtime._pending
            assert rig.runtime.budget.view(P).hour == before.hour
            assert rig.runtime.budget.view(P).in_flight == 0
            assert rig.runtime.forecast_routes() == ()
            assert channel.sent.empty()
            assert rig.channel.sent.empty()
            exact = rig.journal.replay()
            assert await rig.runtime.receive_completion(current, native) is None
            assert rig.journal.replay() == exact

    asyncio.run(run())
