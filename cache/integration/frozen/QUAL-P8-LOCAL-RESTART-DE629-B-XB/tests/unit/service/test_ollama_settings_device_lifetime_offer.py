"""UNRUN lifetime DATA controls; no session, peer, issuer, source or H acceptance."""

import pytest

from trader.sys.service.ollama_settings_session import (
    SettingsSessionRefusedError,
    _require_settings_device_lifetime,
)
from trader_domain.clock import NS_PER_MS, ManualClock
from trader_domain.ollama_settings_session import SettingsConfirmation, SettingsPairingEnvelope
from trader_domain.portal_devices import DevicePolicy, DeviceRecord, DeviceStatus, device_status

_DEADLINE = 1_000_000


def _confirmation(*, revoked: bool = False) -> SettingsConfirmation:
    """Explicit domain DATA with an originally ACTIVE device; no transport is constructed."""
    record = DeviceRecord("d" * 64, paired_ms=100, last_seen_ms=100, revoked=revoked)
    policy = DevicePolicy(
        pair_code_ttl_ms=1000,
        pair_max_failures=5,
        pair_lockout_ms=1000,
        device_idle_ms=2000,
        device_max_ms=3000,
        max_devices=4,
    )
    pairing = SettingsPairingEnvelope(
        purpose="SETTINGS",
        method="POST",
        record=record,
        policy=policy,
        custody_revision=1,
        observed_ms=1000,
    )
    return SettingsConfirmation(
        action="settings.ollama.confirm.v1",
        session_id="a" * 32,
        nonce="b" * 64,
        intent_sha256="c" * 64,
        device_digest=record.token_digest,
        pairing=pairing,
    )


def test_active_device_data_survives_utc_backstep_with_immutable_mono_deadline() -> None:
    confirmation = _confirmation()
    clock = ManualClock(1000 * NS_PER_MS, 100_000)
    before_mono = clock.monotonic_ns()
    clock.step_utc_ns(-NS_PER_MS)
    original = confirmation.pairing
    assert clock.now_utc_ns() // NS_PER_MS == 999 < original.observed_ms
    assert device_status(original.record, 999, original.policy) is DeviceStatus.ACTIVE
    assert clock.monotonic_ns() == before_mono < _DEADLINE
    assert (
        _require_settings_device_lifetime(
            confirmation, clock, deadline_ns=_DEADLINE, exchange_deadline_ns=_DEADLINE
        )
        is None
    )
    assert clock.monotonic_ns() == before_mono


@pytest.mark.parametrize("state", ["idle", "maximum", "deadline", "mismatch"])
def test_actual_device_expiry_or_immutable_deadline_still_refuses_data(state: str) -> None:
    confirmation = _confirmation()
    clock = ManualClock(1000 * NS_PER_MS, 100_000)
    deadline = _DEADLINE
    if state in {"idle", "maximum"}:
        now_ms = 2100 if state == "idle" else 3100
        clock.step_utc_ns((now_ms - 1000) * NS_PER_MS)
        expected = DeviceStatus.IDLE_EXPIRED if state == "idle" else DeviceStatus.MAX_EXPIRED
        assert (
            device_status(confirmation.pairing.record, now_ms, confirmation.pairing.policy)
            is expected
        )
        assert clock.monotonic_ns() < deadline
    elif state == "deadline":
        clock.advance_ns(_DEADLINE - clock.monotonic_ns())
        assert clock.monotonic_ns() == deadline
    else:
        deadline -= 1
    with pytest.raises(SettingsSessionRefusedError):
        _require_settings_device_lifetime(
            confirmation, clock, deadline_ns=deadline, exchange_deadline_ns=_DEADLINE
        )


def test_actual_pairing_model_refuses_revoked_device_data_before_any_session() -> None:
    with pytest.raises(ValueError, match="original device lifetime unavailable"):
        _confirmation(revoked=True)
