"""The scan vocabulary: the pinned MissReason list (PLN-8), the scan families on the captured
exchangeInfo, the tiers and the ``srg_`` and ``shl_`` ids (task OP7)."""

import json
import re
from collections import Counter
from pathlib import Path
from typing import Final

import pytest

from trader_domain.canonical_json import CanonicalJsonError, content_id
from trader_domain.contract_family import ContractFamily, ContractVenue, classify_contract
from trader_domain.scan_vocab import (
    LIVE_ONLY_MISS_REASONS,
    MISS_REASON_GROUP,
    SHORTLIST_ID_PATTERN,
    SURGE_ID_PATTERN,
    BarDirection,
    BarState,
    CandleColour,
    CandleShape,
    CandleSize,
    CloseClass,
    DonchianToken,
    ExtensionArm,
    FeatureState,
    MajorTrend,
    MarketContext,
    MissGroup,
    MissReason,
    RangeClass,
    ScanFamily,
    ShortlistAction,
    ShortlistReason,
    SurgeKind,
    SurgeOutcome,
    Tier,
    ValueLabel,
    miss_group_of,
    scan_family_of,
    shortlist_change_id_of,
    surge_id_of,
)

EXCHANGE_ROWS: Final = Path(__file__).resolve().parents[1] / "domain" / "data"

# The pin of PLN-8: the OP14 table in its order, then the amendments' appends. Append-only: a
# new reason goes at the END of this tuple and of the enum, never anywhere else.
PINNED_MISS_REASONS: Final = (
    "NOT_ARMED", "ARMING_EXPIRED", "NO_AUTHORITY", "AI_UNAVAILABLE", "QUOTA",
    "NOT_SHORTLISTED", "NOT_HOT", "NO_BOOK", "DATA_QUALITY", "DATA_GAP", "SCOUT_DOWN",
    "ROUTER_DOWN", "UNDETECTED",
    "BELOW_VOLUME_FLOOR", "SPREAD", "LISTING_COOLDOWN", "SESSION_CLOSED", "BTC_SHOCK_VETO",
    "REGIME_BLOCK",
    "LINEAGE_OFF", "STAGE_SIMULATION", "COST_GATE",
    "RISK_REJECTED", "FAST_BUDGET", "SLIPPAGE_CAP", "IOC_NOT_FILLED", "LATE", "CAPACITY",
    "ALGO_SLOTS", "MANUAL_LOCK", "POSITION_CONFLICT", "MAX_POSITIONS",
    "NO_ROUTE", "GATE_REFUSED", "GUARD_BLOCKED",
)  # fmt: skip
PINNED_GROUP_SIZES: Final = {
    MissGroup.AUTHORITY: 5,
    MissGroup.DETECTION: 8,
    MissGroup.MARKET: 6,
    MissGroup.LINEAGE: 3,
    MissGroup.EXECUTION: 13,
}


def test_miss_reasons_are_the_pinned_closed_list_in_order() -> None:
    assert tuple(reason.value for reason in MissReason) == PINNED_MISS_REASONS
    assert tuple(reason.name for reason in MissReason) == PINNED_MISS_REASONS


def test_every_miss_reason_has_exactly_its_op14_group() -> None:
    assert set(MISS_REASON_GROUP) == set(MissReason)
    sizes = Counter(MISS_REASON_GROUP.values())
    assert dict(sizes) == PINNED_GROUP_SIZES
    assert miss_group_of(MissReason.BTC_SHOCK_VETO) is MissGroup.MARKET
    assert miss_group_of(MissReason.NOT_ARMED) is MissGroup.AUTHORITY
    assert miss_group_of(MissReason.NO_ROUTE) is MissGroup.EXECUTION
    with pytest.raises(TypeError):
        miss_group_of("NOT_ARMED")  # type: ignore[arg-type]


def test_the_safe_box_reasons_are_counted_on_live_only() -> None:
    assert frozenset({MissReason.GATE_REFUSED, MissReason.GUARD_BLOCKED}) == LIVE_ONLY_MISS_REASONS


def test_the_small_vocabularies_are_pinned() -> None:
    assert [tier.value for tier in Tier] == ["U", "C", "W", "H"]
    assert [family.value for family in ScanFamily] == ["CRYPTO", "TRADFI", "COINM", "QUARTERLY"]
    assert [kind.value for kind in SurgeKind] == ["PUMP", "DUMP"]
    assert [outcome.value for outcome in SurgeOutcome] == ["OPEN", "TRADED", "SKIPPED"]
    assert [state.value for state in FeatureState] == [
        "OK", "INSUFFICIENT_DATA", "STALE", "MISSING",
    ]  # fmt: skip
    assert ValueLabel.UNCALIBRATED in set(ValueLabel)
    assert ValueLabel.SAMPLE in set(ValueLabel)
    assert ValueLabel.PROXY in set(ValueLabel)
    assert [action.value for action in ShortlistAction] == ["ADDED", "REMOVED", "SKIPPED"]
    assert {reason.value for reason in ShortlistReason} >= {"PIN", "ALARM", "TOP_RANK", "CHURN"}


# --- families ------------------------------------------------------------------------------------


def test_every_known_contract_family_has_one_scan_family_and_unknown_has_none() -> None:
    expected = {
        ContractFamily.CRYPTO_PERPETUAL: ScanFamily.CRYPTO,
        ContractFamily.TRADIFI_PERPETUAL: ScanFamily.TRADFI,
        ContractFamily.COIN_M_PERPETUAL: ScanFamily.COINM,
        ContractFamily.COIN_M_DELIVERY: ScanFamily.COINM,
        ContractFamily.QUARTERLY_DELIVERY: ScanFamily.QUARTERLY,
    }
    for family in ContractFamily:
        assert scan_family_of(family) is expected.get(family)
    assert scan_family_of(ContractFamily.UNKNOWN) is None
    with pytest.raises(TypeError):
        scan_family_of("CRYPTO_PERPETUAL")  # type: ignore[arg-type]


def _classified(name: str, venue: ContractVenue) -> tuple[Counter[str], Counter[str]]:
    document = json.loads((EXCHANGE_ROWS / name).read_text(encoding="utf-8"))
    every: Counter[str] = Counter()
    trading: Counter[str] = Counter()
    for row in document["rows"]:
        family = classify_contract(
            venue, row["contractType"], row.get("underlyingType"), row["symbol"], row.get("pair")
        )
        scan = scan_family_of(family)
        key = "NONE" if scan is None else scan.value
        every[key] += 1
        if (row.get("status") or row.get("contractStatus")) == "TRADING":
            trading[key] += 1
    return every, trading


def test_scan_families_on_the_captured_exchange_info_are_pinned() -> None:
    """Family classification through the Phase 3 ContractFamily (OP7; the sibling probe's ad-hoc
    counts were wrong, test report SP-8): the 924 USD-M and 30 COIN-M rows of 2026-10-10."""
    usd_m, usd_m_trading = _classified("exchange_rows_fapi.json", ContractVenue.USD_M)
    coin_m, coin_m_trading = _classified("exchange_rows_dapi.json", ContractVenue.COIN_M)
    assert dict(usd_m) == {"CRYPTO": 703, "TRADFI": 217, "QUARTERLY": 4}
    assert dict(usd_m_trading) == {"CRYPTO": 568, "TRADFI": 217, "QUARTERLY": 4}
    assert dict(coin_m) == {"COINM": 30}
    assert dict(coin_m_trading) == {"COINM": 30}


# --- ids ------------------------------------------------------------------------------------------


def test_a_surge_id_is_the_content_id_of_symbol_kind_and_first_e() -> None:
    first = surge_id_of("ALTUSDT", SurgeKind.PUMP, 1_792_000_060_000)
    assert re.fullmatch(SURGE_ID_PATTERN, first)
    assert first == surge_id_of("ALTUSDT", SurgeKind.PUMP, 1_792_000_060_000)
    assert first == content_id(
        "srg_",
        {"v": 1, "symbol": "ALTUSDT", "kind": "PUMP", "first_event_ms": 1_792_000_060_000},
    )
    others = {
        surge_id_of("ALTUSDT", SurgeKind.DUMP, 1_792_000_060_000),
        surge_id_of("BTCUSDT", SurgeKind.PUMP, 1_792_000_060_000),
        surge_id_of("ALTUSDT", SurgeKind.PUMP, 1_792_000_060_001),
    }
    assert first not in others
    assert len(others) == 3


def test_a_shortlist_change_id_names_time_symbol_action_and_reason() -> None:
    change = shortlist_change_id_of(5, "ETHUSDT", ShortlistAction.ADDED, ShortlistReason.PIN)
    assert re.fullmatch(SHORTLIST_ID_PATTERN, change)
    assert change != shortlist_change_id_of(
        5, "ETHUSDT", ShortlistAction.ADDED, ShortlistReason.ALARM
    )
    assert change != shortlist_change_id_of(
        6, "ETHUSDT", ShortlistAction.ADDED, ShortlistReason.PIN
    )


@pytest.mark.parametrize(
    ("symbol", "moment"),
    [("altusdt", 1), ("", 1), ("ALTUSDT", -1), ("ALTUSDT", True), ("ALTUSDT", 1.0)],
)
def test_ids_refuse_a_bad_symbol_or_time(symbol: str, moment: object) -> None:
    with pytest.raises(ValueError, match=r"symbol|must be an integer"):
        surge_id_of(symbol, SurgeKind.PUMP, moment)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match=r"symbol|must be an integer"):
        shortlist_change_id_of(
            moment,  # type: ignore[arg-type]
            symbol,
            ShortlistAction.ADDED,
            ShortlistReason.PIN,
        )


def test_ids_refuse_a_value_outside_their_enum() -> None:
    with pytest.raises(TypeError):
        surge_id_of("ALTUSDT", "PUMP", 1)  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        shortlist_change_id_of(1, "ALTUSDT", "ADDED", ShortlistReason.PIN)  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        shortlist_change_id_of(1, "ALTUSDT", ShortlistAction.ADDED, "PIN")  # type: ignore[arg-type]
    with pytest.raises(CanonicalJsonError):
        content_id("SRG_", {"v": 1})


def test_the_donchian_tokens_are_pinned() -> None:
    """LR-2 / LR-10 2(d): S5's closed token set {UP, DOWN, INSIDE} plus UNKNOWN."""
    assert [token.value for token in DonchianToken] == ["UP", "DOWN", "INSIDE", "UNKNOWN"]
    assert [token.name for token in DonchianToken] == ["UP", "DOWN", "INSIDE", "UNKNOWN"]


def test_the_bar_primitive_vocabularies_are_pinned() -> None:
    """OP7-C knowledge part 1 (NIS-C00 7.0 A, W5-P04): closed, append-only token sets whose
    names are their values."""
    assert [m.value for m in BarState] == [m.name for m in BarState] == [
        "OK", "INSUFFICIENT", "UNKNOWN",
    ]  # fmt: skip
    assert [m.value for m in CandleColour] == [m.name for m in CandleColour] == [
        "WHITE", "BLACK", "NEITHER",
    ]  # fmt: skip
    assert [m.value for m in CandleSize] == [m.name for m in CandleSize] == [
        "DOJI", "SMALL", "LONG", "XLONG",
    ]  # fmt: skip
    assert [m.value for m in CandleShape] == [m.name for m in CandleShape] == [
        "UMBRELLA", "INV_UMBRELLA",
    ]  # fmt: skip
    assert [m.value for m in RangeClass] == [m.name for m in RangeClass] == [
        "NARROW", "NORMAL", "WIDE",
    ]  # fmt: skip
    assert [m.value for m in CloseClass] == [m.name for m in CloseClass] == [
        "LOW", "MID", "HIGH",
    ]  # fmt: skip
    assert [m.value for m in BarDirection] == [m.name for m in BarDirection] == [
        "UP", "DOWN", "UNCHANGED",
    ]  # fmt: skip


def test_the_bar_context_vocabularies_are_pinned() -> None:
    """OP7-C knowledge part 6 (NIS-C01 7.0 B): closed, append-only token sets whose names are
    their values."""
    assert [m.value for m in MarketContext] == [m.name for m in MarketContext] == [
        "CTX_UP", "CTX_DN", "RANGE", "NEITHER",
    ]  # fmt: skip
    assert [m.value for m in ExtensionArm] == [m.name for m in ExtensionArm] == [
        "RSI", "EMA_GAP",
    ]  # fmt: skip
    assert [m.value for m in MajorTrend] == [m.name for m in MajorTrend] == [
        "MAJ_UP", "MAJ_DN", "MAJ_FLAT",
    ]  # fmt: skip
