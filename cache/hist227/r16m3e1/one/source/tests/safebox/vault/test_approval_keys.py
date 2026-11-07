"""SI4 approval identity in a real isolated vault; RFC8032 fixtures are public DATA."""

import base64
import copy
import json
import logging
import pickle
from collections.abc import Callable

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from cryptography.hazmat.primitives.serialization import load_pem_public_key

from tests.safebox.vault.test_keys import EMPTY_SIGNATURE, FINGERPRINT, PRIVATE_DER, known
from tests.safebox.vault.test_writer_runtime import World, world
from trader_safebox.approve.keys import ApprovalKeyProducer
from trader_safebox.vault.errors import (
    KeyExistsError,
    KeyMismatchError,
    KeyNotFoundError,
    KeyRecordCorruptError,
    SecretNotFoundError,
    VaultCommitUncertainError,
    VaultError,
    VaultGenerationChangedError,
)
from trader_safebox.vault.filevault import CommitReceipt, FileVault
from trader_safebox.vault.keys import GeneratedKey, KeyAlgorithm, KeyManager, SigningKey
from trader_safebox.vault.secret import Secret

__all__ = ("world",)
_LABEL = "approval"
_PRIVATE = "key_approval_private"
_META = "key_approval_meta"


def refusal(action: Callable[[], object]) -> VaultError | None:
    """Only project public refusals become DATA; unrelated errors still propagate."""
    try:
        action()
    except VaultError as error:
        return error
    return None


def observe_signers(monkeypatch: pytest.MonkeyPatch) -> list[SigningKey]:
    native = KeyManager.signer
    observed: list[SigningKey] = []

    def capture(manager: KeyManager, label: str, *, staged: bool = False) -> SigningKey:
        key = native(manager, label, staged=staged)
        observed.append(key)
        return key

    monkeypatch.setattr(KeyManager, "signer", capture)
    return observed


def assert_wiped(keys: list[SigningKey]) -> None:
    assert keys
    assert all(key._private.is_wiped for key in keys)
    assert all(not any(key._private._buffer) for key in keys)


def close_all(keys: list[SigningKey]) -> None:
    for key in keys:
        key.close()


def test_explicit_create_persists_fixed_ed25519_identity_across_reopen(world: World) -> None:
    producer = ApprovalKeyProducer(KeyManager(world.vault, world.clock))
    generation = world.vault.generation()
    public = producer.create()
    assert public.label == _LABEL
    assert public.algorithm is KeyAlgorithm.ED25519
    assert public.generation == generation + 1
    assert world.vault.names() == (_META, _PRIVATE)
    reopened = ApprovalKeyProducer(KeyManager(world.reopen(), world.clock))
    assert reopened.public_key() == public
    verifier = load_pem_public_key(public.public_key_pem.encode("ascii"))
    assert isinstance(verifier, Ed25519PublicKey)
    verifier.verify(reopened.sign(b"SYNTHETIC-APPROVAL-STATEMENT"), b"SYNTHETIC-APPROVAL-STATEMENT")
    assert world.vault.generation() == public.generation


def test_public_rfc8032_fixture_reaches_fixed_producer_without_private_export(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    producer = ApprovalKeyProducer(known(world, monkeypatch))
    public = producer.create()
    assert public.label == _LABEL
    assert public.algorithm is KeyAlgorithm.ED25519
    assert public.fingerprint_sha256 == FINGERPRINT
    assert producer.sign(b"").hex() == EMPTY_SIGNATURE
    assert producer.public_key() == public
    assert not hasattr(public, "private")
    assert not hasattr(public, "private_key")


@pytest.mark.parametrize("operation", ["read", "sign"])
def test_missing_identity_read_or_sign_never_generates(world: World, operation: str) -> None:
    producer = ApprovalKeyProducer(KeyManager(world.vault, world.clock))
    before = (world.directory / "vault.tv1").read_bytes()
    action = producer.public_key if operation == "read" else lambda: producer.sign(b"PUBLIC")
    error = refusal(action)
    assert isinstance(error, KeyNotFoundError)
    assert (world.directory / "vault.tv1").read_bytes() == before
    assert world.vault.names() == ()


@pytest.mark.parametrize("remaining", ["both", "private", "meta"])
def test_existing_or_partial_identity_refuses_create_without_overwrite(
    world: World, remaining: str
) -> None:
    producer = ApprovalKeyProducer(KeyManager(world.vault, world.clock))
    producer.create()
    if remaining == "private":
        world.vault.delete(_META)
    elif remaining == "meta":
        world.vault.delete(_PRIVATE)
    before = (world.directory / "vault.tv1").read_bytes()
    error = refusal(producer.create)
    assert isinstance(error, KeyExistsError)
    assert (world.directory / "vault.tv1").read_bytes() == before


@pytest.mark.parametrize("missing", ["private", "meta"])
def test_partial_identity_read_and_sign_refuse_without_regeneration(
    world: World, missing: str
) -> None:
    producer = ApprovalKeyProducer(KeyManager(world.vault, world.clock))
    producer.create()
    world.vault.delete(_PRIVATE if missing == "private" else _META)
    before = (world.directory / "vault.tv1").read_bytes()
    expected = SecretNotFoundError if missing == "private" else KeyNotFoundError
    for action in (producer.public_key, lambda: producer.sign(b"PUBLIC")):
        error = refusal(action)
        assert isinstance(error, expected)
        assert (world.directory / "vault.tv1").read_bytes() == before


def test_corrupt_identity_is_refused_without_repair_or_regeneration(world: World) -> None:
    producer = ApprovalKeyProducer(KeyManager(world.vault, world.clock))
    producer.create()
    world.store(_META, b"SYNTHETIC-MALFORMED-PUBLIC-METADATA")
    before = (world.directory / "vault.tv1").read_bytes()
    for action in (producer.public_key, lambda: producer.sign(b"PUBLIC")):
        error = refusal(action)
        assert isinstance(error, KeyRecordCorruptError)
        assert (world.directory / "vault.tv1").read_bytes() == before


def test_non_ed25519_role_refuses_and_wipes_actual_borrowed_holder(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    manager = KeyManager(world.vault, world.clock)
    manager.generate(_LABEL, KeyAlgorithm.RSA_2048)
    producer = ApprovalKeyProducer(manager)
    observed = observe_signers(monkeypatch)
    before = (world.directory / "vault.tv1").read_bytes()
    try:
        for action in (producer.public_key, lambda: producer.sign(b"PUBLIC")):
            assert isinstance(refusal(action), KeyMismatchError)
        assert len(observed) == 2
        assert_wiped(observed)
        assert (world.directory / "vault.tv1").read_bytes() == before
    finally:
        close_all(observed)


def test_create_cas_race_never_retries_or_publishes_an_approval_pair(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    producer = ApprovalKeyProducer(known(world, monkeypatch))
    native = FileVault.batch
    calls: list[int] = []
    owned: list[Secret] = []

    def race(
        vault: FileVault,
        expected_generation: int,
        *,
        stores: tuple[tuple[str, Secret], ...],
        deletes: tuple[str, ...],
    ) -> CommitReceipt:
        calls.append(expected_generation)
        owned.extend(value for _, value in stores)
        with Secret(b"SYNTHETIC-CAS-WINNER") as winner:
            native(vault, expected_generation, stores=(("winner", winner),), deletes=())
        return native(vault, expected_generation, stores=stores, deletes=deletes)

    monkeypatch.setattr(FileVault, "batch", race)
    error = refusal(producer.create)
    assert isinstance(error, VaultGenerationChangedError)
    assert len(calls) == 1
    assert world.vault.names() == ("winner",)
    assert owned
    assert all(value.is_wiped for value in owned)
    assert all(not any(value._buffer) for value in owned)


def test_uncertain_publication_is_not_retried_or_compensating_deleted(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    producer = ApprovalKeyProducer(known(world, monkeypatch))
    native = FileVault.batch
    calls: list[int] = []

    def uncertain(
        vault: FileVault,
        expected_generation: int,
        *,
        stores: tuple[tuple[str, Secret], ...],
        deletes: tuple[str, ...],
    ) -> CommitReceipt:
        calls.append(expected_generation)
        native(vault, expected_generation, stores=stores, deletes=deletes)
        raise VaultCommitUncertainError

    monkeypatch.setattr(FileVault, "batch", uncertain)
    error = refusal(producer.create)
    assert isinstance(error, VaultCommitUncertainError)
    assert len(calls) == 1
    assert world.vault.names() == (_META, _PRIVATE)
    assert producer.public_key().fingerprint_sha256 == FINGERPRINT
    assert producer.sign(b"").hex() == EMPTY_SIGNATURE


def test_public_identity_race_is_bound_to_the_actual_opened_signer(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    with monkeypatch.context() as public_fixture:
        manager = known(world, public_fixture)
        producer = ApprovalKeyProducer(manager)
        producer.create()
    alternate = manager.generate("other")
    replacement = json.loads(world.fetch("key_other_meta"))
    replacement["label"] = _LABEL
    replacement_bytes = json.dumps(replacement, separators=(",", ":")).encode("ascii")
    original_metadata = world.fetch(_META)
    public_native = KeyManager.public_key
    observed = observe_signers(monkeypatch)

    def raced(manager: KeyManager, label: str, *, staged: bool = False) -> GeneratedKey:
        world.store(_META, replacement_bytes)
        return public_native(manager, label, staged=staged)

    monkeypatch.setattr(KeyManager, "public_key", raced)
    try:
        error = refusal(producer.public_key)
        assert isinstance(error, KeyMismatchError)
        assert alternate.fingerprint_sha256 != FINGERPRINT
        assert len(observed) == 1
        assert_wiped(observed)
    finally:
        close_all(observed)
        world.store(_META, original_metadata)


def test_successful_read_and_sign_wipe_each_actual_borrowed_signer(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    producer = ApprovalKeyProducer(known(world, monkeypatch))
    producer.create()
    observed = observe_signers(monkeypatch)
    try:
        assert producer.public_key().fingerprint_sha256 == FINGERPRINT
        assert producer.sign(b"").hex() == EMPTY_SIGNATURE
        assert len(observed) == 2
        assert_wiped(observed)
    finally:
        close_all(observed)


def test_signing_interruption_still_wipes_actual_borrowed_signer(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    producer = ApprovalKeyProducer(known(world, monkeypatch))
    producer.create()
    observed = observe_signers(monkeypatch)

    def interrupted(key: SigningKey, message: bytes) -> bytes:
        del key, message
        raise KeyboardInterrupt

    monkeypatch.setattr(SigningKey, "sign", interrupted)
    try:
        with pytest.raises(KeyboardInterrupt):
            producer.sign(b"SYNTHETIC-INTERRUPTION")
        assert len(observed) == 1
        assert_wiped(observed)
    finally:
        close_all(observed)


def test_rendering_copy_and_pickle_never_export_public_fixture_material(
    world: World, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    producer = ApprovalKeyProducer(known(world, monkeypatch))
    producer.create()
    assert repr(producer) == str(producer) == format(producer) == "***"
    logging.getLogger("approval.public.fixture").warning("%r %s %s", producer, producer, producer)
    rendered = "\n".join(record.getMessage() for record in caplog.records)
    assert PRIVATE_DER.hex() not in rendered
    assert base64.b64encode(PRIVATE_DER).decode("ascii") not in rendered
    for action in (
        lambda: copy.copy(producer),
        lambda: copy.deepcopy(producer),
        lambda: pickle.dumps(producer),
    ):
        error = None
        try:
            action()
        except TypeError as observed:
            error = observed
        assert error is not None
        assert str(error) == "approval key producer cannot be copied or pickled"
