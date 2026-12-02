"""Original receipt codec DATA and actual Core publication/result bindings.

The existing owned STATUS/journal fixtures are declared unit DATA. No native
clock, protected export custody, provider execution or financial grant is claimed.
"""

from __future__ import annotations

import asyncio
import hashlib
from dataclasses import asdict, replace
from typing import TYPE_CHECKING

import pytest
from pydantic import ValidationError

from tests.unit.brain.management_builders import management_reply
from tests.unit.brain.test_management_completion_receipt import (
    bracket_clock_data as bracket_clock_data,  # noqa: PLC0414 -- Actual live-read unit clock fixture.
)
from tests.unit.brain.test_management_runtime import (
    CALL_WINDOW_NS,
    WAIT_S,
    management_job,
    management_runtime,
)
from tests.unit.brain.test_management_slot_publication import (
    BOOT,
    DOMAIN,
    horizon_for,
    original_lineage,
    physical_frame,
    retire_unfinished,
    with_horizon,
)
from tests.unit.service.brain_status_fixture import (
    owned_status_files as owned_status_files,  # noqa: PLC0414 -- Existing owned-file DATA fixture.
)
from trader.agent.brain.management import ManagementReviewResults
from trader.agent.brain.runtime import InvocationPublication as RuntimePublication
from trader.sys.service.brain_account_context import raw_call_bytes as service_raw_call_bytes
from trader_domain.brain_invocation import InvocationPublication, publication_data
from trader_domain.brain_outputs import Abstain, Parsed
from trader_domain.brain_records import (
    AiCallRecordV2,
    AiInvocationRecordV3,
    JournalEntry,
    ManagementCompletionReceiptV1,
    management_call_export,
    management_completion_time_reason,
    read_entry,
)
from trader_domain.brain_wire import BrainReason, ManagementCallRequest, raw_call_bytes
from trader_domain.canonical_json import canonical_bytes, canonical_sha256
from trader_domain.clock import ClockBracketRead

if TYPE_CHECKING:
    from pathlib import Path


def receipt_data() -> ManagementCompletionReceiptV1:
    """Closed codec DATA only, not a publication or receive producer."""
    return ManagementCompletionReceiptV1(
        publication=InvocationPublication(
            context_ref="calls/cal_" + "0" * 26 + "." + "c" * 64 + ".json",
            context_sha256="a" * 64,
            call_payload_sha256="c" * 64,
            dispatch_record_hash="d" * 64,
            invocation_record_hash="e" * 64,
            issued_mono_ns=100,
            expires_mono_ns=200,
            boot_id=BOOT,
            time_namespace=DOMAIN,
        ),
        received=ClockBracketRead(
            monotonic_before_ns=120, host_utc_ns=1000, monotonic_after_ns=121
        ),
        boot_id=BOOT,
        time_namespace=DOMAIN,
        native_result_sha256="f" * 64,
    )


@pytest.mark.parametrize(
    ("before", "after", "domain", "reason"),
    [
        (120, 121, DOMAIN, None),
        (99, 121, DOMAIN, BrainReason.STALE_RESPONSE),
        (199, 200, DOMAIN, BrainReason.LATE),
        (201, 210, DOMAIN, BrainReason.LATE),
        (120, 121, "time:[7]", BrainReason.STALE_RESPONSE),
    ],
)
def test_receipt_retains_late_facts_without_turning_utc_into_timeliness(
    before: int, after: int, domain: str, reason: BrainReason | None
) -> None:
    original = receipt_data()
    row = ManagementCompletionReceiptV1(
        publication=original.publication,
        received=ClockBracketRead(
            monotonic_before_ns=before, host_utc_ns=0, monotonic_after_ns=after
        ),
        boot_id=BOOT,
        time_namespace=domain,
        native_result_sha256=original.native_result_sha256,
    )
    assert management_completion_time_reason(row) is reason
    assert row.received.host_utc_ns == 0
    assert row.publication is original.publication
    assert ManagementCompletionReceiptV1.model_validate_json(row.model_dump_json()) == row


@pytest.mark.parametrize(
    ("part", "key", "value"),
    [
        ("receipt", "v", True),
        ("receipt", "unexpected", 1),
        ("receipt", "native_result_sha256", "F" * 64),
        ("publication", "issued_mono_ns", True),
        ("publication", "expires_mono_ns", 100),
        ("publication", "expires_mono_ns", 300_000_000_101),
        ("publication", "context_ref", "calls/../other.json"),
        ("publication", "context_sha256", "not-a-digest"),
        ("publication", "extra", 1),
        ("received", "monotonic_before_ns", "120"),
        ("received", "monotonic_after_ns", 119),
        ("received", "host_utc_ns", -1),
        ("received", "extra", 1),
    ],
)
def test_external_receipt_is_closed_and_native(part: str, key: str, value: object) -> None:
    original = receipt_data()
    document = original.model_dump(mode="python")
    target = document if part == "receipt" else document[part]
    assert isinstance(target, dict)
    target[key] = value
    with pytest.raises((ValidationError, ValueError)):
        ManagementCompletionReceiptV1.model_validate_json(canonical_bytes(document))


def test_publication_same_object_reexport_and_external_shape() -> None:
    assert RuntimePublication is InvocationPublication
    original = receipt_data().publication
    assert publication_data(original) is original
    assert publication_data(asdict(original)) == original
    with pytest.raises(ValueError, match="CALL_PUBLICATION_REFUSED"):
        publication_data({**asdict(original), "extra": True})


def test_actual_payload_locator_receipt_codec_and_historical_parsed_replay(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:
        async with management_runtime(tmp_path, owned_status_files) as rig:
            job = management_job(rig.clock, rig.connected.account)
            horizon = horizon_for(job, rig.clock)
            job = with_horizon(job, horizon)
            assert isinstance(job.request, ManagementCallRequest)
            future = rig.runtime.submit_management_review_job(job)
            try:
                frame = await physical_frame(rig, future)
                original, debit, invoked = original_lineage(rig, job, frame, horizon)
                assert isinstance(invoked.record, AiInvocationRecordV3)
                assert service_raw_call_bytes(frame) == raw_call_bytes(frame)
                digest = hashlib.sha256(raw_call_bytes(frame)).hexdigest()
                assert invoked.record.call_payload_sha256 == digest
                native = rig.answer(job, management_reply(job.request.pack_ref))
                received = rig.runtime.receive(rig.connected.session, native)
                assert received is await asyncio.wait_for(future, WAIT_S)
                assert received is not None
                assert isinstance(received.parsed, Parsed)
                completed = next(
                    e for e in rig.journal.replay() if e.record_hash == received.journal_hash
                )
                assert isinstance(completed.record, AiCallRecordV2)
                receipt = completed.record.completion_receipt
                assert receipt is not None
                assert receipt.native_result_sha256 == canonical_sha256(
                    native.model_dump(mode="python")
                )
                document = management_call_export(original, debit, invoked, receipt.publication)
                assert document["call_payload_sha256"] == digest
                assert read_entry(completed.line()).record == completed.record
                old = completed.record.model_dump(mode="python")
                del old["completion_receipt"]
                legacy = AiCallRecordV2.model_validate(old, strict=True)
                assert "completion_receipt" not in legacy.body()
                assert canonical_bytes(legacy.body()) == canonical_bytes(old)
                old_inv = invoked.record.model_dump(mode="python")
                del old_inv["call_payload_sha256"]
                assert AiInvocationRecordV3.model_validate(old_inv).body() == old_inv
                with pytest.raises(ValueError, match="MANAGEMENT_COMPLETION_BINDING_REFUSED"):
                    management_call_export(
                        original,
                        debit,
                        invoked,
                        replace(receipt.publication, invocation_record_hash="0" * 64),
                    )
                rig.clock.advance_ns(CALL_WINDOW_NS + 1)
                (delivery,) = ManagementReviewResults(rig.journal).pending()
                assert delivery.answer == received.parsed.answer
                assert delivery.operation_horizon == horizon
                assert delivery.result_record_hash == completed.record_hash
                assert JournalEntry.seal(completed.prev_hash, completed.record) == completed
            finally:
                await retire_unfinished(rig, job, future)

    asyncio.run(run())


def test_missing_actual_bracket_does_not_backfill_a_management_receipt(
    tmp_path: Path, owned_status_files: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def run() -> None:
        async with management_runtime(tmp_path, owned_status_files) as rig:
            job = management_job(rig.clock, rig.connected.account)
            job = with_horizon(job, horizon_for(job, rig.clock))
            assert isinstance(job.request, ManagementCallRequest)
            future = rig.runtime.submit_management_review_job(job)
            try:
                await physical_frame(rig, future)
                monkeypatch.setattr(rig.clock, "read_bracket", None)
                receipt = rig.runtime.receive(
                    rig.connected.session, rig.answer(job, management_reply(job.request.pack_ref))
                )
                assert receipt is await asyncio.wait_for(future, WAIT_S)
                assert receipt is not None
                assert isinstance(receipt.parsed, Abstain)
                assert receipt.parsed.reason is BrainReason.STALE_RESPONSE
                (delivery,) = ManagementReviewResults(rig.journal).pending()
                assert delivery.answer is None
                assert delivery.refusal_reason is BrainReason.STALE_RESPONSE
                completed = next(
                    e.record for e in rig.journal.replay() if e.record_hash == receipt.journal_hash
                )
                assert isinstance(completed, AiCallRecordV2)
                assert completed.completion_receipt is None
            finally:
                await retire_unfinished(rig, job, future)

    asyncio.run(run())
