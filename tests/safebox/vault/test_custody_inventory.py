"""Native vault custody metadata over declared test material, without query-time loads."""

from __future__ import annotations

import base64
from typing import TYPE_CHECKING

import pytest

from tests.safebox.vault.test_writer_runtime import world
from trader_safebox.gate.senders import VaultKeys
from trader_safebox.vault.filevault import FileVault
from trader_safebox.vault.keys import (
    HmacSigningKey,
    KeyAlgorithm,
    KeyCustodyMetadata,
    KeyCustodyShape,
    KeyManager,
)
from trader_safebox.vault.secret import Secret
from trader_safebox.wire import Venue

if TYPE_CHECKING:
    from tests.safebox.vault.test_writer_runtime import World

__all__ = ("world",)

_ABSENT = {"BINANCE": "ABSENT", "BYBIT": "ABSENT", "OKX": "ABSENT", "KRAKEN": "ABSENT"}
_UNKNOWN = {"BINANCE": "UNKNOWN", "BYBIT": "UNKNOWN", "OKX": "UNKNOWN", "KRAKEN": "UNKNOWN"}


def _fetch_trap(monkeypatch: pytest.MonkeyPatch) -> None:
    def refused(self: FileVault, name: str) -> Secret:
        del self, name
        raise AssertionError("INVENTORY_MUST_NOT_FETCH_RECORD_VALUES")

    monkeypatch.setattr(FileVault, "fetch", refused)


def _configured(world: World, venue: Venue) -> tuple[KeyManager, VaultKeys]:
    manager = KeyManager(world.vault, world.clock)
    if venue is Venue.BINANCE:
        manager.generate("binance")
        manager.set_api_key_id("binance", "public-binance-test-id")
    elif venue is Venue.BYBIT:
        manager.generate("bybit", KeyAlgorithm.RSA_2048)
        manager.set_api_key_id("bybit", "public-bybit-test-id")
    elif venue is Venue.OKX:
        world.store("key_okx_keyid", b"public-okx-test-id")
        world.store("key_okx_secret", b"public-okx-test-material")
        world.store("key_okx_passphrase", b"public-okx-test-passphrase")
    else:
        world.store("key_kraken_keyid", b"public-kraken-test-id")
        world.store("key_kraken_secret", base64.b64encode(b"public-kraken-test-material"))
    keys = VaultKeys(manager)
    loaded = keys.key(venue)
    assert loaded is not None
    assert loaded.load_generation == world.vault.generation()
    return manager, keys


def test_verified_empty_native_vault_is_absent_without_loading_any_key(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    manager = KeyManager(world.vault, world.clock)
    keys = VaultKeys(manager)
    _fetch_trap(monkeypatch)
    assert dict(keys.custody_inventory()) == _ABSENT
    assert keys._keys == {}
    metadata = manager.custody_metadata("binance", hmac=False)
    assert metadata.shape is KeyCustodyShape.ABSENT
    assert metadata.generation == world.vault.generation()


@pytest.mark.parametrize("venue", [Venue.BINANCE, Venue.BYBIT, Venue.OKX, Venue.KRAKEN])
def test_only_original_successfully_loaded_native_key_is_configured(
    world: World, monkeypatch: pytest.MonkeyPatch, venue: Venue
) -> None:
    _manager, keys = _configured(world, venue)
    expected = dict(_ABSENT)
    expected[venue.value] = "CONFIGURED"
    _fetch_trap(monkeypatch)
    try:
        assert dict(keys.custody_inventory()) == expected
        held = keys._keys[venue]
        assert repr(held) == str(held) == "***"
    finally:
        keys.drop(venue)


@pytest.mark.parametrize(
    "names",
    [
        ("key_binance_private",),
        ("key_binance_meta",),
        ("key_binance_private_next", "key_binance_meta_next"),
        ("key_binance_private", "key_binance_meta", "key_binance_extra"),
    ],
)
def test_partial_staged_or_extra_names_never_prove_absence_or_configuration(
    world: World, monkeypatch: pytest.MonkeyPatch, names: tuple[str, ...]
) -> None:
    for name in names:
        world.store(name, b"declared-incomplete-test-material")
    manager = KeyManager(world.vault, world.clock)
    keys = VaultKeys(manager)
    _fetch_trap(monkeypatch)
    metadata = manager.custody_metadata("binance", hmac=False)
    assert metadata.shape is KeyCustodyShape.UNKNOWN
    assert metadata.generation == world.vault.generation()
    expected = dict(_ABSENT)
    expected["BINANCE"] = "UNKNOWN"
    assert dict(keys.custody_inventory()) == expected


def test_complete_record_names_do_not_donate_a_failed_key_load(  # fence-guard: REAL invalid key parsing
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    world.store("key_binance_private", b"declared-invalid-private-test-material")
    world.store("key_binance_meta", b"{}")
    manager = KeyManager(world.vault, world.clock)
    keys = VaultKeys(manager)
    assert keys.key(Venue.BINANCE) is None
    _fetch_trap(monkeypatch)
    metadata = manager.custody_metadata("binance", hmac=False)
    assert metadata.shape is KeyCustodyShape.COMPLETE
    expected = dict(_ABSENT)
    expected["BINANCE"] = "UNKNOWN"
    assert dict(keys.custody_inventory()) == expected


def test_unavailable_native_metadata_is_unknown_instead_of_absent(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    manager = KeyManager(world.vault, world.clock)
    keys = VaultKeys(manager)

    def unavailable(self: FileVault, prefix: str = "") -> tuple[str, ...]:
        del self, prefix
        raise OSError("DECLARED_METADATA_UNAVAILABLE")

    monkeypatch.setattr(FileVault, "names", unavailable)
    _fetch_trap(monkeypatch)
    metadata = manager.custody_metadata("binance", hmac=False)
    assert metadata.shape is KeyCustodyShape.UNKNOWN
    assert metadata.generation is None
    assert dict(keys.custody_inventory()) == _UNKNOWN


def test_change_inside_original_metadata_cut_keeps_the_inventory_unknown(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    manager = KeyManager(world.vault, world.clock)
    keys = VaultKeys(manager)
    names = FileVault.names
    mutations: list[int] = []

    def changing(self: FileVault, prefix: str = "") -> tuple[str, ...]:
        original = names(self, prefix)
        mutations.append(len(mutations))
        world.store("public_cut_race", str(len(mutations)).encode("ascii"))
        return original

    monkeypatch.setattr(FileVault, "names", changing)
    _fetch_trap(monkeypatch)
    assert dict(keys.custody_inventory()) == _UNKNOWN
    assert len(mutations) == 4


def test_four_venue_metadata_cuts_must_have_the_same_original_generation(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    manager = KeyManager(world.vault, world.clock)
    keys = VaultKeys(manager)
    original = KeyManager.custody_metadata

    def changed_after_first(
        self: KeyManager, label: str, *, hmac: bool, require_passphrase: bool = False
    ) -> KeyCustodyMetadata:
        found = original(self, label, hmac=hmac, require_passphrase=require_passphrase)
        if label == "binance":
            world.store("public_between_cuts", b"declared-generation-change")
        return found

    monkeypatch.setattr(KeyManager, "custody_metadata", changed_after_first)
    _fetch_trap(monkeypatch)
    assert dict(keys.custody_inventory()) == _UNKNOWN


def test_stale_original_holder_cannot_be_relabelled_with_a_new_metadata_generation(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    _manager, keys = _configured(world, Venue.BINANCE)
    original = keys._keys[Venue.BINANCE]
    generation = original.load_generation
    world.store("public_other_write", b"declared-new-generation")
    _fetch_trap(monkeypatch)
    try:
        expected = dict(_ABSENT)
        expected["BINANCE"] = "UNKNOWN"
        assert dict(keys.custody_inventory()) == expected
        assert original.load_generation == generation
        assert generation != world.vault.generation()
    finally:
        keys.drop(Venue.BINANCE)


def test_query_does_not_hold_cache_lock_and_rechecks_its_same_original_entry(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    _manager, keys = _configured(world, Venue.BINANCE)
    native_names = FileVault.names
    dropped: list[Venue] = []

    def drop_during_query(self: FileVault, prefix: str = "") -> tuple[str, ...]:
        assert keys._lock.acquire(blocking=False)
        keys._lock.release()
        if prefix == "key_binance_":
            keys.drop(Venue.BINANCE)
            dropped.append(Venue.BINANCE)
        return native_names(self, prefix)

    monkeypatch.setattr(FileVault, "names", drop_during_query)
    _fetch_trap(monkeypatch)
    try:
        expected = dict(_ABSENT)
        expected["BINANCE"] = "UNKNOWN"
        assert dict(keys.custody_inventory()) == expected
        assert dropped == [Venue.BINANCE]
        assert keys._keys == {}
    finally:
        keys.drop(Venue.BINANCE)


def test_absent_records_do_not_erase_a_contradictory_original_held_key(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    _manager, keys = _configured(world, Venue.BINANCE)
    world.vault.batch(
        world.vault.generation(),
        stores=(),
        deletes=("key_binance_private", "key_binance_meta"),
    )
    _fetch_trap(monkeypatch)
    try:
        expected = dict(_ABSENT)
        expected["BINANCE"] = "UNKNOWN"
        assert dict(keys.custody_inventory()) == expected
        assert Venue.BINANCE in keys._keys
    finally:
        keys.drop(Venue.BINANCE)


def test_closed_native_holder_does_not_retain_a_configured_observation(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    _manager, keys = _configured(world, Venue.BINANCE)
    held = keys._keys[Venue.BINANCE]
    held.close()
    _fetch_trap(monkeypatch)
    try:
        expected = dict(_ABSENT)
        expected["BINANCE"] = "UNKNOWN"
        assert held.load_generation is None
        assert dict(keys.custody_inventory()) == expected
    finally:
        keys.drop(Venue.BINANCE)


def test_legacy_holder_without_an_original_load_generation_stays_unknown(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    world.store("key_okx_keyid", b"public-legacy-test-id")
    world.store("key_okx_secret", b"public-legacy-test-material")
    world.store("key_okx_passphrase", b"public-legacy-test-passphrase")
    keys = VaultKeys(KeyManager(world.vault, world.clock))
    # A native legacy constructor still has no original-load observation. This
    # donated cache value is deliberately negative DATA, never a valid producer.
    old = HmacSigningKey(
        Secret(b"public-legacy-test-material"),
        "public-legacy-test-id",
        Secret(b"public-legacy-test-passphrase"),
    )
    keys._keys[Venue.OKX] = old
    _fetch_trap(monkeypatch)
    try:
        expected = dict(_ABSENT)
        expected["OKX"] = "UNKNOWN"
        assert old.load_generation is None
        assert dict(keys.custody_inventory()) == expected
    finally:
        keys.drop(Venue.OKX)
