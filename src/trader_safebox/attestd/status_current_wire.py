"""Closed private STATUS wire DATA only; no IO, approval or current authority."""

from __future__ import annotations

import re
from dataclasses import asdict
from typing import cast

from trader_safebox.attestd.helper_client import HelperHeldError
from trader_safebox.attestd.status_protocol import (
    AccountStatusRequestV1,
    AccountStatusRequestV2,
    _object,
)
from trader_safebox.gate.attest import canonical

CAP = 4096
HEADER_BYTES = 4


def require(*, condition: bool) -> None:
    if not condition:
        raise HelperHeldError("Core STATUS observation unavailable")


def encode_request(
    provider: str, start_nonce: str, nonce: str, check: AccountStatusRequestV1
) -> bytes:
    require(condition=type(check) is AccountStatusRequestV1)
    check.__post_init__()
    result = canonical(
        {
            "format": "brain.status-current.request.v1",
            "provider_id": provider,
            "start_nonce": start_nonce,
            "nonce": nonce,
            "check": {"operation_version": 1, **asdict(check)},
        }
    )
    require(condition=0 < len(result) <= CAP)
    return result


def reply_length(header: bytes) -> int:
    require(condition=type(header) is bytes and len(header) == HEADER_BYTES)
    size = int.from_bytes(header, "big")
    require(condition=0 < size <= CAP)
    return size


def decode_reply(payload: bytes, nonce: str) -> dict[str, object]:
    require(condition=type(payload) is bytes and 0 < len(payload) <= CAP)
    value = _object(payload)
    require(
        condition=set(value) == {"format", "nonce", "identity"}
        and value["format"] == "brain.status-current.reply.v1"
        and value["nonce"] == nonce
        and type(value["identity"]) is dict
    )
    return cast("dict[str, object]", value["identity"])


def encode_request_v2(
    provider: str, start_nonce: str, nonce: str, check: AccountStatusRequestV2
) -> bytes:
    require(condition=type(check) is AccountStatusRequestV2)
    check.__post_init__()
    require(condition=all(type(value) is str for value in (provider, start_nonce, nonce)))
    require(
        condition=re.fullmatch(r"[a-z][a-z0-9_]{0,31}", provider) is not None
        and re.fullmatch(r"[0-9a-f]{32}", start_nonce) is not None
        and re.fullmatch(r"[0-9a-f]{32}", nonce) is not None
    )
    result = canonical(
        {
            "format": "brain.status-current.request.v2",
            "provider_id": provider,
            "start_nonce": start_nonce,
            "nonce": nonce,
            "check": {"operation_version": 2, **asdict(check)},
        }
    )
    require(condition=0 < len(result) <= CAP)
    return result


def decode_reply_v2(payload: bytes, nonce: str) -> dict[str, object]:
    require(condition=type(payload) is bytes and 0 < len(payload) <= CAP)
    value = _object(payload)
    require(
        condition=set(value) == {"format", "nonce", "identity"}
        and value["format"] == "brain.status-current.reply.v2"
        and type(value["nonce"]) is str
        and value["nonce"] == nonce
        and type(value["identity"]) is dict
        and canonical(value) == payload
    )
    return cast("dict[str, object]", value["identity"])


class CurrentStatusDeniedError(HelperHeldError):
    """Exact native RPC denial; never permission or a cleanup acknowledgement.

    Only the authenticated transport may raise this after all original fences.
    Constructing an exception or decoding DATA alone proves no native fact.
    """


def denied_reply_v2(
    payload: bytes, provider: str, start_nonce: str, nonce: str, check: AccountStatusRequestV2
) -> bool:
    """Closed denial DATA only; its caller still owns peer/Clock/EOF custody."""
    encode_request_v2(provider, start_nonce, nonce, check)
    require(condition=type(payload) is bytes and 0 < len(payload) <= CAP)
    value = _object(payload)
    if value.get("format") != "brain.status-current.denied.v2":
        return False
    expected = {
        "format": "brain.status-current.denied.v2",
        "nonce": nonce,
        "provider_id": provider,
        "start_nonce": start_nonce,
        "check": {"operation_version": 2, **asdict(check)},
    }
    require(condition=canonical(value) == canonical(expected))
    return True
