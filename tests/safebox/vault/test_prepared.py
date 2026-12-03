"""Prepared-key lifetime over native synthetic vault/intake fixtures, not MV22 acceptance.

These cases check only the first read-only candidate facet. They do not provide
paired HUMAN authority, privateStream readiness, an activation/unswap transaction,
a full connect-time private check or a send/admission budget. Original custody
inventory remains authoritative, including truthful UNKNOWN after staged writes.
All key material belongs to the original declared public test fixtures or the
test's own temporary FileVault. No real vault, credentials or provider is read.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, cast

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from cryptography.hazmat.primitives.serialization import load_pem_public_key

from tests.safebox.vault.test_intake import DEVICE, MESSAGE, VECTORS, session
from tests.safebox.vault.test_writer_runtime import world
from trader_safebox.gate.senders import VaultKeys
from trader_safebox.vault import prepared as prepared_owner
from trader_safebox.vault.errors import KeyMismatchError
from trader_safebox.vault.intake import IntakeRefusedError, SealedIntake
from trader_safebox.vault.keys import HmacSigningKey, KeyManager, SigningKey
from trader_safebox.vault.prepared import PreparedKeySource
from trader_safebox.vault.secret import Secret
from trader_safebox.wire import Venue

if TYPE_CHECKING:
    from tests.safebox.vault.test_writer_runtime import World
    from trader_safebox.gate.senders import KeySource

__all__ = ("world",)
_ACTIVE_API_ID = "public-active-binance-id"
_STAGED_API_ID = "public-staged-binance-id"
_READ_CHECK = b"DECLARED_PREPARED_READ_CHECK"


def _verifier(pem: str) -> Ed25519PublicKey:
    public = load_pem_public_key(pem.encode("ascii"))
    assert isinstance(public, Ed25519PublicKey)
    return public


def _active(world: World) -> tuple[KeyManager, VaultKeys, SigningKey, Ed25519PublicKey]:
    manager = KeyManager(world.vault, world.clock)
    public = manager.generate("binance")
    manager.set_api_key_id("binance", _ACTIVE_API_ID)
    keys = VaultKeys(manager)
    holder = keys.key(Venue.BINANCE)
    assert isinstance(holder, SigningKey)
    assert holder.load_generation == world.vault.generation()
    return manager, keys, holder, _verifier(public.public_key_pem)


def _staged(manager: KeyManager) -> Ed25519PublicKey:
    public = manager.generate("binance", staged=True)
    manager.set_api_key_id("binance", _STAGED_API_ID, staged=True)
    return _verifier(public.public_key_pem)


def test_staged_private_pair_is_loaded_without_replacing_the_active_key(world: World) -> None:
    manager, keys, active, active_public = _active(world)
    loaded_generation = active.load_generation
    candidate: PreparedKeySource | None = None
    try:
        staged_public = _staged(manager)
        generation = world.vault.generation()
        names = world.vault.names()
        inventory = dict(keys.custody_inventory())
        assert inventory["BINANCE"] == "UNKNOWN"
        candidate = keys.prepare_staged(Venue.BINANCE)
        assert candidate is not None
        source: KeySource = candidate
        holder = source.key(Venue.BINANCE)
        assert isinstance(holder, SigningKey)
        assert holder.api_key_id == _STAGED_API_ID
        assert holder.load_generation == generation
        staged_public.verify(holder.sign(_READ_CHECK), _READ_CHECK)
        assert source.key(Venue.BYBIT) is None
        assert source.key(Venue.OKX) is None
        assert source.key(Venue.KRAKEN) is None
        assert active.api_key_id == _ACTIVE_API_ID
        active_public.verify(active.sign(_READ_CHECK), _READ_CHECK)
        assert active.load_generation == loaded_generation
        assert world.vault.generation() == generation
        assert world.vault.names() == names
        assert dict(keys.custody_inventory()) == inventory
        candidate.close()
        candidate.close()
        closed_holder: SigningKey = holder
        assert closed_holder.load_generation is None
        assert holder._private.is_wiped
        assert candidate.key(Venue.BINANCE) is None
        with pytest.raises(KeyMismatchError):
            holder.sign(_READ_CHECK)
        active_public.verify(active.sign(_READ_CHECK), _READ_CHECK)
        assert active.load_generation == loaded_generation
        assert keys.key(Venue.BINANCE) is not None
        assert world.vault.generation() == generation
        assert world.vault.names() == names
        assert dict(keys.custody_inventory()) == inventory
    finally:
        if candidate is not None:
            candidate.close()
        keys.drop(Venue.BINANCE)


def test_missing_api_id_closes_the_actual_successfully_loaded_staged_holder(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    manager, keys, active, active_public = _active(world)
    loaded: list[SigningKey] = []
    original = KeyManager.signer

    def observe(self: KeyManager, label: str, *, staged: bool = False) -> SigningKey:
        holder = original(self, label, staged=staged)
        loaded.append(holder)
        return holder

    try:
        manager.generate("binance", staged=True)
        generation = world.vault.generation()
        names = world.vault.names()
        monkeypatch.setattr(KeyManager, "signer", observe)
        assert keys.prepare_staged(Venue.BINANCE) is None
        assert len(loaded) == 1
        assert loaded[0]._private.is_wiped
        assert loaded[0].load_generation is None
        with pytest.raises(KeyMismatchError):
            loaded[0].sign(_READ_CHECK)
        active_public.verify(active.sign(_READ_CHECK), _READ_CHECK)
        assert world.vault.generation() == generation
        assert world.vault.names() == names
        assert keys.custody_inventory()["BINANCE"] == "UNKNOWN"
    finally:
        keys.drop(Venue.BINANCE)


def test_valid_but_wrong_private_pair_is_refused_by_original_manager_and_wiped(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    manager, keys, active, active_public = _active(world)
    wiped: list[Secret] = []
    original_wipe = Secret.wipe

    def observe_wipe(self: Secret) -> None:
        original_wipe(self)
        wiped.append(self)

    try:
        _staged(manager)
        staged = manager.public_key("binance", staged=True)
        assert staged.fingerprint_sha256 != active.fingerprint_sha256
        # Only this test's own synthetic FileVault is read; install another valid
        # native private key beside the staged public record to exercise pairing.
        private = world.fetch("key_binance_private")
        world.store("key_binance_private_next", private)
        del private
        generation = world.vault.generation()
        names = world.vault.names()
        monkeypatch.setattr(Secret, "wipe", observe_wipe)
        assert keys.prepare_staged(Venue.BINANCE) is None
        assert wiped
        assert all(secret.is_wiped for secret in wiped)
        active_public.verify(active.sign(_READ_CHECK), _READ_CHECK)
        assert world.vault.generation() == generation
        assert world.vault.names() == names
        assert keys.custody_inventory()["BINANCE"] == "UNKNOWN"
    finally:
        keys.drop(Venue.BINANCE)


def test_absent_candidate_does_not_load_or_close_the_cached_active_holder(world: World) -> None:
    _manager, keys, active, active_public = _active(world)
    try:
        generation = world.vault.generation()
        names = world.vault.names()
        inventory = dict(keys.custody_inventory())
        assert inventory["BINANCE"] == "CONFIGURED"
        assert keys.prepare_staged(Venue.BINANCE) is None
        assert keys.prepare_staged(Venue.OKX) is None
        assert keys.prepare_staged(Venue.KRAKEN) is None
        active_public.verify(active.sign(_READ_CHECK), _READ_CHECK)
        assert active.load_generation == generation
        assert world.vault.generation() == generation
        assert world.vault.names() == names
        assert dict(keys.custody_inventory()) == inventory
    finally:
        keys.drop(Venue.BINANCE)


@pytest.mark.parametrize("venue", [Venue.BINANCE, Venue.BYBIT])
def test_configured_hmac_venue_never_loads_an_asymmetric_staged_slot(
    world: World, monkeypatch: pytest.MonkeyPatch, venue: Venue
) -> None:
    manager = KeyManager(world.vault, world.clock)
    keys = VaultKeys(manager, hmac_venues=frozenset({venue}))

    def forbidden(self: KeyManager, label: str, *, staged: bool = False) -> SigningKey:
        del self, label, staged
        raise AssertionError("HMAC_PREPARATION_MUST_NOT_LOAD_ASYMMETRIC_SLOT")

    generation = world.vault.generation()
    monkeypatch.setattr(KeyManager, "signer", forbidden)
    assert keys.prepare_staged(venue) is None
    assert world.vault.generation() == generation
    assert world.vault.names() == ()


def test_constructor_refusal_closes_its_fresh_original_holder(world: World) -> None:
    manager = KeyManager(world.vault, world.clock)
    _staged(manager)
    holder = manager.signer("binance", staged=True)
    with pytest.raises(KeyMismatchError, match="prepared key venue refused"):
        PreparedKeySource(venue=cast("Venue", "DECLARED_BAD_VENUE"), holder=holder)
    assert holder._private.is_wiped
    assert holder.load_generation is None
    with pytest.raises(KeyMismatchError):
        holder.sign(_READ_CHECK)


@pytest.mark.parametrize(("index", "venue"), [(0, Venue.OKX), (1, Venue.BYBIT)])
def test_original_sealed_intake_is_one_fixed_unsaved_source_and_close_wipes_owned_buffers(
    world: World,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    index: int,
    venue: Venue,
) -> None:
    _manager, keys, active, active_public = _active(world)
    slot = session(monkeypatch, index)
    vector = VECTORS[index]
    candidate: PreparedKeySource | None = None
    try:
        generation = world.vault.generation()
        names = world.vault.names()
        inventory = dict(keys.custody_inventory())
        candidate = PreparedKeySource.from_intake(
            slot, vector["envelope_utf8"].encode("ascii"), device_binding=DEVICE
        )
        assert slot.consumed
        source: KeySource = candidate
        holder = source.key(venue)
        assert isinstance(holder, HmacSigningKey)
        assert holder.api_key_id == vector["credentials"]["api_key_id"]
        assert holder.load_generation is None
        assert holder.sign(MESSAGE).hex() == vector["expected_check_hmac_hex"]
        if venue is Venue.OKX:
            assert holder.passphrase() == vector["credentials"]["passphrase"]
            assert holder._passphrase is not None
        for other in Venue:
            if other is not venue:
                assert source.key(other) is None
        assert repr(candidate) == str(candidate) == format(candidate, ">40") == "***"
        for value in vector["credentials"].values():
            assert isinstance(value, str)
            assert value not in repr(candidate)
            assert value not in caplog.text
        assert world.vault.generation() == generation
        assert world.vault.names() == names
        assert dict(keys.custody_inventory()) == inventory
        assert inventory["BINANCE"] == "CONFIGURED"
        candidate.close()
        candidate.close()
        assert holder._secret.is_wiped
        if holder._passphrase is not None:
            assert holder._passphrase.is_wiped
        assert all(candidate.key(known) is None for known in Venue)
        with pytest.raises(KeyMismatchError):
            holder.sign(MESSAGE)
        active_public.verify(active.sign(_READ_CHECK), _READ_CHECK)
        assert active.load_generation == generation
        assert world.vault.generation() == generation
        assert world.vault.names() == names
        assert dict(keys.custody_inventory()) == inventory
    finally:
        if candidate is not None:
            candidate.close()
        slot.close()
        keys.drop(Venue.BINANCE)


def test_failed_original_intake_returns_no_candidate_and_does_not_touch_active_keys(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    _manager, keys, active, active_public = _active(world)
    slot = session(monkeypatch)
    try:
        generation = world.vault.generation()
        names = world.vault.names()
        inventory = dict(keys.custody_inventory())
        with pytest.raises(IntakeRefusedError, match="sealed intake refused"):
            PreparedKeySource.from_intake(slot, b"{}", device_binding=DEVICE)
        assert slot.consumed
        with pytest.raises(IntakeRefusedError):
            PreparedKeySource.from_intake(
                slot, VECTORS[0]["envelope_utf8"].encode("ascii"), device_binding=DEVICE
            )
        active_public.verify(active.sign(_READ_CHECK), _READ_CHECK)
        assert world.vault.generation() == generation
        assert world.vault.names() == names
        assert dict(keys.custody_inventory()) == inventory
    finally:
        slot.close()
        keys.drop(Venue.BINANCE)


def test_local_lock_allocation_failure_closes_the_actual_consumed_native_holder(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    slot = session(monkeypatch)
    consumed: list[HmacSigningKey] = []
    original = SealedIntake.consume

    def observe(self: SealedIntake, data: bytes, *, device_binding: bytes) -> HmacSigningKey:
        holder = original(self, data, device_binding=device_binding)
        consumed.append(holder)
        return holder

    def unavailable() -> object:
        raise MemoryError("DECLARED_LOCAL_LOCK_ALLOCATION_FAILURE")

    monkeypatch.setattr(SealedIntake, "consume", observe)
    monkeypatch.setattr(prepared_owner, "Lock", unavailable)
    try:
        with pytest.raises(MemoryError, match="DECLARED_LOCAL_LOCK_ALLOCATION_FAILURE"):
            PreparedKeySource.from_intake(
                slot, VECTORS[0]["envelope_utf8"].encode("ascii"), device_binding=DEVICE
            )
        assert slot.consumed
        assert len(consumed) == 1
        holder = consumed[0]
        assert holder._secret.is_wiped
        assert holder._passphrase is not None
        assert holder._passphrase.is_wiped
        with pytest.raises(KeyMismatchError):
            holder.sign(MESSAGE)
    finally:
        for holder in consumed:
            holder.close()
        slot.close()
