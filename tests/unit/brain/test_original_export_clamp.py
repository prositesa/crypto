"""Original publisher/queue/fsync controls over declared keyless native unit DATA.

No provider, real credentials, OS authentication or physical-retirement authority
is provided by these fixtures. All protected bytes here are owned synthetic test
exports, read only by their exact original call path.
"""

from __future__ import annotations

import asyncio
import hashlib
from typing import TYPE_CHECKING

import pytest

from tests.safebox.attestd.test_slots import profiles
from tests.unit.brain import pack_builders as packs
from tests.unit.brain import record_builders as old
from tests.unit.brain import test_original_timing_runtime as timing
from tests.unit.brain.test_budget import P
from tests.unit.brain.test_original_window_producer import BracketClock
from tests.unit.brain.test_original_window_runtime import planned
from tests.unit.service import brain_status_fixture as status_data
from tests.unit.service.brain_status_fixture import owned_status_files as owned_status_files  # noqa: PLC0414 -- Original explicit keyless directory custody fixture.
from trader.agent.brain.call_timing import assess_owned_call_timing
from trader.agent.brain.discussion import late_deadline_ms
from trader.agent.brain.runtime import RuntimeRefusedError
from trader.sys.service.brain_account_context import AccountContextPublisher, ContextIdentity
from trader_domain.brain_invocation import read_call_export
from trader_domain.brain_records import (
    AiDispatchRecordV3,
    AiInvocationRecordV3,
    CycleStartedRecordV3,
)
from trader_domain.brain_wire import BrainInvocationV2, raw_call_bytes
from trader_domain.clock import NS_PER_MS
from trader_safebox.attestd.accounts import AccountContextError, _decode
from trader_safebox.attestd.protocol import bind_call, decode_call

if TYPE_CHECKING:
    from pathlib import Path

    from trader_domain.brain_invocation import InvocationPublication
    from trader_domain.brain_records import JournalEntry
    from trader_domain.brain_wire import NativeBrainInvocation


@pytest.mark.parametrize("proof", ["role_cap", "attest_slot"])
def test_actual_protected_export_never_outlives_role_cap_after_allowed_wall_rollback(
    tmp_path: Path, owned_status_files: Path, proof: str
) -> None:
    async def run() -> None:
        async with timing.ready(
            tmp_path, owned_status_files, native_invocations=True, clock=BracketClock(old.AT_NS)
        ) as rig:
            # Existing configured outer discussion limit is longer than this
            # forecast's own immutable F: the parent must not replace its cap.
            job = planned(rig, parent_deadline_ms=late_deadline_ms(packs.AS_OF_MS + 900_000))
            assert job.plan is not None
            rig.clock.advance_ns(1000 * NS_PER_MS)
            rig.clock.step_utc_ns(-2 * NS_PER_MS)
            future = rig.runtime.submit(job)
            frame = await timing.frame_before_terminal(rig.channel.sent, future)
            assert isinstance(frame.body, BrainInvocationV2)
            entries = rig.journal.replay()
            debit = next(e for e in entries if isinstance(e.record, AiDispatchRecordV3))
            assert isinstance(debit.record, AiDispatchRecordV3)
            cap = assess_owned_call_timing(
                job.plan.original_deadline, debit.record.dispatched
            ).deadline_mono_ns
            assert cap is not None
            start = next(e.record for e in entries if isinstance(e.record, CycleStartedRecordV3))
            window = start.original_call_window
            assert window is not None
            assert window.expires_mono_ns > cap
            invocation = next(
                e
                for e in entries
                if isinstance(e.record, AiInvocationRecordV3)
                and e.record.request_id == job.request.request_id
            )
            publication = rig.runtime._pending[job.request.request_id].publication
            assert publication is not None
            digest = hashlib.sha256(raw_call_bytes(frame.body)).hexdigest()
            raw = (
                owned_status_files / "calls" / f"{frame.body.context.call_id}.{digest}.json"
            ).read_bytes()
            row = read_call_export(raw)
            if proof == "role_cap":
                assert row["expires_mono_ns"] == publication.expires_mono_ns == cap
            assert publication.issued_mono_ns == rig.clock.monotonic_ns()
            assert row["dispatch_record_hash"] == debit.record_hash
            assert row["invocation_record_hash"] == invocation.record_hash
            assert row["request_sha256"] == frame.body.context.request_sha256
            assert row["call_payload_sha256"] == digest
            assert rig.runtime.budget.view(P).in_flight == 1
            if proof == "attest_slot":
                # Adapt the released P7 cc74 same-byte admission witness to this
                # Root owner fixture; no replacement parser or native profile.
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
                    assert binding.account_id == job.request.account_id

                permit(rig.clock.monotonic_ns())
                rig.clock.advance_ns(cap - rig.clock.monotonic_ns())
                assert (
                    owned_status_files / "calls" / f"{frame.body.context.call_id}.{digest}.json"
                ).read_bytes() == raw
                with pytest.raises(AccountContextError):
                    permit(rig.clock.monotonic_ns())
                assert rig.runtime.budget.view(P).in_flight == 0
            future.cancel()

    asyncio.run(run())


@pytest.mark.parametrize("changed", ["boot", "namespace", "unavailable"])
def test_actual_publisher_current_domain_failure_keeps_original_debit_without_send(
    tmp_path: Path, owned_status_files: Path, monkeypatch: pytest.MonkeyPatch, changed: str
) -> None:
    async def run() -> None:
        async with timing.ready(
            tmp_path, owned_status_files, native_invocations=True, clock=BracketClock(old.AT_NS)
        ) as rig:
            job = planned(rig)
            identity = status_data._IdentityData().measure()
            original = AccountContextPublisher.publish_invocation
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
                    return original(self, frame, dispatch, invocation)

                source.setattr(AccountContextPublisher, "publish_invocation", publish)
                future = rig.runtime.submit(job)
                with pytest.raises(RuntimeRefusedError, match="DELIVERY_UNCERTAIN"):
                    await asyncio.wait_for(future, timing.WAIT_S)
                assert len(captured) == 1
                assert rig.channel.sent.empty()
                assert rig.runtime.budget.view(P).in_flight == 1
            frame = captured[0]
            assert isinstance(frame, BrainInvocationV2)
            digest = hashlib.sha256(raw_call_bytes(frame)).hexdigest()
            assert not (
                owned_status_files / "calls" / f"{frame.context.call_id}.{digest}.json"
            ).exists()
            entries = rig.journal.replay()
            assert sum(isinstance(e.record, AiDispatchRecordV3) for e in entries) == 1
            assert (
                sum(
                    isinstance(e.record, AiInvocationRecordV3)
                    and e.record.request_id == job.request.request_id
                    for e in entries
                )
                == 1
            )

    asyncio.run(run())


@pytest.mark.parametrize("stage", ["before_rename", "after_rename"])
def test_actual_publication_elapsed_keeps_original_cleanup_and_never_sends(
    tmp_path: Path, owned_status_files: Path, monkeypatch: pytest.MonkeyPatch, stage: str
) -> None:
    async def run() -> None:
        async with timing.ready(
            tmp_path, owned_status_files, native_invocations=True, clock=BracketClock(old.AT_NS)
        ) as rig:
            job = planned(rig)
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
                wanted = 1 if stage == "before_rename" else 2
                if checks == wanted:
                    expiry = value["expires_mono_ns"]
                    assert type(expiry) is int
                    rig.clock.advance_ns(expiry - rig.clock.monotonic_ns())
                return original_clock(self, value, previous)

            with monkeypatch.context() as source:
                source.setattr(AccountContextPublisher, "publish_invocation", publish)
                source.setattr(AccountContextPublisher, "_publication_clock", publication_clock)
                future = rig.runtime.submit(job)
                with pytest.raises(RuntimeRefusedError, match="DELIVERY_UNCERTAIN"):
                    await asyncio.wait_for(future, timing.WAIT_S)
            assert checks == (1 if stage == "before_rename" else 2)
            assert len(captured) == 1
            assert rig.channel.sent.empty()
            frame = captured[0]
            assert isinstance(frame, BrainInvocationV2)
            digest = hashlib.sha256(raw_call_bytes(frame)).hexdigest()
            path = owned_status_files / "calls" / f"{frame.context.call_id}.{digest}.json"
            assert path.exists() == (stage == "after_rename")
            # A renamed expired export remains owned evidence/debt; no absence
            # or terminal future is used as physical-retirement proof here.
            assert sum(isinstance(e.record, AiDispatchRecordV3) for e in rig.journal.replay()) == 1

    asyncio.run(run())
