"""Real isolated-vault key custody; RFC8032/8410 literals are public test data."""

import base64
import copy
import hashlib
import hmac
import json
import logging
import pickle
from typing import cast

import pytest
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from cryptography.hazmat.primitives.asymmetric.rsa import RSAPublicKey
from cryptography.hazmat.primitives.serialization import load_pem_public_key

from tests.safebox.vault.test_writer_runtime import World, world
from trader_safebox.vault import keys as owner
from trader_safebox.vault.errors import (
    KeyExistsError,
    KeyMismatchError,
    KeyRecordCorruptError,
    VaultCommitUncertainError,
    VaultGenerationChangedError,
)
from trader_safebox.vault.filevault import CommitReceipt, FileVault
from trader_safebox.vault.keys import KeyAlgorithm, KeyManager
from trader_safebox.vault.secret import Secret

__all__ = ("world",)
API_ID = "Ab1" * 21 + "x"
SEED = bytes.fromhex("9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60")
PUBLIC = bytes.fromhex("d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a")
PRIVATE_DER = bytes.fromhex("302e020100300506032b657004220420") + SEED
PUBLIC_DER = bytes.fromhex("302a300506032b6570032100") + PUBLIC
FINGERPRINT = "06e3fd8fda29bb60ab59557de61edb0aecdb231134be30e75b455f8e1b792fa9"
EMPTY_SIGNATURE = (
    "e5564300c360ac729086e2cc806e828a84877f1eb8e5d974d873e065224901555f"
    "b8821590a33bacc61e39701cf9b46bd25bf5f0595bbe24655141438e7a100b"
)


def known(world: World, monkeypatch: pytest.MonkeyPatch) -> KeyManager:
    monkeypatch.setattr(owner, "_new_private", lambda _: (PRIVATE_DER, PUBLIC_DER))
    return KeyManager(world.vault, world.clock)


def test_ed25519_rfc8032_known_answer_and_public_spki(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    manager = known(world, monkeypatch)
    start = world.vault.generation()
    public = manager.generate("binance")
    assert public.generation == start + 1
    assert public.fingerprint_sha256 == FINGERPRINT
    assert public.public_key_pem == (
        "-----BEGIN PUBLIC KEY-----\n"
        "MCowBQYDK2VwAyEA11qYAYKxCrfVS/7TyWQHOg7hcvPapiMlrwIaaPcHURo=\n"
        "-----END PUBLIC KEY-----\n"
    )
    assert world.fetch("key_binance_private") == PRIVATE_DER
    record = json.loads(world.fetch("key_binance_meta"))
    assert tuple(record) == (
        "schema_version",
        "label",
        "algorithm",
        "public_key_spki_der_b64",
        "fingerprint_sha256",
        "created_utc_ns",
        "api_key_id",
    )
    assert record["created_utc_ns"] == 100
    assert record["public_key_spki_der_b64"] == base64.b64encode(PUBLIC_DER).decode()
    manager.set_api_key_id("binance", API_ID)
    key = manager.signer("binance")
    try:
        assert key.sign(b"").hex() == EMPTY_SIGNATURE
        assert key.api_key_id == API_ID
    finally:
        key.close()


@pytest.mark.parametrize("algorithm", [KeyAlgorithm.ED25519, KeyAlgorithm.RSA_2048])
def test_real_generation_and_standard_public_verifier(
    world: World, algorithm: KeyAlgorithm
) -> None:
    manager = KeyManager(world.vault, world.clock)
    result = manager.generate("venue", algorithm)
    key = manager.signer("venue")
    try:
        signature = key.sign(b"SI4-public-test-message")
        public = load_pem_public_key(result.public_key_pem.encode())
        if algorithm is KeyAlgorithm.ED25519:
            assert isinstance(public, Ed25519PublicKey)
            public.verify(signature, b"SI4-public-test-message")
        else:
            assert isinstance(public, RSAPublicKey)
            public.verify(
                signature, b"SI4-public-test-message", padding.PKCS1v15(), hashes.SHA256()
            )
        assert key.algorithm is algorithm
    finally:
        key.close()


def test_next_activation_is_one_real_generation_and_removes_both_next_entries(world: World) -> None:
    manager = KeyManager(world.vault, world.clock)
    old = manager.generate("venue")
    new = manager.generate("venue", staged=True)
    manager.set_api_key_id("venue", API_ID, staged=True)
    before = world.vault.generation()
    result = manager.activate_next("venue", expected_generation=before)
    assert result.generation == before + 1
    assert result.fingerprint_sha256 == new.fingerprint_sha256 != old.fingerprint_sha256
    assert world.vault.names() == ("key_venue_meta", "key_venue_private")
    key = manager.signer("venue")
    try:
        assert key.api_key_id == API_ID
        verifier = load_pem_public_key(new.public_key_pem.encode())
        assert isinstance(verifier, Ed25519PublicKey)
        verifier.verify(key.sign(b"after-swap"), b"after-swap")
    finally:
        key.close()


def test_stale_activation_leaves_active_and_next_bytes_unchanged(world: World) -> None:
    manager = KeyManager(world.vault, world.clock)
    manager.generate("venue")
    manager.generate("venue", staged=True)
    before = (world.directory / "vault.tv1").read_bytes()
    with pytest.raises(VaultGenerationChangedError, match="GENERATION_CHANGED"):
        manager.activate_next("venue", expected_generation=world.vault.generation() - 1)
    assert (world.directory / "vault.tv1").read_bytes() == before
    assert len(world.vault.names()) == 4


def test_generation_race_uses_actual_batch_cas_and_wipes_owned_material(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    manager = known(world, monkeypatch)
    native = world.vault.batch
    observed: list[Secret] = []

    def race(
        self: FileVault,
        expected_generation: int,
        *,
        stores: tuple[tuple[str, Secret], ...],
        deletes: tuple[str, ...],
    ) -> CommitReceipt:
        assert self is world.vault
        observed.extend(value for _, value in stores)
        world.store("concurrent", b"public-race")
        return native(expected_generation, stores=stores, deletes=deletes)

    monkeypatch.setattr(FileVault, "batch", race)
    with pytest.raises(VaultGenerationChangedError):
        manager.generate("venue")
    assert observed
    assert all(value.is_wiped for value in observed)
    assert world.vault.names() == ("concurrent",)


def test_partial_existing_pair_never_overwrites_or_compensates(world: World) -> None:
    world.store("key_venue_private", b"old-public-synthetic")
    manager = KeyManager(world.vault, world.clock)
    before = (world.directory / "vault.tv1").read_bytes()
    with pytest.raises(KeyExistsError):
        manager.generate("venue")
    assert (world.directory / "vault.tv1").read_bytes() == before


def test_native_private_public_mismatch_is_refused(world: World) -> None:
    manager = KeyManager(world.vault, world.clock)
    manager.generate("venue")
    manager.generate("venue", staged=True)
    key = manager.signer("venue")
    assert key.sign(b"positive")
    key.close()
    world.store("key_venue_private", world.fetch("key_venue_private_next"))
    with pytest.raises(KeyMismatchError, match="key operation refused"):
        manager.signer("venue")


@pytest.mark.parametrize(
    "raw",
    [b"{}", b"[]", b'{"schema_version":1,"schema_version":1}', b'{"algorithm":NaN}', b"x" * 16385],
)
def test_malformed_native_record_never_becomes_key(world: World, raw: bytes) -> None:
    world.store("key_venue_meta", raw)
    with pytest.raises(KeyRecordCorruptError, match="key record refused"):
        KeyManager(world.vault, world.clock).public_key("venue")


@pytest.mark.parametrize("value", [True, "ed25519", None])
def test_algorithm_requires_native_enum_before_publication(world: World, value: object) -> None:
    before = (world.directory / "vault.tv1").read_bytes()
    with pytest.raises(KeyMismatchError):
        KeyManager(world.vault, world.clock).generate("venue", cast("KeyAlgorithm", value))
    assert (world.directory / "vault.tv1").read_bytes() == before


def test_maximum_label_next_slot_and_hmac_vault_loader(world: World) -> None:
    label = "a" * 24
    manager = KeyManager(world.vault, world.clock)
    manager.generate(label, staged=True)
    assert f"key_{label}_private_next" in world.vault.names()
    world.store("key_okx_keyid", b"public-key-id")
    world.store("key_okx_secret", b"public-HMAC-test-material")
    world.store("key_okx_passphrase", b"public-test-passphrase")
    key = manager.hmac_signer("okx", require_passphrase=True)
    assert key.api_key_id == "public-key-id"
    assert key.passphrase() == "public-test-passphrase"
    assert len(key.sign(b"hello")) == 32
    key.close()


def test_published_but_uncertain_generation_is_never_compensating_deleted(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    manager = KeyManager(world.vault, world.clock)
    native = world.vault.batch

    def published_uncertain(
        self: FileVault,
        expected_generation: int,
        *,
        stores: tuple[tuple[str, Secret], ...],
        deletes: tuple[str, ...],
    ) -> CommitReceipt:
        assert self is world.vault
        native(expected_generation, stores=stores, deletes=deletes)
        raise VaultCommitUncertainError

    monkeypatch.setattr(FileVault, "batch", published_uncertain)
    with pytest.raises(VaultCommitUncertainError):
        manager.generate("venue")
    assert world.vault.names() == ("key_venue_meta", "key_venue_private")
    # This tests the consumer response to a native uncertainty signal. It does
    # not claim a real fsync fault or physical-power-loss qualification.


def test_kraken_base64_is_decoded_only_inside_vault_holder(world: World) -> None:

    world.store("key_kraken_keyid", b"public-kraken-key")
    world.store("key_kraken_secret", base64.b64encode(b"public-decoded-test-key"))
    key = KeyManager(world.vault, world.clock).hmac_signer("kraken", base64_secret=True)
    assert (
        key.sign(b"message", sha512=True)
        == hmac.new(b"public-decoded-test-key", b"message", hashlib.sha512).digest()
    )
    key.close()


def test_frozen_native_record_is_revalidated_before_signing(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    manager = known(world, monkeypatch)
    manager.generate("venue")
    key = manager.signer("venue")
    assert key.sign(b"").hex() == EMPTY_SIGNATURE
    object.__setattr__(key._record, "schema_version", True)
    with pytest.raises(KeyRecordCorruptError, match="key record refused"):
        key.sign(b"")
    key.close()


def test_native_signing_key_never_renders_logs_copies_or_pickles_public_fixture(
    world: World, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    manager = known(world, monkeypatch)
    manager.generate("binance")
    key = manager.signer("binance")
    assert type(key) is owner.SigningKey
    try:
        assert repr(key) == str(key) == format(key, "anything") == "***"
        caplog.clear()
        logger = logging.getLogger("si4.public-rfc-signing-key")
        with caplog.at_level(logging.INFO, logger=logger.name):
            logger.info("key=%r", key)
            logger.info("key=%s", key)
            logger.info("key=%s", f"{key}")
        messages = [record.getMessage() for record in caplog.records]
        assert messages == ["key=***", "key=***", "key=***"]
        rendered = "\n".join(messages)
        for canary in (
            PRIVATE_DER.hex(),
            SEED.hex(),
            base64.b64encode(PRIVATE_DER).decode("ascii"),
            repr(PRIVATE_DER),
        ):
            assert canary not in rendered
        for action in (copy.copy, copy.deepcopy, pickle.dumps):
            with pytest.raises(TypeError):
                action(key)
    finally:
        key.close()
    assert key._private.is_wiped
    assert repr(key) == str(key) == "***"
    with pytest.raises(KeyMismatchError, match="key operation refused") as error:
        key.sign(b"public-message")
    assert error.value.__context__ is None
    assert PRIVATE_DER.hex() not in str(error.value)
