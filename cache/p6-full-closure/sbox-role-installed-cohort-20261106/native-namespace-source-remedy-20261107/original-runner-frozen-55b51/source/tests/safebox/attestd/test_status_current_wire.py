"""Pure wire DATA controls: no IO or authority is established by decoding."""

from __future__ import annotations

import json

import pytest

from tests.safebox.attestd.test_account_status_protocol import request
from trader_safebox.attestd import status_current_wire as wire
from trader_safebox.attestd.helper_client import HelperHeldError
from trader_safebox.attestd.status_protocol import StatusProtocolError
from trader_safebox.gate.attest import canonical


def test_request_preserves_exact_existing_private_abi_and_metadata_only_reply() -> None:
    check = request()
    raw = wire.encode_request("codex_cli", "a" * 32, "b" * 32, check)
    assert json.loads(raw) == {
        "format": "brain.status-current.request.v1",
        "provider_id": "codex_cli",
        "start_nonce": "a" * 32,
        "nonce": "b" * 32,
        "check": {
            "operation_version": 1,
            "account_id": check.account_id,
            "session_id": check.session_id,
            "operation_id": check.operation_id,
            "context_sha256": check.context_sha256,
        },
    }
    assert canonical(json.loads(raw)) == raw
    body = canonical(
        {"format": "brain.status-current.reply.v1", "nonce": "b" * 32, "identity": {"DATA": True}}
    )
    assert wire.reply_length(len(body).to_bytes(4, "big")) == len(body)
    assert wire.decode_reply(body, "b" * 32) == {"DATA": True}


@pytest.mark.parametrize(
    "fault",
    [
        "nonce",
        "extra",
        "identity",
        "duplicate",
        "float",
        "whitespace",
        "large",
        "zero",
        "oversize",
        "header",
    ],
)
def test_untrusted_wire_data_is_closed_and_bounded(fault: str) -> None:
    row: dict[str, object] = {
        "format": "brain.status-current.reply.v1",
        "nonce": "a" * 32,
        "identity": {"DATA": True},
    }
    if fault == "nonce":
        row["nonce"] = "foreign"
    elif fault == "extra":
        row["approval"] = True
    elif fault == "identity":
        row["identity"] = []
    raw = canonical(row)
    if fault == "duplicate":
        raw = raw[:-1] + b',"nonce":"duplicate"}'
    elif fault == "float":
        raw = raw.replace(b"true", b"0.5")
    elif fault == "whitespace":
        raw += b" "
    elif fault == "large":
        raw += b" " * 4096
    if fault in {"zero", "oversize", "header"}:
        header = {"zero": bytes(4), "oversize": (4097).to_bytes(4, "big"), "header": bytes(3)}[
            fault
        ]
        with pytest.raises(HelperHeldError):
            wire.reply_length(header)
    else:
        with pytest.raises((HelperHeldError, StatusProtocolError)):
            wire.decode_reply(raw, "a" * 32)
