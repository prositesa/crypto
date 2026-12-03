"""``BinanceWiring``: the composition of Vault, transport and ``BinanceAdapter`` for the commands.

No network here: the settings point at a port nothing listens on and every test stops before a
request. What is tested is who gets what: the key checks and their messages, the signer that is
loaded (and refused when it does not match), the public adapter that has no credentials, and the
SQLite grade that opens no file.
"""

import asyncio
import errno
import os
import sqlite3
from pathlib import Path

import pytest

from tests.unit.binance_read import fixtures
from tests.unit.binance_read.rig import (
    SCRIPTED_ORIGIN,
    SCRIPTED_SPOT_ORIGIN,
    credentials_for,
    loopback_rig,
    scripted_rig,
)
from tests.unit.binance_read.scripted import query_of, response
from tests.unit.config.support import row as config_row
from tests.unit.config.support import valid_bootstrap
from tests.unit.ctl.support import LABEL, new_clock
from tests.unit.ctl.world import world
from tests.unit.vault.support import FaultyVault, canary
from tests.unit.vault.test_vault_contract import LinuxVaultCase, linux_case
from trader.adapters.base import ExchangeAdapter, prove_read_only
from trader.adapters.binance import BinanceAdapter, BinanceReadSettings
from trader.adapters.binance.adapter import default_budgets
from trader.adapters.binance.endpoints import HostKind
from trader.admin.ctl.clock_service import BinanceClockBundle
from trader.admin.ctl.real_wiring import (
    PRODUCTION_COIN_M_ORIGIN,
    PRODUCTION_FUTURES_ORIGIN,
    PRODUCTION_SPOT_ORIGIN,
    BinanceWiring,
    RegistryDefaults,
    production_settings,
)
from trader.admin.ctl.wiring import KeyNotReadyError
from trader.admin.vault import filevault as file_owner
from trader.admin.vault.errors import KeyMismatchError, VaultError, VaultUnavailableError
from trader.admin.vault.fileformat import EntryRecord, FileKeys, Subkeys, derive, open_entry_record
from trader.admin.vault.filevault import FileVault, VaultState
from trader.admin.vault.keypairs import KeyManager, private_entry, record_entry
from trader.admin.vault.memory import InMemoryVault
from trader.admin.vault.scrub import Masker
from trader.admin.vault.secret import Secret
from trader.admin.vault.vault import Vault
from trader.admin.vault.vaultkey import IntakeProblem, VaultKey
from trader.config import ConfigError, IssueKind, Settings, build_settings
from trader.config import keys as k
from trader.store.grade import SqliteGrade
from trader_domain.key_model import ExchangeKeyModel
from trader_domain.outcomes import ExchangeReadError, OutcomeClass

LOOPBACK_ORIGIN = "http://127.0.0.1:9"


def _wiring(vault: Vault, keys: KeyManager) -> BinanceWiring:
    settings = BinanceReadSettings(
        futures_origin=LOOPBACK_ORIGIN, spot_origin=LOOPBACK_ORIGIN, sync_clock_on_connect=False
    )
    return BinanceWiring(
        keys=keys,
        vault=vault,
        clock=new_clock(),
        masker=Masker(),
        settings=settings,
        key_model=ExchangeKeyModel.SEPARATE_READ_TRADE,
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


def test_the_record_check_does_not_decide_whether_the_private_key_is_there() -> None:
    """SAFE-08: ``read_key`` used to test the private entry, which loads it on Windows."""
    vault, _, wiring, api_key_id = _ready()
    vault.delete(private_entry(LABEL))
    info = wiring.read_key(LABEL)
    assert info.label == LABEL
    assert info.api_key_id == api_key_id


def test_a_missing_private_key_is_refused_where_the_signer_is_loaded_and_the_fix_is_named() -> None:
    vault, _, wiring, _ = _ready()
    vault.delete(private_entry(LABEL))

    async def build() -> None:
        wiring.read_adapter(LABEL)

    with pytest.raises(KeyNotReadyError, match="no private key") as caught:
        asyncio.run(build())
    assert f"key delete {LABEL}" in str(caught.value)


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


def test_the_key_check_never_decrypts_the_private_entry_on_the_native_file_vault(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """read_key is metadata-only; the real adapter provides the private-read positive control."""
    case = linux_case(tmp_path)
    vault = case.vault
    keys = KeyManager(vault, new_clock())
    keys.generate(LABEL)
    keys.set_api_key_id(LABEL, canary("KEYID"))
    wiring = _wiring(vault, keys)
    decrypted: list[str] = []
    original = open_entry_record
    assert _same_native_opener(vars(file_owner)["open_entry_record"], original)

    def observed(subkeys: Subkeys, namespace: str, record: EntryRecord) -> Secret:
        decrypted.append(record.name)
        return original(subkeys, namespace, record)

    monkeypatch.setattr(file_owner, "open_entry_record", observed)
    wiring.read_key(LABEL)
    assert private_entry(LABEL) not in decrypted
    assert decrypted == [record_entry(LABEL)]

    async def build() -> None:
        adapter = wiring.read_adapter(LABEL)
        await adapter.close()

    asyncio.run(build())
    assert decrypted.count(private_entry(LABEL)) == 1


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


def test_the_public_adapter_cannot_name_the_coin_m_host_either() -> None:
    """A ping has no line about COIN-M: its adapter has neither the key nor the host."""
    with world() as w:

        async def attempt() -> ExchangeReadError:
            adapter = w.wiring.public_adapter()
            try:
                with pytest.raises(ExchangeReadError) as raised:
                    await adapter.coin_m_holdings()  # type: ignore[attr-defined]
            finally:
                await adapter.close()
            return raised.value

        error = asyncio.run(attempt())
        assert error.outcome.rule == "local:coin_m_origin_not_configured"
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


def test_the_production_settings_name_the_documented_hosts_and_nothing_plain() -> None:
    settings = production_settings()
    assert settings.futures_origin == PRODUCTION_FUTURES_ORIGIN == "https://fapi.binance.com"
    assert settings.spot_origin == PRODUCTION_SPOT_ORIGIN == "https://api.binance.com"
    assert settings.coin_m_origin == PRODUCTION_COIN_M_ORIGIN == "https://dapi.binance.com"
    assert settings.origins() == {
        PRODUCTION_FUTURES_ORIGIN,
        PRODUCTION_SPOT_ORIGIN,
        PRODUCTION_COIN_M_ORIGIN,
    }
    assert all(origin.startswith("https://") for origin in settings.origins())
    assert settings.sync_clock_on_connect is False
    assert settings.transport_settings().allow_plaintext_loopback is False


def test_the_wiring_never_allows_plaintext_unless_the_test_asks() -> None:
    vault = InMemoryVault()
    keys = KeyManager(vault, new_clock())
    wiring = BinanceWiring(
        keys=keys,
        vault=vault,
        clock=new_clock(),
        masker=Masker(),
        settings=production_settings(),
        key_model=ExchangeKeyModel.SEPARATE_READ_TRADE,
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
        key_model=ExchangeKeyModel.SEPARATE_READ_TRADE,
    )
    known_to_masker = canary("MASKED")
    given = canary("GIVEN")
    masker.add(known_to_masker)
    scrubber = wiring._scrubber(given)
    text = f"a {known_to_masker} b {given} c"
    assert scrubber.scrub(text) == "a *** b *** c"


# --- the numbers come from the configuration (review finding F9, GL 4.1) --------------------------


def _config_with(**rows: str) -> Settings:
    """Settings in which the named Phase 2 keys have a stored row (not the default)."""
    by_name = {
        "recv_window": k.EXEC_RECV_WINDOW_MS,
        "ip_fraction": k.RATE_IP_WEIGHT_FRACTION,
        "alarm": k.TIME_OFFSET_ALARM_MS,
        "resync": k.TIME_RESYNC_INTERVAL_S,
        "history_pace": k.INTEL_HISTORY_WEIGHT_PER_MIN,
    }
    return build_settings(
        valid_bootstrap(), [config_row(by_name[name], text) for name, text in rows.items()]
    )


def test_the_production_settings_take_their_numbers_from_the_registry_defaults() -> None:
    settings = production_settings()
    assert settings.recv_window_ms == 5000  # BX-CFG-02
    assert settings.ip_weight_fraction == 0.5  # BX-CFG-14
    assert settings.clock_policy.offset_alarm_ms == 500  # BX-CFG-03, amended on 2026-10-10
    assert settings.clock_policy.resync_interval_s == 300  # BX-CFG-03


def test_a_configured_value_reaches_the_read_settings() -> None:
    # a quarter of the pool leaves 600 - 590 of reserve for the history pace (hardening H6-F1)
    config = _config_with(
        recv_window="7000", ip_fraction="0.25", alarm="200", resync="120", history_pace="10"
    )
    settings = production_settings(config)
    assert settings.recv_window_ms == 7000
    assert settings.ip_weight_fraction == 0.25
    assert settings.clock_policy.offset_alarm_ms == 200
    assert settings.clock_policy.resync_interval_s == 120
    assert settings.futures_origin == PRODUCTION_FUTURES_ORIGIN  # the hosts are not configuration


def test_a_configured_value_changes_what_the_adapter_signs_and_spends() -> None:
    """The point of F9: editing the configuration has an effect on the request and the budget."""
    config = _config_with(recv_window="7000", ip_fraction="0.25", history_pace="10")
    rig = scripted_rig()
    settings = production_settings(config).model_copy(
        update={"futures_origin": SCRIPTED_ORIGIN, "spot_origin": SCRIPTED_SPOT_ORIGIN}
    )
    bundle = BinanceClockBundle(
        settings=settings,
        transport=rig.transport,
        clock=rig.clock,
        budgets=default_budgets(settings, rig.clock),
        states=(),
        ledgers=(),
    )
    adapter = bundle.new_adapter(credentials=credentials_for(rig.private_key))

    async def scenario() -> None:
        await adapter.server_time_offset()
        rig.transport.on("/fapi/v1/accountConfig", response(fixtures.account_config_body()))
        await adapter.account_config()

    asyncio.run(scenario())
    assert query_of(rig.transport.requests[-1])["recvWindow"] == "7000"
    assert adapter.budget_snapshots()[HostKind.FUTURES].cap_non_protect == 600  # 2400 x 0.25


@pytest.mark.parametrize("entry", ["public", "read"])
@pytest.mark.parametrize("erased", ["spot_origin", "sample_count"])
def test_original_settings_cannot_be_repaired_by_public_diagnostic_replacement_before_resource(
    monkeypatch: pytest.MonkeyPatch,
    entry: str,
    erased: str,
) -> None:
    vault = InMemoryVault()
    keys = KeyManager(vault, new_clock())
    wiring = _wiring(vault, keys)
    original = wiring._settings if erased == "spot_origin" else wiring._settings.clock_policy
    original.__dict__.pop(erased)
    original.__pydantic_fields_set__.discard(erased)
    called: list[str] = []

    def forbidden(*_args: object, **_kwargs: object) -> object:
        called.append("resource")
        raise AssertionError("invalid original must precede resource/key lookup")

    monkeypatch.setattr(wiring, "_transport", forbidden)
    monkeypatch.setattr(wiring, "read_key", forbidden)

    def invoke() -> object:
        if entry == "public":
            return wiring.public_adapter(clock_samples=1)
        return wiring.read_adapter("unused-valid-label")

    with pytest.raises((TypeError, ValueError)):
        invoke()
    assert called == []


def test_registry_defaults_refuse_a_key_that_has_no_default_value() -> None:
    with pytest.raises(ConfigError) as caught:
        RegistryDefaults().get(k.UNIVERSE_ACTIVE_SET)  # class A: no seed value
    assert caught.value.kinds == {IssueKind.MISSING_REQUIRED}


def test_an_out_of_range_stored_value_is_refused_by_the_loader_not_by_the_adapter() -> None:
    for name, text in (("recv_window", "60001"), ("ip_fraction", "1.5"), ("resync", "901")):
        with pytest.raises(ConfigError):
            _config_with(**{name: text})


LOCKED_NATIVE_FILE_STATES = (
    VaultState.ABSENT,
    VaultState.KEY_MISSING,
    VaultState.KEY_MALFORMED,
    VaultState.KEY_WRONG,
    VaultState.FILE_CORRUPT,
    VaultState.FORMAT_UNSUPPORTED,
    VaultState.PERMISSIONS,
    VaultState.STORAGE_UNAVAILABLE,
)


def _locked_file_vault(
    case: LinuxVaultCase, state: VaultState, monkeypatch: pytest.MonkeyPatch
) -> FileVault:
    keys = case.keys
    primary = case.directory / "vault.tv1"
    if state is VaultState.ABSENT:
        primary.unlink()
    elif state is VaultState.KEY_MISSING:
        keys = FileKeys(None, None, (IntakeProblem.KEY_MISSING,))
    elif state is VaultState.KEY_MALFORMED:
        keys = FileKeys(None, None, (IntakeProblem.KEY_MALFORMED,))
    elif state is VaultState.KEY_WRONG:
        with VaultKey(b"W" * 32) as master:
            keys = FileKeys(derive(master), None, ())
    elif state in {VaultState.FILE_CORRUPT, VaultState.FORMAT_UNSUPPORTED}:
        data = bytearray(primary.read_bytes())
        data[-1 if state is VaultState.FILE_CORRUPT else 0] ^= 1
        primary.unlink()
        primary.write_bytes(data)
        primary.chmod(0o600)
    elif state is VaultState.PERMISSIONS:
        primary.chmod(0o644)
    else:
        assert state is VaultState.STORAGE_UNAVAILABLE

        def unavailable(*_args: object, **_kwargs: object) -> int:
            raise OSError(errno.EIO, "synthetic closed native storage")

        monkeypatch.setattr(file_owner, "_open", unavailable)
    return FileVault(
        str(case.directory),
        keys,
        expected_uid=os.getuid(),
        namespace=case.namespace,
        clock=case.clock,
    )


@pytest.mark.parametrize("state", LOCKED_NATIVE_FILE_STATES)
def test_every_locked_native_file_state_refuses_keys_and_real_wiring_before_any_loopback_request(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, state: VaultState
) -> None:
    case = linux_case(tmp_path)
    ready = KeyManager(case.vault, case.clock)
    ready.generate(LABEL)
    ready.set_api_key_id(LABEL, canary("NATIVEKEYID"))
    vault = _locked_file_vault(case, state, monkeypatch)
    health = vault.status()
    assert health.state is state
    assert not health.allows_signing
    keys = KeyManager(vault, case.clock)
    with pytest.raises(VaultError):
        keys.signer(LABEL)
    with loopback_rig() as rig:
        wiring = BinanceWiring(
            keys=keys,
            vault=vault,
            clock=rig.clock,
            masker=Masker(),
            settings=rig.settings(),
            key_model=ExchangeKeyModel.SEPARATE_READ_TRADE,
            allow_plaintext_loopback=True,
        )
        with pytest.raises((VaultError, KeyNotReadyError)):
            wiring.read_key(LABEL)

        async def attempt() -> None:
            adapter = wiring.read_adapter(LABEL)
            try:
                await adapter.account_config()
            finally:
                await adapter.close()

        with pytest.raises((VaultError, KeyNotReadyError)):
            asyncio.run(attempt())
        assert rig.futures.requests == []
        assert rig.spot.requests == []
        assert rig.coin_m.requests == []


def _same_native_opener(consumer: object, original: object) -> bool:
    """Keep actual consumer identity without narrowing the typed original to Any."""
    return consumer is original
