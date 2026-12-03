"""Closed charter binding DATA contracts, not native peer or release authority.

The export cases use actual Core journal/fsync and existing test-uid files. The
account decoder checks the exact payload digest; native mount/UID/HOME custody
remains the separate AccountBindings owner's responsibility.
"""

from __future__ import annotations

import hashlib
from dataclasses import replace
from typing import TYPE_CHECKING

import pytest
from pydantic import ValidationError

from tests.safebox.attestd.test_slots import profiles
from tests.unit.brain import record_builders as old
from tests.unit.brain.test_attest_client import CALL, context
from tests.unit.brain.test_budget import P, enabled, policy
from tests.unit.brain.test_invocation_runtime import dispatch, forecast_job, session
from tests.unit.brain.test_invocation_wire import guard, invocation
from tests.unit.brain.test_native_charter_binding_pipeline import ORIGINAL, exported_call
from tests.unit.brain.test_runner import HOME, PINNED
from tests.unit.brain.test_runtime import Channel
from tests.unit.brain.test_wire import RECEIVED_NS
from tests.unit.service.test_brain_account_context import IdentityData
from tests.unit.service.test_brain_account_context import files as files  # noqa: PLC0414 -- Actual test-uid files, never native custody.
from trader.agent.brain.budget import CallBudget
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.providers_state import provider_state_digest
from trader.agent.brain.runtime import CoreInvocationProducer, RuntimeRefusedError
from trader.sys.service.brain_account_context import raw_call_bytes
from trader_domain.brain_invocation import InvocationKind
from trader_domain.brain_records import (
    AiDispatchRecord,
    AiInvocationRecordV3,
    RecordKind,
)
from trader_domain.brain_wire import (
    LINK_VERBS_TO_RUNNER,
    BrainInvocationV1,
    BrainInvocationV2,
    BrainReason,
    FrameError,
    LinkFrame,
    LinkVerb,
    decode_frame,
    encode_frame,
    native_invocation,
)
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.clock import ManualClock
from trader_harness.supervisor import attest_output
from trader_harness.supervisor.attest_client import ClientHeldError, encode_call_payload
from trader_harness.supervisor.invocation import context_of
from trader_harness.supervisor.runner import AdmissionRefusal, BrainRunner, RunnerScope
from trader_safebox.attestd import accounts
from trader_safebox.attestd.protocol import CallRun, CallRunV2, bind_call, decode_call, encode_call
from trader_safebox.attestd.reply import PreSpawnCode, encode_prespawn, prespawn_fault_for_call

if TYPE_CHECKING:
    from pathlib import Path

EXPECTED = hashlib.sha256(ORIGINAL).hexdigest()
OTHER = hashlib.sha256(b"other public charter").hexdigest()


def charter_invocation() -> BrainInvocationV2:
    original = invocation()
    return BrainInvocationV2.model_validate(
        {
            **original.model_dump(mode="python"),
            "context": {
                **original.context.model_dump(mode="python"),
                "v": 2,
                "expected_charter_sha256": EXPECTED,
            },
        },
        strict=True,
    )


def test_v1_literal_payload_and_probe_remain_original_closed_bytes() -> None:
    original = context()
    assert encode_call_payload(original, original.request) == CALL
    assert encode_call(decode_call(CALL)) == CALL
    probe = invocation(kind=InvocationKind.PROBE)
    payload = raw_call_bytes(probe)
    assert encode_call_payload(context_of(probe), probe.request) == payload
    assert type(decode_call(payload)) is CallRun
    parsed = loads_strict(payload)
    assert isinstance(parsed, dict)
    assert set(parsed) == {"call_id", "episode_id", "kind", "role", "model", "body"}
    assert native_invocation(probe) == probe
    assert type(native_invocation(probe)) is BrainInvocationV1


def test_v2_uses_a_closed_new_verb_and_original_request_schema_and_deadline() -> None:
    source = charter_invocation()
    original = invocation()
    frame = LinkFrame(LinkVerb.CALL_INVOKE_V2, source)
    assert decode_frame(encode_frame(frame), accept=LINK_VERBS_TO_RUNNER) == frame
    assert source.request == original.request
    assert source.output_schema_json == original.output_schema_json
    assert source.context.deadline_utc_ns == original.context.deadline_utc_ns
    assert source.context.dispatch_record_hash == original.context.dispatch_record_hash
    assert source.context.expected_charter_sha256 == EXPECTED
    assert native_invocation(source) == source
    with pytest.raises(FrameError):
        LinkFrame(LinkVerb.CALL_INVOKE, source)
    with pytest.raises(FrameError):
        LinkFrame(LinkVerb.CALL_INVOKE_V2, original)
    replay = guard()
    assert replay.take(source, RECEIVED_NS) == source
    with pytest.raises(ValueError, match="replay refused"):
        replay.take(original, RECEIVED_NS)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("expected_charter_sha256", None),
        ("expected_charter_sha256", "A" * 64),
        ("expected_charter_sha256", "a" * 63),
        ("expected_charter_sha256", True),
        ("expected_charter_sha256", b"a" * 64),
        ("v", True),
        ("v", "2"),
        ("v", 1),
        ("unknown", EXPECTED),
    ],
)
def test_v2_metadata_refuses_non_native_or_extra_fields(field: str, value: object) -> None:
    source = charter_invocation()
    with pytest.raises(ValidationError):
        BrainInvocationV2.model_validate(
            {
                **source.model_dump(mode="python"),
                "context": {**source.context.model_dump(mode="python"), field: value},
            },
            strict=True,
        )


def test_v2_requires_digest_and_never_promotes_probe() -> None:
    source = charter_invocation()
    fields = source.context.model_dump(mode="python")
    del fields["expected_charter_sha256"]
    with pytest.raises(ValidationError):
        BrainInvocationV2.model_validate(
            {**source.model_dump(mode="python"), "context": fields}, strict=True
        )
    probe = invocation(kind=InvocationKind.PROBE)
    with pytest.raises(ValidationError, match="decision only"):
        BrainInvocationV2.model_validate(
            {
                **probe.model_dump(mode="python"),
                "context": {
                    **probe.context.model_dump(mode="python"),
                    "v": 2,
                    "expected_charter_sha256": EXPECTED,
                },
            },
            strict=True,
        )


def test_native_charter_refusal_remains_bound_and_maps_without_a_process_receipt() -> None:
    source = charter_invocation()
    bound_context = context_of(source)
    call = bind_call(
        decode_call(encode_call_payload(bound_context, source.request)),
        peer_uid=source.context.runner_uid,
        profiles=profiles(),
    )
    raw = encode_prespawn(prespawn_fault_for_call(call, PreSpawnCode.CHARTER_BINDING_REFUSED))
    fault = attest_output.decode_prespawn(raw)
    bound_context.require_prespawn(fault)
    runner = BrainRunner(
        RunnerScope(PINNED, source.request.account_id, HOME), ManualClock(old.AT_NS), None
    )
    result = runner._prespawn_refusal(source.request, fault)
    assert result == AdmissionRefusal(BrainReason.SANDBOX_UNAVAILABLE, "charter_binding_refused")
    with pytest.raises(ClientHeldError, match="not bound"):
        bound_context.require_prespawn(replace(fault, call_id="another-call"))


def test_actual_core_debit_digest_is_durable_and_stale_payload_cannot_rebind(
    tmp_path: Path, files: Path
) -> None:
    clock, identity = ManualClock(old.AT_NS), IdentityData()
    directory = tmp_path / "journal"
    directory.mkdir(mode=0o700)
    with BrainJournal.open(directory, clock, state_digest=provider_state_digest) as journal:
        exported = exported_call(journal, clock, files)
        assert isinstance(exported.call.request, CallRunV2)
        assert exported.call.request.expected_charter_sha256 == EXPECTED
        stamp = identity.measure()
        binding = accounts._decode(
            exported.document,
            exported.call.profile,
            clock_ns=clock.monotonic_ns(),
            boot_id=stamp.boot_id,
            time_namespace=stamp.time_namespace,
            call=exported.call,
        )
        changed = replace(exported.call.request, expected_charter_sha256=OTHER)
        rebound = bind_call(changed, peer_uid=exported.call.profile.runner_uid, profiles=profiles())
        with pytest.raises(accounts.AccountContextError):
            accounts._decode(
                exported.document,
                rebound.profile,
                clock_ns=clock.monotonic_ns(),
                boot_id=stamp.boot_id,
                time_namespace=stamp.time_namespace,
                call=rebound,
            )
        assert binding.context_sha256 == hashlib.sha256(exported.document).hexdigest()
        assert exported.path.read_bytes() == exported.document
        original = next(
            entry for entry in journal.replay() if isinstance(entry.record, AiInvocationRecordV3)
        )
        assert isinstance(original.record, AiInvocationRecordV3)
        assert original.record.context.expected_charter_sha256 == EXPECTED
        line = original.line()
    with BrainJournal.open(directory, clock, state_digest=provider_state_digest) as reopened:
        assert any(entry.line() == line for entry in reopened.replay())


def test_a_different_charter_debit_cannot_replace_the_original_fsynced_debit(
    tmp_path: Path,
) -> None:
    clock = ManualClock(old.AT_NS)
    with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as journal:
        enabled(journal, clock)
        journal.append(old.sample_records()[RecordKind.CYCLE_STARTED])
        job = forecast_job()
        original = dispatch(job, clock)
        budget = CallBudget(journal, clock, policy())
        reserved = budget.reserve(original)
        changed = AiDispatchRecord.model_validate(
            {**original.body(), "charter_sha256": OTHER}, strict=True
        )
        producer = CoreInvocationProducer(journal, clock)
        current = session(Channel(journal), clock)
        before = tuple(entry.line() for entry in journal.replay())
        with pytest.raises(RuntimeRefusedError, match="DURABLE_INVOCATION_DEBIT_REQUIRED"):
            producer.produce(job, current, changed)
        assert tuple(entry.line() for entry in journal.replay()) == before
        result = producer.produce(job, current, reserved)
        assert isinstance(result, BrainInvocationV2)
        assert result.context.expected_charter_sha256 == original.charter_sha256
        assert canonical_bytes(result.request.model_dump(mode="python")) == canonical_bytes(
            job.request.model_dump(mode="python")
        )
        assert budget.view(P).hour == budget.view(P).in_flight == 1
