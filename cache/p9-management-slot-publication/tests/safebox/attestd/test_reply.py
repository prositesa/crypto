"""P78-2 R2: the closed pre-spawn refusal and CallOutput v1 records are strict and canonical."""

import hashlib
import json
from dataclasses import replace
from typing import TYPE_CHECKING, Final, cast

import pytest

from tests.safebox.attestd.test_slots import profiles
from trader_safebox import wire
from trader_safebox.attestd.protocol import BoundCall, CallBody, CallRun, ProtocolError
from trader_safebox.attestd.reply import (
    ADMISSION_CODES,
    STDOUT_CAP_BYTES,
    CallOutput,
    OutputStop,
    PreSpawnCode,
    PreSpawnFault,
    admission_fault,
    decode_output,
    decode_prespawn,
    encode_output,
    encode_prespawn,
    prespawn_fault_for_call,
)
from trader_safebox.attestd.spawn_profile import STDERR_CAP_BYTES, RunKind

if TYPE_CHECKING:
    from collections.abc import Callable

EMPTY: Final = hashlib.sha256(b"").hexdigest()


def bound(kind: wire.CallKind | RunKind = wire.CallKind.FINAL, role: str = "FINAL") -> BoundCall:
    profile = profiles().for_peer(1133)
    return BoundCall(
        profile, CallRun("call1", "episode1", kind, role, "gpt-test", CallBody("r", "u"))
    )


def output(**changes: object) -> CallOutput:
    value = CallOutput(
        provider_id="codex_cli",
        runner_uid=1133,
        call_id="call1",
        episode_id="episode1",
        kind=wire.CallKind.FINAL,
        role="FINAL",
        model="gpt-test",
        cli_version="0.162.1",
        exit_code=0,
        signal=None,
        stop=None,
        t_start_ns=1,
        t_end_ns=2,
        stdout_bytes=0,
        stdout_sha256=EMPTY,
        stderr_bytes=0,
        stderr_sha256=EMPTY,
        schema_sha256=None,
        attested=True,
        answer_sha256="a" * 64,
    )
    untyped_replace = cast("Callable[..., CallOutput]", replace)
    return untyped_replace(value, **changes)


def test_the_closed_pre_spawn_code_set_is_exactly_the_design_list() -> None:
    assert {code.value for code in PreSpawnCode} == {
        "NOT_SIGNED_IN",
        "ACCOUNT_METADATA_REFUSED",
        "CHARTER_BINDING_REFUSED",
        "PROFILE_HELD",
        "SLOT_BUSY",
        "PROMPT_TOO_LARGE",
        "SETTINGS_REFUSED",
        "SPAWN_FAILED",
        "SIGN_IN_IN_PROGRESS",
    }
    assert {code.value for code in ADMISSION_CODES} == {
        "PROFILE_HELD",
        "SLOT_BUSY",
        "SIGN_IN_IN_PROGRESS",
    }
    assert "TOOL_EVENT" not in {code.value for code in PreSpawnCode}


@pytest.mark.parametrize("code", sorted(set(PreSpawnCode) - ADMISSION_CODES))
def test_a_call_bound_refusal_round_trips_with_the_call_identity(code: PreSpawnCode) -> None:
    fault = prespawn_fault_for_call(bound(RunKind.PROBE), code)
    data = encode_prespawn(fault)
    row = json.loads(data)
    assert row["type"] == "call.refused"
    assert row["version"] == "1"
    assert (row["provider_id"], row["runner_uid"], row["call_id"], row["kind"]) == (
        "codex_cli",
        1133,
        "call1",
        "PROBE",
    )
    assert decode_prespawn(data) == fault
    assert decode_prespawn(data).kind is RunKind.PROBE


@pytest.mark.parametrize("code", sorted(ADMISSION_CODES))
def test_an_admission_refusal_names_no_call(code: PreSpawnCode) -> None:
    fault = admission_fault(profiles().listed_peer(1133), code)
    row = json.loads(encode_prespawn(fault))
    assert [row[name] for name in ("call_id", "episode_id", "kind", "role", "model")] == [None] * 5
    assert decode_prespawn(encode_prespawn(fault)) == fault
    with pytest.raises(ProtocolError):
        prespawn_fault_for_call(bound(), code)


@pytest.mark.parametrize("code", sorted(set(PreSpawnCode) - ADMISSION_CODES))
def test_a_call_code_cannot_be_sent_without_identity_or_as_admission(code: PreSpawnCode) -> None:
    with pytest.raises(ProtocolError):
        PreSpawnFault("codex_cli", 1133, code)
    with pytest.raises(ProtocolError):
        admission_fault(profiles().listed_peer(1133), code)


GOLDEN: Final = encode_prespawn(prespawn_fault_for_call(bound(), PreSpawnCode.NOT_SIGNED_IN))


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("type", "call.fault"),
        ("type", "call.output"),
        ("version", "2"),
        ("version", 1),
        ("code", "TOOL_EVENT"),
        ("code", "not_signed_in"),
        ("code", "SLOT_BUSY"),
        ("kind", "ENGINEERING"),
        ("kind", None),
        ("runner_uid", True),
        ("runner_uid", 0),
        ("runner_uid", 1133.0),
        ("call_id", "bad id"),
        ("role", "lower"),
    ],
)
def test_wrong_refusal_fields_never_decode(field: str, value: object) -> None:
    row = json.loads(GOLDEN)
    row[field] = value
    with pytest.raises(ProtocolError):
        decode_prespawn(json.dumps(row, sort_keys=True, separators=(",", ":")).encode())


@pytest.mark.parametrize(
    "data",
    [GOLDEN + b"\n", GOLDEN.replace(b'"code"', b'"code":"X","code"'), b"{}", b"", b"\xff", b"[]"],
)
def test_noncanonical_duplicate_or_malformed_refusals_are_refused(data: bytes) -> None:
    with pytest.raises(ProtocolError):
        decode_prespawn(data)


def test_a_call_output_round_trips_canonically() -> None:
    value = output()
    data = encode_output(value)
    assert decode_output(data) == value
    assert json.loads(data)["type"] == "call.output"
    assert set(json.loads(data)) >= {"stdout_sha256", "stderr_sha256", "answer_sha256"}
    non_attested = output(
        kind=RunKind.FORECASTER, role="FORECASTER", attested=False, answer_sha256=None
    )
    assert decode_output(encode_output(non_attested)).kind is RunKind.FORECASTER
    stopped = output(
        stop=OutputStop.TIMEOUT, exit_code=None, signal=9, attested=False, answer_sha256=None
    )
    assert decode_output(encode_output(stopped)) == stopped


@pytest.mark.parametrize(
    "changes",
    [
        {"kind": RunKind.PROBE, "role": "FINAL"},
        {"attested": False},
        {"answer_sha256": None},
        {"stop": OutputStop.OUTPUT_LIMIT},
        {"exit_code": 1},
        {"exit_code": None, "signal": 15},
        {"exit_code": 0, "signal": 15, "attested": False, "answer_sha256": None},
        {"exit_code": 256, "attested": False, "answer_sha256": None},
        {"signal": 0, "exit_code": None, "attested": False, "answer_sha256": None},
        {"stdout_bytes": STDOUT_CAP_BYTES + 1},
        {"stderr_bytes": STDERR_CAP_BYTES + 1},
        {"stdout_bytes": -1},
        {"stdout_bytes": True},
        {"t_end_ns": 0},
        {"stdout_sha256": "A" * 64},
        {"schema_sha256": "short"},
        {"answer_sha256": "x" * 64},
        {"attested": 1},
        {"stop": "TIMEOUT", "attested": False, "answer_sha256": None},
        {"kind": "FINAL"},
        {"cli_version": "9.9 beta"},
    ],
)
def test_inconsistent_or_widened_outputs_are_refused(changes: dict[str, object]) -> None:
    with pytest.raises(ProtocolError):
        output(**changes)


def test_the_caps_are_inclusive_and_the_stdout_cap_is_the_amendment_value() -> None:
    assert STDOUT_CAP_BYTES == 4 * 1024 * 1024
    assert STDERR_CAP_BYTES == 256 * 1024
    edge = output(stdout_bytes=STDOUT_CAP_BYTES, stderr_bytes=STDERR_CAP_BYTES)
    assert decode_output(encode_output(edge)) == edge


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("stop", "OUTPUT"),
        ("exit_code", 0.0),
        ("t_start_ns", "1"),
        ("attested", "true"),
        ("kind", "PROBE"),
        ("type", "call.refused"),
        ("version", "2"),
    ],
)
def test_wrong_output_fields_never_decode(field: str, value: object) -> None:
    row = json.loads(encode_output(output()))
    row[field] = value
    with pytest.raises(ProtocolError):
        decode_output(json.dumps(row, sort_keys=True, separators=(",", ":")).encode())


@pytest.mark.parametrize("extra", ["stdout", "answer_bytes", "memfd", "fd"])
def test_no_output_bytes_or_descriptor_numbers_travel_in_the_record(extra: str) -> None:
    row = json.loads(encode_output(output()))
    row[extra] = "x"
    with pytest.raises(ProtocolError, match="field"):
        decode_output(json.dumps(row, sort_keys=True, separators=(",", ":")).encode())
    assert cast("dict[str, object]", json.loads(encode_output(output()))).get(extra) is None
