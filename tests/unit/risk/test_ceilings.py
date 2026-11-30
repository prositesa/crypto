"""Independent GR-1 numbers and non-live accounting boundaries (R9).

The expected values below come from Fraction formulas and stated cash ledgers,
never from production fence helpers or the safe box. These are ordinary unit
goldens; Phase 4's three property files remain unchanged.
"""

from dataclasses import replace
from decimal import Decimal, Inexact, localcontext
from fractions import Fraction
from types import MappingProxyType
from typing import cast

import pytest

from trader_domain.contract_family import ContractFamily
from trader_domain.exchange_models import MarginType, PositionDirection
from trader_domain.guard_wire import (
    AuthorityKind,
    AuthoritySide,
    CanaryFacts,
    CeilingKey,
    CeilingView,
    GlobalSteps,
    LiquidityLimits,
    MarginMode,
    PermissionState,
    RegisteredAuthority,
    VenueSteps,
)
from trader_domain.risk_ceilings import (
    FenceFormCase,
    FenceFormFailure,
    FenceFundingCase,
    FenceGapCase,
    FenceHeadroomCase,
    FenceLeg,
    FenceLeverageCase,
    FenceRiskCase,
    PaperAccount,
    PaperPendingEntry,
    PaperPool,
    PaperPosition,
    PaperSteps,
    PaperVenueAccount,
    _paper_projection,
    fence_form,
    fence_funding,
    fence_gap,
    fence_headroom,
    fence_leverage,
    fence_risk,
    paper_guard_facts,
)
from trader_domain.risk_intent import OrderKind, RiskBook
from trader_domain.venues import VenueId

D = Decimal
LONG = PositionDirection.LONG
SHORT = PositionDirection.SHORT
BINANCE = VenueId.BINANCE
NOW = 1_000_000_000_000
MONEY = Fraction(1, 100_000_000)
SHA = "a" * 64


def _up(value: Fraction) -> Fraction:
    return -(-value // MONEY) * MONEY


def _ceiling() -> CeilingView:
    return CeilingView(
        values={
            CeilingKey.RISK_PER_TRADE: D(".10"),
            CeilingKey.DAILY_LOSS: D(".20"),
            CeilingKey.DRAWDOWN_FLATTEN: D(".25"),
            CeilingKey.DRAWDOWN_REST_S: D(86400),
            CeilingKey.TOTAL_LOSS: D(".40"),
            CeilingKey.LEVERAGE: D(50),
            CeilingKey.LIQ_BUFFER_MULT: D(3),
            CeilingKey.FAST_DAILY_LOSS: D(".10"),
            CeilingKey.OPEN_POSITIONS: D(10),
            CeilingKey.MARGIN_MODE: MarginMode.ISOLATED,
        },
        liquidity=LiquidityLimits(
            min_quote_volume_24h=D(1),
            max_notional_share_of_volume_24h=D(".01"),
            new_listing_cooldown_hours=1,
            max_spread_bps={ContractFamily.CRYPTO_PERPETUAL: D(10)},
        ),
        max_slippage_bps={ContractFamily.CRYPTO_PERPETUAL: D(10)},
        allowed_families=(ContractFamily.CRYPTO_PERPETUAL,),
        gap_budget_on=True,
        f_v={venue: D(".0006") for venue in VenueId},
        slippage_allowance=D(".002"),
        m_min=D(".005"),
        band_tol_bps=D(5),
        version=1,
        sha256=SHA,
        as_of_ns=NOW,
    )


def _steps(*venues: VenueId) -> PaperSteps:
    return PaperSteps(
        venues={
            venue: VenueSteps(
                risk_per_trade=D(".10"),
                daily_loss=D(".20"),
                drawdown=D(".25"),
                last_up_ns=None,
            )
            for venue in venues or (BINANCE,)
        },
        fast=GlobalSteps(fast=D(".10"), last_up_ns=None),
    )


def _venue() -> PaperVenueAccount:
    return PaperVenueAccount(
        venue=BINANCE,
        pools=(
            PaperPool(pool_id="USD", wallet_balance=D(200), margin_balance=D(200), usd_price=D(1)),
        ),
        positions=(),
        pending_entries=(),
        day_start_equity_usd=D(200),
        hwm_nav=D(1),
        nav_units=D(200),
        reference_capital_usd=D(200),
        fast_realized_pnl_usd=D(0),
        realized_day_pnl_usd=D(0),
        total_hwm_nav=D(1),
    )


def _paper(*venues: PaperVenueAccount, book: RiskBook = RiskBook.PAPER) -> PaperAccount:
    return PaperAccount(book=book, venues=venues or (_venue(),), as_of_ns=NOW, facts_seq=7)


def _position() -> PaperPosition:
    return PaperPosition(
        symbol="BTCUSDT",
        pool_id="USD",
        side=LONG,
        notional_usd=D(100),
        x_pos_usd=D(-10),
        isolated_margin_usd=D(15),
        s_star=D(90),
        whole_cover=True,
        leverage=10,
        predicted_rate=D(0),
        last_rate=D(0),
    )


def _pending() -> PaperPendingEntry:
    return PaperPendingEntry(
        symbol="BTCUSDT",
        pool_id="USD",
        leg=FenceLeg(side=LONG, entry_price=D(100), quantity=D(1), contract_size=None),
        declared_stop=D(99),
        mark_price=D(100),
        leverage=10,
        predicted_rate=D(0),
        last_rate=D(0),
    )


def _risk() -> FenceRiskCase:
    return FenceRiskCase(
        legs=(FenceLeg(side=LONG, entry_price=D(100), quantity=D(1), contract_size=None),),
        declared_stop=D(99),
        fee_rate=D(".0006"),
        slippage_allowance=D(".002"),
        equity_guard_usd=D(200),
        ceiling_fraction=D(".1"),
        guard_step_fraction=D(".1"),
        canary_cap_fraction=None,
        fence_margin=D(".02"),
        reserved_risk_usd=D(0),
        next_funding_usd=D(0),
    )


def _headroom() -> FenceHeadroomCase:
    return FenceHeadroomCase(
        loss_usd=D(2),
        next_funding_usd=D(1),
        daily_usd=D(10),
        drawdown_usd=D(20),
        total_usd=D(30),
        fast_venue_usd=D(10),
        fast_total_usd=D(20),
        fence_margin=D(".02"),
        reserved_risk_usd=D(1),
        reserved_fast_usd=D(1),
        is_fast=False,
        open_count=1,
        open_count_max=10,
        reserved_new_positions=0,
        candidate_new_position=True,
        canary_active=False,
        canary_open_count=0,
        canary_max_positions=2,
        canary_reserved_new_positions=0,
    )


@pytest.mark.parametrize(
    ("side", "stop", "mark", "tighter"),
    [(LONG, "99", "100", "99.5"), (SHORT, "101", "100", "100.5")],
)
def test_form_stop_sides_and_attached_cover(
    side: PositionDirection, stop: str, mark: str, tighter: str
) -> None:
    case = FenceFormCase(
        side=side,
        entry_price=D(100),
        declared_stop=D(stop),
        mark_price=D(mark),
        order_kind=OrderKind.LIMIT,
        margin_type=MarginType.ISOLATED,
        attached_stop=D(tighter),
    )
    assert fence_form(case).allowed
    assert fence_form(replace(case, mark_price=case.declared_stop)).failures == (
        FenceFormFailure.STOP_MARK_SIDE,
    )
    assert fence_form(replace(case, entry_price=case.declared_stop)).failures == (
        FenceFormFailure.STOP_ENTRY_SIDE,
    )
    looser = D(98) if side is LONG else D(102)
    assert fence_form(replace(case, attached_stop=looser)).failures == (
        FenceFormFailure.ATTACHED_STOP_LOOSER,
    )


def test_form_refuses_market_cross_and_both_invalid_stop_sides_in_order() -> None:
    case = FenceFormCase(
        side=LONG,
        entry_price=D(100),
        declared_stop=D(101),
        mark_price=D(100),
        order_kind=OrderKind.MARKET,
        margin_type=MarginType.CROSSED,
        attached_stop=D(99),
    )
    assert fence_form(case).failures == tuple(FenceFormFailure)


def test_linear_add_sum_and_inverse_w_use_independent_usd_fraction_oracle() -> None:
    case = _risk()
    expected_linear = Fraction(1) + Fraction(6, 10000) * 199 + Fraction(2, 1000) * 99
    assert Fraction(fence_risk(case).loss_usd) == _up(expected_linear)
    assert Fraction(fence_risk(replace(case, legs=case.legs * 2)).loss_usd) == _up(
        2 * expected_linear
    )
    inverse = replace(
        case,
        legs=(FenceLeg(side=LONG, entry_price=D(80000), quantity=D(2), contract_size=D(100)),),
        declared_stop=D(79200),
    )
    expected = 200 * (Fraction(800, 79200) + Fraction(12, 10000) + Fraction(2, 1000))
    assert Fraction(fence_risk(inverse).loss_usd) == _up(expected)
    assert fence_risk(inverse).notional_usd == D(200)
    short = replace(inverse, legs=(replace(inverse.legs[0], side=SHORT),), declared_stop=D(80800))
    expected_short = 200 * (Fraction(800, 80000) + Fraction(12, 10000) + Fraction(2, 1000))
    assert Fraction(fence_risk(short).loss_usd) == _up(expected_short)


@pytest.mark.parametrize(
    ("side", "predicted", "last", "adverse"),
    [
        (SHORT, "-.01", "-.001", ".01"),
        (SHORT, "-.003", "-.01", ".01"),
        (LONG, ".001", ".01", ".01"),
        (SHORT, ".005", ".002", "0"),
        (LONG, "-.01", "-.001", "0"),
    ],
)
def test_m107_side_precedes_max_and_one_print_uses_inverse_usd_face(
    side: PositionDirection,
    predicted: str,
    last: str,
    adverse: str,
) -> None:
    case = FenceFundingCase(
        side=side,
        notional_usd=D(200),
        predicted_rate=D(predicted),
        last_rate=D(last),
        core_funding_usd=D(2),
    )
    result = fence_funding(case)
    assert result.adverse_rate == D(adverse)
    assert Fraction(result.next_payment_usd) == _up(200 * Fraction(adverse))
    assert result.covered
    if result.next_payment_usd:
        assert not fence_funding(replace(case, core_funding_usd=D("1.99999999"))).covered


def test_m104_funding_is_added_to_w_and_guard_margin_reservations_only_tighten() -> None:
    case = replace(
        _risk(),
        equity_guard_usd=D(10),
        ceiling_fraction=D(1),
        guard_step_fraction=D(1),
        fee_rate=D(0),
        slippage_allowance=D(0),
        declared_stop=D(91),
        fence_margin=D(0),
    )
    assert fence_risk(replace(case, next_funding_usd=D(1))).allowed
    assert not fence_risk(replace(case, next_funding_usd=D("1.00000001"))).allowed
    assert not fence_risk(replace(case, next_funding_usd=D(1), fence_margin=D(".02"))).allowed
    assert not fence_risk(
        replace(case, next_funding_usd=D(1), reserved_risk_usd=D(".00000001"))
    ).allowed
    assert not fence_risk(replace(case, guard_step_fraction=D(".8"))).allowed
    assert not fence_risk(replace(case, canary_cap_fraction=D(".8"))).allowed


def test_money_boundaries_round_loss_up_budget_down_without_ambient_context() -> None:
    case = replace(
        _risk(),
        declared_stop=D("99.999999999"),
        fee_rate=D(0),
        slippage_allowance=D(0),
        equity_guard_usd=D(".000000019"),
        ceiling_fraction=D(1),
        guard_step_fraction=D(1),
        fence_margin=D(0),
    )
    with localcontext() as context:
        context.prec = 2
        result = fence_risk(case)
    assert result.loss_usd == result.budget_usd == D(".00000001")
    assert result.allowed
    assert not fence_risk(replace(case, equity_guard_usd=D(".000000009"))).allowed


@pytest.mark.parametrize(
    ("stop", "maintenance", "expected"),
    [("99", ".005", 21), ("99.5", ".005", 39), ("99.7", ".011", 42), ("99.5", ".051", 13)],
)
def test_m99_m103_unified_leverage_uses_b_plus_one_and_the_numerator(
    stop: str,
    maintenance: str,
    expected: int,
) -> None:
    case = FenceLeverageCase(
        entry_price=D(100),
        declared_stop=D(stop),
        buffer_beyond_stop=D(3),
        m_eff=D(maintenance),
        guard_l_max=125,
        ceiling_l_max=125,
        target_leverage=expected,
    )
    d = abs(Fraction(100) - Fraction(stop)) / 100
    oracle = min(50, int((1 - 4 * d) // (4 * d + Fraction(maintenance))))
    assert oracle == expected
    assert fence_leverage(case).max_leverage == expected
    assert fence_leverage(case).allowed
    assert not fence_leverage(replace(case, target_leverage=expected + 1)).allowed


def test_leverage_absolute_50_cap_and_nonpositive_numerator_boundary() -> None:
    case = FenceLeverageCase(
        entry_price=D(100),
        declared_stop=D("99.9"),
        buffer_beyond_stop=D(3),
        m_eff=D(".005"),
        guard_l_max=125,
        ceiling_l_max=125,
        target_leverage=51,
    )
    assert fence_leverage(case).max_leverage == 50
    assert not fence_leverage(case).allowed
    assert fence_leverage(replace(case, declared_stop=D(75))).max_leverage == 0
    assert fence_leverage(replace(case, declared_stop=D(74))).max_leverage == 0
    assert fence_leverage(replace(case, guard_l_max=7)).max_leverage == 7
    assert fence_leverage(replace(case, ceiling_l_max=6)).max_leverage == 6
    with pytest.raises(ValueError, match="minimum maintenance"):
        replace(case, m_eff=D(".00499999"))


def test_headroom_charges_inverse_coin_k_increment_without_changing_g6_w() -> None:
    case = _headroom()
    assert fence_headroom(case).risk_headroom_usd == D("8.8")
    assert fence_headroom(replace(case, collateral_increment_usd=D("5.8"))).allowed
    assert not fence_headroom(replace(case, collateral_increment_usd=D("5.80000001"))).allowed
    assert not fence_headroom(replace(case, total_usd=D("2.9"))).allowed


def test_headroom_discrete_counts_canary_and_fast_budget_are_independent() -> None:
    case = _headroom()
    assert fence_headroom(replace(case, open_count=10, candidate_new_position=False)).allowed
    assert not fence_headroom(replace(case, open_count=10)).allowed
    assert not fence_headroom(replace(case, open_count=9, reserved_new_positions=1)).allowed
    assert not fence_headroom(replace(case, canary_active=True, canary_open_count=2)).allowed
    assert fence_headroom(replace(case, canary_active=False, canary_open_count=2)).allowed
    assert not fence_headroom(replace(case, is_fast=True, fast_total_usd=D(2))).allowed
    assert fence_headroom(replace(case, is_fast=False, fast_total_usd=D(-2))).allowed


def test_gap_uses_inverse_usd_margin_fees_and_own_undispatched_reserves() -> None:
    case = FenceGapCase(
        notional_usd=D(200),
        target_leverage=10,
        fee_rate=D(".0006"),
        headroom_gap_usd=D("20.24"),
        fence_margin=D(0),
        reserved_gap_usd=D(0),
        gap_budget_on=True,
    )
    result = fence_gap(case)
    assert Fraction(result.exposure_usd) == Fraction(200, 10) + Fraction(12, 10000) * 200
    assert result.allowed
    assert not fence_gap(replace(case, target_leverage=9)).allowed
    assert not fence_gap(replace(case, reserved_gap_usd=D(".00000001"))).allowed
    assert not fence_gap(replace(case, fence_margin=D(".02"))).allowed
    assert fence_gap(replace(case, headroom_gap_usd=D(-1), gap_budget_on=False)).allowed


def test_virtual_ev_hwm_ignores_open_profit_and_realised_profit_raises_it() -> None:
    venue = replace(
        _venue(),
        pools=(
            PaperPool(
                pool_id="USD", wallet_balance=D("199.1"), margin_balance=D("269.1"), usd_price=D(1)
            ),
        ),
        positions=(replace(_position(), x_pos_usd=D(0)),),
    )
    facts = paper_guard_facts(_paper(venue), _ceiling(), _steps(), None)
    assert facts.venues[BINANCE].equity_guard_usd == D("199.1")
    assert facts.venues[BINANCE].headroom_drawdown_usd == D("49.1")
    assert not facts.venues[BINANCE].drawdown_rest_until_ns
    realised = replace(
        venue, pools=(replace(venue.pools[0], wallet_balance=D("269.1")),), positions=()
    )
    after = paper_guard_facts(_paper(realised), _ceiling(), _steps(), None)
    assert after.venues[BINANCE].headroom_drawdown_usd == D("67.275")


def test_virtual_a_is_worst_ev_fall_not_sum_of_stop_losses_or_open_profit_credit() -> None:
    venue = replace(
        _venue(),
        pools=(
            PaperPool(pool_id="USD", wallet_balance=D(100), margin_balance=D(97), usd_price=D(1)),
        ),
        positions=(
            replace(_position(), x_pos_usd=D(10)),
            replace(_position(), symbol="ETHUSDT", x_pos_usd=D(-20)),
        ),
    )
    facts = paper_guard_facts(_paper(venue), _ceiling(), _steps(), None)
    assert facts.venues[BINANCE].open_at_risk_usd == D(17)
    winner = replace(
        venue,
        pools=(replace(venue.pools[0], margin_balance=D(140)),),
        positions=(replace(_position(), x_pos_usd=D(0)),),
    )
    assert (
        paper_guard_facts(_paper(winner), _ceiling(), _steps(), None)
        .venues[BINANCE]
        .open_at_risk_usd
        == 0
    )


def test_m106_virtual_gap_counts_posted_margin_and_pending_margin_once_per_leg() -> None:
    venue = replace(_venue(), positions=(_position(),), pending_entries=(_pending(),))
    facts = paper_guard_facts(_paper(venue), _ceiling(), _steps(), None)
    # Same (venue,symbol) is one position; each financial commitment still counts.
    assert facts.open_count == 1
    assert facts.venues[BINANCE].pending_entries == 1
    assert facts.gap_exposure_usd == D("25.24")
    assert facts.headroom_gap_usd == D("54.76")
    assert facts.venues[BINANCE].open_at_risk_usd == D("11.3174")
    assert facts.venues[BINANCE].headroom_daily_usd == D("28.6826")
    off = paper_guard_facts(_paper(venue), replace(_ceiling(), gap_budget_on=False), _steps(), None)
    assert not off.gap_budget_on
    assert off.gap_exposure_usd == facts.gap_exposure_usd
    assert off.headroom_gap_usd == facts.headroom_gap_usd


def test_virtual_inverse_pending_reserves_usd_w_funding_gap_and_coin_k() -> None:
    pool = PaperPool(
        pool_id="BTC",
        wallet_balance=D(".0025"),
        margin_balance=D(".0025"),
        usd_price=D(80000),
        coin_collateral=True,
    )
    pending = replace(
        _pending(),
        pool_id="BTC",
        symbol="BTCUSD_PERP",
        leg=FenceLeg(side=LONG, entry_price=D(80000), quantity=D(2), contract_size=D(100)),
        declared_stop=D(79200),
        mark_price=D(80000),
        predicted_rate=D(".01"),
    )
    venue = replace(_venue(), pools=(pool,), pending_entries=(pending,))
    facts = paper_guard_facts(_paper(venue), _ceiling(), _steps(), None)
    w = _up(200 * (Fraction(800, 79200) + Fraction(12, 10000) + Fraction(2, 1000)))
    k = Fraction(25, 10000) * 800 * Fraction(1002, 1000)
    assert Fraction(facts.venues[BINANCE].open_at_risk_usd) == w + 2 + k
    assert facts.venues[BINANCE].funding_reserve_usd == D(2)
    assert facts.gap_exposure_usd == D("20.24")
    assert facts.headroom_gap_usd == D("59.76")
    assert facts.venues[BINANCE].equity_guard_usd == D(200)


def test_coin_k_is_lowest_inverse_long_stop_once_per_pool_and_no_short_credit() -> None:
    pool = PaperPool(
        pool_id="BTC",
        wallet_balance=D(".0025"),
        margin_balance=D(".0025"),
        usd_price=D(80000),
        coin_collateral=True,
    )
    first = replace(
        _position(),
        pool_id="BTC",
        symbol="BTCUSD_PERP",
        inverse=True,
        s_star=D(79200),
        x_pos_usd=D(0),
    )
    second = replace(first, symbol="BTCUSD_QUARTER", s_star=D(78400))
    venue = replace(_venue(), pools=(pool,), positions=(first, second))
    facts = paper_guard_facts(_paper(venue), _ceiling(), _steps(), None)
    assert facts.venues[BINANCE].open_at_risk_usd == D("4.008")
    shorts = replace(venue, positions=(replace(first, side=SHORT), replace(second, side=SHORT)))
    assert (
        paper_guard_facts(_paper(shorts), _ceiling(), _steps(), None)
        .venues[BINANCE]
        .open_at_risk_usd
        == 0
    )


def test_uncovered_virtual_position_uses_whole_isolated_margin_despite_positive_x() -> None:
    venue = replace(
        _venue(), positions=(replace(_position(), whole_cover=False, x_pos_usd=D(100)),)
    )
    facts = paper_guard_facts(_paper(venue), _ceiling(), _steps(), None)
    assert facts.venues[BINANCE].open_at_risk_usd == D("15.12")
    assert facts.venues[BINANCE].positions[0].x_pos_usd == D("-15.12")


def test_virtual_fast_budget_uses_net_realised_costs_and_open_arming_loss_only() -> None:
    venue = replace(
        _venue(),
        fast_realized_pnl_usd=D(-3),
        positions=(
            replace(_position(), is_fast=True, x_pos_usd=D(-5)),
            replace(_position(), symbol="ETHUSDT", x_pos_usd=D(-7)),
        ),
    )
    facts = paper_guard_facts(_paper(venue), _ceiling(), _steps(), None)
    assert facts.venues[BINANCE].headroom_fast_usd == facts.headroom_fast_total_usd == D(12)


@pytest.mark.parametrize("book", [RiskBook.PAPER, RiskBook.SIMULATION, RiskBook.BACKTEST])
def test_nonlive_facts_have_only_virtual_numbers_and_copy_only_canary(book: RiskBook) -> None:
    canary = CanaryFacts(
        active=True,
        evidence_venue=BINANCE,
        risk_cap_fraction=D(".00125"),
        max_positions_per_venue=2,
    )
    facts = paper_guard_facts(_paper(book=book), _ceiling(), _steps(), canary)
    assert facts.venues[BINANCE].canary == canary
    assert facts.venues[BINANCE].withdrawal_permission is PermissionState.NOT_CONNECTED
    assert not facts.live_on
    assert not facts.halt
    assert not facts.total_latch
    assert not facts.venues[BINANCE].entry_blocked
    assert facts.consent_id is None
    assert facts.ceiling_set_sha256 == SHA
    assert facts.facts_seq == 7
    assert facts.as_of_ns == NOW
    with pytest.raises(TypeError, match="PaperAccount"):
        paper_guard_facts(cast("PaperAccount", facts), _ceiling(), _steps(), None)


def test_virtual_account_cannot_be_live_and_no_sbox_canary_is_inactive() -> None:
    with pytest.raises(ValueError, match="BACKTEST, SIMULATION or PAPER"):
        _paper(book=RiskBook.LIVE)
    facts = paper_guard_facts(_paper(), _ceiling(), _steps(), None)
    assert not facts.venues[BINANCE].canary.active
    with pytest.raises(ValueError, match="canary"):
        paper_guard_facts(_paper(), _ceiling(), _steps(), cast("CanaryFacts", facts))


def test_paper_authorities_come_only_from_its_own_virtual_registry() -> None:
    authority = RegisteredAuthority(
        kind=AuthorityKind.PLAN,
        symbols=("BTCUSDT",),
        families=(),
        excluded_symbols=(),
        exclude_venues=(),
        sides=(AuthoritySide.LONG,),
        size_factor=D(".5"),
        valid_until_utc_ns=NOW + 1,
    )
    registry = {"virtual-authority": authority}
    account = replace(_paper(), registered_authorities=registry)
    registry.clear()
    facts = paper_guard_facts(account, _ceiling(), _steps(), None)
    assert dict(facts.registered_authorities) == {"virtual-authority": authority}
    assert not paper_guard_facts(_paper(), _ceiling(), _steps(), None).registered_authorities
    with pytest.raises(TypeError):
        cast("dict[str, RegisteredAuthority]", facts.registered_authorities)["forged"] = authority


def test_virtual_scopes_deduplicate_pairs_and_sum_total_reference_and_gap() -> None:
    first = replace(_venue(), positions=(_position(),))
    second = replace(first, venue=VenueId.BYBIT)
    facts = paper_guard_facts(
        _paper(first, second), _ceiling(), _steps(BINANCE, VenueId.BYBIT), None
    )
    assert facts.open_count == 2
    assert facts.headroom_total_usd == D(140)
    assert facts.gap_exposure_usd == D("30.24")
    assert facts.headroom_gap_usd == D("129.76")
    assert isinstance(facts.venues, MappingProxyType)


def test_virtual_own_daily_and_drawdown_latches_and_rest_rebase() -> None:
    venue = replace(
        _venue(),
        pools=(
            PaperPool(pool_id="USD", wallet_balance=D(150), margin_balance=D(150), usd_price=D(1)),
        ),
    )
    facts = paper_guard_facts(_paper(venue), _ceiling(), _steps(), None)
    assert not facts.venues[BINANCE].daily_latch
    assert facts.venues[BINANCE].drawdown_rest_until_ns == NOW + 86400 * 1_000_000_000
    restored = replace(venue, drawdown_rest_until_ns=NOW)
    after = paper_guard_facts(_paper(restored), _ceiling(), _steps(), None)
    assert after.venues[BINANCE].headroom_drawdown_usd == D("37.5")
    assert after.venues[BINANCE].drawdown_rest_until_ns is None
    assert after.venues[BINANCE].total_hwm_nav == D(1)


def test_daily_realized_loss_is_independent_of_open_marks_and_other_venue_profit() -> None:
    loss = replace(_venue(), realized_day_pnl_usd=D(-40))
    profit = replace(_venue(), venue=VenueId.BYBIT, realized_day_pnl_usd=D(100))
    facts = paper_guard_facts(
        _paper(loss, profit), _ceiling(), _steps(BINANCE, VenueId.BYBIT), None
    )
    assert facts.venues[BINANCE].daily_latch
    assert facts.venues[BINANCE].headroom_daily_usd == D(0)
    assert not facts.venues[VenueId.BYBIT].daily_latch
    assert facts.venues[VenueId.BYBIT].headroom_daily_usd == D(40)


def test_total_loss_stops_only_own_venue_from_its_independent_high() -> None:
    loss = replace(
        _venue(),
        hwm_nav=D(".6"),
        pools=(
            PaperPool(pool_id="USD", wallet_balance=D(120), margin_balance=D(120), usd_price=D(1)),
        ),
    )
    profit = replace(
        _venue(),
        venue=VenueId.BYBIT,
        pools=(
            PaperPool(pool_id="USD", wallet_balance=D(400), margin_balance=D(400), usd_price=D(1)),
        ),
    )
    facts = paper_guard_facts(
        _paper(loss, profit), _ceiling(), _steps(BINANCE, VenueId.BYBIT), None
    )
    assert facts.venues[BINANCE].total_latch
    assert facts.venues[BINANCE].entry_blocked
    assert facts.venues[BINANCE].headroom_total_usd == D(0)
    assert not facts.venues[VenueId.BYBIT].total_latch
    assert not facts.venues[VenueId.BYBIT].entry_blocked
    assert facts.venues[VenueId.BYBIT].headroom_total_usd == D(160)


def test_missing_legacy_realized_or_total_high_remains_unrestored() -> None:
    for missing in (
        replace(_venue(), realized_day_pnl_usd=None),
        replace(_venue(), total_hwm_nav=None),
    ):
        facts = paper_guard_facts(_paper(missing), _ceiling(), _steps(), None)
        assert facts.venues[BINANCE].unrestored
        assert facts.venues[BINANCE].entry_blocked


def test_fast_working_steps_are_owned_and_human_ceiling_is_applied_per_venue() -> None:
    steps = replace(
        _steps(BINANCE, VenueId.BYBIT),
        fast_by_venue={
            BINANCE: GlobalSteps(fast=D(".025"), last_up_ns=1),
            VenueId.BYBIT: GlobalSteps(fast=D(".20"), last_up_ns=2),
        },
    )
    account = _paper(
        replace(_venue(), fast_realized_pnl_usd=D(-6)),
        replace(_venue(), venue=VenueId.BYBIT, fast_realized_pnl_usd=D(-3)),
    )
    with localcontext() as context:
        context.prec = 2
        context.traps[Inexact] = True
        before = paper_guard_facts(account, _ceiling(), steps, None)
        after = paper_guard_facts(
            account,
            _ceiling(),
            replace(
                steps,
                fast_by_venue={
                    **steps.fast_by_venue,
                    BINANCE: GlobalSteps(fast=D(".04"), last_up_ns=3),
                },
            ),
            None,
        )
    assert before.venues[BINANCE].fast_step == D(".025")
    assert before.venues[BINANCE].headroom_fast_usd == -1
    assert before.venues[BINANCE].fast_latch
    assert after.venues[BINANCE].fast_step == D(".04")
    assert after.venues[BINANCE].headroom_fast_usd == 2
    assert not after.venues[BINANCE].fast_latch
    assert before.venues[VenueId.BYBIT] == after.venues[VenueId.BYBIT]
    assert before.venues[VenueId.BYBIT].fast_step == D(".10")
    assert before.venues[VenueId.BYBIT].headroom_fast_usd == 17
    assert before.headroom_fast_total_usd == 16
    assert after.headroom_fast_total_usd == 19


def test_legacy_shared_fast_map_is_omitted_from_original_semantic_projection() -> None:
    legacy = _steps()
    assert legacy.fast_by_venue == {}
    assert legacy.fast_for_venue(BINANCE) == legacy.fast
    assert _paper_projection(legacy) == {
        "venues": {
            "BINANCE": {
                "risk_per_trade": D(".10"),
                "daily_loss": D(".20"),
                "drawdown": D(".25"),
                "last_up_ns": None,
            }
        },
        "fast": {"fast": D(".10"), "last_up_ns": None},
        "pending": {},
        "b3": {},
    }
    owned = {BINANCE: GlobalSteps(fast=D(".02"), last_up_ns=None)}
    current = replace(legacy, fast_by_venue=owned)
    owned.clear()
    assert current.fast_for_venue(BINANCE).fast == D(".02")
    assert isinstance(current.fast_by_venue, MappingProxyType)
    with pytest.raises(TypeError):
        cast("dict[VenueId, GlobalSteps]", current.fast_by_venue)[BINANCE] = legacy.fast
    with pytest.raises(ValueError, match="known venue"):
        current.fast_for_venue(VenueId.BYBIT)


@pytest.mark.parametrize(
    "owned",
    [
        {BINANCE: GlobalSteps(fast=D(".02"), last_up_ns=None)},
        {
            BINANCE: GlobalSteps(fast=D(".02"), last_up_ns=None),
            VenueId.KRAKEN: GlobalSteps(fast=D(".02"), last_up_ns=None),
        },
        {
            "BINANCE": GlobalSteps(fast=D(".02"), last_up_ns=None),
            VenueId.BYBIT: GlobalSteps(fast=D(".02"), last_up_ns=None),
        },
        {
            BINANCE: GlobalSteps(fast=D("NaN"), last_up_ns=None),
            VenueId.BYBIT: GlobalSteps(fast=D(".02"), last_up_ns=None),
        },
        {
            BINANCE: GlobalSteps(fast=D("1.01"), last_up_ns=None),
            VenueId.BYBIT: GlobalSteps(fast=D(".02"), last_up_ns=None),
        },
        {
            BINANCE: GlobalSteps(fast=D(".02"), last_up_ns=-1),
            VenueId.BYBIT: GlobalSteps(fast=D(".02"), last_up_ns=None),
        },
    ],
)
def test_nonempty_fast_map_requires_complete_known_valid_original_venue_steps(
    owned: object,
) -> None:
    with pytest.raises((TypeError, ValueError)):
        replace(
            _steps(BINANCE, VenueId.BYBIT), fast_by_venue=cast("dict[VenueId, GlobalSteps]", owned)
        )


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("equity_guard_usd", D("NaN")),
        ("fee_rate", D(-1)),
        ("fence_margin", D(1)),
        ("reserved_risk_usd", D(-1)),
    ],
)
def test_fence_invalid_numbers_do_not_become_pass(field: str, value: Decimal) -> None:
    with pytest.raises(ValueError, match="must"):
        replace(_risk(), **{field: value})  # type: ignore[arg-type]  # malformed-field table


def test_virtual_malformed_pool_and_inverse_margin_unknown_are_refused() -> None:
    with pytest.raises(ValueError, match="unknown pool"):
        replace(_venue(), positions=(replace(_position(), pool_id="missing"),))
    with pytest.raises(ValueError, match="liquidation price"):
        replace(_position(), inverse=True, whole_cover=False)
    with pytest.raises(ValueError, match="coin collateral pool"):
        replace(_venue(), positions=(replace(_position(), inverse=True),))
    with pytest.raises(ValueError, match="repeats"):
        replace(_venue(), pools=_venue().pools * 2)
