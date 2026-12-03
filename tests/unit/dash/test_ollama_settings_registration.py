"""Original paired POST mechanics DATA; native Core/HUMAN acceptance remains separate."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from tests.unit.dash.test_security import owners, paired
from tests.unit.domain.test_portal_http_prelude import facts
from trader_dash.core import PortalCoreClient, PortalCoreRefusedError
from trader_dash.devices import CustodyHeldError
from trader_dash.ollama_settings import OriginalSettingsPairingIssuer
from trader_dash.promotion_revocation import PromotionDeviceRevoker
from trader_dash.security import AdmissionRefusedError
from trader_domain.ollama_settings_session import (
    SettingsChallenge,
    SettingsConfirmation,
    decode_packet,
)
from trader_domain.ollama_settings_write import OllamaSettingsIntent
from trader_domain.portal_devices import token_digest

if TYPE_CHECKING:
    from pathlib import Path


def _intent() -> OllamaSettingsIntent:
    return OllamaSettingsIntent.model_validate(
        {
            "values": {
                "num_thread": 4,
                "num_ctx": 8192,
                "num_predict": 1024,
                "timeout_s": 120,
                "max_response_bytes": 65536,
            },
            "expected_versions": {
                "num_thread": 0,
                "num_ctx": 0,
                "num_predict": 0,
                "timeout_s": 0,
                "max_response_bytes": 0,
            },
        },
        strict=True,
    )


def _challenge(intent: OllamaSettingsIntent, expires_ns: int) -> SettingsChallenge:
    # Codec DATA only. These unit tests never create a native Core exchange/grant.
    return SettingsChallenge(
        action="settings.ollama.challenge",
        session_id="a" * 32,
        nonce="b" * 64,
        intent_sha256=intent.body_sha256,
        expires_mono_ns=expires_ns,
    )


def test_same_original_owners_project_settings_purpose_and_exact_body(tmp_path: Path) -> None:
    with owners(tmp_path) as (custody, security, clock, _entropy):
        cookie, csrf, token = paired(custody, security)
        client = PortalCoreClient(tmp_path / "core.sock")
        revoker = PromotionDeviceRevoker(custody, client)
        issuer = OriginalSettingsPairingIssuer(custody, client, revoker)
        intent = _intent()
        confirmation = decode_packet(
            issuer.confirmation(
                security,
                facts(csrf=csrf),
                cookie,
                _challenge(intent, clock.monotonic_ns() + 1_000_000_000),
                intent,
            )
        )
        assert isinstance(confirmation, SettingsConfirmation)
        assert confirmation.action == "settings.ollama.confirm.v1"
        assert confirmation.pairing.purpose == "SETTINGS"
        assert confirmation.pairing.method == "POST"
        assert confirmation.pairing.custody_revision == custody.revision()
        assert confirmation.device_digest == token_digest(token)
        assert confirmation.intent_sha256 == intent.body_sha256


def test_wrong_csrf_never_mints_settings_confirmation(tmp_path: Path) -> None:
    with owners(tmp_path) as (custody, security, clock, _entropy):
        cookie, _csrf, _token = paired(custody, security)
        client = PortalCoreClient(tmp_path / "core.sock")
        issuer = OriginalSettingsPairingIssuer(
            custody, client, PromotionDeviceRevoker(custody, client)
        )
        intent = _intent()
        with pytest.raises(AdmissionRefusedError):
            issuer.confirmation(
                security,
                facts(csrf="incorrect-unit-data"),
                cookie,
                _challenge(intent, clock.monotonic_ns() + 1_000_000_000),
                intent,
            )


def test_pending_original_rotation_prevents_new_settings_confirmation(tmp_path: Path) -> None:
    with owners(tmp_path) as (custody, security, clock, _entropy):
        cookie, csrf, token = paired(custody, security)
        client = PortalCoreClient(tmp_path / "core.sock")
        issuer = OriginalSettingsPairingIssuer(
            custody, client, PromotionDeviceRevoker(custody, client)
        )
        ticket = custody.begin_promotion_rotation(token)
        assert ticket is not None
        intent = _intent()
        with pytest.raises(PortalCoreRefusedError):
            issuer.confirmation(
                security,
                facts(csrf=csrf),
                cookie,
                _challenge(intent, clock.monotonic_ns() + 1_000_000_000),
                intent,
            )
        assert custody.pending_promotion_rotations() == (ticket,)


def test_original_revocation_block_is_not_bypassed_by_settings(tmp_path: Path) -> None:
    with owners(tmp_path) as (custody, security, clock, _entropy):
        cookie, csrf, token = paired(custody, security)
        client = PortalCoreClient(tmp_path / "core.sock")
        issuer = OriginalSettingsPairingIssuer(
            custody, client, PromotionDeviceRevoker(custody, client)
        )
        with pytest.raises(CustodyHeldError):
            custody.revoke(token_digest(token))
        intent = _intent()
        with pytest.raises(AdmissionRefusedError):
            issuer.confirmation(
                security,
                facts(csrf=csrf),
                cookie,
                _challenge(intent, clock.monotonic_ns() + 1_000_000_000),
                intent,
            )
        assert len(custody.pending_promotion_revocations()) == 1


def test_unregistered_reducing_adapter_cannot_register_settings(tmp_path: Path) -> None:
    with owners(tmp_path) as (custody, _security, _clock, _entropy):
        original_client = PortalCoreClient(tmp_path / "core.sock")
        revoker = PromotionDeviceRevoker(custody, original_client)
        other_client = PortalCoreClient(tmp_path / "core.sock")
        with pytest.raises(PortalCoreRefusedError):
            OriginalSettingsPairingIssuer(custody, other_client, revoker)
