"""Kraken sealed intake over original crypto/native holders; synthetic DATA only.

The SDK sealer already has the original independent WebCrypto known-answer
controls. This adds Kraken decoding/custody controls, not HUMAN/device authority
or MV22 acceptance. All FileVault records belong to the native temporary fixture.
"""

import base64
import hashlib
import hmac
import json

import pytest

from tests.safebox.vault.test_intake import DEVICE, MESSAGE, ManualClock, canonical, reference_seal
from tests.safebox.vault.test_writer_runtime import World, world
from trader_safebox.sign import kraken
from trader_safebox.vault.errors import KeyMismatchError
from trader_safebox.vault.intake import IntakeRefusedError, SealedIntake
from trader_safebox.vault.keys import HmacSigningKey, KeyManager
from trader_safebox.vault.prepared import PreparedKeySource
from trader_safebox.vault.scrub import Masker
from trader_safebox.vault.secret import Secret
from trader_safebox.venues import CanonicalRequest, Kind
from trader_safebox.wire import Venue

__all__ = ("world",)
_API = "SYNTHETIC_KRAKEN_ID_PUBLIC"
_RAW = bytes(range(64))
_ENCODED = base64.b64encode(_RAW).decode("ascii")


def _slot(
    *, purpose: str = "CONNECT", clock: ManualClock | None = None, masker: Masker | None = None
) -> SealedIntake:
    return SealedIntake(
        "kraken",
        purpose,
        device_binding=DEVICE,
        ttl_s=600,  # Original explicit test DATA; no production default or authority.
        clock=clock if clock is not None else ManualClock(),
        masker=masker if masker is not None else Masker(),
    )


def _packet(slot: SealedIntake, *, secret: object = _ENCODED, api_key: str = _API) -> bytes:
    return reference_seal(slot.offer, canonical({"api_key_id": api_key, "secret": secret}))


@pytest.mark.parametrize("purpose", ["CONNECT", "RENEW"])
def test_original_encrypted_kraken_intake_decodes_once_and_keeps_owned_holder(
    world: World, purpose: str
) -> None:
    masker = Masker()
    slot = _slot(purpose=purpose, masker=masker)
    generation, names = world.vault.generation(), world.vault.names()
    source = PreparedKeySource.from_intake(slot, _packet(slot), device_binding=DEVICE)
    holder = source.key(Venue.KRAKEN)
    assert isinstance(holder, HmacSigningKey)
    try:
        assert holder.sign(MESSAGE, sha512=True) == hmac.digest(_RAW, MESSAGE, "sha512")
        assert holder.load_generation is None
        assert holder.api_key_id == _API
        assert slot.offer.venue == "kraken"
        assert slot.offer.purpose == purpose
        assert slot.consumed
        for value in (_API, _ENCODED, _RAW.hex(), _RAW.hex().upper()):
            assert value not in masker.mask(value)
            assert value not in slot.offer.encode().decode("ascii")
        assert repr(holder) == str(source) == format(slot) == "***"
        for venue in (Venue.BINANCE, Venue.BYBIT, Venue.OKX):
            assert source.key(venue) is None
        assert world.vault.generation() == generation
        assert world.vault.names() == names
        source.close()
        source.close()
        assert holder._secret.is_wiped
        assert source.key(Venue.KRAKEN) is None
        with pytest.raises(KeyMismatchError):
            holder.sign(MESSAGE, sha512=True)
    finally:
        source.close()
        slot.close()


def test_prepared_decoded_holder_matches_original_base64_native_reload(world: World) -> None:
    slot = _slot()
    source = PreparedKeySource.from_intake(slot, _packet(slot), device_binding=DEVICE)
    holder = source.key(Venue.KRAKEN)
    assert isinstance(holder, HmacSigningKey)
    # Explicit synthetic persisted records model the original native loader only;
    # this fixture does not manufacture an activation/Consent receipt.
    world.store("key_kraken_keyid", _API.encode("ascii"))
    world.store("key_kraken_secret", _ENCODED.encode("ascii"))
    manager = KeyManager(world.vault, world.clock)
    reloaded = manager.hmac_signer("kraken", base64_secret=True)
    request = CanonicalRequest(
        "GET",
        "futures.kraken.com",
        "/derivatives/api/v3/accounts",
        "",
        b"",
        (),
        None,
        "KRAKEN_PF",
        Kind.READ,
        "SYNTHETIC_READ",
        1,
    )
    try:
        checked = kraken.sign(request, holder, nonce=123)
        loaded = kraken.sign(request, reloaded, nonce=123)
        assert checked == loaded
        digest = hashlib.sha256(b"123/api/v3/accounts").digest()
        expected = base64.b64encode(hmac.digest(_RAW, digest, "sha512")).decode("ascii")
        assert dict(checked.headers)["Authent"] == expected
        assert reloaded.load_generation == world.vault.generation()
        assert holder.load_generation is None
    finally:
        reloaded.close()
        source.close()
        slot.close()


@pytest.mark.parametrize(
    "secret", ["", "not standard base64!", "YQ", "__8=", "AA==\n", "ط¢", True, 12]
)
def test_invalid_kraken_base64_or_secret_schema_is_one_fixed_consuming_refusal(
    secret: object,
) -> None:
    slot = _slot()
    try:
        with pytest.raises(IntakeRefusedError, match=r"^sealed intake refused$"):
            slot.consume(_packet(slot, secret=secret), device_binding=DEVICE)
        assert slot.consumed
    finally:
        slot.close()


def test_kraken_payload_has_no_passphrase_or_extra_fields() -> None:
    slot = _slot()
    packet = reference_seal(
        slot.offer,
        canonical({"api_key_id": _API, "secret": _ENCODED, "passphrase": "SYNTHETIC_EXTRA"}),
    )
    try:
        with pytest.raises(IntakeRefusedError, match=r"^sealed intake refused$"):
            slot.consume(packet, device_binding=DEVICE)
        assert slot.consumed
    finally:
        slot.close()


def test_wrong_device_cannot_consume_kraken_then_actual_bound_submit_is_one_use() -> None:
    slot = _slot()
    packet = _packet(slot)
    try:
        with pytest.raises(IntakeRefusedError, match=r"^sealed intake refused$"):
            slot.consume(packet, device_binding=b"X" * 32)
        assert not slot.consumed
        source = PreparedKeySource.from_intake(slot, packet, device_binding=DEVICE)
        try:
            holder = source.key(Venue.KRAKEN)
            assert isinstance(holder, HmacSigningKey)
            assert holder.sign(MESSAGE, sha512=True) == hmac.digest(_RAW, MESSAGE, "sha512")
            with pytest.raises(IntakeRefusedError, match=r"^sealed intake refused$"):
                slot.consume(packet, device_binding=DEVICE)
        finally:
            source.close()
    finally:
        slot.close()


@pytest.mark.parametrize("fault", ["ttl", "tag", "cap", "venue"])
def test_kraken_preserves_original_ttl_aad_envelope_and_cap(fault: str) -> None:
    clock = ManualClock()
    slot = _slot(clock=clock)
    packet = _packet(slot)
    if fault == "ttl":
        clock.value = 600_000_000_000
    elif fault == "cap":
        packet = b"x" * 8193
    else:
        value = json.loads(packet)
        if fault == "venue":
            value["venue"] = "bybit"
        else:
            text = value["ciphertext"]
            value["ciphertext"] = ("A" if text[0] != "A" else "B") + text[1:]
        packet = canonical(value)
    try:
        with pytest.raises(IntakeRefusedError, match=r"^sealed intake refused$"):
            slot.consume(packet, device_binding=DEVICE)
        assert slot.consumed
    finally:
        slot.close()


def test_decoded_and_encoded_owned_buffers_are_wiped_on_late_refusal(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    created: list[Secret] = []
    original = Secret.__init__

    def observe(self: Secret, value: bytes | bytearray | memoryview) -> None:
        original(self, value)
        created.append(self)

    slot = _slot()
    monkeypatch.setattr(Secret, "__init__", observe)
    try:
        with pytest.raises(IntakeRefusedError, match=r"^sealed intake refused$"):
            slot.consume(_packet(slot, api_key="SYNTHETIC_BAD\nAPI_ID"), device_binding=DEVICE)
        assert len(created) == 2
        assert all(secret.is_wiped for secret in created)
        assert slot.consumed
    finally:
        slot.close()
