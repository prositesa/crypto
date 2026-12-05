"""STATUS codecs/public context DATA, never authenticated Root/Core/CLI evidence."""

from __future__ import annotations

import hashlib
import json
from dataclasses import replace

import pytest

from tests.safebox.attestd.test_slots import profiles
from trader_safebox.attestd.accounts import AccountContextError, _decode_status
from trader_safebox.attestd.helper_client import TerminalReceipt
from trader_safebox.attestd.identity import ContextIdentity
from trader_safebox.attestd.protocol import ProtocolError, decode_request
from trader_safebox.attestd.status_protocol import (
    AccountStatusRequestV1,
    StatusOutput,
    StatusProtocolError,
    StatusRefused,
    decode_status_reply,
    decode_status_request,
    encode_status_reply,
    encode_status_request,
)

ACCOUNT = "acc_" + "0" * 26
SESSION = "sgn_" + "1" * 26
BOOT = "12345678-1234-1234-1234-123456789abc"


def request() -> AccountStatusRequestV1:
    return AccountStatusRequestV1(ACCOUNT, SESSION, "a" * 64, "b" * 64)


def canonical(value: dict[str, object]) -> bytes:
    return json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode(
        "ascii"
    )


def output() -> StatusOutput:
    return StatusOutput(
        "codex_cli",
        1133,
        request(),
        "0.162.1",
        "c" * 64,
        TerminalReceipt("EXITED", 0, 17, 0, None),
        None,
        0,
        4,
        hashlib.sha256(b"").hexdigest(),
        hashlib.sha256(b"DATA").hexdigest(),
    )


def test_status_request_is_exact_six_and_legacy_envelopes_cannot_execute_it() -> None:
    value = request()
    raw = encode_status_request(value)
    assert set(json.loads(raw)) == {
        "type",
        "version",
        "account_id",
        "session_id",
        "operation_id",
        "context_sha256",
    }
    assert decode_status_request(raw) == value
    assert type(decode_request(raw)) is AccountStatusRequestV1
    with pytest.raises(StatusProtocolError):
        decode_status_request(encode_status_reply(output()))


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("version", 1),
        ("version", True),
        ("version", "2"),
        ("account_id", None),
        ("account_id", SESSION),
        ("session_id", ACCOUNT),
        ("operation_id", "A" * 64),
        ("context_sha256", True),
        ("model", "forbidden"),
        ("provider", "codex_cli"),
        ("timeout_ms", 1),
    ],
)
def test_status_request_rejects_type_field_or_authority_additions(
    field: str, value: object
) -> None:
    row = json.loads(encode_status_request(request()))
    row[field] = value
    with pytest.raises(StatusProtocolError):
        decode_status_request(canonical(row))
    with pytest.raises(ProtocolError):
        decode_request(canonical(row))


@pytest.mark.parametrize(
    "fault", ["missing", "duplicate", "whitespace", "newline", "nonascii", "oversize"]
)
def test_status_request_refuses_noncanonical_or_ambiguous_bytes(fault: str) -> None:
    raw = encode_status_request(request())
    if fault == "missing":
        row = json.loads(raw)
        del row["session_id"]
        raw = canonical(row)
    elif fault == "duplicate":
        raw = raw[:-1] + b',"version":"1"}'
    elif fault == "whitespace":
        raw = json.dumps(json.loads(raw)).encode("ascii")
    elif fault == "newline":
        raw += b"\n"
    elif fault == "nonascii":
        raw = b'"' + b"\xce\xa9" + b'"'
    else:
        raw += b" " * 8192
    with pytest.raises(StatusProtocolError):
        decode_status_request(raw)


def test_status_output_and_refusal_are_closed_different_directions() -> None:
    value = output()
    raw = encode_status_reply(value)
    assert len(json.loads(raw)) == 16
    assert decode_status_reply(raw) == value
    refused = StatusRefused("codex_cli", 1133, request(), "SLOT_BUSY")
    assert decode_status_reply(encode_status_reply(refused)) == refused
    assert set(json.loads(encode_status_reply(refused))) == {
        "type",
        "version",
        "provider_id",
        "runner_uid",
        "account_id",
        "session_id",
        "operation_id",
        "context_sha256",
        "code",
    }
    with pytest.raises(StatusProtocolError):
        decode_status_reply(encode_status_request(request()))


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("runner_uid", True),
        ("stdout_bytes", 4194305),
        ("stderr_bytes", True),
        ("stderr_bytes", 262145),
        ("stdout_sha256", "bad"),
        ("output_stop", "SUCCESS"),
        ("cleanup", "COMPLETE"),
        ("version", 1),
    ],
)
def test_status_output_rejects_mutated_fields(field: str, value: object) -> None:
    row = json.loads(encode_status_reply(output()))
    row[field] = value
    with pytest.raises(StatusProtocolError):
        decode_status_reply(canonical(row))


@pytest.mark.parametrize("fault", ["bool", "nonterminal", "failure", "extra", "contradiction"])
def test_status_cannot_replace_native_terminal_with_json_success(fault: str) -> None:
    row = json.loads(encode_status_reply(output()))
    terminal = row["terminal"]
    if fault == "bool":
        terminal["wait_status"] = True
    elif fault == "nonterminal":
        terminal["wait_status"] = 0x137F
    elif fault == "failure":
        terminal["cleanup"] = "FAILED"
    elif fault == "extra":
        terminal["exit_code"] = 0
    else:
        terminal["type"] = "helper.failure"
    with pytest.raises(StatusProtocolError):
        decode_status_reply(canonical(row))


def test_status_encode_revalidates_unsafe_or_mutated_records() -> None:
    value = request()
    object.__setattr__(value, "operation_id", True)
    with pytest.raises(StatusProtocolError):
        encode_status_request(value)
    result = output()
    object.__setattr__(result, "stdout_bytes", True)
    with pytest.raises(StatusProtocolError):
        encode_status_reply(result)


def context() -> tuple[dict[str, object], AccountStatusRequestV1]:
    row: dict[str, object] = {
        "format": "brain.account-status-context.v1",
        "purpose": "POST_SIGNIN_STATUS",
        "provider_id": "codex_cli",
        "runner_uid": 1133,
        "account_id": ACCOUNT,
        "core_signin_session_id": SESSION,
        "account_add_record_hash": "a" * 64,
        "signin_admin_record_hash": "b" * 64,
        "boot_id": BOOT,
        "time_namespace": "kernel-global",
        "issued_mono_ns": 10,
        "expires_mono_ns": 1000000010,
        "start_nonce": "c" * 32,
    }
    identity = {
        "format": "brain.post-signin-status-id.v1",
        **{
            name: row[name]
            for name in (
                "provider_id",
                "account_id",
                "core_signin_session_id",
                "signin_admin_record_hash",
                "start_nonce",
            )
        },
    }
    operation = hashlib.sha256(canonical(identity)).hexdigest()
    row["operation_id"] = operation
    raw = canonical(row) + b"\n"
    return row, AccountStatusRequestV1(ACCOUNT, SESSION, operation, hashlib.sha256(raw).hexdigest())


def test_status_protected_context_decoder_binds_all_lineage_and_purpose() -> None:
    row, selected = context()
    raw = canonical(row) + b"\n"
    bound = _decode_status(
        raw, profiles().for_peer(1133), selected, ContextIdentity(BOOT, "kernel-global", 11), 11
    )
    assert bound.request == selected
    assert bound.context_ref == "status/codex_cli.json"
    assert bound.expires_mono_ns == row["expires_mono_ns"]
    assert not hasattr(bound, "home")


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("purpose", "LOGIN"),
        ("runner_uid", True),
        ("account_id", "acc_" + "2" * 26),
        ("core_signin_session_id", "sgn_" + "3" * 26),
        ("start_nonce", "d" * 32),
        ("boot_id", "00000000-0000-0000-0000-000000000000"),
        ("time_namespace", "time:[7]"),
        ("model", "not-status"),
        ("issued_mono_ns", True),
        ("expires_mono_ns", 11),
    ],
)
def test_status_context_rejects_foreign_current_generation(field: str, value: object) -> None:
    row, selected = context()
    row[field] = value
    raw = canonical(row) + b"\n"
    selected = replace(selected, context_sha256=hashlib.sha256(raw).hexdigest())
    with pytest.raises(AccountContextError):
        _decode_status(
            raw, profiles().for_peer(1133), selected, ContextIdentity(BOOT, "kernel-global", 11), 11
        )


@pytest.mark.parametrize("value", [None, True, [], {}, "call.output"])
def test_status_reply_discriminator_never_coerces_or_falls_back(value: object) -> None:
    row = json.loads(encode_status_reply(output()))
    row["type"] = value
    with pytest.raises(StatusProtocolError):
        decode_status_reply(canonical(row))


def test_unsafe_derived_terminal_bool_cannot_bypass_encode_revalidation() -> None:
    value = output()
    changed = replace(value, terminal=TerminalReceipt("EXITED", 256, 17, 1, None))
    object.__setattr__(changed.terminal, "exit_code", True)
    with pytest.raises(StatusProtocolError):
        encode_status_reply(changed)
