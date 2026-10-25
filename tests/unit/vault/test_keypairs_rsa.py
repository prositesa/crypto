"""RSA-2048 key pairs: the fallback of RD-Q-28 for a refused Ed25519 signature (finding F11).

If the first signed read of the user fails with ``-1022`` or ``-2014`` (BX-PROBE-14), the answer is
a key of the type that the REST page documents (BX-SEC-02): RSASSA-PKCS1-v1_5, SHA-256, PKCS#8. This
file proves the Vault side: generation, storage, the record, the cross-checks between record and
key, and the signer. What the signer's output is made into (base64, percent-encoding) is proven in
``tests/unit/transport/test_signing_rsa.py``; the end-to-end test here joins the two.

NOT proven: that the exchange accepts the public key (``-4057`` if it does not) or the signature.
The expected values below come from ``cryptography`` and from SHA-256 over the DER of the key, not
from the code under test.
"""

import base64
import hashlib
import os
from pathlib import Path
from typing import TYPE_CHECKING, cast
from urllib.parse import unquote

import pytest
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.asymmetric.rsa import RSAPrivateKey, RSAPublicKey
from cryptography.hazmat.primitives.serialization import (
    Encoding,
    NoEncryption,
    PrivateFormat,
    PublicFormat,
    load_der_private_key,
    load_pem_public_key,
)

from tests.unit.vault.support import FakeCredentialBackend
from tests.unit.vault.test_vault_contract import linux_case
from trader.adapters.base.transport import Base64SigningKey, HttpRequest, RequestSigner
from trader.adapters.base.transport import Secret as TransportSecret
from trader.adapters.base.transport.signing import RsaSigningKey
from trader.admin.vault.errors import (
    KeyMismatchError,
    KeyRecordCorruptError,
    SecretTooLargeError,
)
from trader.admin.vault.keypairs import (
    KeyAlgorithm,
    KeyManager,
    KeyStatus,
    RsaSigner,
    fingerprint_sha256,
    private_entry,
    public_key_der,
    public_key_pem,
    record_entry,
)
from trader.admin.vault.memory import InMemoryVault
from trader.admin.vault.scrub import Masker
from trader.admin.vault.secret import Secret
from trader_domain.clock import ManualClock

if TYPE_CHECKING:
    from collections.abc import Callable

LABEL = "fallback_key"
PAYLOAD = b"symbol=BTCUSDT&recvWindow=5000&timestamp=1591702613943"
PUBLIC_EXPONENT = 65_537
KEY_BITS = 2_048  # written here, not imported: the test must not agree with a wrong constant
BELOW_MINIMUM_BITS = 1_024
# The largest private value that fits a Credential Manager blob (CRED-01: 5 * 512 bytes of UTF-16
# base64 text): every RSA-2048 PKCS#8 key is larger, which is why it needs the DPAPI overflow.
LARGEST_VALUE_IN_A_BLOB = 960
API_KEY = "test-api-key-not-a-credential-0123456789abcdef"
TIMESTAMP_MS = 1_591_702_613_943


@pytest.fixture(scope="module")
def rsa_key() -> RSAPrivateKey:
    """One RSA-2048 key for the module (generation takes a moment)."""
    return rsa.generate_private_key(public_exponent=PUBLIC_EXPONENT, key_size=KEY_BITS)


@pytest.fixture(scope="module")
def other_rsa_key() -> RSAPrivateKey:
    """A second RSA-2048 key, to tell 'another key' from 'the same key'."""
    return rsa.generate_private_key(public_exponent=PUBLIC_EXPONENT, key_size=KEY_BITS)


@pytest.fixture
def vault() -> InMemoryVault:
    return InMemoryVault()


@pytest.fixture
def manager(vault: InMemoryVault, clock: ManualClock, rsa_key: RSAPrivateKey) -> KeyManager:
    """A manager whose RSA keys come from ``rsa_key`` (the default source is tested separately)."""
    return KeyManager(vault, clock, rsa_key_source=lambda: rsa_key)


def der_of(key: RSAPrivateKey | Ed25519PrivateKey) -> bytes:
    return key.private_bytes(Encoding.DER, PrivateFormat.PKCS8, NoEncryption())


def stored_private(vault: InMemoryVault, label: str = LABEL) -> bytes:
    with vault.fetch(private_entry(label)) as stored:
        return stored.reveal()


class FixedTime:
    def signing_timestamp_ms(self) -> int:
        return TIMESTAMP_MS


# -- generation -------------------------------------------------------------------------------


def test_generate_rsa_makes_an_rsa_2048_pair(
    manager: KeyManager, vault: InMemoryVault, rsa_key: RSAPrivateKey
) -> None:
    generated = manager.generate(LABEL, KeyAlgorithm.RSA_2048)
    spki = rsa_key.public_key().public_bytes(Encoding.DER, PublicFormat.SubjectPublicKeyInfo)
    assert generated.record.algorithm is KeyAlgorithm.RSA_2048
    assert generated.record.algorithm.value == "rsa-2048"
    assert generated.record.public_key_der() == spki
    assert generated.record.fingerprint_sha256 == hashlib.sha256(spki).hexdigest()
    assert generated.record.api_key_id is None
    # The private half is the PKCS#8 DER of the key, and is too large for a Credential Manager blob.
    assert stored_private(vault) == der_of(rsa_key)
    assert len(stored_private(vault)) > LARGEST_VALUE_IN_A_BLOB
    assert set(vault.names()) == {record_entry(LABEL), private_entry(LABEL)}


def test_the_public_key_is_a_pem_spki_block_that_loads_as_the_same_rsa_key(
    manager: KeyManager, rsa_key: RSAPrivateKey
) -> None:
    pem = manager.generate(LABEL, KeyAlgorithm.RSA_2048).public_key_pem
    assert pem.startswith("-----BEGIN PUBLIC KEY-----\n")
    assert pem.endswith("-----END PUBLIC KEY-----\n")
    loaded = load_pem_public_key(pem.encode("ascii"))
    assert isinstance(loaded, RSAPublicKey)
    assert loaded.key_size == KEY_BITS
    assert loaded.public_numbers() == rsa_key.public_key().public_numbers()
    assert manager.public_key_pem(LABEL) == pem


def test_the_default_key_source_makes_a_fresh_2048_bit_key(
    vault: InMemoryVault, clock: ManualClock, rsa_key: RSAPrivateKey
) -> None:
    KeyManager(vault, clock).generate(LABEL, KeyAlgorithm.RSA_2048)
    loaded = load_der_private_key(stored_private(vault), password=None)
    assert isinstance(loaded, RSAPrivateKey)
    assert loaded.key_size == KEY_BITS
    assert loaded.public_key().public_numbers().e == PUBLIC_EXPONENT
    assert loaded.public_key().public_numbers() != rsa_key.public_key().public_numbers()


def test_the_default_algorithm_stays_ed25519(vault: InMemoryVault, clock: ManualClock) -> None:
    generated = KeyManager(vault, clock).generate("ed_key")
    assert generated.record.algorithm is KeyAlgorithm.ED25519
    assert len(stored_private(vault, "ed_key")) == 48


def test_a_listing_and_a_verify_know_the_algorithm(manager: KeyManager) -> None:
    manager.generate(LABEL, KeyAlgorithm.RSA_2048)
    (summary,) = manager.list_keys()
    assert summary.status is KeyStatus.OK
    assert summary.algorithm is KeyAlgorithm.RSA_2048
    manager.verify(LABEL)


def test_the_fingerprint_is_the_sha256_of_the_der_public_key(
    manager: KeyManager, rsa_key: RSAPrivateKey
) -> None:
    generated = manager.generate(LABEL, KeyAlgorithm.RSA_2048)
    assert fingerprint_sha256(public_key_der(rsa_key.public_key())) == (
        generated.record.fingerprint_sha256
    )


def test_the_private_key_is_offered_to_the_observer_before_anything_is_stored(
    vault: InMemoryVault, clock: ManualClock, rsa_key: RSAPrivateKey
) -> None:
    seen: list[bytes] = []
    stored_when_seen: list[tuple[str, ...]] = []

    def observe(secret: Secret) -> None:
        seen.append(secret.reveal())
        stored_when_seen.append(vault.names())

    KeyManager(vault, clock, rsa_key_source=lambda: rsa_key, secret_observer=observe).generate(
        LABEL, KeyAlgorithm.RSA_2048
    )
    assert seen == [der_of(rsa_key)]
    assert stored_when_seen == [()]


def test_a_masker_used_as_observer_masks_every_rendering_of_the_rsa_private_key(
    vault: InMemoryVault, clock: ManualClock, rsa_key: RSAPrivateKey
) -> None:
    masker = Masker()
    KeyManager(vault, clock, rsa_key_source=lambda: rsa_key, secret_observer=masker.add).generate(
        LABEL, KeyAlgorithm.RSA_2048
    )
    der = stored_private(vault)
    for rendering in (base64.b64encode(der).decode(), der.hex(), der.hex().upper()):
        assert masker.mask(f"leaked: {rendering}") == "leaked: ***"


# -- the key source must make the key it was asked for ----------------------------------------


def test_a_key_source_of_another_algorithm_is_refused_and_nothing_is_stored(
    vault: InMemoryVault, clock: ManualClock, rsa_key: RSAPrivateKey
) -> None:
    wrong_for_rsa = cast("Callable[[], RSAPrivateKey]", Ed25519PrivateKey.generate)
    wrong_for_ed = cast("Callable[[], Ed25519PrivateKey]", lambda: rsa_key)
    with pytest.raises(KeyMismatchError, match="an RSA-2048 key"):
        KeyManager(vault, clock, rsa_key_source=wrong_for_rsa).generate(
            LABEL, KeyAlgorithm.RSA_2048
        )
    with pytest.raises(KeyMismatchError, match="an Ed25519 key"):
        KeyManager(vault, clock, key_source=wrong_for_ed).generate(LABEL)
    assert vault.names() == ()


class CountingVault(InMemoryVault):
    """An in-memory vault that counts the writes it was asked for (also the ones undone later)."""

    def __init__(self) -> None:
        super().__init__()
        self.store_calls = 0

    def store(self, name: str, secret: Secret) -> None:
        self.store_calls += 1
        super().store(name, secret)


def test_a_wrong_key_is_refused_before_the_observer_or_the_vault_sees_a_byte(
    clock: ManualClock, rsa_key: RSAPrivateKey
) -> None:
    # Without this early check the read-back after the write would still refuse the pair, with the
    # same words, but the wrong key would already have been shown to the observer and stored.
    wrong_for_rsa = cast("Callable[[], RSAPrivateKey]", Ed25519PrivateKey.generate)
    wrong_for_ed = cast("Callable[[], Ed25519PrivateKey]", lambda: rsa_key)
    for wrong_rsa, algorithm in ((True, KeyAlgorithm.RSA_2048), (False, KeyAlgorithm.ED25519)):
        counting = CountingVault()
        observed: list[Secret] = []
        manager = KeyManager(
            counting,
            clock,
            key_source=Ed25519PrivateKey.generate if wrong_rsa else wrong_for_ed,
            rsa_key_source=wrong_for_rsa if wrong_rsa else (lambda: rsa_key),
            secret_observer=observed.append,
        )
        with pytest.raises(KeyMismatchError):
            manager.generate(LABEL, algorithm)
        assert observed == []
        assert counting.store_calls == 0


def test_an_rsa_key_of_the_wrong_size_from_the_source_is_refused(
    vault: InMemoryVault, clock: ManualClock
) -> None:
    weak = rsa.generate_private_key(public_exponent=PUBLIC_EXPONENT, key_size=BELOW_MINIMUM_BITS)
    with pytest.raises(KeyMismatchError, match="an RSA-2048 key"):
        KeyManager(vault, clock, rsa_key_source=lambda: weak).generate(LABEL, KeyAlgorithm.RSA_2048)
    assert vault.names() == ()


# -- the signer -------------------------------------------------------------------------------


def test_the_signer_is_an_rsa_signer_and_its_signature_verifies(
    manager: KeyManager, rsa_key: RSAPrivateKey
) -> None:
    generated = manager.generate(LABEL, KeyAlgorithm.RSA_2048)
    signer = manager.signer(LABEL)
    assert isinstance(signer, RsaSigner)
    assert signer.label == LABEL
    assert signer.fingerprint_sha256 == generated.record.fingerprint_sha256
    assert signer.public_key_pem == generated.public_key_pem
    signature = signer.sign(PAYLOAD)
    assert len(signature) == KEY_BITS // 8
    rsa_key.public_key().verify(signature, PAYLOAD, padding.PKCS1v15(), hashes.SHA256())
    assert signer.sign(PAYLOAD) == signature  # PKCS#1 v1.5 is deterministic


def test_the_vault_signer_and_the_transport_key_make_the_same_text(
    manager: KeyManager, vault: InMemoryVault
) -> None:
    manager.generate(LABEL, KeyAlgorithm.RSA_2048)
    from_vault = Base64SigningKey(manager.signer(LABEL)).sign(PAYLOAD)
    from_transport = RsaSigningKey.from_pkcs8_der(stored_private(vault)).sign(PAYLOAD)
    assert from_vault == from_transport


def test_a_signed_read_made_with_the_vault_signer_verifies_end_to_end(
    manager: KeyManager, rsa_key: RSAPrivateKey
) -> None:
    manager.generate(LABEL, KeyAlgorithm.RSA_2048)
    request_signer = RequestSigner(
        Base64SigningKey(manager.signer(LABEL)), TransportSecret(API_KEY), FixedTime(), 5_000
    )
    signed = request_signer.sign(
        HttpRequest(
            origin="https://fapi.binance.com",
            path="/fapi/v3/account",
            query=(("symbol", "BTCUSDT"),),
        )
    )
    payload, _, wire_signature = signed.target().split("?", 1)[1].rpartition("&signature=")
    raw = base64.b64decode(unquote(wire_signature), validate=True)
    rsa_key.public_key().verify(raw, payload.encode("ascii"), padding.PKCS1v15(), hashes.SHA256())
    assert wire_signature.endswith("%3D%3D")


def test_the_signer_never_shows_the_key(manager: KeyManager, rsa_key: RSAPrivateKey) -> None:
    manager.generate(LABEL, KeyAlgorithm.RSA_2048)
    signer = manager.signer(LABEL)
    shown = repr(signer) + str(signer)
    der = der_of(rsa_key)
    assert LABEL in shown
    assert base64.b64encode(der).decode()[:40] not in shown
    assert format(rsa_key.private_numbers().d, "x")[:40] not in shown
    assert format(rsa_key.public_key().public_numbers().n, "x")[:40] not in shown
    assert not hasattr(signer, "__dict__")


# -- record and key must agree ---------------------------------------------------------------


def test_an_ed25519_private_key_under_an_rsa_record_is_a_mismatch(
    manager: KeyManager, vault: InMemoryVault
) -> None:
    manager.generate(LABEL, KeyAlgorithm.RSA_2048)
    vault.store(private_entry(LABEL), Secret(der_of(Ed25519PrivateKey.generate())))
    with pytest.raises(KeyMismatchError, match="not an RSA-2048 key"):
        manager.verify(LABEL)
    with pytest.raises(KeyMismatchError, match="not an RSA-2048 key"):
        manager.signer(LABEL)


def test_an_rsa_private_key_under_an_ed25519_record_is_a_mismatch(
    vault: InMemoryVault, clock: ManualClock, rsa_key: RSAPrivateKey
) -> None:
    KeyManager(vault, clock).generate("ed_key")
    vault.store(private_entry("ed_key"), Secret(der_of(rsa_key)))
    manager = KeyManager(vault, clock)
    with pytest.raises(KeyMismatchError, match="not an Ed25519 key"):
        manager.verify("ed_key")
    with pytest.raises(KeyMismatchError, match="not an Ed25519 key"):
        manager.signer("ed_key")


def test_another_rsa_key_under_the_record_is_a_mismatch(
    manager: KeyManager, vault: InMemoryVault, other_rsa_key: RSAPrivateKey
) -> None:
    manager.generate(LABEL, KeyAlgorithm.RSA_2048)
    vault.store(private_entry(LABEL), Secret(der_of(other_rsa_key)))
    with pytest.raises(KeyMismatchError, match="does not belong"):
        manager.verify(LABEL)
    with pytest.raises(KeyMismatchError, match="does not belong"):
        manager.signer(LABEL)


def test_an_rsa_key_of_the_wrong_size_in_the_vault_is_a_mismatch(
    manager: KeyManager, vault: InMemoryVault
) -> None:
    manager.generate(LABEL, KeyAlgorithm.RSA_2048)
    weak = rsa.generate_private_key(public_exponent=PUBLIC_EXPONENT, key_size=BELOW_MINIMUM_BITS)
    vault.store(private_entry(LABEL), Secret(der_of(weak)))
    with pytest.raises(KeyMismatchError, match="not an RSA-2048 key"):
        manager.signer(LABEL)


def test_a_record_whose_algorithm_was_changed_is_refused_not_trusted(
    manager: KeyManager, vault: InMemoryVault
) -> None:
    manager.generate(LABEL, KeyAlgorithm.RSA_2048)
    with vault.fetch(record_entry(LABEL)) as stored:
        text = stored.reveal().decode("utf-8")
    assert '"algorithm":"rsa-2048"' in text
    vault.store(
        record_entry(LABEL),
        Secret.from_text(text.replace('"algorithm":"rsa-2048"', '"algorithm":"ed25519"')),
    )
    with pytest.raises(KeyRecordCorruptError, match="not an Ed25519 key"):
        manager.public_key_pem(LABEL)
    with pytest.raises(KeyMismatchError, match="not an Ed25519 key"):
        manager.signer(LABEL)


def test_the_public_key_function_checks_the_algorithm_it_is_given(
    rsa_key: RSAPrivateKey,
) -> None:
    rsa_spki = public_key_der(rsa_key.public_key())
    ed_spki = public_key_der(Ed25519PrivateKey.generate().public_key())
    weak_spki = public_key_der(
        rsa.generate_private_key(
            public_exponent=PUBLIC_EXPONENT, key_size=BELOW_MINIMUM_BITS
        ).public_key()
    )
    assert public_key_pem(rsa_spki, KeyAlgorithm.RSA_2048).startswith("-----BEGIN PUBLIC KEY-----")
    assert public_key_pem(ed_spki, KeyAlgorithm.ED25519).startswith("-----BEGIN PUBLIC KEY-----")
    with pytest.raises(KeyRecordCorruptError, match="not an RSA-2048 key"):
        public_key_pem(ed_spki, KeyAlgorithm.RSA_2048)
    with pytest.raises(KeyRecordCorruptError, match="not an RSA-2048 key"):
        public_key_pem(weak_spki, KeyAlgorithm.RSA_2048)
    with pytest.raises(KeyRecordCorruptError, match="not an Ed25519 key"):
        public_key_pem(rsa_spki)  # the default algorithm is Ed25519
    with pytest.raises(KeyRecordCorruptError, match="not a valid public key"):
        public_key_pem(b"junk", KeyAlgorithm.RSA_2048)


# -- the real Windows vault: the blob limit and the DPAPI overflow ----------------------------

windows_only = pytest.mark.skipif(os.name != "nt", reason="needs the Windows APIs")


@windows_only
def test_a_vault_without_an_overflow_directory_refuses_the_rsa_key_and_keeps_nothing(
    test_namespace: str, clock: ManualClock, rsa_key: RSAPrivateKey
) -> None:
    from trader.admin.vault.windows import WindowsVault  # noqa: PLC0415

    backend = FakeCredentialBackend()
    vault = WindowsVault(test_namespace, backend=backend, overflow_dir=None)
    manager = KeyManager(vault, clock, rsa_key_source=lambda: rsa_key)
    with pytest.raises(SecretTooLargeError):
        manager.generate(LABEL, KeyAlgorithm.RSA_2048)
    assert backend.blobs == {}
    assert vault.names() == ()


@windows_only
def test_with_an_overflow_directory_the_rsa_pair_is_stored_and_signs(
    test_namespace: str, clock: ManualClock, rsa_key: RSAPrivateKey, tmp_path: Path
) -> None:
    from trader.admin.vault.windows import WindowsVault  # noqa: PLC0415

    backend = FakeCredentialBackend()
    vault = WindowsVault(test_namespace, backend=backend, overflow_dir=tmp_path / "overflow")
    manager = KeyManager(vault, clock, rsa_key_source=lambda: rsa_key)
    manager.generate(LABEL, KeyAlgorithm.RSA_2048)
    # The small public record is a credential; the large private key is a DPAPI file.
    assert list(backend.blobs) == [f"{test_namespace}/{record_entry(LABEL)}"]
    assert vault.exists(private_entry(LABEL))
    manager.verify(LABEL)
    signature = manager.signer(LABEL).sign(PAYLOAD)
    rsa_key.public_key().verify(signature, PAYLOAD, padding.PKCS1v15(), hashes.SHA256())
    assert manager.delete(LABEL) is True
    assert vault.names() == ()


def test_rsa_pair_uses_native_encrypted_file_storage_without_the_windows_overflow(
    tmp_path: Path, rsa_key: RSAPrivateKey
) -> None:
    case = linux_case(tmp_path)
    keys = KeyManager(case.vault, case.clock, rsa_key_source=lambda: rsa_key)
    generated = keys.generate(LABEL, KeyAlgorithm.RSA_2048)
    assert generated.record.algorithm is KeyAlgorithm.RSA_2048
    with case.vault.fetch(private_entry(LABEL)) as stored:
        private = stored.reveal()
    assert private == der_of(rsa_key)
    assert len(private) > LARGEST_VALUE_IN_A_BLOB
    assert private not in (case.directory / "vault.tv1").read_bytes()
    keys.verify(LABEL)
    signature = keys.signer(LABEL).sign(PAYLOAD)
    rsa_key.public_key().verify(signature, PAYLOAD, padding.PKCS1v15(), hashes.SHA256())
    assert {record_entry(LABEL), private_entry(LABEL)} == set(case.vault.names())
    assert keys.delete(LABEL)
    assert case.vault.names() == ()
