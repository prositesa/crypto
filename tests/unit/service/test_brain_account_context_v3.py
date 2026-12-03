"""Timed debit DATA reaches the actual P7 producer, journal and export owner.

The pack, planned debit, clock and identity are declared unit DATA. Actual file
custody uses the existing local uid/gid fixture; it does not prove the production
mount, native identity, account/STATUS admission, budget or provider execution.
No invocation row or publication is fabricated: the original Core producer
appends INV3 and invokes the real publisher before returning its native frame.
"""

from __future__ import annotations

import hashlib
import json
import stat
from dataclasses import replace
from typing import TYPE_CHECKING

import pytest

from tests.unit.brain import record_builders as old
from tests.unit.brain.discussion_builders import PACK
from tests.unit.brain.test_budget import P, policy
from tests.unit.brain.test_call_timing import origin_and_deadline, owned_point
from tests.unit.brain.test_invocation_runtime import dispatch, forecast_job, session
from tests.unit.brain.test_original_window_p7_owner import BracketClock
from tests.unit.brain.test_runtime import Channel
from tests.unit.service.test_brain_account_context import (
    IdentityData,
)
from tests.unit.service.test_brain_account_context import (
    files as files,  # noqa: PLC0414 -- Reuse actual local-filesystem ownership fixture.
)
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.prompts import compile_forecast_call
from trader.agent.brain.providers_state import provider_state_digest
from trader.agent.brain.routing import ForecastRoute
from trader.agent.brain.runtime import BrainJob, CoreInvocationProducer, RuntimeRefusedError
from trader.sys.service import brain_account_context as context
from trader_domain.brain_records import (
    AiCallPlannedRecord,
    AiDispatchRecordV3,
    AiInvocationRecordV3,
    CyclePolicySnapshotV1,
    CycleStartedRecordV3,
    JournalEntry,
)
from trader_domain.brain_wire import BrainInvocationV2, InvocationMetadataV2, request_sha256
from trader_domain.clock import NS_PER_S, ManualClock
from trader_harness.supervisor import attest_client as runner_oracle
from trader_safebox.attestd import protocol as safebox_oracle

if TYPE_CHECKING:
    from pathlib import Path


def planned_debit(
    journal: BrainJournal,
    clock: ManualClock,
    publisher: context.AccountContextPublisher,
    *,
    deadline_s: int = 150,
) -> tuple[BrainJob, JournalEntry, JournalEntry]:
    """Use the native publisher's original window for a declared forecast scope."""
    original = forecast_job()
    old_debit = dispatch(original, clock)
    route = ForecastRoute(
        P,
        original.request.account_id,
        original.request.model_id,
        old_debit.context_sha256,
        old_debit.context_generation,
        policy().configured_cadence_s,
    )
    deadline, window = publisher.capture_original_call_window(
        lambda: origin_and_deadline(clock, span_ms=deadline_s * NS_PER_S // 1_000_000),
        observe=lambda: owned_point(clock),
    )
    symbols = tuple(row.symbol for row in PACK.symbols)
    cycle_policy = CyclePolicySnapshotV1(
        enabled=True,
        symbols=symbols,
        cycle_offset_s=5,
        forecast_deadline_s=deadline_s,
        horizons_s=(900,),
        max_repair=0,
        cadence_s=policy().configured_cadence_s,
    )
    start = journal.append(
        CycleStartedRecordV3(
            at_utc_ns=clock.now_utc_ns(),
            cycle_id=original.request.cycle_id,
            boundary_exch_ms=PACK.as_of_exch_ms,
            pack_sha256=PACK.content_sha256(),
            pack_ref=PACK.pack_ref,
            symbols=symbols,
            providers=(P,),
            horizons_s=cycle_policy.horizons_s,
            pool_min_ok=1,
            started=deadline.origin,
            forecast_deadline=deadline,
            original_cycle_policy=cycle_policy,
            original_call_window=window,
        )
    )
    compiled = compile_forecast_call(
        route, original.request.cycle_id, PACK, deadline.deadline_utc_ns, 0, None
    )
    plan = compiled.plan(
        provider_id=P,
        episode_id=None,
        symbol=None,
        round_no=0,
        attempt=0,
        started_record_hash=start.record_hash,
        episode_opened_record_hash=None,
        original_deadline=deadline,
        at_utc_ns=clock.now_utc_ns(),
    )
    plan_entry = journal.append(plan)
    job = replace(original, request=compiled.prepared.outbound_request(), pack=PACK, plan=plan)
    debit = AiDispatchRecordV3.model_validate(
        {
            **dispatch(job, clock).model_dump(mode="python"),
            "v": 3,
            "planned_record_hash": plan_entry.record_hash,
            "dispatched": owned_point(clock),
        },
        strict=True,
    )
    return job, plan_entry, journal.append(debit)


@pytest.mark.parametrize(("deadline_s", "expected_s"), [(150, 150), (600, 300)])
def test_actual_v3_producer_publishes_original_native_export_after_plan_and_debit(
    files: Path, tmp_path: Path, deadline_s: int, expected_s: int
) -> None:
    clock = BracketClock(old.AT_NS, 123)
    journal_path = tmp_path / "journal"
    journal_path.mkdir(mode=0o700)
    with BrainJournal.open(journal_path, clock, state_digest=provider_state_digest) as journal:
        publisher = context.AccountContextPublisher(journal, clock, IdentityData())
        job, planned, debit = planned_debit(journal, clock, publisher, deadline_s=deadline_s)
        assert type(planned.record) is AiCallPlannedRecord
        assert type(debit.record) is AiDispatchRecordV3
        frame = CoreInvocationProducer(journal, clock, publisher=publisher).produce(
            job, session(Channel(journal), clock), debit.record
        )
        assert isinstance(frame, BrainInvocationV2)
        invoked = journal.replay()[-1]
        assert type(invoked.record) is AiInvocationRecordV3
        assert invoked.record.context == frame.context
        assert frame.context.expected_charter_sha256 == debit.record.charter_sha256
        assert frame.context.dispatch_record_hash == debit.record_hash
        assert frame.context.scope_record_hash == planned.record.started_record_hash
        assert frame.context.request_sha256 == request_sha256(frame.request)
        assert debit.record.planned_record_hash == planned.record_hash
        assert journal.replay().index(planned) < journal.replay().index(debit)
        assert journal.replay().index(debit) < journal.replay().index(invoked)

        raw = context.raw_call_bytes(frame)
        native = frame.context
        explicit = runner_oracle.CallContext(
            provider_id=native.provider_id,
            runner_uid=native.runner_uid,
            call_id=native.call_id,
            episode_id=native.episode_id,
            kind=runner_oracle.RunKind(native.kind.value),
            request=frame.request,
            schema_json=frame.output_schema_json,
            probe_only=native.probe_only,
            expected_charter_sha256=debit.record.charter_sha256,
        )
        assert raw == runner_oracle.encode_call_payload(explicit, frame.request)
        assert raw == safebox_oracle.encode_call(safebox_oracle.decode_call(raw))
        digest = hashlib.sha256(raw).hexdigest()
        targets = tuple((files / "calls").iterdir())
        assert len(targets) == 1
        target = targets[0]
        document = target.read_bytes()
        value = json.loads(document)
        assert target.name == f"{native.call_id}.{digest}.json"
        assert value["call_payload_sha256"] == digest
        assert value["request_sha256"] == native.request_sha256
        assert value["dispatch_record_hash"] == debit.record_hash
        assert value["invocation_record_hash"] == invoked.record_hash
        assert value["start_nonce"] == native.start_nonce
        assert (value["boot_id"], value["time_namespace"]) == (
            IdentityData().measure().boot_id,
            IdentityData().measure().time_namespace,
        )
        assert value["issued_mono_ns"] == clock.monotonic_ns()
        assert value["expires_mono_ns"] == clock.monotonic_ns() + expected_s * NS_PER_S
        assert stat.S_IMODE(target.lstat().st_mode) == 0o444
        assert target.lstat().st_nlink == 1
        with pytest.raises(RuntimeRefusedError, match="ACCOUNT_CONTEXT_UNAVAILABLE"):
            publisher.publish_invocation(frame, debit, invoked)
        assert target.read_bytes() == document
        original = journal.replay()
    with BrainJournal.open(journal_path, clock, state_digest=provider_state_digest) as reopened:
        assert reopened.replay() == original
        assert target.read_bytes() == document


@pytest.mark.parametrize("case", ["nonce", "debit", "identity"])
def test_actual_v3_invocation_cannot_export_mismatched_or_unavailable_originals(
    files: Path, tmp_path: Path, case: str
) -> None:
    clock = BracketClock(old.AT_NS)
    journal_path = tmp_path / "journal"
    journal_path.mkdir(mode=0o700)
    with BrainJournal.open(journal_path, clock, state_digest=provider_state_digest) as journal:
        identity_unavailable = False

        class Identity(IdentityData):
            def measure(self) -> context.ContextIdentity:
                if identity_unavailable:
                    raise OSError("declared unavailable unit identity measurement")
                return super().measure()

        publisher = context.AccountContextPublisher(journal, clock, Identity())
        job, _, debit = planned_debit(journal, clock, publisher)
        assert type(debit.record) is AiDispatchRecordV3
        frame = CoreInvocationProducer(journal, clock).produce(
            job, session(Channel(journal), clock), debit.record
        )
        assert isinstance(frame, BrainInvocationV2)
        invoked = journal.replay()[-1]
        assert type(invoked.record) is AiInvocationRecordV3
        if case == "nonce":
            changed = "0" * 32 if frame.context.start_nonce != "0" * 32 else "1" * 32
            frame = BrainInvocationV2(
                context=InvocationMetadataV2.model_validate(
                    {**frame.context.model_dump(mode="python"), "start_nonce": changed},
                    strict=True,
                ),
                request=frame.request,
                output_schema_json=frame.output_schema_json,
            )
        elif case == "debit":
            debit = journal.append(debit.record)

        identity_unavailable = case == "identity"
        before = journal.replay()
        with pytest.raises(RuntimeRefusedError, match="ACCOUNT_CONTEXT_UNAVAILABLE"):
            publisher.publish_invocation(frame, debit, invoked)
        assert journal.replay() == before
        assert tuple((files / "calls").iterdir()) == ()
