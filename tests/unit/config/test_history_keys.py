"""The keys of the candle history (Phase 3, task T14): documents, class, bounds, settings.

The defaults themselves are pinned in ``test_defaults.py``. Here: the name is written in the two
documents that own it, the key is class H with AI reach NEVER, the range is enforced when the
settings load (``intel.history.min_days`` 1 to 90, ``weight_per_min`` 1 to 2400, ``concurrency`` 1
to 16), and the history settings are built from the loaded values without a default of their own.
"""

from collections.abc import Sequence
from typing import Final

import pytest

from tests.conftest import PROJECT_ROOT
from tests.unit.config.support import row, valid_bootstrap
from trader.config import ConfigError, ConfigRow, IssueKind, build_settings, default_registry
from trader.config import keys as k
from trader.config.vocab import AiReach, KeyClass
from trader.marketdata.history import HISTORY_SETTINGS_KEYS, HistorySettings
from trader_domain.candles import Timeframe
from trader_domain.market_quality import CRITICAL_TIMEFRAMES

DOCS: Final = PROJECT_ROOT / "docs"
NAMES: Final = [key.name for key in k.PHASE_3_HISTORY_KEYS]
BOUNDS: Final = {
    "intel.history.min_days": (k.INTEL_HISTORY_MIN_DAYS, 1, 90),
    "intel.history.weight_per_min": (k.INTEL_HISTORY_WEIGHT_PER_MIN, 1, 2400),
    "intel.history.concurrency": (k.INTEL_HISTORY_CONCURRENCY, 1, 16),
}


def refused(rows: Sequence[ConfigRow]) -> ConfigError:
    with pytest.raises(ConfigError) as caught:
        build_settings(valid_bootstrap(), rows)
    return caught.value


def test_the_three_history_keys_are_registered_once_and_apart_from_the_other_groups() -> None:
    assert NAMES == [
        "intel.history.min_days",
        "intel.history.weight_per_min",
        "intel.history.concurrency",
    ]
    registered = [key.name for key in k.REGISTERED_KEYS]
    for name in NAMES:
        assert registered.count(name) == 1
    for other in (k.PHASE_3_KEYS, k.PHASE_3_HUB_KEYS, k.PHASE_2_KEYS, k.STEP_1B_KEYS):
        assert not set(NAMES) & {key.name for key in other}


@pytest.mark.parametrize("name", NAMES)
def test_every_history_key_is_class_h_and_never_reachable_by_an_ai(name: str) -> None:
    registry = default_registry()
    key = registry.resolve(name)
    rule = registry.rule_for(name)
    assert key.cls is KeyClass.H
    assert rule is not None
    assert rule.ai_reach is AiReach.NEVER
    assert rule.prefix == "intel."
    assert "PROPOSED" not in key.source
    assert key.source.strip()
    assert not key.secret_reference


@pytest.mark.parametrize("name", NAMES)
@pytest.mark.parametrize("document", ["GLOSSARY.md", "MARKET_INTELLIGENCE.md"])
def test_every_history_key_is_named_in_the_documents_that_own_it(name: str, document: str) -> None:
    text = (DOCS / document).read_text(encoding="utf-8")
    assert f"`{name}`" in text, f"{name} is not in {document}"
    assert "Phase 3, task T14" in text


def test_the_decision_frames_stay_a_documented_constant_as_the_registry_has_no_list_key() -> None:
    assert CRITICAL_TIMEFRAMES == (Timeframe.M15, Timeframe.H1, Timeframe.H4)
    assert "intel.critical.timeframes" not in {key.name for key in k.REGISTERED_KEYS}
    glossary = (DOCS / "GLOSSARY.md").read_text(encoding="utf-8")
    assert "`intel.critical.timeframes` (15m, 1h, 4h) stay a documented constant" in glossary


@pytest.mark.parametrize("name", NAMES)
def test_the_bounds_of_a_history_key_are_the_ones_the_settings_check(name: str) -> None:
    key, low, high = BOUNDS[name]
    for good in (low, high):
        if key is k.INTEL_HISTORY_WEIGHT_PER_MIN and good == high:
            # in range, but no share of the pool can hold the whole pool beside the reserve of
            # the hub's urgent reads (the rule below): refused as a contradiction, not a range
            assert refused([row(key, str(good))]).kinds == {IssueKind.CONTRADICTION}
            continue
        settings = build_settings(valid_bootstrap(), [row(key, str(good))])
        assert settings.values[name] == good
    for bad in (low - 1, high + 1):
        assert refused([row(key, str(bad))]).kinds == {IssueKind.INVALID_VALUE}


@pytest.mark.parametrize(
    ("pace", "fraction", "books", "accepted"),
    [
        (610, "0.5", "25", True),  # 1200 of the pool, less 25 x 20 + 90 = 590
        (611, "0.5", "25", False),
        (1210, "0.75", "25", True),  # 1800 less 590
        (1211, "0.75", "25", False),
        (1010, "0.5", "5", True),  # 1200 less 5 x 20 + 90 = 190
        (1011, "0.5", "5", False),
    ],
)
def test_the_pace_of_the_history_leaves_the_reserve_of_the_urgent_reads_free(
    pace: int, fraction: str, books: str, accepted: bool
) -> None:
    """Hardening finding H6-F1: the history pace and the book snapshots of a reconnect cannot
    both fit in the share of the pool when the pace is above it less the reserve."""
    rows = [
        row(k.INTEL_HISTORY_WEIGHT_PER_MIN, str(pace)),
        row(k.RATE_IP_WEIGHT_FRACTION, fraction),
        row(k.BOOK_MAX_SYMBOLS, books),
    ]
    if accepted:
        settings = build_settings(valid_bootstrap(), rows)
        assert settings.values["intel.history.weight_per_min"] == pace
    else:
        error = refused(rows)
        assert error.kinds == {IssueKind.CONTRADICTION}
        assert {issue.key for issue in error.issues} == {"intel.history.weight_per_min"}


@pytest.mark.parametrize("name", NAMES)
@pytest.mark.parametrize("value", ['"30"', "30.0", "true"])
def test_a_history_key_of_the_wrong_type_is_refused(name: str, value: str) -> None:
    key, _, _ = BOUNDS[name]
    error = refused([row(key, value)])
    assert error.kinds <= {IssueKind.WRONG_TYPE, IssueKind.INVALID_VALUE}
    assert error.kinds


def test_the_history_settings_are_built_from_the_loaded_settings() -> None:
    settings = build_settings(
        valid_bootstrap(),
        [
            row(k.INTEL_HISTORY_MIN_DAYS, "14"),
            row(k.INTEL_HISTORY_WEIGHT_PER_MIN, "300"),
            row(k.INTEL_HISTORY_CONCURRENCY, "2"),
        ],
    )
    built = HistorySettings.from_values(settings.values)
    assert (built.min_days, built.weight_per_min, built.concurrency) == (14, 300, 2)
    assert set(HISTORY_SETTINGS_KEYS) == set(NAMES)
    assert set(HISTORY_SETTINGS_KEYS) <= set(settings.values)


def test_the_defaults_alone_are_the_documented_numbers() -> None:
    built = HistorySettings.from_values(build_settings(valid_bootstrap()).values)
    assert (built.min_days, built.weight_per_min, built.concurrency) == (30, 600, 4)
