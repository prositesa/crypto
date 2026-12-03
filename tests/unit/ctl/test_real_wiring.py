"""``BinanceWiring``: the composition of the transport and the keyless ``BinanceAdapter``.

No network here: the settings point at a port nothing listens on or at a loopback fake exchange,
and every test stops before a signed request could be sent. P6R-08 (SI9 single key custody): Core
holds no key, vault or signing path, so the wiring has no key read, no keyed adapter and no
signer; what is tested is the public adapter that has no credentials and where its numbers come
from.
"""

import asyncio
import inspect

import pytest

from tests.unit.binance_read import fixtures
from tests.unit.binance_read.rig import (
    SCRIPTED_ORIGIN,
    SCRIPTED_SPOT_ORIGIN,
    credentials_for,
    scripted_rig,
)
from tests.unit.binance_read.scripted import query_of, response
from tests.unit.config.support import row as config_row
from tests.unit.config.support import valid_bootstrap
from tests.unit.ctl.support import new_clock
from tests.unit.ctl.world import world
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
from trader.config import ConfigError, IssueKind, Settings, build_settings
from trader.config import keys as k
from trader_domain.outcomes import ExchangeReadError, OutcomeClass

LOOPBACK_ORIGIN = "http://127.0.0.1:9"


def _wiring() -> BinanceWiring:
    settings = BinanceReadSettings(
        futures_origin=LOOPBACK_ORIGIN, spot_origin=LOOPBACK_ORIGIN, sync_clock_on_connect=False
    )
    return BinanceWiring(clock=new_clock(), settings=settings, allow_plaintext_loopback=True)


# --- no key custody (P6R-08) ---------------------------------------------------------------------


def test_the_wiring_has_no_key_read_no_keyed_adapter_and_takes_no_key_owner() -> None:
    for retired in ("read_key", "read_adapter", "key_model", "sqlite_grade", "_scrubber"):
        assert not hasattr(BinanceWiring, retired), retired
    parameters = inspect.signature(BinanceWiring).parameters
    assert set(parameters) == {"clock", "settings", "transport_kind", "allow_plaintext_loopback"}


# --- the public adapter --------------------------------------------------------------------------


def test_the_public_adapter_is_a_read_only_binance_adapter() -> None:
    wiring = _wiring()

    async def build() -> ExchangeAdapter:
        adapter = wiring.public_adapter()
        await adapter.close()
        return adapter

    adapter = asyncio.run(build())
    assert isinstance(adapter, BinanceAdapter)
    assert isinstance(adapter, ExchangeAdapter)
    assert prove_read_only(adapter).access == "READ_ONLY"
    assert adapter.capabilities.permission_read is False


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
    wiring = BinanceWiring(clock=new_clock(), settings=production_settings())
    assert wiring._allow_plaintext_loopback is False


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


@pytest.mark.parametrize("erased", ["spot_origin", "sample_count"])
def test_original_settings_cannot_be_repaired_by_public_diagnostic_replacement_before_resource(
    monkeypatch: pytest.MonkeyPatch,
    erased: str,
) -> None:
    wiring = _wiring()
    original = wiring._settings if erased == "spot_origin" else wiring._settings.clock_policy
    original.__dict__.pop(erased)
    original.__pydantic_fields_set__.discard(erased)
    called: list[str] = []

    def forbidden(*_args: object, **_kwargs: object) -> object:
        called.append("resource")
        raise AssertionError("invalid original must precede resource lookup")

    monkeypatch.setattr(wiring, "_transport", forbidden)
    with pytest.raises((TypeError, ValueError)):
        wiring.public_adapter(clock_samples=1)
    assert called == []


def test_registry_defaults_refuse_a_key_that_has_no_default_value() -> None:
    with pytest.raises(ConfigError) as caught:
        RegistryDefaults().get(k.UNIVERSE_ACTIVE_SET)  # class A: no seed value
    assert caught.value.kinds == {IssueKind.MISSING_REQUIRED}


def test_an_out_of_range_stored_value_is_refused_by_the_loader_not_by_the_adapter() -> None:
    for name, text in (("recv_window", "60001"), ("ip_fraction", "1.5"), ("resync", "901")):
        with pytest.raises(ConfigError):
            _config_with(**{name: text})
