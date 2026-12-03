"""Closed ARMING DATA through the existing paired codecs, store and owned reply.

Real tester-owned SQLite and local socket/FD paths are exercised below through
original explicit fixtures. Synthetic profiles/terminals are never native Root,
provider execution, SI4 authentication or financial/ArmingBook authority.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
from dataclasses import replace
from typing import TYPE_CHECKING, cast

import pytest

from tests.safebox.attestd.test_answer import claude_stream
from tests.safebox.attestd.test_charter_binding import LEGACY
from tests.safebox.attestd.test_helper_client import terminal
from tests.safebox.attestd.test_sbox_client import paired
from tests.safebox.attestd.test_server import MemoryWriter
from tests.safebox.attestd.test_server_output import (
    CHARTER,
    descriptors,
    exchange,
    service,
    unframe,
)
from tests.safebox.gate.test_attest import database, sample_frame, world
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.brain.test_arming_native import arming_call
from trader_domain import guard_wire
from trader_domain.brain_catalog import Role
from trader_domain.brain_invocation import OriginalCallWindowV1
from trader_domain.brain_wire import NativeCallOutputCompletionV1
from trader_domain.canonical_json import canonical_bytes
from trader_harness.supervisor import attest_output as core_output
from trader_harness.supervisor.attest_client import (
    CallContext,
    ClientHeldError,
    decode_fault_payload,
    encode_call_payload,
)
from trader_safebox import wire
from trader_safebox.attestd.helper_client import decode_terminal
from trader_safebox.attestd.protocol import (
    BoundCall,
    CallBody,
    CallRun,
    CallRunV2,
    ProtocolError,
    decode_call,
    encode_call,
    encode_fault,
    fault_for_call,
)
from trader_safebox.attestd.reply import decode_output, encode_output
from trader_safebox.attestd.sbox_client import SboxError
from trader_safebox.attestd.server import AttestServer, ExecutedCall, ServiceRefusedError
from trader_safebox.gate.attest import AttestError, checked_frame

if TYPE_CHECKING:
    from tests.safebox.gate.test_attest import Database

__all__ = ("database", "world")

WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
OP = "a" * 64
CHARTER_SHA = hashlib.sha256(CHARTER.encode("utf-8")).hexdigest()


def native_call(kind: wire.CallKind = wire.CallKind.ARMING) -> CallRunV2:
    role, schema = (
        ("RISK", "brain.advisor.v1") if kind is wire.CallKind.RISK else ("FINAL", "arming.v1")
    )
    return CallRunV2(
        "call-arming",
        None,
        kind,
        role,
        "sonnet",
        CallBody("ROLE", "explicit unit ARMING data", schema, '{"type":"object"}'),
        CHARTER_SHA,
        arming_operation_record_hash=OP,
    )


def native_frame(kind: wire.CallKind = wire.CallKind.ARMING) -> wire.ArmingAttestFrame:
    old = sample_frame(answer='{"note":"ملاحظة café"}')
    return wire.ArmingAttestFrame(
        provider_id=old.provider_id,
        call_id=old.call_id,
        episode_id=None,
        call_kind=kind,
        role="RISK" if kind is wire.CallKind.RISK else "FINAL",
        model=old.model,
        cli_version=old.cli_version,
        charter_core_sha256=old.charter_core_sha256,
        system_sha256=old.system_sha256,
        prompt_sha256=old.prompt_sha256,
        answer_sha256=old.answer_sha256,
        answer_bytes=old.answer_bytes,
        t_start_ns=old.t_start_ns,
        t_end_ns=old.t_end_ns,
        arming_operation_record_hash=OP,
    )


@pytest.mark.parametrize("kind", [wire.CallKind.RISK, wire.CallKind.ARMING])
def test_both_native_stages_preserve_the_original_request_and_paired_closed_wire(
    kind: wire.CallKind,
) -> None:
    role = Role.RISK if kind is wire.CallKind.RISK else Role.FINAL
    call = arming_call(role)
    window = OriginalCallWindowV1(
        issued_mono_ns=10,
        expires_mono_ns=20,
        boot_id="01234567-0123-4567-89ab-0123456789ab",
        time_namespace="kernel-global",
    )
    context = CallContext(
        call.provider_id,
        1131,
        "call-arming",
        None,
        core_output.CallKind(kind.value),
        call.request,
        schema_json='{"type":"object"}',
        expected_charter_sha256=CHARTER_SHA,
        ordinary_window=window,
        arming_operation_record_hash=OP,
    )
    raw = encode_call_payload(context, call.request)
    decoded = decode_call(raw)
    assert isinstance(decoded, CallRunV2)
    assert decoded.episode_id is None
    assert decoded.kind is kind
    assert decoded.role == role.value
    assert decoded.body.user_text == call.request.user_text
    assert decoded.arming_operation_record_hash == OP
    assert encode_call(decoded) == raw
    assert set(json.loads(raw)) == {
        "version",
        "call_id",
        "episode_id",
        "kind",
        "role",
        "model",
        "body",
        "expected_charter_sha256",
        "arming_operation_record_hash",
    }


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("episode_id", "episode1"),
        ("role", "PORTFOLIO"),
        ("kind", "FINAL"),
        ("arming_operation_record_hash", None),
        ("arming_operation_record_hash", "b" * 63),
    ],
)
def test_no_episode_is_admitted_only_by_the_closed_arming_stage_and_reference(
    field: str, value: object
) -> None:
    row = json.loads(encode_call(native_call()))
    row[field] = value
    with pytest.raises(ProtocolError):
        decode_call(canonical_bytes(row))


def test_legacy_literal_call_and_attest_frame_still_use_the_original_strict_codec() -> None:
    assert encode_call(decode_call(LEGACY)) == LEGACY
    assert isinstance(decode_call(LEGACY), CallRun)
    old = sample_frame()
    raw = wire.encode(old)
    assert b'"arming_operation_record_hash"' not in raw
    assert wire.decode(wire.AttestFrame, raw) == old
    assert type(wire.decode_attest(raw)) is wire.AttestFrame
    with pytest.raises(wire.WireError):
        wire.decode(wire.AttestFrame, wire.encode(native_frame()))
    with pytest.raises(ProtocolError):
        CallRun("call-1", None, wire.CallKind.FINAL, "FINAL", "sonnet", CallBody("role", "user"))


@pytest.mark.parametrize("kind", [wire.CallKind.RISK, wire.CallKind.ARMING])
def test_arming_frame_uses_the_same_pair_decoder_and_preserves_exact_utf8_answer(
    kind: wire.CallKind,
) -> None:
    value = native_frame(kind)
    raw = wire.encode(value)
    assert checked_frame(raw) == value
    assert wire.decode_attest(raw) == value
    peer = guard_wire.decode_attest(raw)
    assert isinstance(peer, guard_wire.ArmingAttestFrame)
    assert guard_wire.encode(peer) == raw
    assert peer.answer_bytes == '{"note":"ملاحظة café"}'
    row = json.loads(raw)
    del row["arming_operation_record_hash"]
    with pytest.raises(AttestError):
        checked_frame(canonical_bytes(row))


def test_operation_reference_is_bound_in_the_original_negative_fault_codec() -> None:
    _server, _pool, _backend, _sink, profile = service()
    call = BoundCall(profile, native_call())
    fault = fault_for_call(call)
    raw = encode_fault(fault)
    core = decode_fault_payload(raw)
    assert core.arming_operation_record_hash == OP
    request = arming_call(Role.FINAL)
    context = CallContext(
        request.provider_id,
        1131,
        call.request.call_id,
        None,
        core_output.CallKind.ARMING,
        request.request,
        expected_charter_sha256=CHARTER_SHA,
        ordinary_window=OriginalCallWindowV1(
            issued_mono_ns=10,
            expires_mono_ns=20,
            boot_id="01234567-0123-4567-89ab-0123456789ab",
            time_namespace="kernel-global",
        ),
        arming_operation_record_hash=OP,
    )
    # The actual model also belongs to the call; no literal is used as authority.
    matched = replace(core, model=request.request.model_id)
    context.require_fault(matched)
    with pytest.raises(ClientHeldError):
        context.require_fault(replace(matched, arming_operation_record_hash="b" * 64))


@pytest.mark.parametrize("kind", [wire.CallKind.RISK, wire.CallKind.ARMING])
def test_actual_existing_sqlite_chunk_commit_and_ack_bind_the_arming_operation(
    database: Database, monkeypatch: pytest.MonkeyPatch, kind: wire.CallKind
) -> None:
    async def run() -> None:
        frame = native_frame(kind)
        async with paired(database, monkeypatch) as (client, _state):
            assert await client.submit(frame)
            stored = database.store.lookup(frame.call_id)
            assert stored is not None
            assert stored.frame == wire.encode(frame)
            assert stored.recv_ns == 10_000
            assert stored.ack()["arming_operation_record_hash"] == OP
            database.clock.advance_ns(200)
            assert await client.submit(frame)
            assert database.store.lookup(frame.call_id) == stored

    asyncio.run(run())


@pytest.mark.parametrize("changed", [None, "b" * 64])
def test_foreign_or_omitted_operation_in_ack_is_unknown_after_actual_commit(
    database: Database, monkeypatch: pytest.MonkeyPatch, changed: str | None
) -> None:
    def alter(answer: dict[str, object]) -> dict[str, object]:
        if answer.get("type") == "attest.ack":
            if changed is None:
                answer.pop("arming_operation_record_hash", None)
            else:
                answer["arming_operation_record_hash"] = changed
        return answer

    async def run() -> None:
        frame = native_frame()
        async with paired(database, monkeypatch, mutate=alter) as (client, _state):
            with pytest.raises(SboxError):
                await client.submit(frame)
            retained = database.store.lookup(frame.call_id)
            assert retained is not None
            assert retained.frame == wire.encode(frame)

    asyncio.run(run())


@pytest.mark.parametrize("acknowledged", [False, True])
def test_original_owned_server_completion_keeps_arming_marker_and_physical_result(
    acknowledged: bool,
) -> None:
    async def run() -> None:
        server, pool, backend, sink, profile = service()
        call = native_call()
        structured = {"schema": "arming.v1", "entries": [], "disarm_all": True}
        backend.stdout = claude_stream(structured=structured).encode("utf-8")
        executed = await backend.execute(BoundCall(profile, call))
        assert isinstance(executed, ExecutedCall)
        backend.result = replace(
            executed,
            terminal_receipt=decode_terminal(terminal()),
            account_context_format="brain.account-arming-call-context.v1",
        )
        backend.events.clear()
        sink.answer = acknowledged
        before = descriptors()
        data, fds, error = await exchange(server, profile, call)
        try:
            assert error is None
            wrapped = NativeCallOutputCompletionV1.model_validate_json(unframe(data), strict=True)
            assert (
                wrapped.native_completion.call_payload_sha256
                == hashlib.sha256(encode_call(call)).hexdigest()
            )
            if acknowledged:
                assert len(fds) == 1
                assert wrapped.output_document is not None
                output = decode_output(wrapped.output_document.encode("ascii"))
                assert output.arming_operation_record_hash == OP
                paired_output = core_output.decode_output(encode_output(output))
                assert paired_output.arming_operation_record_hash == OP
            else:
                assert not fds
                assert wrapped.output_document is None
                assert wrapped.unavailable_code == "attestation_unacknowledged"
            assert pool.snapshot().total == 0
        finally:
            for fd in fds:
                os.close(fd)
        assert descriptors() == before

    asyncio.run(run())


def test_repeated_caller_cancellation_retains_terminal_and_joins_same_arming_owner() -> None:
    async def run() -> None:
        template, pool, backend, _sink, profile = service()
        call = native_call()
        executed = await backend.execute(BoundCall(profile, call))
        assert isinstance(executed, ExecutedCall)
        backend.result = replace(
            executed,
            terminal_receipt=decode_terminal(terminal()),
            account_context_format="brain.account-arming-call-context.v1",
        )
        started, cancelled, release = asyncio.Event(), asyncio.Event(), asyncio.Event()
        submits: list[wire.NativeAttestFrame] = []

        class SlowAck:
            async def submit(self, frame: wire.NativeAttestFrame) -> bool:
                submits.append(frame)
                started.set()
                try:
                    await release.wait()
                except asyncio.CancelledError:
                    cancelled.set()
                    await release.wait()
                return False  # No ACK; actual completed native terminal remains DATA.

        server = AttestServer(
            template._profiles,
            pool,
            execution=template._execution,
            attestation=SlowAck(),
            frame_timeout_ms=2000,
        )
        reader, writer = asyncio.StreamReader(), MemoryWriter()
        before = descriptors()
        task = asyncio.create_task(
            server._admitted_connection(
                reader, cast("asyncio.StreamWriter", writer), profile, initial=call
            )
        )
        try:
            await asyncio.wait_for(started.wait(), WAIT_S)
            task.cancel()
            await asyncio.wait_for(cancelled.wait(), WAIT_S)
            task.cancel()
            release.set()
            with pytest.raises(BaseExceptionGroup) as error:
                await task
            assert error.value.subgroup(asyncio.CancelledError) is not None
            assert error.value.subgroup(ServiceRefusedError) is not None
            wrapped = NativeCallOutputCompletionV1.model_validate_json(
                unframe(bytes(writer.data)), strict=True
            )
            assert (
                wrapped.native_completion.call_payload_sha256
                == hashlib.sha256(encode_call(call)).hexdigest()
            )
            assert wrapped.output_document is None
            assert len(submits) == 1
            assert isinstance(submits[0], wire.ArmingAttestFrame)
            assert pool.snapshot().total == 0
            assert descriptors() == before
        finally:
            release.set()
            if not task.done():
                task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    asyncio.run(run())
