"""Core Pending/accounting causals with declared external completion DATA.

The real cycle, journal, queue, INV/frame, clock and replay owners are used.
Direct result injection proves DATA agreement only, not authenticated native
execution, Root retirement, custody or financial authority. No model is called.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
from contextlib import suppress
from typing import TYPE_CHECKING

import pytest

from tests.safebox.attestd.test_helper_client import terminal
from tests.unit.brain import pack_builders as packs
from tests.unit.brain import record_builders as old
from tests.unit.brain import test_original_timing_runtime as timing
from tests.unit.brain.test_budget import P, policy
from tests.unit.brain.test_original_window_producer import BracketClock, cycle
from tests.unit.service.brain_status_fixture import owned_status_files as owned_status_files  # noqa: PLC0414 -- Same real file/owner fixture, explicit unit DATA.
from trader.agent.brain.budget import CallBudget
from trader.agent.brain.completion import ordinary_native_binding
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.providers_state import provider_state_digest
from trader.agent.brain.runtime import BrainJob, RuntimeRefusedError
from trader_domain.brain_outputs import Abstain
from trader_domain.brain_records import (
    AiCallPlannedRecord,
    AiCallRecordV3,
    AiCallRecordV4,
    AiDispatchRecordV3,
    CheckStatus,
    DecisionRecordV3,
)
from trader_domain.brain_wire import (
    BrainCallResult,
    BrainInvocationV2,
    BrainReason,
    CallOutcome,
    NativeCallCompletionV1,
    raw_call_bytes,
)
from trader_safebox.attestd.helper_client import decode_terminal

if TYPE_CHECKING:
    from pathlib import Path


def completion_data(frame: BrainInvocationV2, *, reason: str = "EXITED") -> NativeCallCompletionV1:
    """Explicit synthetic Root terminal input, never an authenticated receipt."""
    received = decode_terminal(terminal(reason=reason))
    return NativeCallCompletionV1.model_validate(
        {
            "call_payload_sha256": hashlib.sha256(raw_call_bytes(frame)).hexdigest(),
            "reason": received.reason,
            "wait_status": received.wait_status,
            "peak_rss_bytes": received.peak_rss_bytes,
            "exit_code": received.exit_code,
            "signal": received.signal,
        },
        strict=True,
    )


def answer_data(
    rig: timing.Rig,
    frame: BrainInvocationV2,
    *,
    native_reason: BrainReason | None = None,
    secret: bool = False,
) -> BrainCallResult:
    (plan,) = (
        e.record
        for e in rig.journal.replay()
        if isinstance(e.record, AiCallPlannedRecord)
        and e.record.request.request_id == frame.request.request_id
    )
    pack = packs.evidence_pack()
    job = BrainJob(P, frame.request, None, None, 0, 0, pack, None, plan=plan)
    text = json.dumps(packs.forecast_answer(pack))
    if secret:
        text = '{"api_key":"sk-' + "x" * 48 + '"}'
    result = rig.connected.answer(
        rig.clock,
        job,
        output_json=text,
        output_sha256=hashlib.sha256(text.encode()).hexdigest(),
    )
    fields = dict(result)
    fields["native_completion"] = completion_data(
        frame, reason="TIMEOUT" if native_reason is BrainReason.TIMEOUT else "EXITED"
    )
    if native_reason is not None:
        fields.update(
            outcome=CallOutcome.ABSTAIN,
            reason=native_reason,
            detail_code="original_native_timeout",
            output_json=None,
            output_sha256=None,
        )
    return BrainCallResult.model_validate(fields, strict=True)


async def native_frame[T](rig: timing.Rig, task: asyncio.Task[T]) -> BrainInvocationV2:
    frame = await timing.frame_before_terminal(rig.channel.sent, task)
    assert isinstance(frame.body, BrainInvocationV2)
    return frame.body


def assert_late_record(
    rig: timing.Rig,
    journal_hash: str,
    result: BrainCallResult,
    native_reason: BrainReason | None,
) -> None:
    (entry,) = (e for e in rig.journal.replay() if e.record_hash == journal_hash)
    assert isinstance(entry.record, AiCallRecordV3)
    assert entry.record.result.native_completion == result.native_completion
    assert entry.record.result.outcome is result.outcome
    if native_reason is None:
        assert entry.record.check is CheckStatus.ABSTAIN
        assert entry.record.check_reason is BrainReason.LATE
    else:
        assert entry.record.check is CheckStatus.NOT_CHECKED
        assert entry.record.result.reason is native_reason


@pytest.mark.parametrize("native_reason", [None, BrainReason.TIMEOUT])
def test_expiry_retains_same_pending_until_correlated_terminal_without_semantic_effects(
    tmp_path: Path,
    owned_status_files: Path,
    native_reason: BrainReason | None,
) -> None:
    async def run() -> None:
        clock = BracketClock(old.AT_NS)
        async with timing.ready(
            tmp_path, owned_status_files, native_invocations=True, clock=clock
        ) as rig:
            engine, _policy = cycle(rig)
            engine.bind_original_timing()
            task = asyncio.create_task(engine.run_boundary(packs.AS_OF_MS))
            try:
                frame = await native_frame(rig, task)
                request_id = frame.request.request_id
                pending = rig.runtime._pending[request_id]
                (debit,) = (
                    e.record
                    for e in rig.journal.replay()
                    if isinstance(e.record, AiDispatchRecordV3)
                )
                binding = ordinary_native_binding(rig.journal.replay(), debit)
                assert binding is not None
                assert (
                    binding.invocation.call_payload_sha256
                    == hashlib.sha256(raw_call_bytes(frame)).hexdigest()
                )
                before = rig.runtime.budget.view(P)
                clock.advance_ns(binding.window.expires_mono_ns - clock.monotonic_ns())
                rig.runtime._expire(clock.now_utc_ns())
                assert rig.runtime._pending[request_id] is pending
                assert pending.effect_closed
                assert pending.queued.future.done()
                assert rig.runtime.budget.view(P).in_flight == 1
                assert rig.runtime.budget.view(P).hour == before.hour
                # Repeating expiry cannot append, charge, retry or remove the borrower.
                prefix = rig.journal.replay()
                rig.runtime._expire(clock.now_utc_ns())
                assert rig.journal.replay() == prefix
                result = answer_data(rig, frame, native_reason=native_reason)
                receipt = rig.runtime.receive(rig.connected.session, result)
                assert receipt is not None
                assert isinstance(receipt.parsed, Abstain)
                assert_late_record(rig, receipt.journal_hash, result, native_reason)
                assert request_id not in rig.runtime._pending
                assert rig.runtime.budget.view(P).in_flight == 0
                assert rig.runtime.budget.view(P).hour == before.hour
                assert not any(isinstance(e.record, DecisionRecordV3) for e in rig.journal.replay())
                await asyncio.wait_for(task, timing.WAIT_S)
            finally:
                if not task.done():
                    task.cancel()
                    with suppress(asyncio.CancelledError):
                        await task
                await engine.close()
        with BrainJournal.open(
            tmp_path / "journal", clock, state_digest=provider_state_digest
        ) as reopened:
            rebuilt = CallBudget(reopened, clock, policy()).view(P)
            assert rebuilt.in_flight == 0
            assert rebuilt.hour == before.hour

    asyncio.run(run())


def test_missing_completion_stays_unknown_after_close_and_reopen(
    tmp_path: Path,
    owned_status_files: Path,
) -> None:
    clock = BracketClock(old.AT_NS)

    async def exercise() -> None:
        async with timing.ready(
            tmp_path, owned_status_files, native_invocations=True, clock=clock
        ) as rig:
            engine, _policy = cycle(rig)
            engine.bind_original_timing()
            task = asyncio.create_task(engine.run_boundary(packs.AS_OF_MS))
            try:
                frame = await native_frame(rig, task)
                result = answer_data(rig, frame)
                without = BrainCallResult.model_validate(
                    {**dict(result), "native_completion": None}, strict=True
                )
                assert rig.runtime.receive(rig.connected.session, without) is None
                assert rig.runtime.budget.view(P).in_flight == 1
                assert not any(isinstance(e.record, AiCallRecordV3) for e in rig.journal.replay())
                await asyncio.wait_for(task, timing.WAIT_S)
            finally:
                if not task.done():
                    task.cancel()
                    with suppress(asyncio.CancelledError):
                        await task
                await engine.close()

    async def run() -> None:
        with pytest.raises(RuntimeRefusedError, match="NATIVE_RETIREMENT_UNCONFIRMED"):
            await exercise()

    asyncio.run(run())
    with BrainJournal.open(
        tmp_path / "journal", clock, state_digest=provider_state_digest
    ) as reopened:
        assert CallBudget(reopened, clock, policy()).view(P).in_flight == 1


def test_secret_redaction_keeps_only_safe_terminal_companion(
    tmp_path: Path,
    owned_status_files: Path,
) -> None:
    async def run() -> None:
        clock = BracketClock(old.AT_NS)
        async with timing.ready(
            tmp_path, owned_status_files, native_invocations=True, clock=clock
        ) as rig:
            engine, _policy = cycle(rig)
            engine.bind_original_timing()
            task = asyncio.create_task(engine.run_boundary(packs.AS_OF_MS))
            try:
                frame = await native_frame(rig, task)
                result = answer_data(rig, frame, secret=True)
                receipt = rig.runtime.receive(rig.connected.session, result)
                assert receipt is not None
                (record,) = (
                    e.record for e in rig.journal.replay() if e.record_hash == receipt.journal_hash
                )
                assert isinstance(record, AiCallRecordV4)
                assert record.native_completion == result.native_completion
                assert record.completion_receipt is None
                assert result.output_json is not None
                document = record.model_dump_json()
                assert "output_json" not in document
                assert "sk-" + "x" * 48 not in document
                assert rig.runtime.budget.view(P).in_flight == 0
                await asyncio.wait_for(task, timing.WAIT_S)
            finally:
                if not task.done():
                    task.cancel()
                    with suppress(asyncio.CancelledError):
                        await task
                await engine.close()

    asyncio.run(run())
