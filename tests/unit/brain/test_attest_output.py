"""The runner's independent CallOutput mirror matches the SAFE_BOX wire and seals."""

import dataclasses
import os

import pytest

from trader_harness.supervisor import attest_client, attest_output
from trader_harness.supervisor.attest_output import (
    AttestOutputError,
    CallKind,
    CallOutput,
    PreSpawnCode,
    PreSpawnFault,
    RunKind,
    decode_output,
    decode_prespawn,
    digest,
    encode_output,
    encode_prespawn,
    read_sealed,
)
from trader_safebox import wire
from trader_safebox.attestd import reply
from trader_safebox.attestd.output import seal_output
from trader_safebox.attestd.spawn_profile import RunKind as SafeRunKind


def output(kind: CallKind | RunKind = CallKind.FINAL) -> CallOutput:
    attested = type(kind) is CallKind
    return CallOutput(
        "claude_cli",
        1131,
        "call1",
        "episode1",
        kind,
        "FORECASTER",
        "claude-sonnet-4-5",
        "2.1.292",
        0,
        None,
        None,
        10,
        20,
        3,
        digest(b"out"),
        5,
        digest(b" errs"),
        digest(b"schema"),
        attested,
        digest(b"answer") if attested else None,
    )


def safe_output(value: CallOutput) -> reply.CallOutput:
    fields = dataclasses.asdict(value)
    fields["kind"] = (
        wire.CallKind[value.kind.name]
        if type(value.kind) is CallKind
        else SafeRunKind[value.kind.name]
    )
    fields["stop"] = None if value.stop is None else reply.OutputStop[value.stop.name]
    return reply.CallOutput(**fields)


@pytest.mark.parametrize("kind", list(CallKind) + list(RunKind))
def test_call_output_v1_is_byte_identical_to_the_safebox_record(kind: CallKind | RunKind) -> None:
    value = output(kind)
    encoded = encode_output(value)
    assert encoded == reply.encode_output(safe_output(value))
    assert decode_output(encoded) == value


def test_prespawn_admission_refusal_is_byte_identical_and_has_no_call_identity() -> None:
    value = PreSpawnFault("claude_cli", 1131, PreSpawnCode.SLOT_BUSY)
    expected = reply.PreSpawnFault("claude_cli", 1131, reply.PreSpawnCode.SLOT_BUSY)
    assert encode_prespawn(value) == reply.encode_prespawn(expected)
    assert decode_prespawn(encode_prespawn(value)) == value


def test_prespawn_call_refusal_preserves_the_bound_identity() -> None:
    value = PreSpawnFault(
        "claude_cli",
        1131,
        PreSpawnCode.PROMPT_TOO_LARGE,
        "call1",
        "episode1",
        CallKind.FINAL,
        "FORECASTER",
        "claude-sonnet-4-5",
    )
    expected = reply.PreSpawnFault(
        "claude_cli",
        1131,
        reply.PreSpawnCode.PROMPT_TOO_LARGE,
        "call1",
        "episode1",
        wire.CallKind.FINAL,
        "FORECASTER",
        "claude-sonnet-4-5",
    )
    assert encode_prespawn(value) == reply.encode_prespawn(expected)
    assert decode_prespawn(encode_prespawn(value)) == value


def test_the_existing_fault_client_uses_the_same_attested_kind_vocabulary() -> None:
    assert attest_client.CallKind is CallKind
    assert attest_client.CallKind.FINAL is CallKind.FINAL


def test_decode_refuses_noncanonical_and_unknown_records() -> None:
    encoded = encode_output(output())
    with pytest.raises(AttestOutputError, match="canonical"):
        decode_output(encoded + b" ")
    with pytest.raises(AttestOutputError, match="unknown output kind"):
        decode_output(encoded.replace(b"FINAL", b"OTHER"))


def test_an_attested_answer_cannot_use_a_non_attested_kind() -> None:
    value = output(RunKind.FORECASTER)
    with pytest.raises(AttestOutputError, match="clean attested call"):
        CallOutput(
            value.provider_id,
            value.runner_uid,
            value.call_id,
            value.episode_id,
            value.kind,
            value.role,
            value.model,
            value.cli_version,
            value.exit_code,
            value.signal,
            value.stop,
            value.t_start_ns,
            value.t_end_ns,
            value.stdout_bytes,
            value.stdout_sha256,
            value.stderr_bytes,
            value.stderr_sha256,
            value.schema_sha256,
            attested=True,
            answer_sha256=digest(b"answer"),
        )


def test_sealed_sections_and_digests_match_the_call_output() -> None:
    value = output()
    descriptor = seal_output(b"out", b" errs")
    try:
        stdout, stderr = read_sealed(descriptor, value.stdout_bytes, value.stderr_bytes)
    finally:
        os.close(descriptor)
    assert (stdout, stderr) == (b"out", b" errs")
    assert digest(stdout) == value.stdout_sha256
    assert digest(stderr) == value.stderr_sha256


def test_sealed_reader_refuses_a_size_mismatch() -> None:
    descriptor = seal_output(b"out", b" errs")
    try:
        with pytest.raises(AttestOutputError, match="sealed output"):
            read_sealed(descriptor, 2, 5)
    finally:
        os.close(descriptor)


def test_attest_output_module_has_no_safebox_import() -> None:
    assert attest_output.__name__ == "trader_harness.supervisor.attest_output"
    assert not any(name.startswith("trader_safebox") for name in vars(attest_output))
