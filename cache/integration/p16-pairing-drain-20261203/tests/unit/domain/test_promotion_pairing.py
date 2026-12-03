"""Native lifetime DATA codec; no constructor or frame grants HUMAN authority."""

import pytest

from trader_domain.canonical_json import canonical_bytes
from trader_domain.portal_devices import DevicePolicy, DeviceRecord
from trader_domain.promotion_approval import ApprovalWireError, decode_packet
from trader_domain.promotion_pairing import (
    NativeApprovalConfirmationV2,
    NativePairingSnapshot,
    confirmation_frame,
    decode_confirmation,
)


def confirmation() -> NativeApprovalConfirmationV2:
    return NativeApprovalConfirmationV2(
        action="promo.approve.confirm.v2",
        session_id="1" * 32,
        nonce="2" * 64,
        intent_sha256="3" * 64,
        device_digest="4" * 64,
        method="POST",
        pairing=NativePairingSnapshot(
            record=DeviceRecord("4" * 64, 10, 20),
            policy=DevicePolicy(device_idle_ms=100, device_max_ms=200),
            custody_revision=7,
            observed_ms=20,
        ),
    )


def test_native_v2_roundtrip_keeps_original_lifetime_and_is_not_legacy_confirmation() -> None:
    raw = confirmation_frame(confirmation())
    original = decode_confirmation(raw)
    assert original.action == "promo.approve.confirm.v2"
    assert original.pairing.record.paired_ms == 10
    assert original.pairing.record.last_seen_ms == 20
    assert original.pairing.policy.device_idle_ms == 100
    assert original.pairing.policy.device_max_ms == 200
    assert original.pairing.custody_revision == 7
    with pytest.raises(ApprovalWireError):
        decode_packet(raw)


@pytest.mark.parametrize("field", ["record", "policy"])
def test_wire_cannot_fill_native_dataclass_defaults(field: str) -> None:
    data = confirmation().model_dump(mode="json")
    data["pairing"][field].pop("revoked" if field == "record" else "max_devices")
    raw = canonical_bytes(data)
    with pytest.raises(ApprovalWireError):
        decode_confirmation(len(raw).to_bytes(4, "big") + raw)
