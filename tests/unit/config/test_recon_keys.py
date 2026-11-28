"""P5 E13 recon keys: class H, AI reach NEVER, one definition, the plan's proposed defaults.

recon.account_max_age_ms (Phase 4) and recon.poll_s.coinm_algo (E12) were registered earlier;
recon.poll_s.api_permissions, exec.perm.poll_enabled and exec.perm.unknown_alert_s stay
deferred as the plan says. ReconKeys is built from the settings, never from a second copy.
"""

from decimal import Decimal
from typing import Final

import pytest

from tests.unit.config.support import valid_bootstrap
from trader.config import ConfigError, build_settings, default_registry
from trader.config.deferred import DEFERRED_KEYS
from trader.config.keys import PHASE_5_RECON_KEYS
from trader.config.vocab import AiReach, KeyClass
from trader.recon.recon import ReconError, ReconKeys

EXPECTED: Final[dict[str, object]] = {
    "recon.max_resolve_s": 120,
    "recon.stable_reads_required": 2,
    "recon.flat_reads": 2,
    "recon.absent.quarantine_s": 60,
    "recon.absent.recheck_s": 10,
    "recon.periodic_full_s": 900,
    "recon.poll_s.positions": 30,
    "recon.poll_s.working_orders": 30,
    "recon.poll_s.algo_orders": 30,
    "recon.poll_s.balance": 60,
    "recon.poll_s.symbol_config": 600,
    "recon.poll_s.mode_flags": 900,
    "recon.poll_s.api_trading_status": 300,
    "recon.net.recover_hold_s": 30,
    "recon.tol.qty_steps": 0,
    "recon.tol.price_ticks": 1,
    "recon.tol.balance_fraction": Decimal("0.0005"),
    "recon.tol.balance_min_units": Decimal("0.01"),
    "recon.tol.liq_price_fraction": Decimal("0.005"),
    "recon.unfiltered_reads_above_symbols": 8,
}
STILL_DEFERRED: Final = ("recon.poll_s.api_permissions", "exec.perm.poll_enabled")


def test_the_recon_keys_are_the_plan_defaults_class_h_never_ai_and_not_deferred() -> None:
    assert {key.name: key.default.value for key in PHASE_5_RECON_KEYS} == EXPECTED
    deferred = {key.name for key in DEFERRED_KEYS}
    assert not set(EXPECTED) & deferred
    assert set(STILL_DEFERRED) <= deferred
    registry = default_registry()
    for name, value in EXPECTED.items():
        key = registry.resolve(name)
        assert key.cls is KeyClass.H
        assert [row.name for row in registry.keys].count(name) == 1
        assert type(key.default.value) is type(value)
        rule = registry.rule_for(name)
        assert rule is not None
        assert rule.ai_reach is AiReach.NEVER
        with pytest.raises(ConfigError):
            registry.check_ai_read(name)


@pytest.mark.parametrize("name", ["recon.max_resolve_s", "recon.stable_reads_required"])
def test_a_zero_count_or_window_is_refused(name: str) -> None:
    registry = default_registry()
    with pytest.raises(ConfigError):
        registry.parse_value(registry.resolve(name), "0")


def test_recon_keys_come_from_the_settings_and_refuse_an_impossible_window() -> None:
    settings = build_settings(valid_bootstrap(), [])
    keys = ReconKeys.from_settings(
        settings, settle_window_ms=5000, indeterminate_recheck_ms=1000, reduce_only_attempts=3
    )
    assert keys == ReconKeys(protection_deadline_ms=35_000)
    policy = keys.policy()
    assert policy.quarantine_ns == 60 * 1_000_000_000
    assert policy.max_resolve_ns == 120 * 1_000_000_000
    with pytest.raises(ReconError):
        ReconKeys(max_resolve_s=30, absent_quarantine_s=60)
    with pytest.raises(ReconError):
        ReconKeys(stable_reads_required=0)
