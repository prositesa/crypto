"""Original Cycle -> Plan -> publisher/export admission controls over unit DATA.

The current original factory, compiler, queue, journal and protected export
codec are used unchanged. Directory/peer/identity fixtures prove no native
custody, provider execution, actor deadline, physical retirement or slot release.
No model is called and no unadopted Runtime/Budget supplier is imported.
"""

from __future__ import annotations

import asyncio
import hashlib
from contextlib import suppress
from typing import TYPE_CHECKING

import pytest

from tests.safebox.attestd.test_slots import profiles
from tests.unit.brain import pack_builders as packs
from tests.unit.brain import record_builders as old
from tests.unit.brain import test_original_timing_runtime as timing
from tests.unit.brain.test_original_window_consumers import _original_native_chain
from tests.unit.brain.test_original_window_producer import BracketClock
from tests.unit.service import brain_status_fixture as status_data
from tests.unit.service.brain_status_fixture import owned_status_files as owned_status_files  # noqa: PLC0414 -- Original explicit unit directory-custody profile.
from trader.agent.brain.call_timing import assess_owned_call_timing
from trader.agent.brain.cycle import BrainCycleEngine, CyclePolicy
from trader.agent.brain.pack import PackBuild
from trader.agent.brain.prompts import compile_forecast_call
from trader.sys.service.brain_account_context import AccountContextPublisher, ContextIdentity
from trader_domain.brain_invocation import read_call_export
from trader_domain.brain_records import (
    AiDispatchRecordV3,
    AiInvocationRecordV3,
    CycleFinishedRecord,
    CycleRequestState,
)
from trader_domain.brain_wire import BrainInvocationV2, raw_call_bytes
from trader_domain.clock import NS_PER_MS
from trader_safebox.attestd.accounts import AccountContextError, _decode
from trader_safebox.attestd.protocol import bind_call, decode_call

if TYPE_CHECKING:
    from pathlib import Path

    from trader.agent.brain.cycle import CycleRun
    from trader_domain.brain_invocation import InvocationPublication
    from trader_domain.brain_records import JournalEntry
    from trader_domain.brain_wire import NativeBrainInvocation


def _cycle(rig: timing.Rig) -> BrainCycleEngine:
    """The actual original producer with an existing allowed 120s role policy."""
    pack = packs.evidence_pack()
    policy = CyclePolicy(
        enabled=True,
        symbols=tuple(sorted(pack.symbol_names())),
        cycle_offset_s=30,
        forecast_deadline_s=120,
        horizons_s=(3600, 14400),
        max_repair=1,
    )
    engine = BrainCycleEngine(
        rig.runtime,
        rig.clock,
        build_pack=lambda _cut, _symbols: PackBuild(pack, ()),
        exchange_ms=lambda: rig.clock.now_utc_ns() // NS_PER_MS,
        policy=lambda: policy,
        prepare=compile_forecast_call,
    )
    engine.bind_original_timing()
    return engine


async def _close_cycle(engine: BrainCycleEngine, task: asyncio.Task[CycleRun]) -> None:
    try:
        if not task.done():
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task
        else:
            task.result()
    finally:
        await engine.close()


@pytest.mark.parametrize("proof", ["role_cap", "attest_permit"])
def test_actual_export_never_outlives_original_role_cap_after_allowed_wall_rollback(
    tmp_path: Path, owned_status_files: Path, monkeypatch: pytest.MonkeyPatch, proof: str
) -> None:
    async def run() -> None:
        async with timing.ready(
            tmp_path, owned_status_files, native_invocations=True, clock=BracketClock(old.AT_NS)
        ) as rig:
            engine = _cycle(rig)
            original_publish = AccountContextPublisher.publish_invocation
            published: list[InvocationPublication] = []

            def publish(
                self: AccountContextPublisher,
                frame: NativeBrainInvocation,
                dispatch: JournalEntry,
                invocation: JournalEntry,
            ) -> InvocationPublication:
                # Actual recorded Plan/debit/INV already exist. Move this same
                # declared clock: +3ms mono/+1ms UTC, a permitted 2ms rollback.
                if isinstance(dispatch.record, AiDispatchRecordV3):
                    rig.clock.advance_ns(3 * NS_PER_MS)
                    rig.clock.step_utc_ns(-2 * NS_PER_MS)
                result = original_publish(self, frame, dispatch, invocation)
                published.append(result)
                return result

            with monkeypatch.context() as source:
                source.setattr(AccountContextPublisher, "publish_invocation", publish)
                task = asyncio.create_task(engine.run_boundary(packs.AS_OF_MS))
                try:
                    frame = await timing.frame_before_terminal(rig.channel.sent, task)
                    assert isinstance(frame.body, BrainInvocationV2)
                    _start, plan, window = _original_native_chain(rig, frame.body)
                    entries = rig.journal.replay()
                    (debit,) = (e for e in entries if isinstance(e.record, AiDispatchRecordV3))
                    assert isinstance(debit.record, AiDispatchRecordV3)
                    cap = assess_owned_call_timing(
                        plan.original_deadline,
                        debit.record.dispatched,
                        original_window=window,
                    ).deadline_mono_ns
                    assert cap is not None
                    (publication,) = published
                    digest = hashlib.sha256(raw_call_bytes(frame.body)).hexdigest()
                    path = (
                        owned_status_files / "calls" / f"{frame.body.context.call_id}.{digest}.json"
                    )
                    raw = path.read_bytes()
                    row = read_call_export(raw)
                    assert row["dispatch_record_hash"] == debit.record_hash
                    assert row["call_payload_sha256"] == digest
                    assert row["request_sha256"] == frame.body.context.request_sha256
                    assert publication.issued_mono_ns == rig.clock.monotonic_ns()
                    if proof == "role_cap":
                        assert row["expires_mono_ns"] == publication.expires_mono_ns == cap
                    else:
                        call = bind_call(
                            decode_call(raw_call_bytes(frame.body)),
                            peer_uid=frame.body.context.runner_uid,
                            profiles=profiles(),
                        )

                        def permit(at: int) -> None:
                            binding = _decode(
                                raw,
                                call.profile,
                                clock_ns=at,
                                boot_id=window.boot_id,
                                time_namespace=window.time_namespace,
                                call=call,
                            )
                            assert binding.account_id == plan.request.account_id

                        permit(rig.clock.monotonic_ns())
                        rig.clock.advance_ns(cap - rig.clock.monotonic_ns())
                        assert path.read_bytes() == raw
                        with pytest.raises(AccountContextError):
                            permit(rig.clock.monotonic_ns())
                finally:
                    await _close_cycle(engine, task)

    asyncio.run(run())


@pytest.mark.parametrize("changed", ["boot", "namespace", "unavailable"])
def test_actual_publisher_domain_failure_keeps_original_journal_without_send(
    tmp_path: Path, owned_status_files: Path, monkeypatch: pytest.MonkeyPatch, changed: str
) -> None:
    async def run() -> None:
        async with timing.ready(
            tmp_path, owned_status_files, native_invocations=True, clock=BracketClock(old.AT_NS)
        ) as rig:
            engine = _cycle(rig)
            identity = status_data._IdentityData().measure()
            original_publish = AccountContextPublisher.publish_invocation
            captured: list[NativeBrainInvocation] = []
            with monkeypatch.context() as source:

                def measure(_self: object) -> ContextIdentity:
                    if changed == "unavailable":
                        raise OSError("declared identity source unavailable")
                    return ContextIdentity(
                        "11234567-0123-4567-89ab-0123456789ab"
                        if changed == "boot"
                        else identity.boot_id,
                        "time:[7]" if changed == "namespace" else identity.time_namespace,
                    )

                def publish(
                    self: AccountContextPublisher,
                    frame: NativeBrainInvocation,
                    dispatch: JournalEntry,
                    invocation: JournalEntry,
                ) -> InvocationPublication:
                    if isinstance(dispatch.record, AiDispatchRecordV3):
                        captured.append(frame)
                        source.setattr(status_data._IdentityData, "measure", measure)
                    return original_publish(self, frame, dispatch, invocation)

                source.setattr(AccountContextPublisher, "publish_invocation", publish)
                task = asyncio.create_task(engine.run_boundary(packs.AS_OF_MS))
                try:
                    outcome = await asyncio.wait_for(task, timing.WAIT_S)
                    assert outcome.state == "INCOMPLETE"
                    (frame,) = captured
                    assert isinstance(frame, BrainInvocationV2)
                    _original_native_chain(rig, frame)
                    digest = hashlib.sha256(raw_call_bytes(frame)).hexdigest()
                    assert not (
                        owned_status_files / "calls" / f"{frame.context.call_id}.{digest}.json"
                    ).exists()
                    assert rig.channel.sent.empty()
                    _assert_one_original_unknown(rig)
                finally:
                    await _close_cycle(engine, task)

    asyncio.run(run())


def _assert_one_original_unknown(rig: timing.Rig) -> None:
    entries = rig.journal.replay()
    assert sum(isinstance(e.record, AiDispatchRecordV3) for e in entries) == 1
    assert sum(isinstance(e.record, AiInvocationRecordV3) for e in entries) == 1
    (finished,) = (e.record for e in entries if isinstance(e.record, CycleFinishedRecord))
    assert len(finished.requests) == 1
    assert finished.requests[0].state is CycleRequestState.DELIVERY_UNKNOWN


@pytest.mark.parametrize("stage", ["before_rename", "after_rename"])
def test_actual_publication_elapsed_keeps_original_cleanup_and_never_sends(
    tmp_path: Path, owned_status_files: Path, monkeypatch: pytest.MonkeyPatch, stage: str
) -> None:
    async def run() -> None:
        async with timing.ready(
            tmp_path, owned_status_files, native_invocations=True, clock=BracketClock(old.AT_NS)
        ) as rig:
            engine = _cycle(rig)
            original_clock = AccountContextPublisher._publication_clock
            original_publish = AccountContextPublisher.publish_invocation
            captured: list[NativeBrainInvocation] = []
            checks = 0

            def publish(
                self: AccountContextPublisher,
                frame: NativeBrainInvocation,
                dispatch: JournalEntry,
                invocation: JournalEntry,
            ) -> InvocationPublication:
                captured.append(frame)
                return original_publish(self, frame, dispatch, invocation)

            def publication_clock(
                self: AccountContextPublisher, value: dict[str, object], previous: int | None
            ) -> int | None:
                nonlocal checks
                checks += 1
                if checks == (1 if stage == "before_rename" else 2):
                    expiry = value["expires_mono_ns"]
                    assert type(expiry) is int
                    rig.clock.advance_ns(expiry - rig.clock.monotonic_ns())
                return original_clock(self, value, previous)

            with monkeypatch.context() as source:
                source.setattr(AccountContextPublisher, "publish_invocation", publish)
                source.setattr(AccountContextPublisher, "_publication_clock", publication_clock)
                task = asyncio.create_task(engine.run_boundary(packs.AS_OF_MS))
                try:
                    outcome = await asyncio.wait_for(task, timing.WAIT_S)
                    assert outcome.state == "INCOMPLETE"
                    assert checks == (1 if stage == "before_rename" else 2)
                    (frame,) = captured
                    assert isinstance(frame, BrainInvocationV2)
                    _original_native_chain(rig, frame)
                    digest = hashlib.sha256(raw_call_bytes(frame)).hexdigest()
                    path = owned_status_files / "calls" / f"{frame.context.call_id}.{digest}.json"
                    assert path.exists() == (stage == "after_rename")
                    assert rig.channel.sent.empty()
                    _assert_one_original_unknown(rig)
                finally:
                    await _close_cycle(engine, task)

    asyncio.run(run())
