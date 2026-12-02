"""Exact STATUS string-version2 DATA and closed family routing.

Native operation custody and execution acceptance are separate.
"""

import hashlib
import json
from typing import Literal

import pytest

from tests.safebox.attestd.status_reply_v2 import decode_status_reply_v2
from trader_safebox.attestd import status_protocol as status
from trader_safebox.attestd.helper_client import TerminalReceipt
from trader_safebox.attestd.protocol import decode_request

_ACCOUNT = "acc_" + "0" * 26
_SESSION = "sgn_" + "1" * 26
Kind = Literal["output", "refused"]
_GOLDEN = {
    "output": "9a5f2c62e10c5ba898df1cc47f8668ea74492b4e5458d377c387fec481fb5951",
    "refused": "034fcde642d12a22c24fae71547170af0f8f1c80d81b9f583aed8d427baf9f95",
}


def _request() -> status.AccountStatusRequestV2:
    return status.AccountStatusRequestV2(_ACCOUNT, "a" * 64, "b" * 64)


def _canonical(row: dict[str, object]) -> bytes:
    return json.dumps(row, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode("ascii")


def _output() -> status.StatusOutputV2:
    return status.StatusOutputV2(
        "codex_cli",
        1133,
        _request(),
        "0.162.1",
        "c" * 64,
        TerminalReceipt("EXITED", 0, 17, 0, None),
        None,
        0,
        4,
        hashlib.sha256(b"").hexdigest(),
        hashlib.sha256(b"DATA").hexdigest(),
    )


def _reply(kind: Kind) -> status.StatusOutputV2 | status.StatusRefusedV2:
    return (
        _output()
        if kind == "output"
        else status.StatusRefusedV2("codex_cli", 1133, _request(), "SLOT_BUSY")
    )


def test_request_is_exact_no_sid_data_and_generic_router_dispatches_closed_v2() -> None:
    value = _request()
    raw = status.encode_status_request_v2(value)
    expected = _canonical(
        {
            "type": "account.status",
            "version": "2",
            "account_id": _ACCOUNT,
            "operation_id": "a" * 64,
            "context_sha256": "b" * 64,
        }
    )
    assert raw == expected
    assert status.decode_status_request_v2(raw) == value
    assert set(json.loads(raw)) == {
        "type",
        "version",
        "account_id",
        "operation_id",
        "context_sha256",
    }
    with pytest.raises(status.StatusProtocolError):
        status.decode_status_request(raw)
    decoded = decode_request(raw)
    assert type(decoded) is status.AccountStatusRequestV2
    assert decoded == value


@pytest.mark.parametrize("kind", ["output", "refused"])
def test_reply_roundtrip_uses_exact_v2_fields_with_original_terminal_data(kind: Kind) -> None:
    value = _reply(kind)
    raw = status.encode_status_reply_v2(value)
    row = json.loads(raw)
    assert row["version"] == "2"
    assert "session_id" not in row
    assert row["operation_id"] == _request().operation_id
    assert row["context_sha256"] == _request().context_sha256
    assert decode_status_reply_v2(raw) == value
    assert status.encode_status_reply_v2(decode_status_reply_v2(raw)) == raw
    assert raw == _canonical(row)
    assert hashlib.sha256(raw).hexdigest() == _GOLDEN[kind]
    with pytest.raises(status.StatusProtocolError):
        status.decode_status_reply(raw)
    with pytest.raises(status.StatusProtocolError):
        status.decode_status_request_v2(raw)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("version", 2),
        ("version", True),
        ("version", "1"),
        ("version", "3"),
        ("session_id", _SESSION),
        ("core_signin_session_id", _SESSION),
        ("account_id", None),
        ("account_id", _SESSION),
        ("operation_id", "A" * 64),
        ("context_sha256", True),
        ("model", "forbidden"),
        ("purpose", "STARTUP"),
        ("timeout_ms", 1),
    ],
)
def test_request_rejects_cross_version_signin_aliases_and_foreign_fields(
    field: str, value: object
) -> None:
    row = json.loads(status.encode_status_request_v2(_request()))
    row[field] = value
    with pytest.raises(status.StatusProtocolError):
        status.decode_status_request_v2(_canonical(row))


@pytest.mark.parametrize("kind", ["output", "refused"])
@pytest.mark.parametrize(
    "fault", ["duplicate", "whitespace", "missing", "oversize", "float", "mixed"]
)
def test_replies_are_closed_canonical_bounded_and_unambiguous(kind: Kind, fault: str) -> None:
    raw = status.encode_status_reply_v2(_reply(kind))
    if fault == "duplicate":
        raw = raw[:-1] + b',"version":"2"}'
    elif fault == "whitespace":
        raw += b"\n"
    elif fault == "missing":
        row = json.loads(raw)
        del row["account_id"]
        raw = _canonical(row)
    elif fault == "oversize":
        raw += b" " * status.MAX_STATUS_BYTES
    elif fault == "float":
        row = json.loads(raw)
        row["runner_uid"] = 1133.0
        raw = _canonical(row)
    else:
        row = json.loads(raw)
        row["session_id"] = _SESSION
        raw = _canonical(row)
    with pytest.raises(status.StatusProtocolError):
        decode_status_reply_v2(raw)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("runner_uid", True),
        ("runner_uid", 0),
        ("stdout_bytes", status.STDOUT_CAP + 1),
        ("stderr_bytes", True),
        ("stderr_bytes", status.STDERR_CAP + 1),
        ("stdout_sha256", "bad"),
        ("output_stop", "SUCCESS"),
        ("version", 2),
        ("cleanup", "COMPLETE"),
    ],
)
def test_output_reuses_original_scalar_bounds_and_refuses_authority_fields(
    field: str, value: object
) -> None:
    row = json.loads(status.encode_status_reply_v2(_output()))
    row[field] = value
    with pytest.raises(status.StatusProtocolError):
        decode_status_reply_v2(_canonical(row))


@pytest.mark.parametrize("fault", ["bool", "nonterminal", "cleanup", "extra", "failure"])
def test_terminal_metadata_must_remain_the_original_closed_receipt_shape(fault: str) -> None:
    row = json.loads(status.encode_status_reply_v2(_output()))
    terminal = row["terminal"]
    if fault == "bool":
        terminal["wait_status"] = True
    elif fault == "nonterminal":
        terminal["wait_status"] = 0x137F
    elif fault == "cleanup":
        terminal["cleanup"] = "FAILED"
    elif fault == "extra":
        terminal["exit_code"] = 0
    else:
        terminal["type"] = "helper.failure"
    with pytest.raises(status.StatusProtocolError):
        decode_status_reply_v2(_canonical(row))


def test_old_version1_exact_bytes_models_and_codecs_remain_unchanged() -> None:
    old = status.AccountStatusRequestV1(_ACCOUNT, _SESSION, "a" * 64, "b" * 64)
    raw = status.encode_status_request(old)
    assert raw == _canonical(
        {
            "type": "account.status",
            "version": "1",
            "account_id": _ACCOUNT,
            "session_id": _SESSION,
            "operation_id": "a" * 64,
            "context_sha256": "b" * 64,
        }
    )
    assert status.decode_status_request(raw) == old
    assert type(decode_request(raw)) is status.AccountStatusRequestV1
    wrong_version = json.loads(raw)
    wrong_version["version"] = "2"
    with pytest.raises(status.StatusProtocolError):
        status.decode_status_request(_canonical(wrong_version))
    with pytest.raises(status.StatusProtocolError):
        status.decode_status_request_v2(raw)
    refused = status.StatusRefused("codex_cli", 1133, old, "SLOT_BUSY")
    old_reply = status.encode_status_reply(refused)
    assert status.decode_status_reply(old_reply) == refused
    with pytest.raises(status.StatusProtocolError):
        decode_status_reply_v2(old_reply)


def test_encode_revalidates_mutated_request_output_and_terminal_data() -> None:
    value = _request()
    object.__setattr__(value, "operation_id", True)
    with pytest.raises(status.StatusProtocolError):
        status.encode_status_request_v2(value)
    output = _output()
    object.__setattr__(output, "stdout_bytes", True)
    with pytest.raises(status.StatusProtocolError):
        status.encode_status_reply_v2(output)
    inconsistent = _output()
    object.__setattr__(
        inconsistent,
        "terminal",
        TerminalReceipt(
            reason="EXITED", wait_status=0, peak_rss_bytes=17, exit_code=True, signal=None
        ),
    )
    with pytest.raises(status.StatusProtocolError):
        status.encode_status_reply_v2(inconsistent)


def test_current_account_status_protocol_pins_its_subject_constants() -> None:
    assert status.STDERR_CAP == 262144
    assert status.STDOUT_CAP == 4194304
