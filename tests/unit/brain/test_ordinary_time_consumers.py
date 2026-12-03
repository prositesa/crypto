"""Ordinary-time controls using the real Cycle/Plan/INV/publisher unit owner.

The injected result/terminal and output-header inputs are explicitly external
unit DATA. They prove correlation and chronology handling, never authenticated
native execution, Root cleanup, OS identity or financial authority. No model is
called. The original missing-proof controls remain separate and unchanged.
"""

from __future__ import annotations

import asyncio
import dataclasses
import json
from contextlib import suppress
from typing import TYPE_CHECKING

import pytest

from tests.unit.brain import pack_builders as packs
from tests.unit.brain import record_builders as old
from tests.unit.brain import test_original_timing_runtime as timing
from tests.unit.brain.test_attest_result import output
from tests.unit.brain.test_candidate_discussion_production import production_world
from tests.unit.brain.test_candidate_production import declared_answer
from tests.unit.brain.test_cli_parsers import INIT, _lines, _result
from tests.unit.brain.test_final_v2_production import final_v2_answer
from tests.unit.brain.test_hb1_actual_producers import native_answer
from tests.unit.brain.test_native_completion_bridge import (
    answer_data,
    completion_data,
    native_frame,
)
from tests.unit.brain.test_original_export_clamp import _cycle
from tests.unit.brain.test_original_window_consumers import _original_native_chain
from tests.unit.brain.test_original_window_producer import BracketClock
from tests.unit.service import brain_status_fixture as status_data
from tests.unit.service.brain_status_fixture import owned_status_files as owned_status_files  # noqa: PLC0414 -- Original real file/owner fixture with explicit unit DATA identity.
from tests.unit.service.test_brain_orders import _original_native_request
from trader.agent.brain.call_timing import assess_owned_call_timing
from trader.agent.brain.runtime import RuntimeRefusedError
from trader.sys.service.brain_account_context import ContextIdentity
from trader_domain.brain_catalog import ProviderId, Role
from trader_domain.brain_invocation import OriginalCallWindowV1
from trader_domain.brain_outputs import Abstain, Parsed
from trader_domain.brain_records import (
    AiCallPlannedRecord,
    AiCallRecordV3,
    AiDispatchRecordV3,
    AiInvocationRecordV3,
    DecisionRecordV3,
)
from trader_domain.brain_wire import (
    BrainCallResult,
    BrainInvocationV2,
    BrainReason,
    InvocationMetadataV2,
    LinkFrame,
    raw_call_bytes,
)
from trader_domain.clock import NS_PER_MS
from trader_harness.supervisor.attest_output import AttestOutputError, digest
from trader_harness.supervisor.attest_result import result_from_output

if TYPE_CHECKING:
    from pathlib import Path

    from tests.unit.brain.test_hb1_actual_producers import ProducerWorld
    from trader.agent.brain.cycle import BrainCycleEngine, CycleRun
    from trader.agent.brain.runtime import CallReceipt
    from trader_domain.brain_pack import EvidencePack


async def _close(engine: BrainCycleEngine, task: asyncio.Task[CycleRun]) -> None:
    try:
        if not task.done():
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task
        else:
            task.result()
    finally:
        await engine.close()


def test_actual_timed_invocation_retains_role_window_and_original_native_payload(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:
        async with timing.ready(
            tmp_path, owned_status_files, native_invocations=True, clock=BracketClock(old.AT_NS)
        ) as rig:
            engine = _cycle(rig)
            task = asyncio.create_task(engine.run_boundary(packs.AS_OF_MS))
            try:
                frame = await native_frame(rig, task)
                _start, plan, parent = _original_native_chain(rig, frame)
                fields = frame.context.model_dump(mode="python")
                window = OriginalCallWindowV1.model_validate(fields["original_call_window"])
                (debit,) = (
                    e.record
                    for e in rig.journal.replay()
                    if isinstance(e.record, AiDispatchRecordV3)
                )
                cap = assess_owned_call_timing(
                    plan.original_deadline, debit.dispatched, original_window=parent
                ).deadline_mono_ns
                assert window.expires_mono_ns == cap
                assert (window.issued_mono_ns, window.boot_id, window.time_namespace) == (
                    parent.issued_mono_ns,
                    parent.boot_id,
                    parent.time_namespace,
                )
                (invocation,) = (
                    e.record
                    for e in rig.journal.replay()
                    if isinstance(e.record, AiInvocationRecordV3)
                )
                assert invocation.context == frame.context
                # A legacy None context emits the exact old native CallRun bytes.
                legacy_fields = dict(fields)
                legacy_fields.pop("original_call_window")
                legacy = BrainInvocationV2(
                    context=InvocationMetadataV2.model_validate(legacy_fields, strict=True),
                    request=frame.request,
                    output_schema_json=frame.output_schema_json,
                )
                assert "original_call_window" not in legacy.context.model_dump(mode="python")
                assert raw_call_bytes(legacy) == raw_call_bytes(frame)
                assert frame.context.request_sha256 == legacy.context.request_sha256
                assert (
                    frame.context.expected_charter_sha256 == legacy.context.expected_charter_sha256
                )
                result = answer_data(rig, frame)
                receipt = rig.runtime.receive(rig.connected.session, result)
                assert receipt is not None
                assert isinstance(receipt.parsed, Parsed)
                assert (await asyncio.wait_for(task, timing.WAIT_S)).state == "COMPLETE"
            finally:
                await _close(engine, task)

    asyncio.run(run())


@pytest.mark.parametrize("move", ["host_forward", "host_rollback", "exchange_forward"])
def test_actual_core_receipt_keeps_original_mono_eligibility_when_labels_move(
    tmp_path: Path, owned_status_files: Path, move: str
) -> None:
    async def run() -> None:
        async with timing.ready(
            tmp_path, owned_status_files, native_invocations=True, clock=BracketClock(old.AT_NS)
        ) as rig:
            engine = _cycle(rig)
            task = asyncio.create_task(engine.run_boundary(packs.AS_OF_MS))
            try:
                frame = await native_frame(rig, task)
                pending = rig.runtime._pending[frame.request.request_id]
                publication = pending.publication
                assert publication is not None
                rig.clock.advance_ns(
                    publication.expires_mono_ns - rig.clock.monotonic_ns() - 100 * NS_PER_MS
                )
                if move == "exchange_forward":
                    rig.observations.offset_ns = 200 * NS_PER_MS
                else:
                    rig.clock.step_utc_ns((200 if move == "host_forward" else -200) * NS_PER_MS)
                result = answer_data(rig, frame)
                receipt = rig.runtime.receive(rig.connected.session, result)
                assert receipt is not None
                assert isinstance(receipt.parsed, Parsed)
                (record,) = (
                    e.record for e in rig.journal.replay() if e.record_hash == receipt.journal_hash
                )
                assert isinstance(record, AiCallRecordV3)
                assert record.result == result
                assert record.received.observation is not None
                assert record.received.observation.monotonic_ns < publication.expires_mono_ns
                assert (await asyncio.wait_for(task, timing.WAIT_S)).state == "COMPLETE"
            finally:
                await _close(engine, task)

    asyncio.run(run())


@pytest.mark.parametrize("move", ["forward", "rollback", "expired"])
def test_actual_caller_brackets_remain_raw_and_native_mono_interval_is_not_rebased(
    tmp_path: Path, owned_status_files: Path, move: str
) -> None:
    async def run() -> None:
        clock = BracketClock(old.AT_NS)
        async with timing.ready(
            tmp_path, owned_status_files, native_invocations=True, clock=clock
        ) as rig:
            engine = _cycle(rig)
            task = asyncio.create_task(engine.run_boundary(packs.AS_OF_MS))
            try:
                frame = await native_frame(rig, task)
                window = OriginalCallWindowV1.model_validate(
                    frame.context.model_dump(mode="python")["original_call_window"]
                )
                started = clock.read_bracket()
                rig.clock.advance_ns(NS_PER_MS)
                if move == "expired":
                    rig.clock.advance_ns(window.expires_mono_ns - rig.clock.monotonic_ns())
                else:
                    rig.clock.step_utc_ns((2 if move == "forward" else -2) * NS_PER_MS)
                text = _lines(
                    INIT, _result(structured_output=packs.forecast_answer(packs.evidence_pack()))
                )
                stdout = ("\n".join(text) + "\n").encode()
                # Existing declared native output DATA has its own native MONO
                # interval. Do not project it into this caller's UTC or MONO.
                header = dataclasses.replace(
                    output(),
                    provider_id=frame.context.provider_id.value,
                    runner_uid=frame.context.runner_uid,
                    call_id=frame.context.call_id,
                    episode_id=frame.context.episode_id,
                    model=frame.request.model_id,
                    cli_version=rig.connected.session.hello.cli_version,
                    stdout_bytes=len(stdout),
                    stdout_sha256=digest(stdout),
                    schema_sha256=frame.context.schema_sha256,
                )
                native_span = header.t_start_ns, header.t_end_ns
                if move == "expired":
                    with pytest.raises(AttestOutputError):
                        result_from_output(
                            frame.request,
                            header,
                            stdout,
                            b"",
                            rig.clock,
                            ordinary_window=window,
                            native_completion=completion_data(frame),
                            operation_start=started,
                        )
                else:
                    result = result_from_output(
                        frame.request,
                        header,
                        stdout,
                        b"",
                        rig.clock,
                        ordinary_window=window,
                        native_completion=completion_data(frame),
                        operation_start=started,
                    )
                    assert result.started_utc_ns == started.host_utc_ns
                    assert result.received_utc_ns == rig.clock.now_utc_ns()
                    assert result.latency_ms == NS_PER_MS // NS_PER_MS
                    assert result.native_completion == completion_data(frame)
                    if move == "rollback":
                        assert result.received_utc_ns < result.started_utc_ns
                    assert (header.t_start_ns, header.t_end_ns) == native_span
                # Retire only with an explicit declared terminal DATA result;
                # the expired/failed semantic observation itself proves none.
                result = answer_data(rig, frame)
                receipt = rig.runtime.receive(rig.connected.session, result)
                assert receipt is not None
                await asyncio.wait_for(task, timing.WAIT_S)
            finally:
                await _close(engine, task)

    asyncio.run(run())


async def _drive_final_at_original_cap(  # noqa: PLR0912, PLR0915 -- Preserve the original finite driver and all original physical/native assertions.
    given: ProducerWorld,
    cycle: BrainCycleEngine,
    root: Path,
    pack: EvidencePack,
    boundary: int,
    *,
    expired: bool,
) -> tuple[CycleRun, tuple[CallReceipt, ...]]:
    """Existing finite native-frame driver; terminal inputs are declared UNIT DATA."""
    task = asyncio.create_task(cycle.run_boundary(boundary))
    waiting = {
        asyncio.create_task(channel.sent.get()): provider
        for provider, channel in given.channels.items()
    }
    finals: list[CallReceipt] = []
    try:
        while True:
            done, _ = await asyncio.wait(
                (task, *waiting), timeout=timing.WAIT_S, return_when=asyncio.FIRST_COMPLETED
            )
            assert done, "actual production did not dispatch or reach its terminal"
            for child in tuple(waiting):
                if child not in done:
                    continue
                provider = waiting.pop(child)
                frame = child.result()
                assert isinstance(frame, LinkFrame)
                assert isinstance(frame.body, BrainInvocationV2)
                assert frame.body.context.provider_id is provider
                request, _invocation = _original_native_request(given, frame, root, pack)
                if request.role is Role.FINAL:
                    assert not finals
                    records = {entry.record_hash: entry.record for entry in given.journal.replay()}
                    debit = records[frame.body.context.dispatch_record_hash]
                    assert isinstance(debit, AiDispatchRecordV3)
                    plan = records[debit.planned_record_hash]
                    assert isinstance(plan, AiCallPlannedRecord)
                    window = frame.body.context.original_call_window
                    assert window is not None
                    publication = given.runtime._pending[request.request_id].publication
                    assert publication is not None
                    cap = assess_owned_call_timing(
                        plan.original_deadline, debit.dispatched, original_window=window
                    ).deadline_mono_ns
                    assert cap is not None
                    assert cap <= publication.expires_mono_ns
                    target = cap if expired else cap - 100 * NS_PER_MS
                    given.clock.advance_ns(target - given.clock.monotonic_ns())
                    if not expired:
                        # Fresh selected sample from the same actual observation owner;
                        # its corrected label may cross D while original MONO remains live.
                        given.observations.offset_ns = 200 * NS_PER_MS
                    document = final_v2_answer(pack, "entry")
                else:
                    document = declared_answer(pack, request.role)
                declared = native_answer(given, provider, request, json.dumps(document))
                native = BrainCallResult.model_validate(
                    {
                        **declared.model_dump(mode="python"),
                        "native_completion": completion_data(frame.body),
                    },
                    strict=True,
                )
                receipt = given.runtime.receive(given.sessions[provider], native)
                assert receipt is not None
                if request.role is Role.FINAL:
                    finals.append(receipt)
                else:
                    assert isinstance(receipt.parsed, Parsed)
                waiting[asyncio.create_task(given.channels[provider].sent.get())] = provider
            if task in done:
                return task.result(), tuple(finals)
    finally:
        for owned_task in (*waiting, task):
            if not owned_task.done():
                owned_task.cancel()
        for owned_task in (*waiting, task):
            with suppress(asyncio.CancelledError):
                await owned_task


@pytest.mark.parametrize(
    "expired", [False, True], ids=["within-cap-offset-step", "real-mono-expired"]
)
def test_actual_final_is_decided_by_original_mono_cap_before_authority_reader(
    tmp_path: Path,
    owned_status_files: Path,
    expired: bool,
) -> None:
    async def run() -> None:
        async with production_world(
            tmp_path,
            owned_status_files,
            clock=BracketClock(old.AT_NS),
            native_invocations=True,
        ) as (given, cycle, pack, boundary):
            result, finals = await _drive_final_at_original_cap(
                given,
                cycle,
                owned_status_files,
                pack,
                boundary,
                expired=expired,
            )
            (final,) = finals
            entries = {entry.record_hash: entry.record for entry in given.journal.replay()}
            call = entries[final.journal_hash]
            assert isinstance(call, AiCallRecordV3)
            assert call.result.native_completion is not None
            debit = entries[call.dispatch_record_hash]
            assert isinstance(debit, AiDispatchRecordV3)
            plan = entries[debit.planned_record_hash]
            assert isinstance(plan, AiCallPlannedRecord)
            assert call.received.observation is not None
            if expired:
                assert isinstance(final.parsed, Abstain)
                assert final.parsed.reason is BrainReason.LATE
                assert call.check_reason is BrainReason.LATE
            else:
                assert isinstance(final.parsed, Parsed), final.parsed
                assert call.received.exchange_ms is not None
                assert call.received.exchange_ms > plan.original_deadline.deadline_exch_ms
                (decision_hash,) = result.decision_record_hashes
                decision = entries[decision_hash]
                assert isinstance(decision, DecisionRecordV3)
                assert decision.final_call_record_hash == final.journal_hash

    asyncio.run(run())


def test_historical_unpaired_start_cannot_mint_a_new_native_window(
    tmp_path: Path,
    owned_status_files: Path,
) -> None:
    async def run() -> None:
        async with timing.ready(
            tmp_path,
            owned_status_files,
            native_invocations=True,
            clock=BracketClock(old.AT_NS),
        ) as rig:
            # This existing original legacy fixture captures timing DATA but has
            # no paired START window. Never rewrite it or infer current boot.
            _compiled, job = rig.compiled()
            before = rig.journal.replay()
            budget = rig.runtime.budget.view(ProviderId.CLAUDE_CLI)
            with pytest.raises(RuntimeRefusedError, match="ORIGINAL_CALL_WINDOW_UNAVAILABLE"):
                rig.runtime.submit(job)
            assert rig.journal.replay() == before
            assert rig.runtime.budget.view(ProviderId.CLAUDE_CLI) == budget
            assert rig.channel.sent.empty()

    asyncio.run(run())


@pytest.mark.parametrize("changed", ["boot", "namespace"])
def test_actual_current_owner_domain_change_closes_effects_without_losing_terminal(
    tmp_path: Path,
    owned_status_files: Path,
    monkeypatch: pytest.MonkeyPatch,
    changed: str,
) -> None:
    async def run() -> None:
        async with timing.ready(
            tmp_path,
            owned_status_files,
            native_invocations=True,
            clock=BracketClock(old.AT_NS),
        ) as rig:
            engine = _cycle(rig)
            task = asyncio.create_task(engine.run_boundary(packs.AS_OF_MS))
            try:
                frame = await native_frame(rig, task)
                identity = status_data._IdentityData().measure()
                current = ContextIdentity(
                    "11234567-0123-4567-89ab-0123456789ab"
                    if changed == "boot"
                    else identity.boot_id,
                    "time:[7]" if changed == "namespace" else identity.time_namespace,
                )
                native = answer_data(rig, frame)
                with monkeypatch.context() as owner:
                    owner.setattr(status_data._IdentityData, "measure", lambda _self: current)
                    receipt = rig.runtime.receive(rig.connected.session, native)
                assert receipt is not None
                assert isinstance(receipt.parsed, Abstain)
                assert receipt.parsed.reason is BrainReason.STALE_RESPONSE
                (call,) = (
                    entry.record
                    for entry in rig.journal.replay()
                    if entry.record_hash == receipt.journal_hash
                )
                assert isinstance(call, AiCallRecordV3)
                assert call.result.native_completion == native.native_completion
                await asyncio.wait_for(task, timing.WAIT_S)
            finally:
                await _close(engine, task)

    asyncio.run(run())
