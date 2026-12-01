"""Explicit Core cycle/probe scope has no fabricated discussion episode (P6-R8)."""

import asyncio
import os
from dataclasses import replace

import pytest

from tests.safebox.attestd.test_server_output import exchange, request, service, unframe
from trader_safebox import wire
from trader_safebox.attestd.output import read_sealed
from trader_safebox.attestd.protocol import BoundCall, ProtocolError, decode_call, encode_call
from trader_safebox.attestd.reply import (
    PreSpawnCode,
    decode_output,
    decode_prespawn,
    encode_prespawn,
    prespawn_fault_for_call,
)
from trader_safebox.attestd.spawn_profile import RunKind

NULL_KINDS = (RunKind.FORECASTER, RunKind.PROBE, RunKind.STATUS, RunKind.VERSION)


@pytest.mark.parametrize("kind", NULL_KINDS)
def test_cycle_and_probe_wire_preserve_explicit_absence_of_episode(kind: RunKind) -> None:
    call = replace(request(kind), episode_id=None)
    assert decode_call(encode_call(call)) == call
    assert b'"episode_id":null' in encode_call(call)
    _, _, _, _, profile = service()
    fault = prespawn_fault_for_call(BoundCall(profile, call), PreSpawnCode.NOT_SIGNED_IN)
    assert fault.episode_id is None
    assert decode_prespawn(encode_prespawn(fault)) == fault
    assert fault.call_id == call.call_id
    assert fault.kind is kind


@pytest.mark.parametrize("kind", [*wire.CallKind, RunKind.ADVISOR])
def test_every_attested_kind_and_unimplemented_advisor_requires_its_actual_episode(
    kind: wire.CallKind | RunKind,
) -> None:
    base = request()
    with pytest.raises(ProtocolError):
        replace(base, kind=kind, episode_id=None)


@pytest.mark.parametrize("kind", NULL_KINDS)
def test_actual_sealed_output_with_no_episode_never_sends_an_attest_frame(kind: RunKind) -> None:
    server, pool, backend, _, profile = service()
    call = replace(request(kind), episode_id=None)
    data, descriptors, error = asyncio.run(exchange(server, profile, call))
    try:
        assert error is None
        assert backend.events == ["execute"]
        output = decode_output(unframe(data))
        assert output.episode_id is None
        assert output.kind is kind
        assert (output.attested, output.answer_sha256) == (False, None)
        assert len(descriptors) == 1
        assert read_sealed(descriptors[0], output.stdout_bytes, output.stderr_bytes) == (
            backend.stdout,
            backend.stderr,
        )
        assert pool.snapshot().total == 0
        with pytest.raises(ProtocolError):
            replace(output, kind=wire.CallKind.FINAL)
        with pytest.raises(ProtocolError):
            replace(output, kind=RunKind.ADVISOR)
        with pytest.raises(ProtocolError):
            replace(output, attested=True, answer_sha256="a" * 64)
    finally:
        for descriptor in descriptors:
            os.close(descriptor)


def test_admission_refusal_still_cannot_carry_a_partial_null_identity() -> None:
    _, _, _, _, profile = service()
    fault = prespawn_fault_for_call(
        BoundCall(profile, replace(request(RunKind.FORECASTER), episode_id=None)),
        PreSpawnCode.NOT_SIGNED_IN,
    )
    with pytest.raises(ProtocolError):
        replace(fault, code=PreSpawnCode.SLOT_BUSY)
