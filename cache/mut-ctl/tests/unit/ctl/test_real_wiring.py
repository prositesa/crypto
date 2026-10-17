"""``BinanceWiring``: the composition of Vault, transport and ``BinanceAdapter`` for the commands.

No network here: the settings point at a port nothing listens on and every test stops before a
request. What is tested is who gets what: the key checks and their messages, the signer that is
loaded (and refused when it does not match), the public adapter that has no credentials, and the
SQLite grade that opens no file.
"""

import asyncio
import sqlite3
from pathlib import Path

import pytest

from tests.unit.ctl.support import LABEL, new_clock
from tests.unit.ctl.world import world
from tests.unit.vault.support import FaultyVault, canary
from trader.adapters.base import ExchangeAdapter, prove_read_only
from trader.adapters.binance import BinanceAdapter, BinanceReadSettings
from trader.admin.ctl.real_wiring import (
    PRODUCTION_FUTURES_ORIGIN,
    PRODUCTION_SPOT_ORIGIN,
    BinanceWiring,
    production_settings,
)
from trader.admin.ctl.wiring import KeyNotReadyError
from trader.admin.vault.errors import KeyMismatchError, VaultUnavailableError
from trader.admin.vault.keypairs import KeyManager, private_entry, record_entry
from trader.admin.vault.memory import InMemoryVault
from trader.admin.vault.scrub import Masker
from trader.admin.vault.secret import Secret
from trader.store.grade import SqliteGrade
from trader_domain.outcomes import ExchangeReadError, OutcomeClass

LOOPBACK_ORIGIN = "http://127.0.0.1:9"


def _wiring(vault: InMemoryVault | FaultyVault, keys: KeyManager) -> BinanceWiring:
    settings = BinanceReadSettings(
        futures_origin=LOOPBACK_ORIGIN, spot_origin=LOOPBACK_ORIGIN, sync_clock_on_connect=False
    )
    return BinanceWiring(
        keys=keys,
        vault=vault,
        clock=new_clock(),
        masker=Masker(),
        settings=settings,
        allow_plaintext_loopback=True,
    )


def _ready() -> tuple[InMemoryVault, KeyManager, BinanceWiring, str]:
    vault = InMemoryVault()
    keys = KeyManager(vault, new_clock())
    keys.generate(LABEL)
    api_key_id = canary("KEYID")
    keys.set_api_key_id(LABEL, api_key_id)
    return vault, keys, _wiring(vault, keys), api_key_id


# --- read_key ------------------------------------------------------------------------------------


def test_a_complete_key_pair_gives_its_public_facts() -> None:
    _, keys, wiring, api_key_id = _ready()
    info = wiring.read_key(LABEL)
    record = keys.record(LABEL)
    assert info.label == LABEL
    assert info.algorithm == "ed25519"
    assert info.fingerprint_sha256 == record.fingerprint_sha256
    assert info.api_key_id == api_key_id
    assert api_key_id not in repr(info)


def test_a_missing_pair_names_the_command_that_makes_one() -> None:
    vault = InMemoryVault()
    wiring = _wiring(vault, KeyManager(vault, new_clock()))
    with pytest.raises(KeyNotReadyError, match=f"key generate {LABEL}"):
        wiring.read_key(LABEL)


def test_a_pair_without_an_api_key_id_names_the_command_that_stores_it() -> None:
    vault = InMemoryVault()
    keys = KeyManager(vault, new_clock())
    keys.generate(LABEL)
    with pytest.raises(KeyNotReadyError, match=f"key set-id {LABEL}"):
        _wiring(vault, keys).read_key(LABEL)


def test_a_missing_private_key_is_refused_without_reading_anything() -> None:
    vault, _, wiring, _ = _ready()
    vault.delete(private_entry(LABEL))
    with pytest.raises(KeyNotReadyError, match="no private key"):
        wiring.read_key(LABEL)


def test_a_damaged_record_is_refused_and_says_so() -> None:
    vault, _, wiring, _ = _ready()
    vault.store(record_entry(LABEL), Secret(b'{"not": "a record"}'))
    with pytest.raises(KeyNotReadyError, match="damaged"):
        wiring.read_key(LABEL)


def test_a_vault_that_refuses_is_not_turned_into_a_missing_key() -> None:
    vault, keys, _, _ = _ready()
    faulty = FaultyVault(
        vault, fail={"fetch": VaultUnavailableError("read failed, Windows error 5")}
    )
    broken_keys = KeyManager(faulty, new_clock())
    wiring = _wiring(faulty, broken_keys)
    with pytest.raises(VaultUnavailableError):
        wiring.read_key(LABEL)
    assert keys.record(LABEL).label == LABEL


def test_the_key_check_never_fetches_the_private_key() -> None:
    vault, _, _, _ = _ready()
    fetched: list[str] = []
    original = vault.fetch

    def spy(name: str) -> Secret:
        fetched.append(name)
        return original(name)

    vault.fetch = spy  # type: ignore[method-assign]
    wiring = _wiring(vault, KeyManager(vault, new_clock()))
    wiring.read_key(LABEL)
    assert fetched == [record_entry(LABEL)]


# --- the adapters --------------------------------------------------------------------------------


def test_read_adapter_is_a_read_only_binance_adapter() -> None:
    _, _, wiring, _ = _ready()

    async def build() -> ExchangeAdapter:
        adapter = wiring.read_adapter(LABEL)
        await adapter.close()
        return adapter

    adapter = asyncio.run(build())
    assert isinstance(adapter, BinanceAdapter)
    assert isinstance(adapter, ExchangeAdapter)
    assert prove_read_only(adapter).access == "READ_ONLY"


def test_read_adapter_refuses_a_private_key_that_does_not_match_the_record() -> None:
    vault, keys, wiring, _ = _ready()
    other_vault = InMemoryVault()
    other = KeyManager(other_vault, new_clock())
    other.generate("other_key")
    foreign = other_vault.fetch(private_entry("other_key"))
    vault.store(private_entry(LABEL), foreign)

    async def build() -> None:
        wiring.read_adapter(LABEL)

    with pytest.raises(KeyMismatchError):
        asyncio.run(build())
    assert keys.record(LABEL).label == LABEL


def test_read_adapter_needs_a_complete_key() -> None:
    vault = InMemoryVault()
    wiring = _wiring(vault, KeyManager(vault, new_clock()))

    async def build() -> None:
        wiring.read_adapter(LABEL)

    with pytest.raises(KeyNotReadyError):
        asyncio.run(build())


def test_the_public_adapter_has_no_credentials_and_sends_nothing_for_a_signed_read() -> None:
    with world() as w:

        async def attempt() -> tuple[ExchangeReadError, ExchangeReadError]:
            adapter = w.wiring.public_adapter()
            try:
                with pytest.raises(ExchangeReadError) as spot:
                    await adapter.api_permissions()
                with pytest.raises(ExchangeReadError) as futures:
                    await adapter.account_config()
            finally:
                await adapter.close()
            return spot.value, futures.value

        spot_error, futures_error = asyncio.run(attempt())
        assert spot_error.outcome.rule == "local:spot_origin_not_configured"
        assert futures_error.outcome.outcome_class is OutcomeClass.AUTH_OR_CLOCK
        assert w.exchange.requests == []


def test_only_the_keyed_adapter_knows_the_spot_origin() -> None:
    with world() as w:

        async def permission_read(label: str | None) -> bool:
            adapter = w.wiring.public_adapter() if label is None else w.wiring.read_adapter(label)
            try:
                return adapter.capabilities.permission_read
            finally:
                await adapter.close()

        assert asyncio.run(permission_read(None)) is False
        assert asyncio.run(permission_read(LABEL)) is True


# --- the SQLite grade ----------------------------------------------------------------------------


def test_the_grade_is_the_real_release_grade_and_opens_no_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    vault = InMemoryVault()
    record = _wiring(vault, KeyManager(vault, new_clock())).sqlite_grade()
    assert record.version == sqlite3.sqlite_version
    assert record.grade in {SqliteGrade.PASS, SqliteGrade.WARN}
    assert record.planned_writers_per_file == 1
    assert list(tmp_path.iterdir()) == []


# --- production settings -------------------------------------------------------------------------


def test_the_production_settings_name_the_two_documented_hosts_and_nothing_plain() -> None:
    settings = production_settings()
    assert settings.futures_origin == PRODUCTION_FUTURES_ORIGIN
    assert settings.spot_origin == PRODUCTION_SPOT_ORIGIN
    assert settings.origins() == {PRODUCTION_FUTURES_ORIGIN, PRODUCTION_SPOT_ORIGIN}
    assert all(origin.startswith("https://") for origin in settings.origins())
    assert settings.sync_clock_on_connect is False
    assert settings.transport_settings().allow_plaintext_loopback is False


def test_the_wiring_never_allows_plaintext_unless_the_test_asks() -> None:
    vault = InMemoryVault()
    keys = KeyManager(vault, new_clock())
    wiring = BinanceWiring(
        keys=keys, vault=vault, clock=new_clock(), masker=Masker(), settings=production_settings()
    )
    assert wiring._allow_plaintext_loopback is False


# --- the scrubber of the transport ---------------------------------------------------------------


def test_the_transport_scrubber_knows_the_secrets_of_the_output_masker_and_the_given_ones() -> None:
    vault = InMemoryVault()
    masker = Masker()
    wiring = BinanceWiring(
        keys=KeyManager(vault, new_clock()),
        vault=vault,
        clock=new_clock(),
        masker=masker,
        settings=production_settings(),
    )
    known_to_masker = canary("MASKED")
    given = canary("GIVEN")
    masker.add(known_to_masker)
    scrubber = wiring._scrubber(given)
    text = f"a {known_to_masker} b {given} c"
    assert scrubber.scrub(text) == "a *** b *** c"
