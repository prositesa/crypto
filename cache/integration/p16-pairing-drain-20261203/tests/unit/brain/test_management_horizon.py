"""Original horizon bridge over actual Core/journal/context owners, using unit DATA.

The supplied clock bracket/domain and runner replies are declared synthetic DATA,
not P6 position custody, native clock qualification, charter storage or provider execution.
"""

import asyncio
import json
from dataclasses import replace
from pathlib import Path

import pytest
from pydantic import ValidationError

from tests.unit.brain.management_builders import management_reply, management_review_record
from tests.unit.brain.record_builders import AT_NS
from tests.unit.brain.test_management_runtime import (
    CALL_WINDOW_NS,
    WAIT_S,
    ManagementRig,
    management_job,
    management_owner,
    management_runtime,
)
from tests.unit.brain.test_runtime import Channel
from tests.unit.service import brain_status_fixture as status_data
from tests.unit.service.brain_status_fixture import (
    owned_status_files as owned_status_files,  # noqa: PLC0414 -- Explicit native-file unit DATA fixture.
)
from trader.agent.brain.check import OutputCheck
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.management import ManagementReviewResults
from trader.agent.brain.providers_state import provider_state_digest
from trader.agent.brain.runtime import BrainJob, CoreInvocationProducer, RuntimeRefusedError
from trader.sys.service.brain_account_context import AccountContextPublisher, ContextIdentity
from trader_domain.brain_ids import management_request_id_of
from trader_domain.brain_invocation import InvocationIntent
from trader_domain.brain_management import management_scope_of
from trader_domain.brain_management_context import PreparedManagementContext
from trader_domain.brain_outputs import Abstain, Parsed
from trader_domain.brain_records import (
    GENESIS_HASH,
    RECORD_PAIRS,
    RECORD_READER_REVISION,
    AiCallRecordV2,
    AiDispatchRecordV2,
    JournalEntry,
    ManagementReviewRecord,
    ManagementReviewRecordV2,
    RecordKind,
    read_entry,
)
from trader_domain.brain_wire import BrainReason, ManagementCallRequest
from trader_domain.charter import CharterDigest
from trader_domain.clock import NS_PER_S, ManualClock
from trader_domain.management_horizon import ManagementOperationHorizonV1

BOOT = "01234567-0123-4567-89ab-0123456789ab"
DOMAIN = "kernel-global"


def horizon_for(
    job: BrainJob, clock: ManualClock, *, cap_ns: int = CALL_WINDOW_NS // 2
) -> ManagementOperationHorizonV1:
    request = job.request
    assert isinstance(request, ManagementCallRequest)
    return ManagementOperationHorizonV1(
        original_request_ref=request.scope.original_request_ref,
        issued_utc_ns=clock.now_utc_ns(),
        deadline_utc_ns=request.deadline_utc_ns,
        issued_mono_ns=clock.monotonic_ns(),
        deadline_mono_ns=clock.monotonic_ns() + cap_ns,
        boot_id=BOOT,
        time_namespace=DOMAIN,
    )


def with_horizon(job: BrainJob, horizon: ManagementOperationHorizonV1) -> BrainJob:
    assert isinstance(job.request, ManagementCallRequest)
    assert job.management is not None
    return replace(
        job,
        management=PreparedManagementContext(
            job.request, job.management.pack, operation_horizon=horizon
        ),
    )


def test_closed_original_horizon_and_current_domain_boundaries() -> None:
    original = management_review_record()
    horizon = ManagementOperationHorizonV1(
        original_request_ref=original.scope.original_request_ref,
        issued_utc_ns=original.at_utc_ns,
        deadline_utc_ns=original.scope.deadline_utc_ns,
        issued_mono_ns=100,
        deadline_mono_ns=200,
        boot_id=BOOT,
        time_namespace=DOMAIN,
    )
    assert horizon.remaining_ns(monotonic_ns=150, boot_id=BOOT, time_namespace=DOMAIN) == 50
    for now, boot, domain in (
        (99, BOOT, DOMAIN),
        (200, BOOT, DOMAIN),
        (201, BOOT, DOMAIN),
        (150, "11234567-0123-4567-89ab-0123456789ab", DOMAIN),
        (150, BOOT, "time:[2]"),
        (True, BOOT, DOMAIN),
    ):
        assert horizon.remaining_ns(monotonic_ns=now, boot_id=boot, time_namespace=domain) is None
    for field, value in (("v", True), ("deadline_mono_ns", 100), ("boot_id", "unknown")):
        with pytest.raises(ValidationError):
            ManagementOperationHorizonV1.model_validate({**horizon.model_dump(), field: value})
    with pytest.raises(ValidationError):
        horizon.deadline_mono_ns = 300  # type: ignore[misc]  # Normal frozen-model assignment.


def test_record_two_preserves_canonical_original_scope_and_legacy_pair() -> None:
    legacy = management_review_record()
    horizon = ManagementOperationHorizonV1(
        original_request_ref=legacy.scope.original_request_ref,
        issued_utc_ns=legacy.at_utc_ns,
        deadline_utc_ns=legacy.scope.deadline_utc_ns,
        issued_mono_ns=100,
        deadline_mono_ns=200,
        boot_id=BOOT,
        time_namespace=DOMAIN,
    )
    fields = {**legacy.model_dump(), "v": 2, "operation_horizon": horizon}
    record = ManagementReviewRecordV2.model_validate(fields, strict=True)
    entry = JournalEntry.seal(GENESIS_HASH, record)
    assert read_entry(entry.line()) == entry
    assert record.operation_horizon == horizon
    assert RECORD_READER_REVISION == 10
    assert RECORD_PAIRS[(RecordKind.MANAGEMENT_REVIEW, 1)] is ManagementReviewRecord
    assert RECORD_PAIRS[(RecordKind.MANAGEMENT_REVIEW, 2)] is ManagementReviewRecordV2
    old_line = JournalEntry.seal(GENESIS_HASH, legacy).line()
    assert b"operation_horizon" not in old_line
    assert read_entry(old_line).record == legacy
    absent = ManagementReviewRecordV2.model_validate({**legacy.model_dump(), "v": 2})
    assert absent.operation_horizon is None
    assert "operation_horizon" not in absent.model_dump()
    assert {**absent.model_dump(), "v": 1} == legacy.model_dump()
    for field, value in (
        ("original_request_ref", "another:original:request"),
        ("deadline_utc_ns", horizon.deadline_utc_ns + 1),
    ):
        changed = ManagementOperationHorizonV1.model_validate(
            {**horizon.model_dump(), field: value}
        )
        with pytest.raises(ValidationError, match="horizon and original request differ"):
            ManagementReviewRecordV2.model_validate({**fields, "operation_horizon": changed})


class IdentityData:
    def __init__(self) -> None:
        self.current = ContextIdentity(BOOT, DOMAIN)

    def measure(self) -> ContextIdentity:
        return self.current


def test_actual_publisher_rechecks_current_domain_and_never_renews_cap(tmp_path: Path) -> None:
    clock = ManualClock(2000, 100)
    identity = IdentityData()
    with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as journal:
        publisher = AccountContextPublisher(journal, clock, identity)
        horizon = ManagementOperationHorizonV1(
            original_request_ref="position:review:1",
            issued_utc_ns=2000,
            deadline_utc_ns=10000,
            issued_mono_ns=100,
            deadline_mono_ns=200,
            boot_id=BOOT,
            time_namespace=DOMAIN,
        )
        assert publisher.check_management_horizon(horizon) == 100
        clock.step_utc_ns(-1000)
        clock.advance_ns(50)
        assert publisher.check_management_horizon(horizon) == 50
        for current in (
            ContextIdentity("11234567-0123-4567-89ab-0123456789ab", DOMAIN),
            ContextIdentity(BOOT, "time:[2]"),
        ):
            identity.current = current
            with pytest.raises(RuntimeRefusedError, match="MANAGEMENT_HORIZON_REFUSED"):
                publisher.check_management_horizon(horizon)
        identity.current = ContextIdentity(BOOT, DOMAIN)
        clock.advance_ns(50)
        with pytest.raises(RuntimeRefusedError, match="MANAGEMENT_HORIZON_REFUSED"):
            publisher.check_management_horizon(horizon)
        with pytest.raises(RuntimeRefusedError, match="MANAGEMENT_HORIZON_REFUSED"):
            CoreInvocationProducer(journal, clock).check_management_horizon(horizon)


@pytest.mark.parametrize("changed", ["original_request_ref", "deadline_utc_ns"])
def test_prepared_context_refuses_a_different_original_binding(
    tmp_path: Path, owned_status_files: Path, changed: str
) -> None:
    async def run() -> None:
        async with management_runtime(tmp_path, owned_status_files) as rig:
            job = management_job(rig.clock, rig.connected.account)
            horizon = horizon_for(job, rig.clock)
            fields = horizon.model_dump()
            fields[changed] = (
                "another:request"
                if changed == "original_request_ref"
                else horizon.deadline_utc_ns + 1
            )
            different = ManagementOperationHorizonV1.model_validate(fields)
            with pytest.raises(ValueError, match="horizon and original request differ"):
                with_horizon(job, different)
            assert rig.channel.sent.empty()
            assert rig.runtime.budget.view(job.provider_id).hour == 1

    asyncio.run(run())


def test_actual_request_export_result_and_restart_retain_same_horizon(
    tmp_path: Path, owned_status_files: Path
) -> None:
    retained: list[tuple[ManualClock, ManagementOperationHorizonV1, str]] = []

    async def run() -> None:
        async with management_runtime(tmp_path, owned_status_files) as rig:
            job = management_job(rig.clock, rig.connected.account)
            horizon = horizon_for(job, rig.clock)
            job = with_horizon(job, horizon)
            future = rig.runtime.submit_management_review_job(job)
            frame = await rig.frame()
            original = next(
                e for e in rig.journal.replay() if type(e.record) is ManagementReviewRecordV2
            )
            assert frame.context.scope_record_hash == original.record_hash
            assert isinstance(original.record, ManagementReviewRecordV2)
            assert original.record.operation_horizon == horizon
            (export,) = tuple((rig.context_root / "calls").glob(f"{frame.context.call_id}.*.json"))
            document = json.loads(export.read_bytes())
            assert document["expires_mono_ns"] == horizon.deadline_mono_ns
            assert document["boot_id"] == horizon.boot_id
            assert document["time_namespace"] == horizon.time_namespace
            assert horizon.issued_mono_ns <= document["issued_mono_ns"] < horizon.deadline_mono_ns
            with pytest.raises(RuntimeRefusedError, match="MANAGEMENT_DELIVERY_UNCERTAIN"):
                rig.runtime.submit_management_review_job(job)
            different = ManagementOperationHorizonV1.model_validate(
                {**horizon.model_dump(), "deadline_mono_ns": horizon.deadline_mono_ns - 1}
            )
            with pytest.raises(RuntimeRefusedError, match="MANAGEMENT_HISTORY_CONFLICT"):
                rig.runtime.submit_management_review_job(with_horizon(job, different))
            assert isinstance(job.request, ManagementCallRequest)
            result = rig.runtime.receive(
                rig.connected.session,
                rig.answer(job, management_reply(job.request.pack_ref)),
            )
            assert result is await asyncio.wait_for(future, WAIT_S)
            assert result is not None
            assert isinstance(result.parsed, Parsed)
            (delivery,) = ManagementReviewResults(rig.journal).pending()
            assert delivery.operation_horizon == horizon
            assert delivery.request_record_hash == original.record_hash
            assert delivery.answer is not None
            rig.clock.advance_ns(CALL_WINDOW_NS // 2)
            replay = rig.runtime.submit_management_review_job(job)
            assert (await replay).journal_hash == delivery.result_record_hash
            assert rig.channel.sent.empty()
            assert rig.runtime.budget.view(job.provider_id).hour == 2
            retained.append((rig.clock, horizon, delivery.delivery_ref))

    asyncio.run(run())
    clock, horizon, delivery_ref = retained[0]
    with BrainJournal.open(
        tmp_path / "journal", clock, state_digest=provider_state_digest
    ) as journal:
        (restored,) = ManagementReviewResults(journal).pending()
        assert restored.operation_horizon == horizon
        assert restored.delivery_ref == delivery_ref


def test_original_cap_overrides_semantic_clone_even_before_request_utc_deadline(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:
        async with management_runtime(tmp_path, owned_status_files) as rig:
            job = management_job(rig.clock, rig.connected.account)
            horizon = horizon_for(job, rig.clock)
            job = with_horizon(job, horizon)
            assert job.management is not None
            semantic_clone = OutputCheck(
                job.request, job.management, rig.clock, provider=job.provider_id
            )
            future = rig.runtime.submit_management_review_job(job)
            await rig.frame()
            rig.clock.advance_ns(CALL_WINDOW_NS // 2)
            assert rig.clock.now_utc_ns() < job.request.deadline_utc_ns
            assert isinstance(job.request, ManagementCallRequest)
            result = rig.answer(job, management_reply(job.request.pack_ref))
            assert isinstance(semantic_clone.check(result), Parsed)
            receipt = rig.runtime.receive(rig.connected.session, result)
            assert receipt is await asyncio.wait_for(future, WAIT_S)
            assert receipt is not None
            assert isinstance(receipt.parsed, Abstain)
            assert receipt.parsed.reason is BrainReason.STALE_RESPONSE
            (delivery,) = ManagementReviewResults(rig.journal).pending()
            assert delivery.operation_horizon == horizon
            assert delivery.answer is None
            assert delivery.refusal_reason is BrainReason.STALE_RESPONSE
            calls = [e.record for e in rig.journal.replay() if type(e.record) is AiCallRecordV2]
            assert len(calls) == 1
            assert rig.runtime.budget.view(job.provider_id).hour == 2

    asyncio.run(run())


@pytest.mark.parametrize("cap_s", [400, 600])
def test_native_export_preserves_existing_lifetime_bound_for_long_original_caps(
    tmp_path: Path, owned_status_files: Path, cap_s: int
) -> None:
    async def run() -> None:
        async with management_runtime(tmp_path, owned_status_files) as rig:
            job = management_job(rig.clock, rig.connected.account)
            assert isinstance(job.request, ManagementCallRequest)
            assert job.management is not None
            scope = management_scope_of(
                job.management.pack,
                original_request_ref=job.request.scope.original_request_ref,
                deadline_utc_ns=rig.clock.now_utc_ns() + 600 * NS_PER_S,
            )
            request = ManagementCallRequest.model_validate(
                {
                    **job.request.model_dump(),
                    "scope": scope,
                    "cycle_id": scope.review_id,
                    "request_id": management_request_id_of(scope.review_id, job.provider_id),
                    "deadline_utc_ns": scope.deadline_utc_ns,
                },
                strict=True,
            )
            job = replace(
                job,
                request=request,
                episode_id=scope.episode_id,
                management=PreparedManagementContext(request, job.management.pack),
            )
            horizon = horizon_for(job, rig.clock, cap_ns=cap_s * NS_PER_S)
            job = with_horizon(job, horizon)
            future = rig.runtime.submit_management_review_job(job)
            frame = await rig.frame()
            (export,) = tuple((rig.context_root / "calls").glob(f"{frame.context.call_id}.*.json"))
            document = json.loads(export.read_bytes())
            assert document["expires_mono_ns"] == document["issued_mono_ns"] + 300 * NS_PER_S
            assert document["expires_mono_ns"] < horizon.deadline_mono_ns
            receipt = rig.runtime.receive(
                rig.connected.session, rig.answer(job, management_reply(request.pack_ref))
            )
            assert receipt is await asyncio.wait_for(future, WAIT_S)
            assert receipt is not None
            assert isinstance(receipt.parsed, Parsed)

    asyncio.run(run())


def test_legacy_management_still_records_one_and_delivers_unknown_horizon(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:
        async with management_runtime(tmp_path, owned_status_files) as rig:
            job = management_job(rig.clock, rig.connected.account)
            assert job.management is not None
            assert job.management.operation_horizon is None
            future = rig.runtime.submit_management_review_job(job)
            await rig.frame()
            assert isinstance(job.request, ManagementCallRequest)
            receipt = rig.runtime.receive(
                rig.connected.session, rig.answer(job, management_reply(job.request.pack_ref))
            )
            assert receipt is await asyncio.wait_for(future, WAIT_S)
            (delivery,) = ManagementReviewResults(rig.journal).pending()
            assert delivery.operation_horizon is None
            assert any(type(e.record) is ManagementReviewRecord for e in rig.journal.replay())
            assert not any(type(e.record) is ManagementReviewRecordV2 for e in rig.journal.replay())

    asyncio.run(run())


def test_expired_original_cap_cannot_requeue_debit_or_read_charter(
    tmp_path: Path, owned_status_files: Path
) -> None:
    class CharterData:
        def __init__(self) -> None:
            self.calls = 0

        async def charter_digest(self, *, deadline_ns: int) -> CharterDigest:
            self.calls += 1
            raise AssertionError(f"expired horizon reached charter DATA port at {deadline_ns}")

    async def run() -> None:
        clock = ManualClock(AT_NS)
        directory = tmp_path / "journal"
        directory.mkdir(mode=0o700)
        with BrainJournal.open(directory, clock, state_digest=provider_state_digest) as journal:
            runtime = management_owner(journal, clock)
            charter = CharterData()
            runtime.bind_charter_reader(charter)
            async with status_data.owned_runtime(runtime, owned_status_files, tmp_path) as owner:
                runtime.bind_invocations(
                    CoreInvocationProducer(journal, clock, publisher=owner.publisher)
                )
                channel = Channel(journal)
                connected = await owner.connect(channel)
                await runtime.start()
                rig = ManagementRig(
                    journal, clock, runtime, channel, connected, asyncio.Event(), owned_status_files
                )
                probe = replace(connected.probe(clock), invocation=InvocationIntent.probe())
                future = runtime.submit(probe)
                await rig.frame()
                receipt = runtime.receive(connected.session, connected.answer(clock, probe))
                assert receipt is await asyncio.wait_for(future, WAIT_S)
                job = management_job(clock, connected.account)
                horizon = horizon_for(job, clock)
                job = with_horizon(job, horizon)
                clock.advance_ns(CALL_WINDOW_NS // 2)
                for _ in range(2):
                    with pytest.raises(RuntimeRefusedError, match="MANAGEMENT_HORIZON_REFUSED"):
                        runtime.submit_management_review_job(job)
                assert charter.calls == 0
                assert channel.sent.empty()
                entries = journal.replay()
                originals = [e for e in entries if type(e.record) is ManagementReviewRecordV2]
                assert len(originals) == 1
                assert not any(type(e.record) is AiDispatchRecordV2 for e in entries)
                assert runtime.budget.view(job.provider_id).hour == 1

    asyncio.run(run())
