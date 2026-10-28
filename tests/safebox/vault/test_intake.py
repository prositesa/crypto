"""Public WebCrypto interoperability and one-use vault custody; no real credentials.

Fixed expectations came from one independent native Node WebCrypto run v26.5.1,
not this implementation: reference vector SHA627969a6/provenance3fbe5ec3 in
p6-si4-sealed-intake-v1/public-webcrypto-reference-v1. Private scalars1/2 and
all credential strings are public synthetic test fixtures only.
"""

import base64
import copy
import json
import logging
import pickle
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from typing import TYPE_CHECKING, NotRequired, TypedDict, cast

import pytest
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from trader_safebox.vault import intake
from trader_safebox.vault.errors import KeyMismatchError
from trader_safebox.vault.intake import IntakeOffer, IntakeRefusedError, SealedIntake
from trader_safebox.vault.keys import HmacSigningKey
from trader_safebox.vault.scrub import Masker

if TYPE_CHECKING:
    from collections.abc import Callable

DEVICE = b"S" * 32
MESSAGE = b"SYNTHETIC_READ_CHECK"


class Credentials(TypedDict):
    api_key_id: str
    secret: str
    passphrase: NotRequired[str]


class Vector(TypedDict):
    venue: str
    purpose: str
    intake_id: str
    server_public_key_b64url: str
    envelope_utf8: str
    expected_check_hmac_hex: str
    credentials: Credentials
    envelope_peer: str


VECTORS: tuple[Vector, ...] = (
    {
        "venue": "okx",
        "purpose": "CONNECT",
        "intake_id": "00112233445566778899aabbccddeeff",
        "server_public_key_b64url": (
            "BGsX0fLhLEJH-Lzm5WOkQPJ3A32BLeszoPShOUXYmMKWT-NC4v4af5uO5-tK"
            "fA-eFivOM1drMV7Oy7ZAaDe_UfU"
        ),
        "envelope_utf8": (
            '{"ciphertext":"cS3vEfT7rdO-Z6ecjh-ilMXCWalbeyPoVw7PUCuCeMYx_'
            "iGMcFgDDd27bG8-bC3JG2qjKwJ2STIc_Sk7bDXlDEfivQjiA2PHMyMHABQNU"
            "erlnUl6znkLr9N16Qa-qAmTmWt2aGBltxu-m9xSZTebeD85PoxX6l2PtVjye"
            'agRipNWYDdjjec","ephemeral_public_key":"BHzyexiNA09-ilI4AwS1'
            "GsPAiWnid_IbNaYLSPxHZpl4B3dVENuO0EApPZrGn3Qw27p9reY86YIpngS3"
            'nSJ4c9E","intake_id":"00112233445566778899aabbccddeeff","iv"'
            ':"AAECAwQFBgcICQoL","purpose":"CONNECT","v":1,"venue":"okx"}'
        ),
        "expected_check_hmac_hex": (
            "644eef7124d11052cb9cd92ce8dccac4ab0777bddefaa4e426c41a70189718a5"
        ),
        "credentials": {
            "api_key_id": "SYNTHETIC_OKX_ID",
            "secret": "SYNTHETIC_INTAKE_SECRET_PUBLIC",
            "passphrase": "SYNTHETIC_PASSPHRASE_PUBLIC",
        },
        "envelope_peer": (
            "BHzyexiNA09-ilI4AwS1GsPAiWnid_IbNaYLSPxHZpl4B3dVENuO0EApPZrG"
            "n3Qw27p9reY86YIpngS3nSJ4c9E"
        ),
    },
    {
        "venue": "bybit",
        "purpose": "RENEW",
        "intake_id": "ffeeddccbbaa99887766554433221100",
        "server_public_key_b64url": (
            "BGsX0fLhLEJH-Lzm5WOkQPJ3A32BLeszoPShOUXYmMKWT-NC4v4af5uO5-tK"
            "fA-eFivOM1drMV7Oy7ZAaDe_UfU"
        ),
        "envelope_utf8": (
            '{"ciphertext":"kDpeufObdwJ_Pl6P3s-74lnZNH9N7JkPde6P-EuJ6ub0P'
            "mta4wVKInXrPkja5ZHD7Airv0yw-2wBoWRbN5ayppWJPkVnBAhhfaqHnYn5Q"
            'AeXt-hcNJeIZcpzzNU","ephemeral_public_key":"BHzyexiNA09-ilI4'
            "AwS1GsPAiWnid_IbNaYLSPxHZpl4B3dVENuO0EApPZrGn3Qw27p9reY86YIp"
            'ngS3nSJ4c9E","intake_id":"ffeeddccbbaa99887766554433221100",'
            '"iv":"AAECAwQFBgcICQoL","purpose":"RENEW","v":1,"venue":"byb'
            'it"}'
        ),
        "expected_check_hmac_hex": (
            "61e94e53a7b238134191668489d79776968d261aaa93899c0d060477230644e1"
        ),
        "credentials": {
            "api_key_id": "SYNTHETIC_BYBIT_ID",
            "secret": "SYNTHETIC_BYBIT_SECRET_PUBLIC",
        },
        "envelope_peer": (
            "BHzyexiNA09-ilI4AwS1GsPAiWnid_IbNaYLSPxHZpl4B3dVENuO0EApPZrG"
            "n3Qw27p9reY86YIpngS3nSJ4c9E"
        ),
    },
)


class ManualClock:
    def __init__(self) -> None:
        self.value: object = 0

    def now_utc_ns(self) -> int:
        return 0

    def monotonic_ns(self) -> int:
        return cast("int", self.value)


def canonical(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode("ascii")


def binary(data: bytes | bytearray) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def public_private() -> ec.EllipticCurvePrivateKey:
    return ec.derive_private_key(1, ec.SECP256R1())


def session(
    monkeypatch: pytest.MonkeyPatch,
    index: int = 0,
    *,
    clock: ManualClock | None = None,
    masker: Masker | None = None,
) -> SealedIntake:
    vector = VECTORS[index]
    monkeypatch.setattr(intake, "_new_private", public_private)
    monkeypatch.setattr(intake, "_new_id", lambda: vector["intake_id"])
    return SealedIntake(
        vector["venue"],
        vector["purpose"],
        device_binding=DEVICE,
        ttl_s=600,
        clock=clock if clock is not None else ManualClock(),
        masker=masker if masker is not None else Masker(),
    )


def reference_seal(
    offer: IntakeOffer,
    payload: bytes,
    *,
    aad: bytes | None = None,
    salt: bytes | None = None,
    info: bytes | None = None,
) -> bytes:
    """Independent SDK sealer for adversarial plaintext; known answers are WebCrypto literals."""
    raw = base64.urlsafe_b64decode(offer.public_key + "=" * (-len(offer.public_key) % 4))
    public = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), raw)
    client = ec.derive_private_key(2, ec.SECP256R1())
    shared = client.exchange(ec.ECDH(), public)
    derived = HKDF(
        algorithm=hashes.SHA256(),
        length=32,
        salt=salt if salt is not None else offer.intake_id.encode("ascii"),
        info=info
        if info is not None
        else f"trader-venue-key-v1|{offer.venue}|{offer.purpose}".encode(),
    ).derive(shared)
    iv = bytes(range(12))
    fixed_aad = canonical(
        {"v": 1, "intake_id": offer.intake_id, "venue": offer.venue, "purpose": offer.purpose}
    )
    ciphertext = AESGCM(derived).encrypt(iv, payload, fixed_aad if aad is None else aad)
    return canonical(
        {
            "v": 1,
            "intake_id": offer.intake_id,
            "venue": offer.venue,
            "purpose": offer.purpose,
            "ephemeral_public_key": VECTORS[0]["envelope_peer"],
            "iv": binary(iv),
            "ciphertext": binary(ciphertext),
        }
    )


@pytest.mark.parametrize("index", [0, 1], ids=["okx-connect", "bybit-renew"])
def test_native_webcrypto_known_answers_produce_only_existing_opaque_signer(
    monkeypatch: pytest.MonkeyPatch, index: int
) -> None:
    slot = session(monkeypatch, index)
    vector = VECTORS[index]
    assert slot.offer.public_key == vector["server_public_key_b64url"]
    assert slot.offer.aad() == canonical(
        {
            "v": 1,
            "intake_id": vector["intake_id"],
            "venue": vector["venue"],
            "purpose": vector["purpose"],
        }
    )
    assert json.loads(slot.offer.encode())["ttl_s"] == 600
    signer = slot.consume(vector["envelope_utf8"].encode("ascii"), device_binding=DEVICE)
    try:
        assert type(signer) is HmacSigningKey
        assert signer.api_key_id == vector["credentials"]["api_key_id"]
        assert signer.sign(MESSAGE).hex() == vector["expected_check_hmac_hex"]
        if index == 0:
            assert signer.passphrase() == vector["credentials"]["passphrase"]
        assert slot.consumed
    finally:
        signer.close()
        slot.close()


def test_reference_adversarial_sealer_matches_independent_webcrypto_literal(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    slot = session(monkeypatch)
    assert reference_seal(slot.offer, canonical(VECTORS[0]["credentials"])) == VECTORS[0][
        "envelope_utf8"
    ].encode("ascii")
    slot.close()


@pytest.mark.parametrize("change", ["aad", "salt", "info"])
def test_actual_authenticated_binding_refuses_other_kdf_or_aad(
    monkeypatch: pytest.MonkeyPatch, change: str
) -> None:
    slot = session(monkeypatch)
    kwargs = {change: b"SYNTHETIC_WRONG_CONTEXT"}
    packet = reference_seal(slot.offer, canonical(VECTORS[0]["credentials"]), **kwargs)
    with pytest.raises(IntakeRefusedError, match=r"^sealed intake refused$"):
        slot.consume(packet, device_binding=DEVICE)
    assert slot.consumed
    with pytest.raises(IntakeRefusedError):
        slot.consume(VECTORS[0]["envelope_utf8"].encode(), device_binding=DEVICE)


def test_session_is_consumed_before_crypto_and_cannot_be_replayed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    slot = session(monkeypatch)
    original = intake._open
    consumed: list[bool] = []

    def observed(
        private: ec.EllipticCurvePrivateKey,
        envelope: intake._Envelope,
        offer: IntakeOffer,
        masker: Masker,
    ) -> HmacSigningKey | None:
        consumed.append(slot.consumed)
        return original(private, envelope, offer, masker)

    monkeypatch.setattr(intake, "_open", observed)
    packet = VECTORS[0]["envelope_utf8"].encode()
    signer = slot.consume(packet, device_binding=DEVICE)
    signer.close()
    with pytest.raises(IntakeRefusedError):
        slot.consume(packet, device_binding=DEVICE)
    assert consumed == [True]


def test_wrong_device_data_is_not_an_authority_bypass_or_a_decrypt_attempt(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    slot = session(monkeypatch)
    original = intake._open
    calls: list[int] = []

    def observed(
        private: ec.EllipticCurvePrivateKey,
        envelope: intake._Envelope,
        offer: IntakeOffer,
        masker: Masker,
    ) -> HmacSigningKey | None:
        calls.append(1)
        return original(private, envelope, offer, masker)

    monkeypatch.setattr(intake, "_open", observed)
    with pytest.raises(IntakeRefusedError):
        slot.consume(VECTORS[0]["envelope_utf8"].encode(), device_binding=b"X" * 32)
    assert calls == []
    assert not slot.consumed
    signer = slot.consume(VECTORS[0]["envelope_utf8"].encode(), device_binding=DEVICE)
    signer.close()
    assert calls == [1]


@pytest.mark.parametrize("value", [600_000_000_000, 600_000_000_001, -1, True, None])
def test_ttl_boundary_and_invalid_monotonic_clock_refuse_before_crypto(
    monkeypatch: pytest.MonkeyPatch, value: object
) -> None:
    clock = ManualClock()
    slot = session(monkeypatch, clock=clock)
    clock.value = value
    calls: list[int] = []
    monkeypatch.setattr(intake, "_open", lambda *_args: calls.append(1))
    with pytest.raises(IntakeRefusedError):
        slot.consume(VECTORS[0]["envelope_utf8"].encode(), device_binding=DEVICE)
    assert calls == []
    assert slot.consumed


def test_two_concurrent_submits_have_exactly_one_native_decryption_winner(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    slot = session(monkeypatch)
    barrier = Barrier(2)
    packet = VECTORS[0]["envelope_utf8"].encode()

    def submit() -> HmacSigningKey | None:
        barrier.wait(timeout=5)
        try:
            return slot.consume(packet, device_binding=DEVICE)
        except IntakeRefusedError:
            return None

    with ThreadPoolExecutor(max_workers=2) as workers:
        results = list(workers.map(lambda _index: submit(), range(2)))
    winners = [key for key in results if key is not None]
    assert len(winners) == 1
    assert winners[0].sign(MESSAGE).hex() == VECTORS[0]["expected_check_hmac_hex"]
    winners[0].close()


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("v", True),
        ("v", 2),
        ("venue", "bybit"),
        ("purpose", "RENEW"),
        ("intake_id", "f" * 32),
        ("iv", "AA"),
        ("ephemeral_public_key", "AA"),
        ("ciphertext", "AA"),
        ("device", "SYNTHETIC"),
        ("ciphertext", "padded="),
        ("ephemeral_public_key", "BA" + "A" * 85),
    ],
)
def test_exact_envelope_fields_and_canonical_binary_are_required_once(
    monkeypatch: pytest.MonkeyPatch, field: str, value: object
) -> None:
    slot = session(monkeypatch)
    packet = json.loads(VECTORS[0]["envelope_utf8"])
    packet[field] = value
    with pytest.raises(IntakeRefusedError, match=r"^sealed intake refused$"):
        slot.consume(canonical(packet), device_binding=DEVICE)
    assert slot.consumed


@pytest.mark.parametrize("bad", [b"", b"x" * 8193, b"\xff", b"{}", b" "])
def test_bad_serialized_envelope_never_reaches_crypto(
    monkeypatch: pytest.MonkeyPatch, bad: bytes
) -> None:
    slot = session(monkeypatch)
    calls: list[int] = []
    monkeypatch.setattr(intake, "_open", lambda *_args: calls.append(1))
    with pytest.raises(IntakeRefusedError):
        slot.consume(bad, device_binding=DEVICE)
    assert calls == []
    assert slot.consumed


@pytest.mark.parametrize(
    "fault", ["whitespace", "duplicate", "float", "bad-tag", "point-not-on-curve"]
)
def test_public_valid_payload_cannot_mask_a_wire_or_authentication_fault(
    monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    slot = session(monkeypatch)
    packet = VECTORS[0]["envelope_utf8"].encode()
    if fault == "whitespace":
        packet = b" " + packet
    elif fault == "duplicate":
        packet = packet.replace(b'"v":1', b'"v":1,"v":1')
    elif fault == "float":
        packet = packet.replace(b'"v":1', b'"v":1.0')
    else:
        value = json.loads(packet)
        if fault == "bad-tag":
            raw = bytearray(base64.urlsafe_b64decode(value["ciphertext"] + "=="))
            raw[-1] ^= 1
            value["ciphertext"] = binary(raw)
        else:
            value["ephemeral_public_key"] = binary(b"\x04" + b"\x00" * 64)
        packet = canonical(value)
    with pytest.raises(IntakeRefusedError, match=r"^sealed intake refused$"):
        slot.consume(packet, device_binding=DEVICE)
    assert slot.consumed


@pytest.mark.parametrize(
    "values",
    [
        {},
        {"api_key_id": "SYNTHETIC_OKX_ID", "secret": "SYNTHETIC"},
        {"api_key_id": "SYNTHETIC_OKX_ID", "secret": "", "passphrase": "SYNTHETIC"},
        {"api_key_id": "SYNTHETIC_OKX_ID", "secret": "SYNTHETIC", "passphrase": "bad\npassphrase"},
        {"api_key_id": "bad\nidentifier", "secret": "SYNTHETIC", "passphrase": "SYNTHETIC"},
        {"api_key_id": True, "secret": "SYNTHETIC", "passphrase": "SYNTHETIC"},
        {
            "api_key_id": "SYNTHETIC_OKX_ID",
            "secret": "SYNTHETIC",
            "passphrase": "SYNTHETIC",
            "ready": True,
        },
        {"api_key_id": "SYNTHETIC_ID", "secret": "SYNTHETIC", "passphrase": "SYNTHETIC"},
    ],
)
def test_authenticated_but_invalid_credentials_are_not_exported_or_saved(
    monkeypatch: pytest.MonkeyPatch, values: object
) -> None:
    slot = session(monkeypatch)
    packet = reference_seal(slot.offer, canonical(values))
    with pytest.raises(IntakeRefusedError, match=r"^sealed intake refused$"):
        slot.consume(packet, device_binding=DEVICE)
    assert slot.consumed


def test_canaries_are_masked_and_no_sensitive_owner_can_be_copied_or_pickled(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    masker = Masker()
    slot = session(monkeypatch, masker=masker)
    signer = slot.consume(VECTORS[0]["envelope_utf8"].encode(), device_binding=DEVICE)
    try:
        with caplog.at_level(logging.WARNING):
            logging.getLogger(__name__).warning("slot=%r signer=%s", slot, signer)
        for value in VECTORS[0]["credentials"].values():
            assert type(value) is str
            assert value not in slot.offer.encode().decode()
            assert value not in " ".join(row.getMessage() for row in caplog.records)
            assert value not in masker.mask(value)
        for owner in [slot, signer]:
            assert repr(owner) == str(owner) == format(owner) == "***"
            for operation in [copy.copy, copy.deepcopy, pickle.dumps]:
                with pytest.raises(TypeError):
                    cast("Callable[[object], object]", operation)(owner)
    finally:
        signer.close()
        slot.close()
    assert signer._secret.is_wiped
    if signer._passphrase is not None:
        assert signer._passphrase.is_wiped
    with pytest.raises(KeyMismatchError, match="HMAC operation refused"):
        signer.sign(MESSAGE)


def test_cancel_and_context_exit_destroy_the_unused_one_shot(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with session(monkeypatch) as slot:
        initial_consumed = slot.consumed
        assert initial_consumed is False
    assert slot.consumed
    with pytest.raises(IntakeRefusedError):
        slot.consume(VECTORS[0]["envelope_utf8"].encode(), device_binding=DEVICE)


@pytest.mark.parametrize("elapsed", [0, 599_999_999_999])
def test_explicit_ttl_allows_valid_candidate_strictly_before_deadline(
    monkeypatch: pytest.MonkeyPatch, elapsed: int
) -> None:
    clock = ManualClock()
    slot = session(monkeypatch, clock=clock)
    clock.value = elapsed
    signer = slot.consume(VECTORS[0]["envelope_utf8"].encode(), device_binding=DEVICE)
    try:
        assert signer.sign(MESSAGE).hex() == VECTORS[0]["expected_check_hmac_hex"]
    finally:
        signer.close()
        slot.close()


def test_backwards_clock_refuses_relative_to_creation_before_crypto(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    clock = ManualClock()
    clock.value = 10
    slot = session(monkeypatch, clock=clock)
    clock.value = 9
    calls: list[int] = []
    monkeypatch.setattr(intake, "_open", lambda *_args: calls.append(1))
    with pytest.raises(IntakeRefusedError, match=r"^sealed intake refused$"):
        slot.consume(VECTORS[0]["envelope_utf8"].encode(), device_binding=DEVICE)
    assert calls == []
    assert slot.consumed


@pytest.mark.parametrize(
    ("venue", "purpose", "device", "ttl", "now"),
    [
        ("binance", "CONNECT", DEVICE, 600, 0),
        ("okx", "connect", DEVICE, 600, 0),
        ("okx", "CONNECT", b"", 600, 0),
        ("okx", "CONNECT", b"S" * 31, 600, 0),
        ("okx", "CONNECT", b"S" * 33, 600, 0),
        ("okx", "CONNECT", DEVICE, 0, 0),
        ("okx", "CONNECT", DEVICE, -1, 0),
        ("okx", "CONNECT", DEVICE, True, 0),
        ("okx", "CONNECT", DEVICE, 600, True),
        ("okx", "CONNECT", DEVICE, 600, -1),
    ],
)
def test_invalid_context_refuses_before_ephemeral_key_generation(
    monkeypatch: pytest.MonkeyPatch,
    venue: str,
    purpose: str,
    device: bytes,
    ttl: int,
    now: object,
) -> None:
    clock = ManualClock()
    clock.value = now
    generated: list[int] = []
    monkeypatch.setattr(intake, "_new_private", lambda: generated.append(1))
    with pytest.raises(IntakeRefusedError, match=r"^sealed intake refused$"):
        SealedIntake(venue, purpose, device_binding=device, ttl_s=ttl, clock=clock, masker=Masker())
    assert generated == []


def test_actual_sdk_key_and_server_identifier_are_fresh_and_only_public_points_leave_vault() -> (
    None
):
    first = SealedIntake(
        "okx", "CONNECT", device_binding=DEVICE, ttl_s=600, clock=ManualClock(), masker=Masker()
    )
    second = SealedIntake(
        "okx", "CONNECT", device_binding=DEVICE, ttl_s=600, clock=ManualClock(), masker=Masker()
    )
    try:
        assert first.offer.intake_id != second.offer.intake_id
        assert first.offer.public_key != second.offer.public_key
        for offer in [first.offer, second.offer]:
            assert len(offer.intake_id) == 32
            assert all(character in "0123456789abcdef" for character in offer.intake_id)
            raw = base64.urlsafe_b64decode(offer.public_key + "=")
            assert len(raw) == 65
            assert raw[0] == 4
            public = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), raw)
            assert isinstance(public.curve, ec.SECP256R1)
    finally:
        first.close()
        second.close()


def test_noncanonical_base64url_pad_bits_refuse_before_crypto(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    slot = session(monkeypatch)
    packet = json.loads(VECTORS[0]["envelope_utf8"])
    original = packet["ephemeral_public_key"]
    assert original.endswith("E")
    alternate = original[:-1] + "F"
    assert base64.urlsafe_b64decode(original + "=") == base64.urlsafe_b64decode(alternate + "=")
    packet["ephemeral_public_key"] = alternate
    calls: list[int] = []
    monkeypatch.setattr(intake, "_open", lambda *_args: calls.append(1))
    with pytest.raises(IntakeRefusedError, match=r"^sealed intake refused$"):
        slot.consume(canonical(packet), device_binding=DEVICE)
    assert calls == []
    assert slot.consumed


@pytest.mark.parametrize(
    ("index", "secret_size", "wire_size"),
    [(0, 5859, 8192), (0, 5860, 8193), (1, 5900, 8192), (1, 5901, 8193)],
    ids=["okx-limit", "okx-over-limit", "bybit-limit", "bybit-over-limit"],
)
def test_authenticated_valid_envelope_obeys_exact_8192_byte_boundary_before_crypto(
    monkeypatch: pytest.MonkeyPatch, index: int, secret_size: int, wire_size: int
) -> None:
    slot = session(monkeypatch, index)
    values = {**VECTORS[index]["credentials"], "secret": "S" * secret_size}
    packet = reference_seal(slot.offer, canonical(values))
    assert len(packet) == wire_size
    original = intake._open
    calls: list[int] = []
    opened: list[HmacSigningKey] = []

    def observed(
        private: ec.EllipticCurvePrivateKey,
        envelope: intake._Envelope,
        offer: IntakeOffer,
        masker: Masker,
    ) -> HmacSigningKey | None:
        calls.append(1)
        result = original(private, envelope, offer, masker)
        if result is not None:
            opened.append(result)
        return result

    monkeypatch.setattr(intake, "_open", observed)
    try:
        if wire_size == 8192:
            result = slot.consume(packet, device_binding=DEVICE)
            assert type(result) is HmacSigningKey
            assert result.api_key_id == VECTORS[index]["credentials"]["api_key_id"]
            assert result._secret.byte_length == secret_size
            assert calls == [1]
        else:
            with pytest.raises(IntakeRefusedError, match=r"^sealed intake refused$"):
                slot.consume(packet, device_binding=DEVICE)
            assert calls == []
        assert slot.consumed
    finally:
        for owner in opened:
            owner.close()
        slot.close()


@pytest.mark.parametrize("index", [0, 1], ids=["okx-connect", "bybit-renew"])
def test_public_webcrypto_acceptance_has_an_explicit_assertion_witness(
    monkeypatch: pytest.MonkeyPatch, index: int
) -> None:
    clock = ManualClock()
    slot = session(monkeypatch, index, clock=clock)
    clock.value = 599_999_999_999
    candidate = None
    try:
        try:
            candidate = slot.consume(
                VECTORS[index]["envelope_utf8"].encode(), device_binding=DEVICE
            )
        except IntakeRefusedError:
            candidate = None
        assert candidate is not None, "valid public WebCrypto input must produce an opaque holder"
        assert type(candidate) is HmacSigningKey
        assert not candidate._secret.is_wiped
        if candidate._passphrase is not None:
            assert not candidate._passphrase.is_wiped
        assert candidate.sign(MESSAGE).hex() == VECTORS[index]["expected_check_hmac_hex"]
    finally:
        if candidate is not None:
            candidate.close()
        slot.close()


@pytest.mark.parametrize("field", ["api_key_id", "passphrase"])
def test_authenticated_local_refusal_zeroizes_both_actual_owned_buffers(
    monkeypatch: pytest.MonkeyPatch, field: str
) -> None:
    from trader_safebox.vault.secret import Secret  # noqa: PLC0415 -- Observe the real class locally without changing any original module input.

    slot = session(monkeypatch)
    values = {**VECTORS[0]["credentials"], field: "bad" + chr(10) + field}
    packet = reference_seal(slot.offer, canonical(values))
    created: list[Secret] = []
    original = Secret.from_text

    def observed(text: str) -> Secret:
        owner = original(text)
        created.append(owner)
        return owner

    monkeypatch.setattr(Secret, "from_text", observed)
    try:
        with pytest.raises(IntakeRefusedError, match=r"^sealed intake refused$"):
            slot.consume(packet, device_binding=DEVICE)
        assert len(created) == 2
        for owner in created:
            assert owner.is_wiped
            assert not any(owner._buffer)
        assert slot.consumed
    finally:
        for owner in created:
            owner.wipe()
        slot.close()


@pytest.mark.parametrize("fault", ["compressed-point", "iv-11", "duplicate-plaintext"])
def test_sdk_valid_authenticated_inputs_still_obey_exact_wire_contract(
    monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    slot = session(monkeypatch)
    offer = slot.offer
    plaintext = canonical(VECTORS[0]["credentials"])
    if fault == "duplicate-plaintext":
        plaintext = b'{"api_key_id":"SYNTHETIC_OKX_ID",' + plaintext[1:]
        assert json.loads(plaintext) == VECTORS[0]["credentials"]
    packet = json.loads(reference_seal(offer, plaintext))
    client = ec.derive_private_key(2, ec.SECP256R1())
    raw_server = base64.urlsafe_b64decode(offer.public_key + "=")
    server = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), raw_server)
    shared = client.exchange(ec.ECDH(), server)
    key = HKDF(
        algorithm=hashes.SHA256(),
        length=32,
        salt=offer.intake_id.encode("ascii"),
        info=f"trader-venue-key-v1|{offer.venue}|{offer.purpose}".encode(),
    ).derive(shared)
    aad = canonical(
        {"v": 1, "intake_id": offer.intake_id, "venue": offer.venue, "purpose": offer.purpose}
    )
    iv = bytes(range(12))
    if fault == "compressed-point":
        raw = base64.urlsafe_b64decode(packet["ephemeral_public_key"] + "=")
        compressed = bytes([2 + (raw[-1] & 1)]) + raw[1:33]
        assert len(compressed) == 33
        sdk_peer = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), compressed)
        assert sdk_peer.public_numbers() == client.public_key().public_numbers()
        packet["ephemeral_public_key"] = binary(compressed)
    elif fault == "iv-11":
        iv = bytes(range(11))
        packet["iv"] = binary(iv)
        packet["ciphertext"] = binary(AESGCM(key).encrypt(iv, plaintext, aad))
    raw_ciphertext = base64.urlsafe_b64decode(
        packet["ciphertext"] + "=" * (-len(packet["ciphertext"]) % 4)
    )
    assert AESGCM(key).decrypt(iv, raw_ciphertext, aad) == plaintext
    original = intake._open
    calls: list[int] = []
    opened: list[HmacSigningKey] = []

    def observed(
        private: ec.EllipticCurvePrivateKey,
        envelope: intake._Envelope,
        context: IntakeOffer,
        masker: Masker,
    ) -> HmacSigningKey | None:
        calls.append(1)
        result = original(private, envelope, context, masker)
        if result is not None:
            opened.append(result)
        return result

    monkeypatch.setattr(intake, "_open", observed)
    try:
        with pytest.raises(IntakeRefusedError, match=r"^sealed intake refused$"):
            slot.consume(canonical(packet), device_binding=DEVICE)
        assert calls == ([1] if fault == "duplicate-plaintext" else [])
        assert slot.consumed
    finally:
        for owner in opened:
            owner.close()
        slot.close()


def test_cancel_releases_the_actual_ephemeral_private_reference(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with session(monkeypatch) as slot:
        original_private = slot._private
        assert isinstance(original_private, ec.EllipticCurvePrivateKey)
    assert slot._private is None
    assert slot.consumed
