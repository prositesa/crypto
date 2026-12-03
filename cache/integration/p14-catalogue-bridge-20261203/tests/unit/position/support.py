"""Builders of the OP15 values for the position tests: one long trade (entry 100.00, stop 98.00,
so one R is 2.00; 10 units; tick 0.01, step 0.001), its state at the fill and the facts of one
evaluation, each replaceable field by field. All numbers are SYNTHETIC."""

from dataclasses import replace
from decimal import Decimal
from typing import Any

from trader_domain.clock import NS_PER_S
from trader_domain.exchange_models import PositionDirection
from trader_domain.manage_eval import start_state
from trader_domain.manage_vocab import (
    BreakEvenSpec,
    ClusterPolicy,
    EvidenceKind,
    ExitProfile,
    FundingFacts,
    FundingPolicy,
    InvalidationReading,
    ManageFacts,
    ManageFilters,
    ManageState,
    TimeStopSpec,
    TpKind,
    TpTarget,
    TrailSpec,
    Truth,
)

TICK = Decimal("0.01")
STEP = Decimal("0.001")
FILL_NS = 1_760_000_000 * NS_PER_S
"""2025-10-09 08:53:20 UTC, an arbitrary exchange time."""
HOUR_NS = 3600 * NS_PER_S
HOLD_NS = 4 * HOUR_NS
ENTRY = Decimal("100.00")
STOP = Decimal("98.00")
QUANTITY = Decimal("10.000")


def make_filters(**changes: Any) -> ManageFilters:
    """A linear USD-M-like instrument: tick 0.01, step 0.001, min 0.001 and 5 USD."""
    base = ManageFilters(
        tick=TICK,
        step=STEP,
        min_qty=Decimal("0.001"),
        min_notional=Decimal(5),
        contract_size=None,
    )
    return replace(base, **changes)


def make_profile(**changes: Any) -> ExitProfile:
    """The standard long: the plan defaults for break-even (1R), trailing (1.5R, m 3) and
    funding; a 4 h hard time stop with the soft one at half of it below 0.5R; no ladder."""
    base = ExitProfile(
        side=PositionDirection.LONG,
        entry_price=ENTRY,
        stop=STOP,
        quantity=QUANTITY,
        take_profits=(),
        break_even=BreakEvenSpec(),
        trail=TrailSpec(),
        time_stop=TimeStopSpec(
            hard_hold_ns=HOLD_NS,
            soft_fraction=Decimal("0.5"),
            soft_mfe_r=Decimal("0.5"),
            expiry_close_ns=None,
        ),
        funding=FundingPolicy(),
        cluster=ClusterPolicy(),
        session=None,
    )
    return replace(base, **changes)


def make_short(**changes: Any) -> ExitProfile:
    """The mirror short: entry 100.00, stop 102.00."""
    return make_profile(side=PositionDirection.SHORT, stop=Decimal("102.00"), **changes)


def make_state(profile: ExitProfile | None = None, **changes: Any) -> ManageState:
    """The state at the fill, with the trailing order already placed unless changed."""
    state = start_state(profile or make_profile(), fill_ns=FILL_NS)
    return replace(state, **{"exchange_trail_placed": True, **changes})


def make_facts(**changes: Any) -> ManageFacts:
    """One quiet evaluation one hour after the fill at the entry price: ATR 1.5, spread 1 bp,
    round-trip cost 12 bps, no funding window, no session, no shock, no liquidation price."""
    base = ManageFacts(
        now_ns=FILL_NS + HOUR_NS,
        mark=ENTRY,
        atr=Decimal("1.5"),
        spread=Decimal("0.0001"),
        cost_rt=Decimal("0.0012"),
        bar_closed=True,
        invalidation=(),
        funding=None,
        session_close_ns=None,
        session_close_weekend=False,
        btc_shock_down=False,
        cluster_longs=1,
        cluster_cap_drift=False,
        cluster_reduce=None,
        liquidation=None,
        entry_working=False,
    )
    return replace(base, **changes)


def reading(truth: Truth, evidence: EvidenceKind) -> InvalidationReading:
    """One invalidation verdict."""
    return InvalidationReading(truth=truth, evidence=evidence)


def funding(rate: str, *, at_ns: int, following_ns: int) -> FundingFacts:
    """Funding facts with the rate as a decimal string."""
    return FundingFacts(rate=Decimal(rate), funding_time_ns=at_ns, following_time_ns=following_ns)


def r_target(multiple: str, share: str) -> TpTarget:
    """A take-profit at ``multiple`` R closing ``share`` of the entry quantity."""
    return TpTarget(kind=TpKind.R_MULTIPLE, value=Decimal(multiple), fraction=Decimal(share))


def level_target(price: str, share: str) -> TpTarget:
    """A take-profit in front of the level ``price``."""
    return TpTarget(kind=TpKind.LEVEL, value=Decimal(price), fraction=Decimal(share))
