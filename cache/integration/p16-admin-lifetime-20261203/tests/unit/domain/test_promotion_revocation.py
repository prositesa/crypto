"""Closed reducing frames; these values authenticate no device or HUMAN actor."""

import pytest

from trader_domain import promotion_revocation as wire
from trader_domain.promotion_approval import ApprovalWireError


def test_closed_request_round_trip_retains_original_cut_and_device() -> None:
    request = wire.RevocationRequest(
        action="promo.revoke.fence",
        request_id="1" * 32,
        device_digest="2" * 64,
        custody_revision=7,
        deadline_ns=123,
    )
    decoded = wire.request_frame(wire.frame(request))
    assert decoded.request_id == "1" * 32
    assert decoded.device_digest == "2" * 64
    assert decoded.custody_revision == 7
    assert decoded.deadline_ns == 123
    assert set(type(decoded).model_fields) == {
        "action",
        "request_id",
        "device_digest",
        "custody_revision",
        "deadline_ns",
    }


def test_approval_and_extra_browser_authority_fields_are_not_fence_requests() -> None:
    raw = (
        b'{"action":"promo.revoke.fence","custody_revision":7,"deadline_ns":123,'
        b'"device_digest":"' + b"2" * 64 + b'","human":true,"request_id":"' + b"1" * 32 + b'"}'
    )
    with pytest.raises(ApprovalWireError):
        wire.request_frame(len(raw).to_bytes(4, "big") + raw)
    with pytest.raises(ApprovalWireError):
        wire.reply_frame(
            wire.frame(
                wire.RevocationRequest(
                    action="promo.revoke.fence",
                    request_id="1" * 32,
                    device_digest="2" * 64,
                    custody_revision=7,
                    deadline_ns=123,
                )
            )
        )
