"""The coin map's keys (multi-venue plan .cache/mv-design/PLAN.md, task MV2).

``map.max_price_dev``, ``map.confirm_reads``, ``map.confirm_gap_s`` and ``map.alias_rho`` are class
C with AI reach NEVER (the plan's section 5.1, law 3), their defaults are typed in here from the
plan's task MV2 (not read back from ``keys.py``), they carry the label of a proposed default, their
technical ranges hold at the edges, and their defaults build the L0 ``CoinMapPolicy``.
``test_defaults.py`` (coverage of every default) and ``test_properties.py`` (the Python type of
every key) take their rows from the table below.
"""

from collections.abc import Mapping
from decimal import Decimal
from types import MappingProxyType
from typing import Final

import pytest

from tests.unit.config.support import GOVERNOR, HUMAN, SYSTEM, row, valid_bootstrap
from trader.config import ConfigError, Settings, build_settings, default_registry
from trader.config import keys as k
from trader.config.vocab import AiReach, KeyClass
from trader_domain.coin_map import MAX_PRICE_DEV, CoinMapPolicy

MAP_DEFAULTS: Final[Mapping[str, object]] = MappingProxyType(
    {
        "map.max_price_dev": Decimal("0.02"),
        "map.confirm_reads": 2,
        "map.confirm_gap_s": 60,
        "map.alias_rho": Decimal("0.95"),
    }
)
"""The plan's task MV2, "Keys (class C)": typed in."""


@pytest.fixture(scope="module")
def defaults() -> Settings:
    return build_settings(valid_bootstrap())


def test_the_table_names_exactly_the_map_keys() -> None:
    assert {key.name for key in k.MV_KEYS} == set(MAP_DEFAULTS)
    registered = [key.name for key in k.REGISTERED_KEYS]
    for name in MAP_DEFAULTS:
        assert registered.count(name) == 1, name


@pytest.mark.parametrize("name", sorted(MAP_DEFAULTS))
def test_every_map_key_is_class_c_never_reached_by_an_ai_and_labelled(
    defaults: Settings, name: str
) -> None:
    registry = default_registry()
    key = registry.resolve(name)
    rule = registry.rule_for(name)
    assert key.cls is KeyClass.C
    assert rule is not None
    assert rule.ai_reach is AiReach.NEVER
    assert key.source.startswith("proposed default, not financial advice, to be calibrated")
    assert defaults.values[name] == MAP_DEFAULTS[name]
    assert type(defaults.values[name]) is type(MAP_DEFAULTS[name])


def test_the_defaults_build_the_coin_map_policy(defaults: Settings) -> None:
    policy = CoinMapPolicy(
        max_price_dev=defaults.values["map.max_price_dev"],  # type: ignore[arg-type]
        confirm_reads=defaults.values["map.confirm_reads"],  # type: ignore[arg-type]
        confirm_gap_s=defaults.values["map.confirm_gap_s"],  # type: ignore[arg-type]
        alias_rho=defaults.values["map.alias_rho"],  # type: ignore[arg-type]
    )
    assert policy.max_price_dev == Decimal("0.02")
    assert k.MAP_PRICE_DEV_MAX == MAX_PRICE_DEV


@pytest.mark.parametrize(
    ("name", "inside", "outside"),
    [
        ("map.max_price_dev", '"0.5"', '"0.51"'),
        ("map.max_price_dev", '"0.0001"', '"0"'),
        ("map.max_price_dev", '"0.02"', "0.02"),
        ("map.confirm_reads", "2", "1"),
        ("map.confirm_reads", "100", "101"),
        ("map.confirm_gap_s", "1", "0"),
        ("map.confirm_gap_s", "86400", "86401"),
        ("map.confirm_gap_s", "60", "true"),
        ("map.alias_rho", '"1"', '"1.01"'),
        ("map.alias_rho", '"0.01"', '"0"'),
    ],
)
def test_the_technical_ranges_hold_at_their_edges(name: str, inside: str, outside: str) -> None:
    registry = default_registry()
    key = registry.resolve(name)
    registry.parse_value(key, inside)
    with pytest.raises(ConfigError):
        registry.parse_value(key, outside)


def test_a_map_row_is_refused_whoever_writes_it() -> None:
    """Class C: a code constant, changed only by a software release (no row, not even his)."""
    key = default_registry().resolve("map.max_price_dev")
    for actor in (HUMAN, SYSTEM, GOVERNOR):
        with pytest.raises(ConfigError):
            build_settings(valid_bootstrap(), [row(key, '"0.03"', actor=actor)])
