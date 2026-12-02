"""Local Ed25519 key generation and the key-pair store.

Known answers come from RFC 8032 section 7.1 (test 1) and RFC 8410 (the SubjectPublicKeyInfo
prefix); the PEM text and the SHA-256 fingerprint of that public key were cross-checked with
OpenSSL 3.5.9 on 2026-10-09 (``openssl pkey -pubin -in public.pem -outform DER | openssl dgst
-sha256``) and are written out below, so the code under test is not its own oracle.
"""

import base64
import json
import re
import secrets
from collections.abc import Callable

import pytest
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)
from cryptography.hazmat.primitives.serialization import (
    Encoding,
    NoEncryption,
    PrivateFormat,
    PublicFormat,
    load_der_private_key,
    load_pem_public_key,
)

from tests.unit.vault.support import FaultyVault, canary
from trader.admin.vault.errors import (
    InvalidApiKeyIdError,
    InvalidNameError,
    KeyExistsError,
    KeyMismatchError,
    KeyNotFoundError,
    KeyRecordCorruptError,
    VaultUnavailableError,
)
from trader.admin.vault.keypairs import (
    KeyAlgorithm,
    KeyManager,
    KeyStatus,
    fingerprint_sha256,
    private_entry,
    public_key_pem,
    record_entry,
)
from trader.admin.vault.memory import InMemoryVault
from trader.admin.vault.scrub import Masker
from trader.admin.vault.secret import Secret
from trader_domain.clock import ManualClock

# RFC 8032 section 7.1, test 1 (secret key, public key, signature of the empty message).
RFC_SEED = bytes.fromhex("9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60")
RFC_PUBLIC = bytes.fromhex("d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a")
RFC_SIGNATURE_OF_EMPTY = bytes.fromhex(
    "e5564300c360ac729086e2cc806e828a84877f1eb8e5d974d873e065224901555fb8821590a33bacc61e39701cf9b46"
    "bd25bf5f0595bbe24655141438e7a100b"
)
# RFC 8410 section 4: SubjectPublicKeyInfo of an Ed25519 key = this prefix + the 32 public bytes.
SPKI_PREFIX = bytes.fromhex("302a300506032b6570032100")
EXPECTED_PEM = (
    "-----BEGIN PUBLIC KEY-----\n"
    "MCowBQYDK2VwAyEA11qYAYKxCrfVS/7TyWQHOg7hcvPapiMlrwIaaPcHURo=\n"
    "-----END PUBLIC KEY-----\n"
)
# Computed by OpenSSL over the DER of EXPECTED_PEM, not by this code base.
EXPECTED_FINGERPRINT = "06e3fd8fda29bb60ab59557de61edb0aecdb231134be30e75b455f8e1b792fa9"

API_KEY_ID = "Ab1" * 21 + "x"  # 64 characters, like a Binance key


def rfc_key() -> Ed25519PrivateKey:
    return Ed25519PrivateKey.from_private_bytes(RFC_SEED)


@pytest.fixture
def vault() -> InMemoryVault:
    return InMemoryVault()


@pytest.fixture
def manager(vault: InMemoryVault, clock: ManualClock) -> KeyManager:
    return KeyManager(vault, clock)


@pytest.fixture
def known(vault: InMemoryVault, clock: ManualClock) -> KeyManager:
    """A manager that always generates the RFC 8032 test key."""
    return KeyManager(vault, clock, key_source=rfc_key)


def stored_private(vault: InMemoryVault, label: str) -> bytes:
    with vault.fetch(private_entry(label)) as secret:
        return secret.reveal()


# -- the exported public key -----------------------------------------------------------------


def test_known_answer_pem_and_fingerprint(known: KeyManager) -> None:
    generated = known.generate("known_key")
    assert generated.public_key_pem == EXPECTED_PEM
    assert generated.record.fingerprint_sha256 == EXPECTED_FINGERPRINT
    assert base64.b64decode(generated.record.public_key_spki_der_b64) == SPKI_PREFIX + RFC_PUBLIC


def test_the_fingerprint_is_sha256_of_the_der_public_key_not_of_the_pem_or_the_raw_key() -> None:
    der = SPKI_PREFIX + RFC_PUBLIC
    assert fingerprint_sha256(der) == EXPECTED_FINGERPRINT
    assert fingerprint_sha256(RFC_PUBLIC) != EXPECTED_FINGERPRINT
    assert fingerprint_sha256(EXPECTED_PEM.encode()) != EXPECTED_FINGERPRINT


def test_a_random_key_exports_a_well_formed_spki_pem(manager: KeyManager) -> None:
    pem = manager.generate("fresh_key").public_key_pem
    lines = pem.split("\n")
    assert lines[0] == "-----BEGIN PUBLIC KEY-----"
    assert lines[-2] == "-----END PUBLIC KEY-----"
    assert lines[-1] == ""
    assert "\r" not in pem
    assert all(len(line) <= 64 for line in lines[1:-2])  # RFC 7468 wraps at 64 characters
    body = base64.b64decode("".join(lines[1:-2]), validate=True)
    assert len(body) == len(SPKI_PREFIX) + 32
    assert body.startswith(SPKI_PREFIX)
    assert isinstance(load_pem_public_key(pem.encode("ascii")), Ed25519PublicKey)
    assert re.fullmatch(r"[0-9a-f]{64}", fingerprint_sha256(body))


def test_only_the_public_key_is_exported(manager: KeyManager, vault: InMemoryVault) -> None:
    generated = manager.generate("fresh_key")
    private_der = stored_private(vault, "fresh_key")
    exported = generated.public_key_pem + generated.record.model_dump_json()
    for form in (
        private_der,
        private_der[-32:],  # the 32 secret bytes inside the PKCS#8 structure
    ):
        assert base64.b64encode(form).decode() not in exported
        assert form.hex() not in exported
    assert "PRIVATE" not in exported


def test_two_generated_keys_differ_and_the_labels_are_independent(manager: KeyManager) -> None:
    first = manager.generate("first_key")
    second = manager.generate("second_key")
    assert first.public_key_pem != second.public_key_pem
    assert first.record.fingerprint_sha256 != second.record.fingerprint_sha256


def test_the_default_source_is_a_fresh_key_every_time(clock: ManualClock) -> None:
    fingerprints = {
        KeyManager(InMemoryVault(), clock).generate("any_key").record.fingerprint_sha256
        for _ in range(20)
    }
    assert len(fingerprints) == 20


# -- what is stored --------------------------------------------------------------------------


def test_the_private_key_is_stored_in_the_vault_as_pkcs8_der_and_matches(
    known: KeyManager, vault: InMemoryVault
) -> None:
    known.generate("known_key")
    assert vault.names() == ("key_known_key_meta", "key_known_key_private")
    der = stored_private(vault, "known_key")
    assert len(der) == 48  # PKCS#8 wrapper (16 bytes) + OCTET STRING of the 32-byte seed
    loaded = load_der_private_key(der, password=None)
    assert isinstance(loaded, Ed25519PrivateKey)
    assert loaded.private_bytes(Encoding.Raw, PrivateFormat.Raw, NoEncryption()) == RFC_SEED
    assert loaded.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw) == RFC_PUBLIC


def test_the_public_record_holds_no_private_material(
    known: KeyManager, vault: InMemoryVault
) -> None:
    known.generate("known_key")
    with vault.fetch(record_entry("known_key")) as stored:
        text = stored.reveal().decode("utf-8")
    assert RFC_SEED.hex() not in text
    assert base64.b64encode(RFC_SEED).decode() not in text
    assert json.loads(text).keys() == {
        "schema_version",
        "label",
        "algorithm",
        "public_key_spki_der_b64",
        "fingerprint_sha256",
        "created_utc_ns",
        "api_key_id",
    }


def test_the_creation_time_comes_from_the_injected_clock(
    vault: InMemoryVault, clock: ManualClock
) -> None:
    manager = KeyManager(vault, clock)
    first = manager.generate("early_key")
    clock.advance_ns(5_000_000_000)
    second = manager.generate("later_key")
    assert second.record.created_utc_ns - first.record.created_utc_ns == 5_000_000_000
    assert first.record.created_utc_ns == clock.now_utc_ns() - 5_000_000_000


def test_generation_never_overwrites(known: KeyManager, vault: InMemoryVault) -> None:
    known.generate("known_key")
    before = stored_private(vault, "known_key")
    with pytest.raises(KeyExistsError, match="known_key"):
        KeyManager(vault, ManualClock(0)).generate("known_key")
    assert stored_private(vault, "known_key") == before


@pytest.mark.parametrize("entry", [private_entry, record_entry])
def test_a_half_pair_also_blocks_generation(
    manager: KeyManager, vault: InMemoryVault, entry: Callable[[str], str]
) -> None:
    vault.store(entry("half_key"), Secret(b"left-over-value"))
    with pytest.raises(KeyExistsError):
        manager.generate("half_key")
    assert vault.names() == (entry("half_key"),)


@pytest.mark.parametrize(
    "label",
    ["", "a", "A", "has space", "dot.ted", "a" * 25, "1abc", "_abc", "abc\n", "abc-def", "ключ"],
)
def test_bad_labels_are_refused_everywhere(manager: KeyManager, label: str) -> None:
    for call in (
        lambda: manager.generate(label),
        lambda: manager.record(label),
        lambda: manager.public_key_pem(label),
        lambda: manager.set_api_key_id(label, API_KEY_ID),
        lambda: manager.verify(label),
        lambda: manager.signer(label),
        lambda: manager.delete(label),
    ):
        with pytest.raises(InvalidNameError):
            call()


def test_the_longest_label_still_fits_a_target_name(
    manager: KeyManager, vault: InMemoryVault
) -> None:
    label = "a" * 24
    manager.generate(label)
    assert all(len(name) <= 41 for name in vault.names())  # EB-08, the config pattern


# -- failure handling: nothing half-made is left behind --------------------------------------


class FailingOnNthStore(InMemoryVault):
    """An in-memory vault whose n-th ``store`` raises."""

    def __init__(self, fail_on: int, error: BaseException) -> None:
        super().__init__()
        self._count = 0
        self._fail_on = fail_on
        self._error = error

    def store(self, name: str, secret: Secret) -> None:
        self._count += 1
        if self._count == self._fail_on:
            raise self._error
        super().store(name, secret)


@pytest.mark.parametrize("failing_store", [1, 2])
def test_a_failed_store_leaves_no_entry_behind(failing_store: int, clock: ManualClock) -> None:
    vault = FailingOnNthStore(failing_store, VaultUnavailableError("store failed"))
    with pytest.raises(VaultUnavailableError):
        KeyManager(vault, clock).generate("rolled_back")
    assert vault.names() == ()


def test_an_interrupt_during_generation_also_rolls_back(clock: ManualClock) -> None:
    vault = FailingOnNthStore(2, KeyboardInterrupt())
    with pytest.raises(KeyboardInterrupt):
        KeyManager(vault, clock).generate("interrupted")
    assert vault.names() == ()


def test_a_failed_read_back_rolls_back(clock: ManualClock) -> None:
    inner = InMemoryVault()
    vault = FaultyVault(inner, fail={"fetch": VaultUnavailableError("fetch failed")})
    with pytest.raises(VaultUnavailableError):
        KeyManager(vault, clock).generate("no_readback")
    assert inner.names() == ()


def test_a_failing_rollback_does_not_hide_the_first_error(clock: ManualClock) -> None:
    inner = InMemoryVault()
    vault = FaultyVault(
        inner,
        fail={"fetch": VaultUnavailableError("first"), "delete": VaultUnavailableError("second")},
    )
    with pytest.raises(VaultUnavailableError, match="first"):
        KeyManager(vault, clock).generate("stuck_key")


def test_a_read_back_that_does_not_match_is_caught(clock: ManualClock) -> None:
    """A vault that returns the wrong bytes is detected at generation time."""

    class ScramblingVault(InMemoryVault):
        def fetch(self, name: str) -> Secret:
            real = super().fetch(name)
            if not name.endswith("_private"):
                return real
            return Secret(
                Ed25519PrivateKey.generate().private_bytes(
                    Encoding.DER, PrivateFormat.PKCS8, NoEncryption()
                )
            )

    vault = ScramblingVault()
    with pytest.raises(KeyMismatchError):
        KeyManager(vault, clock).generate("scrambled")
    assert vault.names() == ()


# -- listing and showing never read the private key ------------------------------------------


class RecordingVault(InMemoryVault):
    """Remembers every entry that was fetched and every entry that was tested for existence.

    The existence test matters: on the Windows Vault it reads the whole credential (SAFE-08), so a
    path that "does not load the private key" must not test the private entry either. The same
    claim is checked one level lower, at the Credential Manager backend, in ``test_private_half``.
    """

    def __init__(self) -> None:
        super().__init__()
        self.fetched: list[str] = []
        self.tested: list[str] = []

    def fetch(self, name: str) -> Secret:
        self.fetched.append(name)
        return super().fetch(name)

    def exists(self, name: str) -> bool:
        self.tested.append(name)
        return super().exists(name)


def test_listing_showing_and_setting_the_id_never_fetch_the_private_key(clock: ManualClock) -> None:
    vault = RecordingVault()
    manager = KeyManager(vault, clock)
    manager.generate("watched_key")
    vault.fetched.clear()
    vault.tested.clear()
    manager.list_keys()
    manager.record("watched_key")
    manager.public_key_pem("watched_key")
    manager.api_key_id("watched_key")
    manager.set_api_key_id("watched_key", API_KEY_ID)
    assert vault.fetched
    assert all(name.endswith("_meta") for name in vault.fetched)
    assert not any(name.endswith("_private") for name in vault.tested)


def test_generate_over_a_complete_pair_and_delete_do_not_test_the_private_entry(
    clock: ManualClock,
) -> None:
    vault = RecordingVault()
    manager = KeyManager(vault, clock)
    manager.generate("watched_key")
    vault.fetched.clear()
    vault.tested.clear()
    with pytest.raises(KeyExistsError):
        manager.generate("watched_key")
    manager.delete("watched_key")
    assert not any(name.endswith("_private") for name in vault.fetched + vault.tested)


def test_verify_and_signer_do_read_the_private_key_and_say_so(clock: ManualClock) -> None:
    vault = RecordingVault()
    manager = KeyManager(vault, clock)
    manager.generate("watched_key")
    vault.fetched.clear()
    manager.verify("watched_key")
    assert "key_watched_key_private" in vault.fetched


def test_the_list_has_one_row_per_label_with_status_and_fingerprint(manager: KeyManager) -> None:
    assert manager.list_keys() == ()
    read = manager.generate("binance_read")
    trade = manager.generate("binance_trade")
    summaries = manager.list_keys()
    assert [s.label for s in summaries] == ["binance_read", "binance_trade"]
    assert [s.status for s in summaries] == [KeyStatus.OK, KeyStatus.OK]
    assert summaries[0].fingerprint_sha256 == read.record.fingerprint_sha256
    assert summaries[1].fingerprint_sha256 == trade.record.fingerprint_sha256
    assert summaries[0].algorithm is KeyAlgorithm.ED25519
    assert summaries[0].api_key_id_set is False


def test_the_list_flags_incomplete_and_damaged_pairs(
    manager: KeyManager, vault: InMemoryVault
) -> None:
    for label in ("ok_key", "no_private", "no_record", "bad_record"):
        manager.generate(label)
    vault.delete(private_entry("no_private"))
    vault.delete(record_entry("no_record"))
    vault.store(record_entry("bad_record"), Secret(b"this is not json"))
    states = {s.label: s.status for s in manager.list_keys()}
    assert states == {
        "ok_key": KeyStatus.OK,
        "no_private": KeyStatus.MISSING_PRIVATE,
        "no_record": KeyStatus.MISSING_RECORD,
        "bad_record": KeyStatus.CORRUPT_RECORD,
    }


def test_foreign_entries_and_secrets_are_not_listed_as_keys(
    manager: KeyManager, vault: InMemoryVault
) -> None:
    vault.store("fred_api_key", Secret(b"a-data-source-key"))
    vault.store("key_", Secret(b"odd-one-out"))
    vault.store("key_x_other", Secret(b"odd-one-out"))
    assert manager.list_keys() == ()


# -- the API key id --------------------------------------------------------------------------


def test_the_api_key_id_is_stored_with_the_key_and_changes_nothing_else(
    manager: KeyManager,
) -> None:
    generated = manager.generate("binance_read")
    assert manager.api_key_id("binance_read") is None
    manager.set_api_key_id("binance_read", API_KEY_ID)
    updated = manager.record("binance_read")
    assert updated.api_key_id == API_KEY_ID
    assert manager.api_key_id("binance_read") == API_KEY_ID
    assert updated.fingerprint_sha256 == generated.record.fingerprint_sha256
    assert updated.created_utc_ns == generated.record.created_utc_ns
    assert updated.public_key_spki_der_b64 == generated.record.public_key_spki_der_b64
    assert manager.list_keys()[0].api_key_id_set is True


def test_the_api_key_id_never_appears_in_a_repr_or_in_the_listing(manager: KeyManager) -> None:
    manager.generate("binance_read")
    manager.set_api_key_id("binance_read", API_KEY_ID)
    record = manager.record("binance_read")
    assert API_KEY_ID not in repr(record)
    assert API_KEY_ID not in str(record)
    assert API_KEY_ID not in repr(manager.list_keys())


def test_the_api_key_id_can_be_replaced(manager: KeyManager) -> None:
    manager.generate("binance_read")
    manager.set_api_key_id("binance_read", API_KEY_ID)
    other = "Zz9" * 21 + "q"
    manager.set_api_key_id("binance_read", other)
    assert manager.api_key_id("binance_read") == other


@pytest.mark.parametrize(
    "bad",
    [
        "",
        "short",
        "a" * 15,
        "a" * 129,
        "has space " + "a" * 20,
        "a" * 20 + "\n",
        "ключ" * 8,
        "a" * 20 + "!",
        "a" * 20 + "==",
    ],
)
def test_a_malformed_api_key_id_is_refused_and_not_echoed(manager: KeyManager, bad: str) -> None:
    manager.generate("binance_read")
    with pytest.raises(InvalidApiKeyIdError) as caught:
        manager.set_api_key_id("binance_read", bad)
    if bad:
        assert bad not in str(caught.value)
    assert manager.api_key_id("binance_read") is None


def test_the_bounds_of_the_api_key_id(manager: KeyManager) -> None:
    manager.generate("binance_read")
    manager.set_api_key_id("binance_read", "a" * 16)
    manager.set_api_key_id("binance_read", "a" * 128)
    manager.set_api_key_id("binance_read", "a-b_" * 8)


def test_setting_an_id_for_a_label_without_a_record_is_refused(manager: KeyManager) -> None:
    with pytest.raises(KeyNotFoundError):
        manager.set_api_key_id("missing_key", API_KEY_ID)


def test_setting_an_id_does_not_look_at_the_private_half_so_a_half_made_pair_is_caught_later(
    manager: KeyManager, vault: InMemoryVault
) -> None:
    """SAFE-08: ``set_api_key_id`` used to test the private entry, which loads it on Windows.

    The id of a pair that has lost its private half is therefore stored (it is public record data),
    and the pair is refused where the private key is needed: ``verify`` and ``signer`` raise, and
    the listing shows ``MISSING_PRIVATE`` with the "do not use it" warning.
    """
    manager.generate("half_key")
    vault.delete(private_entry("half_key"))
    manager.set_api_key_id("half_key", API_KEY_ID)
    assert manager.api_key_id("half_key") == API_KEY_ID
    assert [s.status for s in manager.list_keys()] == [KeyStatus.MISSING_PRIVATE]
    with pytest.raises(KeyNotFoundError, match="private"):
        manager.verify("half_key")
    with pytest.raises(KeyNotFoundError, match="private"):
        manager.signer("half_key")


# -- verify, signer, corruption ---------------------------------------------------------------


def test_verify_accepts_a_matching_pair(manager: KeyManager) -> None:
    manager.generate("binance_read")
    manager.verify("binance_read")


def test_verify_detects_a_private_key_from_another_pair(
    manager: KeyManager, vault: InMemoryVault
) -> None:
    manager.generate("first_key")
    manager.generate("second_key")
    vault.store(private_entry("first_key"), Secret(stored_private(vault, "second_key")))
    with pytest.raises(KeyMismatchError):
        manager.verify("first_key")
    with pytest.raises(KeyMismatchError):
        manager.signer("first_key")


@pytest.mark.parametrize(
    "garbage",
    [b"not a key at all", b"\x30\x00", secrets.token_bytes(48)],
    ids=("plaintext", "truncated-der", "random-48-bytes"),
)
def test_verify_detects_an_unreadable_private_key(
    manager: KeyManager, vault: InMemoryVault, garbage: bytes
) -> None:
    manager.generate("binance_read")
    vault.store(private_entry("binance_read"), Secret(garbage))
    with pytest.raises(KeyMismatchError) as caught:
        manager.verify("binance_read")
    assert garbage.hex() not in str(caught.value)


def test_verify_detects_a_private_key_of_another_algorithm(
    manager: KeyManager, vault: InMemoryVault
) -> None:
    manager.generate("binance_read")
    rsa_der = rsa.generate_private_key(public_exponent=65537, key_size=2048).private_bytes(
        Encoding.DER, PrivateFormat.PKCS8, NoEncryption()
    )
    vault.store(private_entry("binance_read"), Secret(rsa_der))
    with pytest.raises(KeyMismatchError, match="not an Ed25519 key"):
        manager.verify("binance_read")


def test_verify_reports_a_missing_half(manager: KeyManager, vault: InMemoryVault) -> None:
    manager.generate("binance_read")
    vault.delete(private_entry("binance_read"))
    with pytest.raises(KeyNotFoundError):
        manager.verify("binance_read")
    manager.generate("other_key")
    vault.delete(record_entry("other_key"))
    with pytest.raises(KeyNotFoundError):
        manager.verify("other_key")


def test_the_signer_signs_what_the_public_key_verifies(known: KeyManager) -> None:
    generated = known.generate("known_key")
    signer = known.signer("known_key")
    assert signer.sign(b"") == RFC_SIGNATURE_OF_EMPTY
    message = canary().encode()
    signature = signer.sign(message)
    assert len(signature) == 64
    public = load_pem_public_key(generated.public_key_pem.encode())
    assert isinstance(public, Ed25519PublicKey)
    public.verify(signature, message)
    with pytest.raises(InvalidSignature):
        public.verify(signature, message + b"x")
    assert signer.fingerprint_sha256 == EXPECTED_FINGERPRINT
    assert signer.public_key_pem == EXPECTED_PEM


def test_the_signer_never_shows_the_key(known: KeyManager) -> None:
    known.generate("known_key")
    signer = known.signer("known_key")
    shown = repr(signer) + str(signer)
    assert RFC_SEED.hex() not in shown
    assert base64.b64encode(RFC_SEED).decode() not in shown
    assert "known_key" in shown
    assert not hasattr(signer, "__dict__")


@pytest.mark.parametrize(
    "damage",
    [
        lambda _text: "{ not json",
        lambda text: json.dumps({**json.loads(text), "label": "other_label"}),
        lambda text: json.dumps({**json.loads(text), "fingerprint_sha256": "0" * 64}),
        lambda text: json.dumps({**json.loads(text), "extra": 1}),
        lambda text: json.dumps({**json.loads(text), "schema_version": 2}),
        lambda text: json.dumps({**json.loads(text), "algorithm": "rsa"}),
        lambda text: json.dumps({**json.loads(text), "created_utc_ns": -1}),
        lambda text: json.dumps({**json.loads(text), "public_key_spki_der_b64": "@@@"}),
        lambda text: json.dumps({**json.loads(text), "api_key_id": "has space in it......"}),
        lambda _text: "",
    ],
    ids=[
        "not-json",
        "label-swapped",
        "fingerprint-forged",
        "extra-field",
        "schema-2",
        "other-algorithm",
        "negative-time",
        "bad-base64",
        "bad-api-key-id",
        "empty",
    ],
)
def test_a_damaged_record_is_corrupt_and_the_message_does_not_echo_it(
    manager: KeyManager, vault: InMemoryVault, damage: Callable[[str], str]
) -> None:
    manager.generate("binance_read")
    with vault.fetch(record_entry("binance_read")) as stored:
        original = stored.reveal().decode()
    damaged = damage(original)
    if damaged:
        vault.store(record_entry("binance_read"), Secret.from_text(damaged))
    else:
        vault.delete(record_entry("binance_read"))
    expected = KeyRecordCorruptError if damaged else KeyNotFoundError
    with pytest.raises(expected) as caught:
        manager.record("binance_read")
    assert "{" not in str(caught.value)


def test_a_record_that_is_not_an_ed25519_key_is_corrupt() -> None:
    rsa_public = (
        rsa.generate_private_key(public_exponent=65537, key_size=2048)
        .public_key()
        .public_bytes(Encoding.DER, PublicFormat.SubjectPublicKeyInfo)
    )
    with pytest.raises(KeyRecordCorruptError, match="not an Ed25519"):
        public_key_pem(rsa_public)
    with pytest.raises(KeyRecordCorruptError):
        public_key_pem(b"junk")


# -- deleting ---------------------------------------------------------------------------------


def test_delete_removes_both_halves(manager: KeyManager, vault: InMemoryVault) -> None:
    manager.generate("binance_read")
    manager.generate("binance_trade")
    assert manager.delete("binance_read") is True
    assert vault.names() == ("key_binance_trade_meta", "key_binance_trade_private")
    assert manager.delete("binance_read") is False
    with pytest.raises(KeyNotFoundError):
        manager.record("binance_read")


def test_delete_removes_a_half_pair_too(manager: KeyManager, vault: InMemoryVault) -> None:
    manager.generate("binance_read")
    vault.delete(record_entry("binance_read"))
    assert manager.delete("binance_read") is True
    assert vault.names() == ()


# -- the observer ------------------------------------------------------------------------------


def test_the_observer_sees_the_private_key_before_it_is_stored(clock: ManualClock) -> None:
    seen: list[bytes] = []
    order: list[str] = []

    class OrderedVault(InMemoryVault):
        def store(self, name: str, secret: Secret) -> None:
            order.append(f"store:{name}")
            super().store(name, secret)

    def observe(secret: Secret) -> None:
        order.append("observe")
        seen.append(secret.reveal())

    vault = OrderedVault()
    KeyManager(vault, clock, key_source=rfc_key, secret_observer=observe).generate("known_key")
    assert order[0] == "observe"
    assert len(seen) == 1
    loaded = load_der_private_key(seen[0], password=None)
    assert isinstance(loaded, Ed25519PrivateKey)
    assert loaded.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw) == RFC_PUBLIC


def test_a_masker_used_as_observer_masks_every_rendering_of_the_private_key(
    vault: InMemoryVault, clock: ManualClock
) -> None:
    masker = Masker()
    KeyManager(vault, clock, key_source=rfc_key, secret_observer=masker.add).generate("known_key")
    der = stored_private(vault, "known_key")
    for rendering in (base64.b64encode(der).decode(), der.hex(), der.hex().upper()):
        assert masker.mask(f"leaked: {rendering}") == "leaked: ***"
