"""The SafeBox issuer and Core mirror keep one primitive completion ABI.

These are codec/field controls only. A constructed receipt proves no native
custody, authentication, successful close or financial permission.
"""

import hashlib
from dataclasses import asdict, replace
from typing import cast

import pytest
from pydantic import ValidationError

from trader_domain.brain_wire import (
    MAX_FRAME_BYTES,
    NativeCallCompletionV1,
    NativeCallOutputCompletionV1,
)
from trader_domain.canonical_json import canonical_bytes
from trader_safebox.attestd.helper_client import HelperError, TerminalReceipt, decode_terminal
from trader_safebox.attestd.native_terminal_contract_proposal import (
    MAX_OUTPUT_DOCUMENT_BYTES,
    CompletionUnavailableCode,
    CompletionUnavailableReason,
    NativeCallTerminalV1,
)
from trader_safebox.attestd.protocol import ProtocolError

_PAYLOAD = "a" * 64
_REASONS = ("EXITED", "RSS_LIMIT", "TIMEOUT", "CANCELLED", "DISCONNECTED", "INVALID_CONTROL")


def _receipt(reason: str = "EXITED", status: int = 0) -> TerminalReceipt:
    return decode_terminal(
        {
            "type": "helper.exit",
            "version": 1,
            "reason": reason,
            "wait_status": status,
            "peak_rss_bytes": 2**63 - 1,
            "cleanup": "COMPLETE",
        }
    )


def _mirror(value: NativeCallTerminalV1, reason: str | None, code: str | None) -> bytes:
    document = value.call_output_document
    mirror = NativeCallOutputCompletionV1.model_validate(
        {
            "native_completion": {"call_payload_sha256": _PAYLOAD, **asdict(value.terminal)},
            "output_document": None if document is None else document.decode("ascii"),
            "output_sha256": None if document is None else hashlib.sha256(document).hexdigest(),
            "unavailable_reason": reason,
            "unavailable_code": code,
        },
        strict=True,
    )
    return canonical_bytes(mirror.model_dump(mode="python"))


@pytest.mark.parametrize("reason", _REASONS)
@pytest.mark.parametrize("status", [0, 255 << 8, 9, 128 | 64])
@pytest.mark.parametrize("document", [b"", b'{"escaped":"a\\b\\"c","unicode":"\\u0628"}'])
def test_positive_issuer_bytes_equal_the_unchanged_core_mirror(
    reason: str, status: int, document: bytes
) -> None:
    receipt = _receipt(reason, status)
    value = NativeCallTerminalV1(_PAYLOAD, receipt, document)
    completion = NativeCallCompletionV1.model_validate(
        {"call_payload_sha256": _PAYLOAD, **asdict(receipt)}, strict=True
    )
    assert value.terminal is receipt
    assert value.completion_document() == canonical_bytes(completion.model_dump(mode="python"))
    assert value.document() == _mirror(value, None, None)
    parsed = NativeCallOutputCompletionV1.model_validate_json(value.document(), strict=True)
    assert parsed.output_document == document.decode("ascii")
    assert parsed.output_sha256 == hashlib.sha256(document).hexdigest()


@pytest.mark.parametrize("reason", _REASONS)
@pytest.mark.parametrize("status", [0, 9, 128 | 64])
@pytest.mark.parametrize(
    "unavailable",
    ["PROV.SANDBOX_UNAVAILABLE", "PROV.CLI_ERROR", "PROV.CANCELLED"],
)
@pytest.mark.parametrize("code", ["native_output_unavailable", "attestation_unacknowledged"])
def test_refusal_issuer_bytes_equal_the_unchanged_core_mirror(
    reason: str,
    status: int,
    unavailable: CompletionUnavailableReason,
    code: CompletionUnavailableCode,
) -> None:
    value = NativeCallTerminalV1(_PAYLOAD, _receipt(reason, status))
    data = value.document(unavailable_reason=unavailable, unavailable_code=code)
    assert data == _mirror(value, unavailable, code)
    parsed = NativeCallOutputCompletionV1.model_validate_json(data, strict=True)
    assert parsed.output_document is None
    assert parsed.output_sha256 is None


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("reason", "FOREIGN"),
        ("wait_status", True),
        ("wait_status", 65536),
        ("wait_status", 127),
        ("peak_rss_bytes", True),
        ("peak_rss_bytes", 2**63),
        ("exit_code", True),
        ("exit_code", 1),
        ("signal", True),
        ("signal", 1),
    ],
)
def test_invalid_terminal_primitives_are_refused_by_both_sides(field: str, value: object) -> None:
    row = asdict(_receipt())
    row[field] = value
    receipt = TerminalReceipt(
        cast("str", row["reason"]),
        cast("int", row["wait_status"]),
        cast("int", row["peak_rss_bytes"]),
        cast("int | None", row["exit_code"]),
        cast("int | None", row["signal"]),
    )
    with pytest.raises((HelperError, ProtocolError)):
        NativeCallTerminalV1(_PAYLOAD, receipt).completion_document()
    with pytest.raises(ValidationError):
        NativeCallCompletionV1.model_validate(
            {"call_payload_sha256": _PAYLOAD, **asdict(receipt)}, strict=True
        )


@pytest.mark.parametrize("digest", ["", "a" * 63, "A" * 64, "g" * 64])
def test_invalid_call_hash_is_refused_by_both_sides(digest: str) -> None:
    receipt = _receipt()
    with pytest.raises(ProtocolError):
        NativeCallTerminalV1(digest, receipt).completion_document()
    with pytest.raises(ValidationError):
        NativeCallCompletionV1.model_validate(
            {"call_payload_sha256": digest, **asdict(receipt)}, strict=True
        )


def test_output_ascii_and_size_bounds_match_the_core_mirror() -> None:
    assert MAX_OUTPUT_DOCUMENT_BYTES == MAX_FRAME_BYTES
    value = NativeCallTerminalV1(_PAYLOAD, _receipt(), b"x" * MAX_OUTPUT_DOCUMENT_BYTES)
    assert value.document() == _mirror(value, None, None)
    for document in (b"\xff", b"x" * (MAX_OUTPUT_DOCUMENT_BYTES + 1)):
        with pytest.raises(ProtocolError):
            replace(value, call_output_document=document).document()


def test_missing_or_foreign_refusal_and_positive_refusal_mix_are_rejected() -> None:
    value = NativeCallTerminalV1(_PAYLOAD, _receipt())
    with pytest.raises(ProtocolError):
        value.document()
    with pytest.raises(ProtocolError):
        value.document(
            unavailable_reason=cast("CompletionUnavailableReason", "PROV.FOREIGN"),
            unavailable_code="native_output_unavailable",
        )
    with pytest.raises(ProtocolError):
        value.document(
            unavailable_reason="PROV.CANCELLED",
            unavailable_code=cast("CompletionUnavailableCode", "FOREIGN"),
        )
    with pytest.raises(ProtocolError):
        replace(value, call_output_document=b"{}").document(
            unavailable_reason="PROV.CANCELLED", unavailable_code="native_output_unavailable"
        )
