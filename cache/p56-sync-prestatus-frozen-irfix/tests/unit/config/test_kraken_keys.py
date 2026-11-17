"""KR1 settings and ceiling seams; expected defaults are copied from the accepted plan."""

import tomllib
from dataclasses import replace
from decimal import Decimal, Inexact, localcontext

import pytest

from tests.conftest import PROJECT_ROOT
from tests.safebox import samples
from tests.unit.config.support import GOVERNOR, SYSTEM, row, valid_bootstrap
from trader.config import ConfigError, build_settings, default_registry
from trader.config import keys as k
from trader.config.consistency import (
    FEE_CEILING_NEEDS_YOU,
    ceiling_issues,
    require_within_ceilings,
)
from trader.config.registry import AnyKey
from trader.config.rows import ActorRef
from trader.config.vocab import AiReach, KeyClass
from trader_domain.guard_wire import CeilingView, decode
from trader_domain.risk_limits import SETTLEMENT_DIRECTIONS, settlement_looser_keys
from trader_domain.settlement import SettlementLimits
from trader_domain.venues import VenueId
from trader_safebox import wire

KR1_DEFAULTS: dict[str, object] = {
    "risk.limits.settlement.max_usdt_usd_basis": Decimal("0.02"),
    "risk.limits.settlement.two_leg_max_basis": Decimal("0.01"),
    "risk.inv.settlement.quote_max_age_ms": 120_000,
    "risk.inv.settlement.clear_s": 3600,
    "venue.kraken.fee_max_taker_bps": Decimal(10),
    "venue.kraken.funding_reserve_h": 24,
    "venue.kraken.funding_risk_h": 24,
    "venue.kraken.collar_margin": Decimal("0.02"),
    "venue.kraken.trailing_max": 30,
    "venue.fixed_ip": "84.8.101.215",
}
HARD = frozenset(
    {
        "risk.limits.settlement.max_usdt_usd_basis",
        "risk.limits.settlement.two_leg_max_basis",
        "venue.kraken.fee_max_taker_bps",
        "venue.fixed_ip",
    }
)


def test_plan_defaults_classes_ai_reach_and_export_are_exact() -> None:
    registry = default_registry()
    settings = build_settings(valid_bootstrap())
    text = (PROJECT_ROOT / "config/settings/defaults.export.toml").read_text(encoding="utf-8")
    exported = tomllib.loads(text)["config"]
    assert {key.name for key in k.SETTLEMENT_KEYS} == set(KR1_DEFAULTS)
    for name, expected in KR1_DEFAULTS.items():
        key = registry.resolve(name)
        assert settings.values[name] == expected
        assert type(settings.values[name]) is type(expected)
        assert key.cls is (KeyClass.H if name in HARD else KeyClass.C)
        rule = registry.rule_for(name)
        assert rule is not None
        assert rule.ai_reach is AiReach.NEVER
        assert "proposed default, not financial advice, to be calibrated" in key.source
        assert exported[name] == (str(expected) if isinstance(expected, Decimal) else expected)
    assert SettlementLimits.from_values(settings.values).clear_s == 3600


@pytest.mark.parametrize("actor", [GOVERNOR, SYSTEM])
@pytest.mark.parametrize("key", [k.RISK_SETTLEMENT_MAX_BASIS, k.RISK_SETTLEMENT_TWO_LEG_MAX_BASIS])
def test_hard_settlement_limits_cannot_be_written_by_ai_or_system(
    actor: ActorRef, key: AnyKey
) -> None:
    with pytest.raises(ConfigError):
        build_settings(valid_bootstrap(), (row(key, '"0.01"', actor=actor),))


@pytest.mark.parametrize(
    ("key", "value"),
    [
        (k.RISK_SETTLEMENT_MAX_BASIS, '"0.0049"'),
        (k.RISK_SETTLEMENT_MAX_BASIS, '"0.0501"'),
        (k.VENUE_FIXED_IP, '"84.8.101.215/32"'),
        (k.VENUE_KRAKEN_TRAILING_MAX, "51"),
        (k.VENUE_KRAKEN_COLLAR_MARGIN, '"0.2"'),
    ],
)
def test_technical_ranges_are_enforced(key: AnyKey, value: str) -> None:
    with pytest.raises(ConfigError):
        default_registry().parse_value(key, value)


def test_two_leg_threshold_above_extreme_is_refused_by_the_loader() -> None:
    with pytest.raises(ConfigError, match="two_leg_max_basis must not exceed"):
        build_settings(valid_bootstrap(), (row(k.RISK_SETTLEMENT_TWO_LEG_MAX_BASIS, '"0.03"'),))


def test_loader_and_changed_startup_ceilings_use_the_same_fee_and_basis_refusals() -> None:
    view = replace(
        decode(CeilingView, wire.encode(samples.ceiling_view())),
        f_v={VenueId.KRAKEN: Decimal("0.0010")},
    )
    settings = build_settings(valid_bootstrap(), ceilings=view, basis_ceiling=Decimal("0.02"))
    require_within_ceilings(settings.values, view, basis_ceiling=Decimal("0.02"))
    with pytest.raises(ConfigError, match="Kraken fee cap above the safe box's fee ceiling"):
        build_settings(
            valid_bootstrap(),
            (row(k.VENUE_KRAKEN_FEE_MAX_TAKER_BPS, '"10.0000001"'),),
            ceilings=view,
        )
    changed = replace(view, f_v={VenueId.KRAKEN: Decimal("0.00099999999")})
    issues = ceiling_issues(settings.values, changed, basis_ceiling=Decimal("0.019"))
    assert {issue.key for issue in issues} == {
        k.VENUE_KRAKEN_FEE_MAX_TAKER_BPS.name,
        k.RISK_SETTLEMENT_MAX_BASIS.name,
    }
    with pytest.raises(ConfigError):
        require_within_ceilings(settings.values, changed, basis_ceiling=Decimal("0.019"))
    assert FEE_CEILING_NEEDS_YOU.en in str(issues)


def test_fee_comparison_is_exact_even_with_a_tiny_global_decimal_context() -> None:
    view = replace(
        decode(CeilingView, wire.encode(samples.ceiling_view())),
        f_v={VenueId.KRAKEN: Decimal("0.001000000001")},
    )
    values = {k.VENUE_KRAKEN_FEE_MAX_TAKER_BPS.name: Decimal("10.000000011")}
    with localcontext() as context:
        context.prec = 2
        context.traps[Inexact] = True
        assert len(ceiling_issues(values, view, basis_ceiling=None)) == 1


def test_all_three_tighter_directions_are_lower_and_read_no_default() -> None:
    expected = {
        "risk.limits.settlement.max_usdt_usd_basis",
        "risk.limits.settlement.two_leg_max_basis",
        "venue.kraken.fee_max_taker_bps",
    }
    assert set(SETTLEMENT_DIRECTIONS) == expected
    reference = {key: Decimal(1) for key in expected}
    assert settlement_looser_keys(reference, reference) == ()
    for key in expected:
        assert settlement_looser_keys({**reference, key: Decimal("0.9")}, reference) == ()
        assert settlement_looser_keys({**reference, key: Decimal("1.1")}, reference) == (key,)
    with pytest.raises(ValueError, match="missing"):
        settlement_looser_keys({}, reference)
