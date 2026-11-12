"""Router-down protection evidence remains factual, worst-case and never grants readiness.

The FN28 columns (a trailing leg's callback rate, a liquidation price's source) have controls
that run their subject on concrete inputs; a mutation test beside each rewrites the original
module source once (exact single match), executes it in a fresh namespace and shows the same
control RED. The controls take a module namespace, so the original and every mutant build
their own inputs.
"""

from collections.abc import Callable, Mapping
from dataclasses import replace
from decimal import Decimal
from typing import Any, Final, cast

import pytest

from tests.conftest import PROJECT_ROOT
from trader_domain import guard_view
from trader_domain.contract_family import ContractVenue, QuantityUnit
from trader_domain.guard_view import (
    LiquidationSource,
    ProtectionState,
    ProtectionView,
    ProtectiveKind,
    ProtectiveLeg,
    RouterDownView,
)
from trader_domain.portal_view import AgeStatus
from trader_domain.risk_intent import RiskBook
from trader_domain.venues import InstrumentKey, VenueId

D = Decimal
BTC = InstrumentKey(ContractVenue.USD_M, "BTCUSDT")
ETH = InstrumentKey(ContractVenue.USD_M, "ETHUSDT")
OKX_BTC = InstrumentKey(ContractVenue.OKX_SWAP, "BTC-USDT-SWAP")
MS = 1_000_000

type Namespace = Mapping[str, Any]

_ORIGINAL: Final[Namespace] = vars(guard_view)
_SOURCE: Final = PROJECT_ROOT / "src" / "trader_domain" / "guard_view.py"


def stop(verified_at_utc_ns: int | None = 42, order_id: str = "stop-1") -> ProtectiveLeg:
    return ProtectiveLeg(ProtectiveKind.STOP, order_id, D("81518.60"), verified_at_utc_ns)


def take_profit(verified_at_utc_ns: int | None = 42, order_id: str = "tp-1") -> ProtectiveLeg:
    return ProtectiveLeg(ProtectiveKind.TAKE_PROFIT, order_id, D("82760.00"), verified_at_utc_ns)


def row(
    state: ProtectionState = ProtectionState.VERIFIED,
    legs: tuple[ProtectiveLeg, ...] | None = None,
    **overrides: Any,
) -> ProtectionView:
    fields: dict[str, Any] = {
        "instrument": BTC,
        "mode": RiskBook.LIVE,
        "state": state,
        "as_of_ms": 40,
        "source_version": "fixture-v1",
        "size": D("0.002"),
        "entry_price": D("82000.00"),
        "mark_price": D("82100.00"),
        "liquidation_price": D("41000.00"),
        "legs": (stop(), take_profit()) if legs is None else legs,
    }
    fields.update(overrides)
    if "liquidation_source" not in overrides:
        # FN28: a shown liquidation price names its source; a dash names none.
        shown = fields["liquidation_price"] is not None
        fields["liquidation_source"] = LiquidationSource.EXCHANGE_POSITION if shown else None
    return ProtectionView(**fields)


# --- the row shape: position columns, venue, unit and mode -----------------------------------


def test_verified_row_carries_the_router_down_columns() -> None:
    verified = row()
    assert verified.instrument.symbol == "BTCUSDT"
    assert (verified.size, verified.entry_price, verified.mark_price) == (
        D("0.002"),
        D("82000.00"),
        D("82100.00"),
    )
    assert verified.liquidation_price == D("41000.00")
    assert [(leg.kind, leg.exchange_order_id, leg.price) for leg in verified.legs] == [
        (ProtectiveKind.STOP, "stop-1", D("81518.60")),
        (ProtectiveKind.TAKE_PROFIT, "tp-1", D("82760.00")),
    ]
    assert verified.venue is VenueId.BINANCE
    assert verified.size_unit is QuantityUnit.BASE


def test_okx_row_states_its_size_in_contracts_of_its_own_account() -> None:
    okx = row(instrument=OKX_BTC, size=D("-100"))
    assert okx.size_unit is QuantityUnit.CONTRACT_LINEAR
    assert okx.venue is VenueId.OKX
    assert okx.size == D("-100")


def test_trailing_leg_may_have_no_price_but_stop_and_take_profit_need_one() -> None:
    trailing = ProtectiveLeg(ProtectiveKind.TRAILING, "trail-1", None, 42)
    assert row(legs=(stop(), trailing)).legs[1].price is None
    for kind in (ProtectiveKind.STOP, ProtectiveKind.TAKE_PROFIT):
        with pytest.raises(ValueError, match="requires its price"):
            ProtectiveLeg(kind, "x-1", None, 42)


@pytest.mark.parametrize("mode", [RiskBook.PAPER, RiskBook.SIMULATION, RiskBook.BACKTEST])
def test_a_non_live_position_is_never_shown_as_exchange_protected(mode: RiskBook) -> None:
    with pytest.raises(ValueError, match="LIVE positions only"):
        row(mode=mode)


def test_missing_liquidation_price_needs_a_reason_and_a_present_one_none() -> None:
    absent = row(liquidation_price=None, liquidation_reason="cross margin: not read yet")
    assert absent.liquidation_price is None
    with pytest.raises(ValueError, match="missing liquidation price needs its reason"):
        row(liquidation_price=None)
    with pytest.raises(ValueError, match="carries no missing reason"):
        row(liquidation_reason="stray")
    with pytest.raises(ValueError, match="liquidation_reason must be non-empty text"):
        row(liquidation_price=None, liquidation_reason=" ")


@pytest.mark.parametrize(
    ("field", "bad", "message"),
    [
        ("size", D(0), "non-zero finite Decimal"),
        ("size", D("-0"), "non-zero finite Decimal"),
        ("size", D("NaN"), "non-zero finite Decimal"),
        ("size", 1.0, "non-zero finite Decimal"),
        ("entry_price", D(0), "entry_price must be a positive finite Decimal"),
        ("entry_price", D("-1"), "entry_price must be a positive finite Decimal"),
        ("mark_price", D(0), "mark_price must be a positive finite Decimal"),
        ("mark_price", D("Infinity"), "mark_price must be a positive finite Decimal"),
        ("liquidation_price", D(0), "liquidation_price must be a positive finite Decimal"),
        ("liquidation_price", D("NaN"), "liquidation_price must be a positive finite Decimal"),
        ("as_of_ms", -1, "non-negative integer timestamp"),
        ("as_of_ms", 40.0, "non-negative integer timestamp"),
        ("source_version", " ", "source_version must be non-empty text"),
        ("reason", "", "reason must be non-empty text"),
    ],
)
def test_invalid_position_values_are_refused(field: str, bad: object, message: str) -> None:
    overrides: dict[str, Any] = {field: bad}
    with pytest.raises(ValueError, match=message):
        row(**overrides)


@pytest.mark.parametrize("price", [D(0), D("-1"), D("NaN"), D("Infinity")])
@pytest.mark.parametrize("kind", list(ProtectiveKind))
def test_protective_order_prices_are_validated(kind: ProtectiveKind, price: Decimal) -> None:
    with pytest.raises(ValueError, match="positive finite Decimal"):
        ProtectiveLeg(kind, "x-1", price, None)


@pytest.mark.parametrize("order_id", [None, "", " ", 7])
def test_every_protective_order_has_its_own_id(order_id: object) -> None:
    with pytest.raises(ValueError, match="exchange_order_id must be non-empty text"):
        ProtectiveLeg(ProtectiveKind.STOP, cast("Any", order_id), D("1"), None)


def test_leg_verification_time_is_a_timestamp() -> None:
    with pytest.raises(ValueError, match="non-negative integer timestamp"):
        ProtectiveLeg(ProtectiveKind.STOP, "x-1", D("1"), -1)
    with pytest.raises(ValueError, match="non-negative integer timestamp"):
        ProtectiveLeg(ProtectiveKind.STOP, "x-1", D("1"), cast("Any", 42.0))


def test_duplicate_order_ids_in_a_row_are_refused() -> None:
    with pytest.raises(ValueError, match="duplicate protective order ids"):
        row(legs=(stop(order_id="same"), take_profit(order_id="same")))


# --- native types ---------------------------------------------------------------------------


def test_plain_strings_and_foreign_objects_are_refused() -> None:
    with pytest.raises(TypeError, match="native protection state"):
        row(state=cast("Any", "VERIFIED"))
    with pytest.raises(TypeError, match="native risk book"):
        row(mode=cast("Any", "LIVE"))
    with pytest.raises(TypeError, match="native instrument key"):
        row(instrument=cast("Any", "USD_M:BTCUSDT"))
    with pytest.raises(TypeError, match="native protective order kind"):
        ProtectiveLeg(cast("Any", "STOP"), "x-1", D("1"), None)
    with pytest.raises(TypeError, match="every protective order must be a ProtectiveLeg"):
        row(legs=cast("Any", (("STOP", "x-1", D("1"), 42),)))
    with pytest.raises(TypeError, match="every router-down row must be a ProtectionView"):
        RouterDownView(cast("Any", ("not a row",)), 40, "fixture-v1")


def test_mutable_sequences_are_refused_so_a_view_stays_as_validated() -> None:
    with pytest.raises(TypeError, match="legs must be a native tuple"):
        row(legs=cast("Any", [stop()]))
    with pytest.raises(TypeError, match="rows must be a native tuple"):
        RouterDownView(cast("Any", [row()]), 40, "fixture-v1")


# --- the state follows from the legs --------------------------------------------------------


@pytest.mark.parametrize(
    "legs",
    [
        (),
        (take_profit(),),
        (stop(verified_at_utc_ns=None),),
        (stop(), take_profit(verified_at_utc_ns=None)),
        (ProtectiveLeg(ProtectiveKind.TRAILING, "trail-1", None, 42),),
    ],
)
def test_verified_requires_a_stop_and_every_order_verified(
    legs: tuple[ProtectiveLeg, ...],
) -> None:
    with pytest.raises(ValueError, match="verified protection requires"):
        row(ProtectionState.VERIFIED, legs)


def test_pending_has_a_stop_and_an_order_still_unverified() -> None:
    pending = row(ProtectionState.PENDING, (stop(), take_profit(verified_at_utc_ns=None)))
    assert pending.protection_verified_ns is None
    assert pending.verification_age(41, 2) is None
    with pytest.raises(ValueError, match="pending protection requires"):
        row(ProtectionState.PENDING, (stop(), take_profit()))
    with pytest.raises(ValueError, match="pending protection requires"):
        row(ProtectionState.PENDING, (take_profit(verified_at_utc_ns=None),))
    with pytest.raises(ValueError, match="pending protection requires"):
        row(ProtectionState.PENDING, ())


def test_missing_has_a_reason_and_no_stop_but_keeps_the_other_orders_as_facts() -> None:
    bare = row(ProtectionState.MISSING, (), reason="no stop read")
    with_tp = row(ProtectionState.MISSING, (take_profit(),), reason="take-profit only")
    assert bare.reason == "no stop read"
    assert with_tp.legs == (take_profit(),)
    assert with_tp.protection_verified_ns is None
    with pytest.raises(ValueError, match="missing protection needs a reason"):
        row(ProtectionState.MISSING, ())
    for legs in ((stop(),), (stop(verified_at_utc_ns=None),), (take_profit(), stop())):
        with pytest.raises(ValueError, match="missing protection needs a reason and no stop"):
            row(ProtectionState.MISSING, legs, reason="none")


def test_unknown_has_a_reason_and_never_claims_a_verification() -> None:
    unknown = row(ProtectionState.UNKNOWN, (stop(verified_at_utc_ns=None),), reason="read failed")
    assert unknown.protection_verified_ns is None
    with pytest.raises(ValueError, match="unknown protection needs a reason"):
        row(ProtectionState.UNKNOWN, ())
    with pytest.raises(ValueError, match="unknown protection needs a reason and no verified"):
        row(ProtectionState.UNKNOWN, (stop(),), reason="read failed")
    with pytest.raises(ValueError, match="unknown protection needs a reason and no verified"):
        row(ProtectionState.UNKNOWN, (stop(None), take_profit()), reason="read failed")


def test_verification_cannot_be_later_than_its_own_fact() -> None:
    assert row(legs=(stop(40 * MS + 999_999),)).protection_verified_ns == 40 * MS + 999_999
    with pytest.raises(ValueError, match="verification is later than its fact"):
        row(legs=(stop(41 * MS),))
    with pytest.raises(ValueError, match="verification is later than its fact"):
        row(legs=(stop(), take_profit(41 * MS)))


# --- worst-case ages ------------------------------------------------------------------------


def test_row_verification_age_is_its_oldest_order() -> None:
    verified = row(legs=(stop(30 * MS), take_profit(10 * MS)), as_of_ms=40)
    assert verified.protection_verified_ns == 10 * MS
    age = verified.verification_age(15, 5)
    assert age is not None
    assert (age.as_of_ms, age.age_ms, age.status) == (10, 5, AgeStatus.STALE)
    assert verified.freshness(41, 2).status is AgeStatus.FRESH


def test_view_headline_is_the_oldest_verification_of_several_rows() -> None:
    rows = (row(legs=(stop(42),)), row(instrument=ETH, legs=(stop(30, "stop-eth"),)))
    view = RouterDownView(rows, 40, "fixture-v1")
    assert view.verified_count == 2
    assert view.unprotected_count == 0
    assert view.protection_verified_ns == 30


def test_view_headline_is_absent_while_any_position_is_not_verified() -> None:
    unknown = row(
        ProtectionState.UNKNOWN,
        (stop(None, "stop-eth"),),
        instrument=ETH,
        reason="read failed",
    )
    view = RouterDownView((row(legs=(stop(42),)), unknown), 40, "fixture-v1")
    assert view.verified_count == 1
    assert view.unprotected_count == 1
    assert view.protection_verified_ns is None
    assert view.verification_age(41, 2) is None
    only_unknown = RouterDownView((unknown,), 40, "fixture-v1")
    assert (only_unknown.verified_count, only_unknown.protection_verified_ns) == (0, None)


def test_view_freshness_follows_its_oldest_row() -> None:
    old = row(as_of_ms=2_000, legs=(stop(2_000 * MS),))
    new = row(instrument=ETH, as_of_ms=9_000, legs=(stop(9_000 * MS, "stop-eth"),))
    view = RouterDownView((new, old), 10_000, "fixture-v1")
    assert view.oldest_as_of_ms == 2_000
    # At 10_500 with a 2_000 ms threshold the view's own read (500 ms) and the newer row
    # (1_500 ms) are fresh; the 8_500 ms old row makes the whole view stale.
    assert new.freshness(10_500, 2_000).status is AgeStatus.FRESH
    assert old.freshness(10_500, 2_000).status is AgeStatus.STALE
    freshness = view.freshness(10_500, 2_000)
    assert (freshness.as_of_ms, freshness.age_ms, freshness.status) == (
        2_000,
        8_500,
        AgeStatus.STALE,
    )
    verification = view.verification_age(10_500, 2_000)
    assert verification is not None
    assert (verification.as_of_ms, verification.status) == (2_000, AgeStatus.STALE)


def test_view_boundaries_and_an_empty_view() -> None:
    view = RouterDownView((row(),), 40, "fixture-v1")
    assert view.freshness(41, 2).status is AgeStatus.FRESH
    assert view.freshness(42, 2).status is AgeStatus.STALE
    assert view.freshness(39, 2).status is AgeStatus.FUTURE
    flat = RouterDownView((), 40, "fixture-v1")
    assert (flat.verified_count, flat.unprotected_count, flat.protection_verified_ns) == (
        0,
        0,
        None,
    )
    assert flat.oldest_as_of_ms == 40
    assert not hasattr(flat, "ready")


def test_duplicate_instruments_and_future_rows_are_refused() -> None:
    with pytest.raises(ValueError, match="duplicate instrument"):
        RouterDownView((row(), row()), 40, "fixture-v1")
    with pytest.raises(ValueError, match="later than its view"):
        RouterDownView((row(),), 39, "fixture-v1")
    assert RouterDownView((row(),), 40, "fixture-v1").rows == (row(),)


def test_view_time_and_source_are_validated() -> None:
    with pytest.raises(ValueError, match="non-negative integer timestamp"):
        RouterDownView((), -1, "fixture-v1")
    with pytest.raises(ValueError, match="source_version"):
        RouterDownView((), 40, " ")


def test_rows_stay_as_validated() -> None:
    verified = row()
    with pytest.raises(ValueError, match="verified protection requires"):
        replace(verified, legs=(take_profit(),))


# --- FN28 columns: the callback rate and the liquidation source -------------------------------


def _mutant(old: str, new: str) -> Namespace:
    """The original module source with one exact edit, executed in a fresh namespace."""
    text = _SOURCE.read_text(encoding="utf-8")
    assert text.count(old) == 1, f"mutation anchor not unique: {old!r}"
    namespace: dict[str, Any] = {"__name__": "mutant_guard_view"}
    exec(compile(text.replace(old, new), str(_SOURCE), "exec"), namespace)  # noqa: S102
    return namespace


def _refused(build: Callable[[], object]) -> bool:
    """Whether building the value is refused by its own validation."""
    try:
        build()
    except (TypeError, ValueError):
        return True
    return False


def _check_callback_rate(ns: Namespace) -> list[str]:
    """A TRAILING leg keeps a positive callback rate or None (not read); no other leg has one."""
    leg, kind = ns["ProtectiveLeg"], ns["ProtectiveKind"]
    cases: tuple[tuple[str, Any, object, bool], ...] = (
        ("trailing 0.5 %", kind.TRAILING, D("0.5"), False),
        ("trailing not read", kind.TRAILING, None, False),
        ("stop with a callback rate", kind.STOP, D("0.5"), True),
        ("take-profit with a callback rate", kind.TAKE_PROFIT, D("0.5"), True),
        ("trailing 0 %", kind.TRAILING, D(0), True),
        ("trailing -1 %", kind.TRAILING, D(-1), True),
        ("trailing NaN", kind.TRAILING, D("NaN"), True),
        ("trailing Infinity", kind.TRAILING, D("Infinity"), True),
        ("trailing float", kind.TRAILING, 0.5, True),
    )
    faults: list[str] = []
    for label, leg_kind, rate, expected in cases:

        def build(leg_kind: Any = leg_kind, rate: object = rate) -> object:
            return leg(leg_kind, "leg-1", D("81518.60"), 42, rate)

        refused = _refused(build)
        if refused is not expected:
            faults.append(f"{label}: refused={refused}")
    kept = leg(kind.TRAILING, "trail-1", None, 42, D("0.5"))
    if kept.callback_rate != D("0.5"):
        faults.append(f"trailing 0.5 % kept as {kept.callback_rate!r}")
    if leg(kind.TRAILING, "trail-1", None, 42).callback_rate is not None:
        faults.append("a trailing leg without a read rate invents one")
    return faults


def test_a_trailing_leg_carries_its_callback_rate_and_no_other_leg_does() -> None:
    assert _check_callback_rate(_ORIGINAL) == []


@pytest.mark.parametrize(
    ("old", "new", "faults"),
    [
        (
            'raise ValueError("only a trailing order carries a callback rate")',
            "pass",
            [
                "stop with a callback rate: refused=False",
                "take-profit with a callback rate: refused=False",
            ],
        ),
        (
            '_positive_decimal(self.callback_rate, "callback_rate")',
            "pass",
            [
                "trailing 0 %: refused=False",
                "trailing -1 %: refused=False",
                "trailing NaN: refused=False",
                "trailing Infinity: refused=False",
                "trailing float: refused=False",
            ],
        ),
    ],
    ids=["callback-rate-on-stop", "callback-rate-unchecked"],
)
def test_callback_rate_control_is_red_for_each_mutant(
    old: str, new: str, faults: list[str]
) -> None:
    assert _check_callback_rate(_mutant(old, new)) == faults


def _check_liquidation_source(ns: Namespace) -> list[str]:
    """A shown liquidation price names its native source; a dash (with its reason) names none."""
    source = ns["LiquidationSource"]
    leg = ns["ProtectiveLeg"](ns["ProtectiveKind"].STOP, "stop-1", D("81518.60"), 42)
    dash = "cross margin: not read yet"
    cases: tuple[tuple[str, Decimal | None, str | None, object, bool], ...] = (
        ("an exchange position read", D("41000.00"), None, source.EXCHANGE_POSITION, False),
        ("a computed estimate", D("41000.00"), None, source.COMPUTED_ESTIMATE, False),
        ("a price without a source", D("41000.00"), None, None, True),
        ("a price with a plain-text source", D("41000.00"), None, "EXCHANGE_POSITION", True),
        ("a dash with a source", None, dash, source.EXCHANGE_POSITION, True),
        ("a dash without a source", None, dash, None, False),
    )
    faults: list[str] = []
    for label, price, reason, given, expected in cases:

        def build(
            price: Decimal | None = price, reason: str | None = reason, given: object = given
        ) -> object:
            return ns["ProtectionView"](
                instrument=BTC,
                mode=RiskBook.LIVE,
                state=ns["ProtectionState"].VERIFIED,
                as_of_ms=40,
                source_version="fixture-v1",
                size=D("0.002"),
                entry_price=D("82000.00"),
                mark_price=D("82100.00"),
                liquidation_price=price,
                liquidation_reason=reason,
                liquidation_source=given,
                legs=(leg,),
            )

        refused = _refused(build)
        if refused is not expected:
            faults.append(f"{label}: refused={refused}")
    return faults


def test_a_shown_liquidation_price_names_its_source() -> None:
    assert _check_liquidation_source(_ORIGINAL) == []
    estimate = row(liquidation_source=LiquidationSource.COMPUTED_ESTIMATE)
    assert estimate.liquidation_source is LiquidationSource.COMPUTED_ESTIMATE
    assert row().liquidation_source is LiquidationSource.EXCHANGE_POSITION
    dash = row(liquidation_price=None, liquidation_reason="cross margin: not read yet")
    assert dash.liquidation_source is None
    assert [member.value for member in LiquidationSource] == [
        "EXCHANGE_POSITION",
        "COMPUTED_ESTIMATE",
    ]


@pytest.mark.parametrize(
    ("old", "new", "faults"),
    [
        (
            "self._check_liquidation_source()",
            "pass",
            [
                "a price without a source: refused=False",
                "a price with a plain-text source: refused=False",
                "a dash with a source: refused=False",
            ],
        ),
        (
            'raise ValueError("a liquidation price needs its source")',
            "return",
            ["a price without a source: refused=False"],
        ),
        (
            'raise TypeError("a native liquidation source is required")',
            "pass",
            ["a price with a plain-text source: refused=False"],
        ),
        (
            'raise ValueError("a missing liquidation price has no source")',
            "pass",
            ["a dash with a source: refused=False"],
        ),
    ],
    ids=["source-unchecked", "price-without-source", "plain-text-source", "dash-with-source"],
)
def test_liquidation_source_control_is_red_for_each_mutant(
    old: str, new: str, faults: list[str]
) -> None:
    assert _check_liquidation_source(_mutant(old, new)) == faults
