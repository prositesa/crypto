"""Closed WORK/native codec DATA; no authenticated session, mount or execution claim.

The existing public profile/CLI fixtures and real parsers are used unchanged.
These direct DATA controls do not prove native custody or create readiness.
"""

from __future__ import annotations

import json
from dataclasses import replace

import pytest
from pydantic import ValidationError

from tests.safebox.attestd.test_slots import profiles
from tests.unit.brain import pack_builders as packs
from tests.unit.brain import record_builders as records
from tests.unit.brain.test_attest_result import operation_clock
from tests.unit.brain.test_attest_result import output as codex_output
from tests.unit.brain.test_cli_parsers_codex import ANSWER, _ok_stream
from tests.unit.brain.test_wire import STARTED_NS, call_request
from trader.agent.brain.prompts import compile_work_call
from trader_domain.brain_catalog import UID_OF, CallPurpose, ProviderId, Role
from trader_domain.brain_invocation import (
    InvocationKind,
    OriginalCallWindowV1,
    call_export_bytes,
    invocation_id_of,
    read_call_export,
)
from trader_domain.brain_outputs import schema_bytes
from trader_domain.brain_records import (
    GENESIS_HASH,
    RECORD_PAIRS,
    RECORD_READER_REVISION,
    JournalEntry,
    RecordKind,
    read_entry,
)
from trader_domain.brain_specs import CODEX_SPEC
from trader_domain.brain_wire import (
    LINK_VERBS_TO_CORE,
    BrainInvocationV2,
    CallOutcome,
    FrameError,
    FrameFault,
    InvocationMetadataV2,
    InvocationReplayGuard,
    LinkFrame,
    LinkVerb,
    RunnerHello,
    WorkCallResultV2,
    WorkInvocationV2,
    decode_frame,
    encode_frame,
    raw_call_bytes,
    request_sha256,
)
from trader_domain.brain_work import WorkDefinitionV1, WorkItemV1, WorkScopeV1, work_id_of
from trader_domain.canonical_json import canonical_bytes, canonical_sha256
from trader_domain.clock import NS_PER_S
from trader_harness.supervisor.attest_client import encode_call_payload
from trader_harness.supervisor.attest_output import AttestOutputError, RunKind, digest
from trader_harness.supervisor.attest_result import result_from_output
from trader_harness.supervisor.invocation import context_of
from trader_safebox.attestd import accounts
from trader_safebox.attestd.protocol import CallRunV2, bind_call, decode_call

DECLARED = "d" * 64
DEBIT = "e" * 64
INVOKED = "f" * 64
BOOT = "01234567-0123-4567-89ab-0123456789ab"
DOMAIN = "kernel-global"
P = ProviderId.CODEX_CLI


def frame() -> WorkInvocationV2:
    pack = packs.evidence_pack()
    scope = WorkScopeV1(
        v=1,
        provider_id=P,
        account_id=packs.ACCOUNT,
        context_ref="core:declared",
        context_generation=1,
        context_sha256="a" * 64,
        cycle_id=packs.CYCLE,
        episode_id=None,
        symbol=None,
        pack_sha256=pack.content_sha256(),
        pack_ref=pack.pack_ref,
        purpose=CallPurpose.DECISION,
        deadline_utc_ns=STARTED_NS + 150 * NS_PER_S,
    )
    definition = WorkDefinitionV1(
        v=1,
        scope=scope,
        parent_work_id="wrk1_" + "0" * 26,
        role=Role.SCREENER,
        specialty="liquidity",
    )
    item = WorkItemV1(v=1, work_id=work_id_of(definition), definition=definition)
    request = compile_work_call(
        item, DECLARED, pack, model_id="gpt-5.2", output_schema_id="brain.forecast.v1"
    )
    schema = schema_bytes(request.output_schema_id)
    metadata = InvocationMetadataV2(
        v=2,
        provider_id=P,
        runner_uid=UID_OF[P] + 30,
        start_nonce="a" * 32,
        call_id=invocation_id_of(DEBIT, request_sha256(request), InvocationKind.FORECASTER),
        episode_id=None,
        kind=InvocationKind.FORECASTER,
        probe_only=False,
        request_sha256=request_sha256(request),
        dispatch_record_hash=DEBIT,
        scope_record_hash=DECLARED,
        issued_utc_ns=STARTED_NS,
        deadline_utc_ns=request.deadline_utc_ns,
        output_schema_id=request.output_schema_id,
        schema_sha256=digest(schema),
        expected_charter_sha256="c" * 64,
        work_declared_record_hash=DECLARED,
    )
    return WorkInvocationV2(
        context=metadata,
        request=request,
        call_window=OriginalCallWindowV1(
            issued_mono_ns=10, expires_mono_ns=150 * NS_PER_S, boot_id=BOOT, time_namespace=DOMAIN
        ),
        output_schema_json=schema.decode("ascii"),
    )


def test_exact_work_payload_and_native_protected_data_decoder_keep_original_binding() -> None:
    actual = frame()
    payload = encode_call_payload(context_of(actual), actual.request)
    assert payload == raw_call_bytes(actual)
    call = bind_call(decode_call(payload), peer_uid=actual.context.runner_uid, profiles=profiles())
    assert isinstance(call.request, CallRunV2)
    assert call.request.expected_charter_sha256 == actual.context.expected_charter_sha256
    window, context = actual.call_window, actual.context
    document = {
        "format": "brain.account-work-call-context.v1",
        "call_id": context.call_id,
        "call_payload_sha256": digest(payload),
        "provider_id": P.value,
        "runner_uid": context.runner_uid,
        "account_id": actual.request.account_id,
        "kind": context.kind.value,
        "model": actual.request.model_id,
        "episode_id": None,
        "boot_id": BOOT,
        "time_namespace": DOMAIN,
        "issued_mono_ns": window.issued_mono_ns,
        "expires_mono_ns": window.expires_mono_ns,
        "start_nonce": context.start_nonce,
        "request_sha256": context.request_sha256,
        "dispatch_record_hash": DEBIT,
        "invocation_record_hash": INVOKED,
        "work_declared_record_hash": DECLARED,
        "work_id": actual.request.binding.definition.work.work_id,
        "dispatch_binding_sha256": canonical_sha256(
            actual.request.binding.model_dump(mode="python")
        ),
        "planned_record_hash": "b" * 64,
        "request_id": actual.request.request_id,
    }
    raw = call_export_bytes(document)
    assert read_call_export(raw) == document
    binding = accounts._decode(
        raw,
        call.profile,
        clock_ns=window.issued_mono_ns,
        boot_id=BOOT,
        time_namespace=DOMAIN,
        call=call,
    )
    assert binding.account_id == actual.request.account_id
    assert binding.context_sha256 == digest(raw)
    assert binding.context_ref == f"calls/{context.call_id}.{digest(payload)}.json"
    for field, value in (
        ("call_payload_sha256", "0" * 64),
        ("request_id", "req_" + "0" * 26),
        ("work_id", "unknown"),
        ("issued_mono_ns", True),
        ("format", "brain.account-call-context.v1"),
    ):
        with pytest.raises(accounts.AccountContextError):
            accounts._decode(
                call_export_bytes({**document, field: value}),
                call.profile,
                clock_ns=window.issued_mono_ns,
                boot_id=BOOT,
                time_namespace=DOMAIN,
                call=call,
            )
    with pytest.raises(accounts.AccountContextError):
        accounts._decode(
            raw,
            call.profile,
            clock_ns=window.expires_mono_ns,
            boot_id=BOOT,
            time_namespace=DOMAIN,
            call=call,
        )


def test_work_verified_output_uses_one_existing_parser_and_actual_executed_context() -> None:
    actual = frame()
    stream = _ok_stream().encode("utf-8")
    observed = replace(
        codex_output(RunKind.FORECASTER),
        call_id=actual.context.call_id,
        episode_id=None,
        role=actual.request.role.value,
        schema_sha256=actual.context.schema_sha256,
    )
    clock, started = operation_clock()
    result = result_from_output(
        actual.request,
        observed,
        stream,
        b"",
        clock,
        executed_metadata=actual.context,
        operation_start=started,
    )
    assert isinstance(result, WorkCallResultV2)
    assert result.request_id == actual.request.request_id
    assert result.context == actual.context
    assert result.output_json == ANSWER
    assert result.output_sha256 == digest(ANSWER.encode("utf-8"))
    assert result.outcome is CallOutcome.OK
    assert result.usage.input_tokens == 12
    encoded = encode_frame(LinkFrame(LinkVerb.WORK_RESULT_V2, result))
    assert decode_frame(encoded, accept=LINK_VERBS_TO_CORE).body == result
    with pytest.raises(FrameError, match="model of the verb"):
        LinkFrame(LinkVerb.CALL_RESULT, result)
    wrong = json.loads(encoded[4:])
    wrong["verb"] = LinkVerb.CALL_RESULT.value
    raw_wrong = canonical_bytes(wrong)
    with pytest.raises(FrameError) as refused:
        decode_frame(len(raw_wrong).to_bytes(4, "big") + raw_wrong, accept=LINK_VERBS_TO_CORE)
    assert refused.value.fault is FrameFault.BAD_BODY
    with pytest.raises(ValidationError) as invalid_id:
        WorkCallResultV2.model_validate(
            {**result.model_dump(mode="python"), "request_id": "req_" + "0" * 26}, strict=True
        )
    assert invalid_id.value.errors()[0]["loc"] == ("request_id",)
    with pytest.raises(AttestOutputError, match="WORK output"):
        result_from_output(actual.request, observed, stream, b"", clock, operation_start=started)
    with pytest.raises(AttestOutputError, match="digest differs"):
        result_from_output(
            actual.request,
            observed,
            b"changed",
            b"",
            clock,
            executed_metadata=actual.context,
            operation_start=started,
        )
    changed = InvocationMetadataV2.model_validate(
        {
            **actual.context.model_dump(mode="python"),
            "scope_record_hash": "0" * 64,
            "work_declared_record_hash": "0" * 64,
        },
        strict=True,
    )
    with pytest.raises(AttestOutputError, match="WORK output"):
        result_from_output(
            actual.request,
            observed,
            stream,
            b"",
            clock,
            executed_metadata=changed,
            operation_start=started,
        )


@pytest.mark.parametrize("direction", ["forward", "backward"])
def test_work_replay_gate_requires_original_native_domain_not_current_utc(direction: str) -> None:
    actual = frame()
    native_hello = RunnerHello(
        provider_id=P,
        cli_version=CODEX_SPEC.version_pin,
        tree_sha256="a" * 64,
        start_nonce=actual.context.start_nonce,
    )
    guard = InvocationReplayGuard(native_hello, actual.context.runner_uid)
    utc = actual.request.deadline_utc_ns + 1 if direction == "forward" else STARTED_NS - 1
    assert (
        guard.take(
            actual,
            utc,
            now_mono_ns=actual.call_window.issued_mono_ns,
            boot_id=BOOT,
            time_namespace=DOMAIN,
        )
        == actual
    )
    with pytest.raises(ValueError, match="replay"):
        guard.take(
            actual,
            utc,
            now_mono_ns=actual.call_window.issued_mono_ns,
            boot_id=BOOT,
            time_namespace=DOMAIN,
        )
    for mono, boot, namespace in (
        (actual.call_window.expires_mono_ns, BOOT, DOMAIN),
        (actual.call_window.issued_mono_ns, "11111111-1111-1111-1111-111111111111", DOMAIN),
        (actual.call_window.issued_mono_ns, BOOT, "time:[123]"),
    ):
        with pytest.raises(ValueError, match="original native window"):
            InvocationReplayGuard(native_hello, actual.context.runner_uid).take(
                actual, utc, now_mono_ns=mono, boot_id=boot, time_namespace=namespace
            )


def test_legacy_metadata_default_bytes_and_closed_wrapper_are_unchanged() -> None:
    request = call_request(model_id="gpt-5.2")
    schema = schema_bytes(request.output_schema_id)
    old = {
        "v": 2,
        "provider_id": P,
        "runner_uid": UID_OF[P] + 30,
        "start_nonce": "a" * 32,
        "call_id": invocation_id_of(DEBIT, request_sha256(request), InvocationKind.FORECASTER),
        "episode_id": None,
        "kind": InvocationKind.FORECASTER,
        "probe_only": False,
        "request_sha256": request_sha256(request),
        "dispatch_record_hash": DEBIT,
        "scope_record_hash": DECLARED,
        "issued_utc_ns": STARTED_NS,
        "deadline_utc_ns": request.deadline_utc_ns,
        "output_schema_id": request.output_schema_id,
        "schema_sha256": digest(schema),
        "expected_charter_sha256": "c" * 64,
    }
    metadata = InvocationMetadataV2.model_validate(old, strict=True)
    assert canonical_bytes(metadata.model_dump(mode="python")) == canonical_bytes(old)
    ordinary = BrainInvocationV2(
        context=metadata, request=request, output_schema_json=schema.decode("ascii")
    )
    assert "work_declared_record_hash" not in json.loads(ordinary.model_dump_json())["context"]
    marked = InvocationMetadataV2.model_validate(
        {**old, "work_declared_record_hash": DECLARED}, strict=True
    )
    with pytest.raises(ValidationError, match="closed WORK frame"):
        BrainInvocationV2(
            context=marked, request=request, output_schema_json=schema.decode("ascii")
        )


def test_new_work_record_pairs_roundtrip_under_the_existing_reader() -> None:
    expected = {
        (RecordKind.WORK_DECLARED, 1),
        (RecordKind.AI_CALL_PLANNED, 2),
        (RecordKind.AI_DISPATCH, 4),
        (RecordKind.AI_INVOCATION, 4),
        (RecordKind.AI_CALL, 5),
    }
    samples = records.work_record_samples()
    assert {(sample.kind, sample.v) for sample in samples} == expected
    assert RECORD_READER_REVISION == 10
    assert len(RECORD_PAIRS) == 55
    assert (RecordKind.RISK_REF, 1) in RECORD_PAIRS
    for sample in samples:
        assert RECORD_PAIRS[sample.kind, sample.v] is type(sample)
        entry = JournalEntry.seal(GENESIS_HASH, sample)
        assert read_entry(entry.line()) == entry
        with pytest.raises(ValidationError):
            type(sample).model_validate(
                {**sample.model_dump(mode="python"), "unknown": 1}, strict=True
            )


def test_coordinator_protected_codec_keeps_the_original_request_namespace() -> None:
    request = call_request(model_id="gpt-5.2")
    schema = schema_bytes(request.output_schema_id)
    metadata = InvocationMetadataV2(
        v=2,
        provider_id=P,
        runner_uid=UID_OF[P] + 30,
        start_nonce="a" * 32,
        call_id=invocation_id_of(DEBIT, request_sha256(request), InvocationKind.FORECASTER),
        episode_id=None,
        kind=InvocationKind.FORECASTER,
        probe_only=False,
        request_sha256=request_sha256(request),
        dispatch_record_hash=DEBIT,
        scope_record_hash="a" * 64,
        issued_utc_ns=STARTED_NS,
        deadline_utc_ns=request.deadline_utc_ns,
        output_schema_id=request.output_schema_id,
        schema_sha256=digest(schema),
        expected_charter_sha256="c" * 64,
        coordinator_declared_record_hash=DECLARED,
    )
    invocation = BrainInvocationV2(
        context=metadata, request=request, output_schema_json=schema.decode("ascii")
    )
    payload = encode_call_payload(context_of(invocation), request)
    call = bind_call(decode_call(payload), peer_uid=metadata.runner_uid, profiles=profiles())
    document = {
        "format": "brain.account-coordinator-call-context.v1",
        "call_id": metadata.call_id,
        "call_payload_sha256": digest(payload),
        "provider_id": P.value,
        "runner_uid": metadata.runner_uid,
        "account_id": request.account_id,
        "kind": metadata.kind.value,
        "model": request.model_id,
        "episode_id": None,
        "boot_id": BOOT,
        "time_namespace": DOMAIN,
        "issued_mono_ns": 10,
        "expires_mono_ns": 150 * NS_PER_S,
        "start_nonce": metadata.start_nonce,
        "request_sha256": metadata.request_sha256,
        "dispatch_record_hash": DEBIT,
        "invocation_record_hash": INVOKED,
        "request_id": request.request_id,
        "work_declared_record_hash": DECLARED,
        "coordinator_work_id": "wrk1_" + "0" * 26,
        "coordinator_material_sha256": "b" * 64,
        "planned_record_hash": "a" * 64,
    }
    raw = call_export_bytes(document)
    assert read_call_export(raw) == document
    bound = accounts._decode(
        raw, call.profile, clock_ns=10, boot_id=BOOT, time_namespace=DOMAIN, call=call
    )
    assert bound.context_sha256 == digest(raw)
    assert bound.account_id == request.account_id
    for name, value in (
        ("request_id", frame().request.request_id),
        ("coordinator_work_id", "unknown"),
        ("coordinator_material_sha256", "not-sha"),
    ):
        with pytest.raises(accounts.AccountContextError):
            accounts._decode(
                call_export_bytes({**document, name: value}),
                call.profile,
                clock_ns=10,
                boot_id=BOOT,
                time_namespace=DOMAIN,
                call=call,
            )
