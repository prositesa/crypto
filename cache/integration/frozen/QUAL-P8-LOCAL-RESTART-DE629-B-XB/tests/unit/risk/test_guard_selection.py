"""Book-selected guard and ceiling sources and the composed limit set (task R11-C4).

P4 AMENDMENT 8 section 6 R11 with M1 and M2, AMENDMENT 6 (P4:1611), H3 and V (P4:1791-1793):
a LIVE book reads only the safe-box sources and no core ceiling; every other book uses its own
virtual guard and reads the safe box for nothing but the canary on PAPER. The guard doubles are
the fixed ``StaticGuard`` family of ``fakes.py`` (decision D2); every L0 answer comes from the
real kernel, and every expected number is stated here, never computed by the code under test.
"""

import hashlib
import inspect
import json
from collections.abc import Mapping
from dataclasses import replace
from decimal import Context, Decimal
from types import MappingProxyType
from typing import Any

import pytest

from tests.unit.risk.engine_support import entry_case
from tests.unit.risk.fakes import StaticAuthorities, StaticGuard, StaticLeverage, StaticVirtualGuard
from tests.unit.risk.family_support import FamilyCase
from tests.unit.risk.input_support import NOW_UTC_NS
from tests.unit.risk.state_support import guard as quiet_guard
from tests.unit.risk.state_support import state as make_state
from tests.unit.risk.support import make_limits
from tests.unit.risk.test_ceilings import _ceiling as quiet_ceiling
from tests.unit.risk.test_engine_execution_caps import _live_stage_case
from trader.risk.inputs import (
    OFFLINE_GUARD_NOTE,
    AuthoritySource,
    GuardRead,
    GuardSelection,
    LeverageBoundSource,
    VirtualGuardSource,
    assemble_limits,
    offline_guard_selection,
    read_guard,
    registered_authorities_of,
    select_guard,
)
from trader_domain import guard_wire as wire
from trader_domain.contract_family import ContractFamily
from trader_domain.exchange_models import MarginType
from trader_domain.guard_wire import (
    AuthorityKind,
    AuthoritySide,
    CanaryFacts,
    CeilingKey,
    CeilingView,
    GlobalSteps,
    GuardFacts,
    MarginMode,
    RegisteredAuthority,
    VenueSteps,
)
from trader_domain.risk_ceilings import (
    PaperAccount,
    PaperPool,
    PaperSteps,
    PaperVenueAccount,
    paper_guard_snapshot,
)
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_evaluate import EvaluationPolicy, evaluate, evaluate_gates
from trader_domain.risk_inputs import (
    CanaryOtherVenues,
    CanarySource,
    GuardLeverageBound,
    GuardOrigin,
    GuardSource,
)
from trader_domain.risk_intent import LiveStage, RiskBook
from trader_domain.risk_limits import (
    LIMIT_FAMILIES,
    LIMIT_PREFIX,
    LimitSetStatus,
    RiskLimitSet,
    family_key,
)
from trader_domain.risk_ports import CeilingSource, GuardFactsSource
from trader_domain.risk_state import RiskState
from trader_domain.risk_verdict import VerdictDecision
from trader_domain.venues import InstrumentKey, VenueId

D = Decimal
LIVE, PAPER, SIMULATION = RiskBook.LIVE, RiskBook.PAPER, RiskBook.SIMULATION
BACKTEST = RiskBook.BACKTEST
BINANCE = VenueId.BINANCE
PAUSE, TRADE_AT_CAP = CanaryOtherVenues.PAUSE, CanaryOtherVenues.TRADE_AT_CAP
APPROVED = {VerdictDecision.APPROVED, VerdictDecision.APPROVED_CLIPPED}
MAX_AGE_NS = 3_000_000_000
"""risk.guard.facts_max_age_ms (3,000), in nanoseconds."""
STEPS = PaperSteps(
    venues={
        BINANCE: VenueSteps(
            risk_per_trade=D("0.005"), daily_loss=D("0.1"), drawdown=D("0.15"), last_up_ns=None
        )
    },
    fast=GlobalSteps(fast=D("0.02"), last_up_ns=None),
)
CRYPTO, COIN_M = ContractFamily.CRYPTO_PERPETUAL, ContractFamily.COIN_M_PERPETUAL
WORKING_CEILINGS = {
    "risk_per_trade": CeilingKey.RISK_PER_TRADE,
    "daily_loss": CeilingKey.DAILY_LOSS,
    "drawdown": CeilingKey.DRAWDOWN_FLATTEN,
    "fast": CeilingKey.FAST_DAILY_LOSS,
    "daily_pending": CeilingKey.DAILY_LOSS,
    "drawdown_pending": CeilingKey.DRAWDOWN_FLATTEN,
}
STEP_ABOVE = Context(prec=28)
"""One step above a ceiling: the next 28-digit Decimal (0.1 -> 0.1000000000000000000000000001)."""


class _Forbidden:
    """Every port a book must never read: any call fails the test."""

    def ceilings(self) -> CeilingView:
        raise AssertionError("read a forbidden ceiling source")

    def facts(self) -> GuardFacts:
        raise AssertionError("read a forbidden facts source")

    def guard_snapshot(
        self,
        canary: Mapping[VenueId, CanaryFacts] | None,
        canary_other_venues: CanaryOtherVenues | None,
    ) -> tuple[GuardFacts, GuardOrigin]:
        raise AssertionError(f"read a forbidden virtual guard ({canary}, {canary_other_venues})")

    def leverage_bound(self, key: InstrumentKey) -> GuardLeverageBound:
        raise AssertionError(f"read a forbidden leverage source ({key})")


def _account(
    book: RiskBook = PAPER,
    *,
    as_of_ns: int = NOW_UTC_NS,
    authorities: AuthoritySource | None = None,
) -> PaperAccount:
    """The flat 10,000 USDT virtual book of ``engine_support.entry_case``."""
    return PaperAccount(
        book=book,
        venues=(
            PaperVenueAccount(
                venue=BINANCE,
                pools=(
                    PaperPool(
                        pool_id="USDT",
                        wallet_balance=D(10_000),
                        margin_balance=D(10_000),
                        usd_price=D(1),
                    ),
                ),
                positions=(),
                pending_entries=(),
                day_start_equity_usd=D(10_000),
                hwm_nav=D(1),
                nav_units=D(10_000),
                reference_capital_usd=D(10_000),
                fast_realized_pnl_usd=D(0),
                realized_day_pnl_usd=D(0),
                total_hwm_nav=D(1),
            ),
        ),
        as_of_ns=as_of_ns,
        facts_seq=1,
        registered_authorities=registered_authorities_of(authorities),
    )


def _composable(view: CeilingView) -> CeilingView:
    """His view with M1 numbers that the core caps decide() keeps can hold.

    The 0.005 risk and 7x leverage limits are explicit tighter HUMAN fixture inputs; independent
    family and cluster limits remain in force. ``_other_offline`` differs in the isolated fields
    too, so each overlay is caught by one leg.
    """
    return replace(
        view,
        values={
            **view.values,
            CeilingKey.RISK_PER_TRADE: D("0.005"),
            CeilingKey.DAILY_LOSS: D("0.2"),
            CeilingKey.DRAWDOWN_FLATTEN: D("0.25"),
            CeilingKey.LEVERAGE: D(7),
            CeilingKey.OPEN_POSITIONS: D(8),
            CeilingKey.LIQ_BUFFER_MULT: D("3.5"),
        },
        allowed_families=(CRYPTO, COIN_M),
        liquidity=replace(
            view.liquidity,
            min_quote_volume_24h=D(6_000_000),
            max_notional_share_of_volume_24h=D("0.002"),
            new_listing_cooldown_hours=48,
            max_spread_bps={CRYPTO: D(12), COIN_M: D(14)},
        ),
    )


def _live() -> FamilyCase:
    """The approved flat LIVE case of test_engine_execution_caps under a composable view."""
    intent, inputs, limits, state, derived, policy = _live_stage_case(LiveStage.FULL, D(10_000))
    assert policy.ceiling is not None
    policy = replace(policy, ceiling=_composable(policy.ceiling))
    return intent, inputs, limits, state, derived, policy


def _bounds(policy: EvaluationPolicy) -> StaticLeverage:
    bound = policy.guard_leverage
    assert bound is not None
    return StaticLeverage({bound.key: bound})


def _applied(
    policy: EvaluationPolicy, selection: GuardSelection, key: InstrumentKey, now_utc_ns: int
) -> EvaluationPolicy:
    """What the collector hands L0 from one selection."""
    return replace(
        policy,
        ceiling=selection.ceiling,
        guard=selection.guard,
        guard_origin=selection.origin,
        guard_leverage=selection.leverage_bound(
            key, now_utc_ns=now_utc_ns, max_age_ns=policy.max_guard_age_ns
        ),
    )


def _virtual_selection(
    book: RiskBook = PAPER, view: CeilingView | None = None, **changes: Any
) -> GuardSelection:
    virtual = StaticVirtualGuard(account=_account(book), view=view or quiet_ceiling(), steps=STEPS)
    return select_guard(
        book,
        live_ceilings=None,
        live_facts=None,
        virtual_guard=virtual,
        now_utc_ns=NOW_UTC_NS,
        max_age_ns=MAX_AGE_NS,
        **changes,
    )


def _with_working(state: RiskState, name: str, value: Decimal) -> RiskState:
    return state.model_copy(update={"working": state.working.model_copy(update={name: value})})


# --- the doubles ------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("protocol", "double"),
    [
        (CeilingSource, StaticGuard()),
        (GuardFactsSource, StaticGuard()),
        (VirtualGuardSource, StaticVirtualGuard(_account(), quiet_ceiling(), STEPS)),
        (LeverageBoundSource, StaticLeverage()),
        (AuthoritySource, StaticAuthorities()),
    ],
    ids=["ceilings", "facts", "virtual", "leverage", "authorities"],
)
def test_each_guard_double_satisfies_its_protocol_with_the_same_parameters(
    protocol: type, double: object
) -> None:
    assert isinstance(double, protocol)
    names = [
        name
        for name, member in vars(protocol).items()
        if inspect.isfunction(member) and not name.startswith("_")
    ]
    assert names
    for name in names:
        wanted = inspect.signature(getattr(protocol, name))
        found = inspect.signature(getattr(type(double), name))
        assert list(found.parameters) == list(wanted.parameters), name


def test_the_static_guard_answers_its_quiet_builders_and_raises_when_told() -> None:
    double: CeilingSource = StaticGuard()
    facts: GuardFactsSource = StaticGuard()
    assert double.ceilings() == quiet_ceiling()
    assert facts.facts() == quiet_guard()
    assert quiet_guard().ceiling_set_sha256 == quiet_ceiling().sha256
    absent = StaticGuard(view=None, snapshot=None)
    with pytest.raises(Exception, match="no ceiling view") as raised:
        absent.ceilings()
    assert type(raised.value).__name__ == "GuardUnavailable"
    with pytest.raises(Exception, match="no facts"):
        absent.facts()
    assert (absent.ceiling_reads, absent.facts_reads) == (1, 1)


# --- LIVE: the safe-box sources only ----------------------------------------------------------


def test_live_reads_only_the_safe_box_sources_and_never_its_virtual_guard() -> None:
    intent, inputs, _limits, _state, _derived, policy = _live()
    assert policy.guard is not None
    assert policy.ceiling is not None
    assert type(policy.guard) is GuardFacts
    live = StaticGuard(view=policy.ceiling, snapshot=policy.guard)
    live_leverage, virtual_leverage = _bounds(policy), _bounds(policy)
    selection = select_guard(
        LIVE,
        live_ceilings=live,
        live_facts=live,
        virtual_guard=_Forbidden(),
        now_utc_ns=inputs.now_utc_ns,
        max_age_ns=policy.max_guard_age_ns,
        live_leverage=live_leverage,
        virtual_leverage=virtual_leverage,
    )
    assert selection.ceiling is policy.ceiling
    assert selection.guard is policy.guard
    assert selection.origin == GuardOrigin(
        book=LIVE,
        source=GuardSource.SBOX_CLIENT,
        virtual_account_hash=None,
        canary_source=CanarySource.SBOX_LAST,
        canary_other_venues=None,
    )
    assert selection.note == "guard facts: LIVE"
    assert selection.leverage is live_leverage
    key = intent.instrument_key
    bound = selection.leverage_bound(key, now_utc_ns=inputs.now_utc_ns, max_age_ns=MAX_AGE_NS)
    assert bound == policy.guard_leverage
    assert (live.ceiling_reads, live.facts_reads) == (1, 1)
    assert (live_leverage.reads, virtual_leverage.reads) == (1, 0)


@pytest.mark.parametrize(
    ("change", "code"),
    [
        ("unavailable", RiskCode.GUARD_UNAVAILABLE),
        ("one-ns-stale", RiskCode.GUARD_UNAVAILABLE),
        ("future", RiskCode.GUARD_UNAVAILABLE),
        ("ceiling-hash", RiskCode.GUARD_UNAVAILABLE),
        ("unrestored", RiskCode.GUARD_BLOCKED),
        ("stale-flag", RiskCode.GUARD_BLOCKED),
        ("oldest-fresh", None),
        ("current", None),
    ],
)
def test_live_facts_missing_stale_mismatched_or_flagged_never_open_the_guard(
    change: str, code: RiskCode | None
) -> None:
    """Missing, old, future or mismatched facts are not selected: NTC.GUARD_UNAVAILABLE, which
    P4:1764 gives for missing or old facts. An unrestored or stale flag is a per-venue fact the
    selection keeps, and L0 closes that venue with NTC.GUARD_BLOCKED (P4:1765; A7 at P4:1621,
    each exchange stops alone). Both close the entry; the slice text's GUARD_UNAVAILABLE for
    the flags is this reading's one difference, reported for the lead's sign-off."""
    intent, inputs, offline, state, derived, policy = _live()
    snapshot, view = policy.guard, policy.ceiling
    assert type(snapshot) is GuardFacts
    assert snapshot is not None
    assert view is not None
    now = inputs.now_utc_ns
    venue = snapshot.venues[BINANCE]
    facts: GuardFacts | None = {
        "unavailable": None,
        "one-ns-stale": replace(snapshot, as_of_ns=now - policy.max_guard_age_ns - 1),
        "future": replace(snapshot, as_of_ns=now + 1),
        "ceiling-hash": replace(snapshot, ceiling_set_sha256="b" * 64),
        "unrestored": replace(snapshot, venues={BINANCE: replace(venue, unrestored=True)}),
        "stale-flag": replace(snapshot, venues={BINANCE: replace(venue, stale=True)}),
        "oldest-fresh": replace(snapshot, as_of_ns=now - policy.max_guard_age_ns),
        "current": snapshot,
    }[change]
    live = StaticGuard(view=view, snapshot=facts)
    selection = select_guard(
        LIVE,
        live_ceilings=live,
        live_facts=live,
        virtual_guard=_Forbidden(),
        now_utc_ns=now,
        max_age_ns=policy.max_guard_age_ns,
        live_leverage=_bounds(policy),
    )
    assert selection.ceiling is view
    assert (selection.guard is None) is (code is RiskCode.GUARD_UNAVAILABLE)
    limits = assemble_limits(LIVE, offline, selection, state)
    assert type(limits) is RiskLimitSet
    applied = _applied(policy, selection, intent.instrument_key, now)
    answer = evaluate(intent, inputs, limits, state, derived, applied)
    if code is None:
        assert answer.approval is not None, answer.verdict.reason_codes
        assert answer.approval.quantity == D(10)
        assert selection.note == "guard facts: LIVE"
    else:
        assert evaluate_gates(intent, inputs, limits, state, applied).codes == (code,)
        assert answer.verdict.decision is VerdictDecision.REJECTED
        assert answer.verdict.reason_codes == (code,)
        assert answer.approval is None


def test_live_without_a_ceiling_view_reads_no_facts_and_builds_no_limit_set() -> None:
    live = StaticGuard(view=None)
    selection = select_guard(
        LIVE,
        live_ceilings=live,
        live_facts=live,
        virtual_guard=_Forbidden(),
        now_utc_ns=NOW_UTC_NS,
        max_age_ns=MAX_AGE_NS,
        live_leverage=StaticLeverage(),
    )
    assert (selection.ceiling, selection.guard, selection.origin) == (None, None, None)
    assert selection.leverage is None
    assert selection.note == "guard facts: LIVE unavailable (ceilings)"
    assert (live.ceiling_reads, live.facts_reads) == (1, 0)
    assert selection.entry_cap_bps(CRYPTO) is None
    state = make_state(book=LIVE)
    assert assemble_limits(LIVE, make_limits(), selection, state) is RiskCode.GUARD_UNAVAILABLE
    absent = select_guard(
        LIVE,
        live_ceilings=None,
        live_facts=None,
        virtual_guard=None,
        now_utc_ns=NOW_UTC_NS,
        max_age_ns=MAX_AGE_NS,
    )
    assert absent.ceiling is None
    assert assemble_limits(LIVE, make_limits(), absent, None) is RiskCode.GUARD_UNAVAILABLE


def test_live_with_ceilings_but_no_facts_source_is_unknown_not_a_crash() -> None:
    """The collector may hold the ceiling client before the facts client: the selection is
    then unknown (L0 answers NTC.GUARD_UNAVAILABLE), never an AttributeError."""
    ceilings = StaticGuard()
    selection = select_guard(
        LIVE,
        live_ceilings=ceilings,
        live_facts=None,
        virtual_guard=_Forbidden(),
        now_utc_ns=NOW_UTC_NS,
        max_age_ns=MAX_AGE_NS,
        live_leverage=_Forbidden(),
    )
    assert selection.ceiling == quiet_ceiling()
    assert (selection.guard, selection.origin, selection.leverage) == (None, None, None)
    assert selection.note == "guard facts: LIVE unavailable (facts)"
    assert (ceilings.ceiling_reads, ceilings.facts_reads) == (1, 0)


# --- PAPER, SIMULATION and BACKTEST: their own virtual guard ----------------------------------


def _active_canary(evidence: VenueId = BINANCE) -> CanaryFacts:
    return CanaryFacts(
        active=True,
        evidence_venue=evidence,
        risk_cap_fraction=D("0.002"),
        max_positions_per_venue=1,
    )


@pytest.mark.parametrize("book", [PAPER, SIMULATION, BACKTEST])
@pytest.mark.parametrize("sbox", [True, False], ids=["sbox-facts", "sbox-unavailable"])
def test_virtual_books_read_the_safe_box_for_the_paper_canary_only(
    book: RiskBook, *, sbox: bool
) -> None:
    """PAPER copies the canary block and the policy that scopes it; SIMULATION and BACKTEST
    use their own account only (P4:1766) and never read the live facts at all."""
    canary = _active_canary()
    live_snapshot = quiet_guard(
        venues={BINANCE: replace(quiet_guard().venues[BINANCE], canary=canary)},
        headroom_total_usd=D(1),
    )
    live = StaticGuard(snapshot=live_snapshot if sbox else None)
    virtual = StaticVirtualGuard(account=_account(book), view=quiet_ceiling(), steps=STEPS)
    live_leverage, virtual_leverage = StaticLeverage(), StaticLeverage()
    selection = select_guard(
        book,
        live_ceilings=live,
        live_facts=live,
        virtual_guard=virtual,
        now_utc_ns=NOW_UTC_NS,
        max_age_ns=MAX_AGE_NS,
        live_leverage=live_leverage,
        virtual_leverage=virtual_leverage,
        canary_other_venues=PAUSE,
    )
    copied = book is PAPER and sbox
    expected_canary = MappingProxyType({BINANCE: canary}) if copied else None
    assert live.ceiling_reads == 0
    assert live.facts_reads == (1 if book is PAPER else 0)
    assert virtual.canaries == [expected_canary]
    assert virtual.scopes == [PAUSE if copied else None]
    expected = paper_guard_snapshot(
        _account(book),
        quiet_ceiling(),
        STEPS,
        expected_canary,
        canary_source=CanarySource.SBOX_LAST if copied else CanarySource.UNAVAILABLE,
        canary_other_venues=PAUSE if copied else None,
    )
    assert (selection.guard, selection.origin) == expected
    assert selection.guard is not None
    assert selection.guard.headroom_total_usd != live_snapshot.headroom_total_usd
    assert selection.guard.venues[BINANCE].canary.active is copied
    assert selection.guard.live_on is False
    assert selection.ceiling == quiet_ceiling()
    assert selection.leverage is virtual_leverage
    suffix = "" if copied else " (sbox unavailable)"
    assert selection.note == f"guard facts: {book.value}{suffix}"
    assert live_leverage.reads == 0


@pytest.mark.parametrize(
    "fault",
    ["unavailable", "other-book", "sbox-source", "claims-sbox-canary", "stale", "ceiling-hash"],
)
def test_virtual_facts_that_are_not_this_books_current_ones_are_not_selected(fault: str) -> None:
    view = quiet_ceiling()

    class Offered:
        def ceilings(self) -> CeilingView:
            return view

        def guard_snapshot(
            self,
            canary: Mapping[VenueId, CanaryFacts] | None,
            canary_other_venues: CanaryOtherVenues | None,
        ) -> tuple[GuardFacts, GuardOrigin]:
            assert (canary, canary_other_venues) == (None, None)
            source = CanarySource.UNAVAILABLE
            if fault == "claims-sbox-canary":
                source = CanarySource.SBOX_LAST
            account = _account(SIMULATION if fault == "other-book" else PAPER)
            if fault == "stale":
                account = _account(as_of_ns=NOW_UTC_NS - MAX_AGE_NS - 1)
            facts, origin = paper_guard_snapshot(
                account,
                view,
                STEPS,
                None,
                canary_source=CanarySource.UNAVAILABLE,
                canary_other_venues=None,
            )
            if fault == "ceiling-hash":
                facts = replace(facts, ceiling_set_sha256="b" * 64)
            # model_copy skips GuardOrigin's validator, as a forged producer would.
            forged: dict[str, Any] = {"canary_source": source}
            if fault == "sbox-source":
                forged["source"] = GuardSource.SBOX_CLIENT
            return facts, origin.model_copy(update=forged)

    virtual: VirtualGuardSource = Offered()
    if fault == "unavailable":
        virtual = StaticVirtualGuard(_account(), view, STEPS, available=False)
    selection = select_guard(
        PAPER,
        live_ceilings=None,
        live_facts=None,
        virtual_guard=virtual,
        now_utc_ns=NOW_UTC_NS,
        max_age_ns=MAX_AGE_NS,
        virtual_leverage=StaticLeverage(),
    )
    assert (selection.guard, selection.origin, selection.leverage) == (None, None, None)
    assert selection.note.startswith("guard facts: PAPER unavailable (")
    if fault == "unavailable":
        assert selection.ceiling is None
        assert assemble_limits(PAPER, make_limits(), selection, None) is RiskCode.CALC_FAILURE
    else:
        assert selection.ceiling is view


def test_virtual_books_never_read_a_live_ceiling_and_paper_reads_facts_only_for_canary() -> None:
    """V (P4:1793) at the boundary: even an unavailable virtual guard never falls back to LIVE,
    and an available one reaches its canary step without SIMULATION or BACKTEST reading the
    live facts (``_Forbidden`` fails the test on any read)."""
    live = StaticGuard()
    for book in (PAPER, SIMULATION, BACKTEST):
        selection = select_guard(
            book,
            live_ceilings=live,
            live_facts=_Forbidden() if book is not PAPER else live,
            virtual_guard=None,
            now_utc_ns=NOW_UTC_NS,
            max_age_ns=MAX_AGE_NS,
            live_leverage=_Forbidden(),
        )
        assert (selection.ceiling, selection.guard) == (None, None)
        assert selection.note == f"guard facts: {book.value} unavailable (ceilings)"
    assert (live.ceiling_reads, live.facts_reads) == (0, 0)
    for book in (SIMULATION, BACKTEST):
        virtual = StaticVirtualGuard(account=_account(book), view=quiet_ceiling(), steps=STEPS)
        selection = select_guard(
            book,
            live_ceilings=_Forbidden(),
            live_facts=_Forbidden(),
            virtual_guard=virtual,
            now_utc_ns=NOW_UTC_NS,
            max_age_ns=MAX_AGE_NS,
            live_leverage=_Forbidden(),
            canary_other_venues=PAUSE,
        )
        assert selection.guard is not None
        assert selection.note == f"guard facts: {book.value} (sbox unavailable)"
        assert (virtual.canaries, virtual.scopes) == ([None], [None])


@pytest.mark.parametrize("fault", ["drops-sbox-canary", "rescoped", "scope-without-canary"])
def test_virtual_facts_must_carry_the_copied_canary_and_its_scope_as_given(fault: str) -> None:
    """The check runs both ways: facts that ignore the canary PAPER copied (the R10 mutation
    'the canary ignored on PAPER'), or that change or invent its canary.other_venues scope,
    are not selected, so a PAPER entry is never approved past a live canary."""
    intent, inputs, limits, state, derived, policy = entry_case()
    assert policy.ceiling is not None
    view = policy.ceiling
    sbox = fault != "scope-without-canary"
    canary = _active_canary(VenueId.OKX)
    live = StaticGuard(
        snapshot=quiet_guard(
            venues={BINANCE: replace(quiet_guard().venues[BINANCE], canary=canary)}
        )
        if sbox
        else None
    )
    given: list[tuple[object, object]] = []

    class Offered:
        def ceilings(self) -> CeilingView:
            return view

        def guard_snapshot(
            self,
            canary: Mapping[VenueId, CanaryFacts] | None,
            canary_other_venues: CanaryOtherVenues | None,
        ) -> tuple[GuardFacts, GuardOrigin]:
            given.append((canary, canary_other_venues))
            if fault == "drops-sbox-canary":
                # Echoes the scope it was given, so only the canary check can refuse it.
                return paper_guard_snapshot(
                    _account(),
                    view,
                    STEPS,
                    None,
                    canary_source=CanarySource.UNAVAILABLE,
                    canary_other_venues=canary_other_venues,
                )
            scope = TRADE_AT_CAP if fault == "rescoped" else canary_other_venues
            if fault == "scope-without-canary":
                scope = TRADE_AT_CAP
            return paper_guard_snapshot(
                _account(),
                view,
                STEPS,
                canary,
                canary_source=CanarySource.UNAVAILABLE
                if canary is None
                else CanarySource.SBOX_LAST,
                canary_other_venues=scope,
            )

    selection = select_guard(
        PAPER,
        live_ceilings=None,
        live_facts=live,
        virtual_guard=Offered(),
        now_utc_ns=inputs.now_utc_ns,
        max_age_ns=MAX_AGE_NS,
        virtual_leverage=_bounds(policy),
        canary_other_venues=PAUSE,
    )
    expected = (MappingProxyType({BINANCE: canary}), PAUSE) if sbox else (None, None)
    assert given == [expected]
    assert (selection.guard, selection.origin) == (None, None)
    assert selection.note == "guard facts: PAPER unavailable (facts of another source)"
    applied = _applied(policy, selection, intent.instrument_key, inputs.now_utc_ns)
    answer = evaluate(intent, inputs, limits, state, derived, applied)
    assert answer.verdict.decision is VerdictDecision.REJECTED
    assert answer.verdict.reason_codes == (RiskCode.CALC_FAILURE,)


@pytest.mark.parametrize(
    ("evidence", "scope", "code"),
    [
        (BINANCE, PAUSE, None),
        (BINANCE, TRADE_AT_CAP, None),
        (VenueId.OKX, TRADE_AT_CAP, None),
        (VenueId.OKX, PAUSE, RiskCode.GUARD_BLOCKED),
        (BINANCE, None, RiskCode.GUARD_BLOCKED),
    ],
    ids=["evidence-pause", "evidence-trade", "other-trade", "other-pause", "no-policy"],
)
@pytest.mark.parametrize("book", [PAPER, LIVE])
def test_an_active_canary_is_scoped_by_its_policy_on_paper_as_on_live(
    book: RiskBook, evidence: VenueId, scope: CanaryOtherVenues | None, code: RiskCode | None
) -> None:
    """P4:1765-1766: the canary PAPER copies scopes its entries the way G16 scopes live ones.
    The evidence venue trades; under PAUSE another venue blocks; with no canary.other_venues
    policy supplied (None) an active canary closes every venue, the evidence venue included."""
    canary = _active_canary(evidence)
    if book is LIVE:
        intent, inputs, limits, state, derived, policy = _live()
        assert policy.guard is not None
        assert policy.ceiling is not None
        assert type(policy.guard) is GuardFacts
        venue = policy.guard.venues[BINANCE]
        live_facts = replace(policy.guard, venues={BINANCE: replace(venue, canary=canary)})
        live = StaticGuard(view=policy.ceiling, snapshot=live_facts)
        virtual: VirtualGuardSource = _Forbidden()
    else:
        intent, inputs, limits, state, derived, policy = entry_case()
        assert policy.ceiling is not None
        live = StaticGuard(
            view=None,
            snapshot=quiet_guard(
                venues={BINANCE: replace(quiet_guard().venues[BINANCE], canary=canary)}
            ),
        )
        virtual = StaticVirtualGuard(account=_account(), view=policy.ceiling, steps=STEPS)
    selection = select_guard(
        book,
        live_ceilings=live,
        live_facts=live,
        virtual_guard=virtual,
        now_utc_ns=inputs.now_utc_ns,
        max_age_ns=MAX_AGE_NS,
        live_leverage=_bounds(policy),
        virtual_leverage=_bounds(policy),
        canary_other_venues=scope,
    )
    assert selection.origin is not None
    assert selection.origin.canary_source is CanarySource.SBOX_LAST
    assert selection.origin.canary_other_venues is scope
    assert selection.guard is not None
    assert selection.guard.venues[BINANCE].canary == canary
    assert live.ceiling_reads == (1 if book is LIVE else 0)
    composed = assemble_limits(book, limits, selection, state)
    assert type(composed) is RiskLimitSet
    applied = _applied(policy, selection, intent.instrument_key, inputs.now_utc_ns)
    answer = evaluate(intent, inputs, composed, state, derived, applied)
    if code is None:
        assert answer.verdict.decision in APPROVED, answer.verdict.reason_codes
    else:
        assert answer.verdict.decision is VerdictDecision.REJECTED
        assert answer.verdict.reason_codes == (code,)


# --- the limit set (M1, AMENDMENT 6) ---------------------------------------------------------


def _other_offline() -> RiskLimitSet:
    """A valid offline copy whose every M1 number differs from the registry and the view."""
    return make_limits(
        {
            LIMIT_PREFIX + "max_risk_per_trade_fraction": D("0.004"),
            LIMIT_PREFIX + "daily_loss_fraction": D("0.03"),
            LIMIT_PREFIX + "max_drawdown_fraction": D("0.12"),
            LIMIT_PREFIX + "max_leverage": 6,
            **{family_key(family, "max_leverage"): 6 for family in LIMIT_FAMILIES},
            LIMIT_PREFIX + "max_open_positions": 5,
            LIMIT_PREFIX + "min_liq_buffer_ratio": D("4.0"),
            LIMIT_PREFIX + "allowed_margin_types": (MarginType.ISOLATED, MarginType.CROSSED),
            LIMIT_PREFIX + "allowed_families": (CRYPTO,),
            LIMIT_PREFIX + "min_quote_volume_24h": D(1),
            LIMIT_PREFIX + "max_notional_share_of_volume_24h": D("0.5"),
            LIMIT_PREFIX + "max_notional_share_of_depth": D("0.05"),
            LIMIT_PREFIX + "new_listing_cooldown_hours": 1,
            family_key(CRYPTO, "max_spread_bps"): D(99),
            family_key(COIN_M, "max_spread_bps"): D(98),
            family_key(CRYPTO, "max_leverage"): 4,
            family_key(ContractFamily.TRADIFI_PERPETUAL, "max_leverage"): 2,
        },
        status=LimitSetStatus.USER_SET,
    )


def _loose_offline() -> RiskLimitSet:
    """A valid offline copy looser than ``_composable``'s view on every M1 key."""
    return make_limits(
        {
            LIMIT_PREFIX + "max_risk_per_trade_fraction": D("0.006"),
            family_key(ContractFamily.QUARTERLY_DELIVERY, "max_risk_fraction"): D("0.006"),
            family_key(ContractFamily.COIN_M_DELIVERY, "max_risk_fraction"): D("0.006"),
            LIMIT_PREFIX + "daily_loss_fraction": D("0.3"),
            LIMIT_PREFIX + "max_drawdown_fraction": D("0.3"),
            LIMIT_PREFIX + "max_leverage": 10,
            **{family_key(family, "max_leverage"): 10 for family in LIMIT_FAMILIES},
            LIMIT_PREFIX + "max_open_positions": 9,
            LIMIT_PREFIX + "min_liq_buffer_ratio": D("3.0"),
            LIMIT_PREFIX + "allowed_margin_types": (MarginType.ISOLATED, MarginType.CROSSED),
            LIMIT_PREFIX + "min_quote_volume_24h": D(1),
            LIMIT_PREFIX + "max_notional_share_of_volume_24h": D("0.5"),
            LIMIT_PREFIX + "new_listing_cooldown_hours": 1,
            family_key(CRYPTO, "max_spread_bps"): D(99),
            family_key(COIN_M, "max_spread_bps"): D(98),
        },
        status=LimitSetStatus.USER_SET,
    )


def _family_leverage(limits: RiskLimitSet) -> dict[ContractFamily, int]:
    return {family: limits.family_limits(family).max_leverage for family in LIMIT_FAMILIES}


def _leverage_of(*values: int) -> dict[ContractFamily, int]:
    """Family leverage caps stated in LIMIT_FAMILIES order."""
    return dict(zip(LIMIT_FAMILIES, values, strict=True))


def _fixed(view: CeilingView) -> GuardSelection:
    """A LIVE selection of ``view`` without facts: all ``assemble_limits`` reads."""
    return GuardSelection(
        book=LIVE, ceiling=view, guard=None, origin=None, leverage=None, note="guard facts: LIVE"
    )


_M1_NAMES = (
    "max_risk_per_trade_fraction",
    "daily_loss_fraction",
    "max_drawdown_fraction",
    "max_leverage",
    "max_open_positions",
    "min_liq_buffer_ratio",
    "allowed_margin_types",
    "allowed_families",
    "min_quote_volume_24h",
    "max_notional_share_of_volume_24h",
    "new_listing_cooldown_hours",
)
_HIS = (
    D("0.005"), D("0.2"), D("0.25"), 7, 8, D("3.5"), (MarginType.ISOLATED,), (CRYPTO, COIN_M),
    D(6_000_000), D("0.002"), 48,
)  # fmt: skip
"""``_composable``'s view in ``_M1_NAMES`` order (his spreads: CRYPTO 12, COIN_M 14)."""


@pytest.mark.parametrize(
    ("offline", "expected", "spreads", "families"),
    [
        (
            "registry",
            # View bounds risk/leverage/positions; registry bounds volume/cooldown.
            (
                D("0.005"), D("0.2"), D("0.25"), 7, 8, D("3.5"), (MarginType.ISOLATED,),
                (CRYPTO, COIN_M), D(6_000_000), D("0.001"), 72,
            ),
            (D(12), D(14)),
            _leverage_of(7, 7, 7, 7, 7),
        ),
        (
            "other",
            # Core tighter: per trade, daily, drawdown, leverage, positions, buffer, families.
            (
                D("0.004"), D("0.03"), D("0.12"), 6, 5, D("4.0"), (MarginType.ISOLATED,),
                (CRYPTO,), D(6_000_000), D("0.002"), 48,
            ),
            (D(12), D(14)),
            _leverage_of(4, 6, 2, 6, 6),
        ),
        ("loose", _HIS, (D(12), D(14)), _leverage_of(7, 7, 7, 7, 7)),
    ],
    ids=["registry", "other", "loose"],
)  # fmt: skip
def test_live_limit_set_is_the_tighter_of_the_view_and_the_offline_copy_on_every_m1_key(
    offline: str,
    expected: tuple[object, ...],
    spreads: tuple[Decimal, Decimal],
    families: dict[ContractFamily, int],
) -> None:
    """D12 (lead default, 2026-10-22): his ceiling bounds every M1 key and a ceiling above a
    core cap keeps the core cap, so each effective value is the tighter of the two (the lower
    cap, the higher floor, the common allowed list). D11: each family's leverage cap is
    min(core family cap, his LEVERAGE 7). A core number can only tighten his ceiling: the
    ``loose`` copy gives his view on every key, the other two copies each win some keys."""
    _intent, inputs, _limits, state, _derived, policy = _live()
    view, snapshot = policy.ceiling, policy.guard
    assert type(snapshot) is GuardFacts
    assert view is not None
    assert snapshot is not None
    copy = {"registry": make_limits, "other": _other_offline, "loose": _loose_offline}[offline]()
    live = StaticGuard(view=view, snapshot=snapshot)
    selection = select_guard(
        LIVE,
        live_ceilings=live,
        live_facts=live,
        virtual_guard=None,
        now_utc_ns=inputs.now_utc_ns,
        max_age_ns=MAX_AGE_NS,
    )
    limits = assemble_limits(LIVE, copy, selection, state)
    assert type(limits) is RiskLimitSet
    assert {name: getattr(limits, name) for name in _M1_NAMES} == dict(
        zip(_M1_NAMES, expected, strict=True)
    )
    assert (
        limits.family_limits(CRYPTO).max_spread_bps,
        limits.family_limits(COIN_M).max_spread_bps,
    ) == spreads
    assert _family_leverage(limits) == families
    # The numbers decide() keeps (R9 step 8 caps) stay the core's, and so does the status.
    for name in ("max_cluster_risk_fraction", "max_open_risk_fraction", "initial_risk_fraction"):
        assert getattr(limits, name) == getattr(copy, name)
    assert limits.status is copy.status


@pytest.mark.parametrize("offline", ["registry", "other"])
def test_live_depth_share_stays_the_offline_copy_until_the_view_carries_it(offline: str) -> None:
    """SPEC GAP, reported for the lead's decision: risk.limits.max_notional_share_of_depth is an
    AMENDMENT 1 liquidity key that M1 (P4:1687) gives to CeilingSource, but CeilingView has no
    field for it (guard_wire.LiquidityLimits). Until it does, LIVE keeps the offline copy's
    number. This pins that one exception to V (P4:1793) so a change to it is a decision."""
    _intent, _inputs, _limits, state, _derived, policy = _live()
    assert policy.ceiling is not None
    copy = make_limits() if offline == "registry" else _other_offline()
    limits = assemble_limits(LIVE, copy, _fixed(policy.ceiling), state)
    assert type(limits) is RiskLimitSet
    expected = D("0.10") if offline == "registry" else D("0.05")
    assert limits.max_notional_share_of_depth == copy.max_notional_share_of_depth == expected


@pytest.mark.parametrize(
    ("leverage", "effective", "families", "gross", "net"),
    [
        (50, 50, _leverage_of(50, 50, 50, 50, 50), D("1.5"), D("1.0")),
        (5, 5, _leverage_of(5, 5, 5, 5, 5), D("1.5"), D("1.0")),
        (4, 4, _leverage_of(4, 4, 4, 4, 4), D("1.5"), D("1.0")),
        (3, 3, _leverage_of(3, 3, 3, 3, 3), D("1.5"), D("1.0")),
        (2, 2, _leverage_of(2, 2, 2, 2, 2), D("1.20"), D("1.0")),
        (1, 1, _leverage_of(1, 1, 1, 1, 1), D("0.60"), D("0.60")),
    ],
    ids=["50", "5", "4", "3", "2", "1"],
)
def test_a_tighter_live_leverage_ceiling_lowers_the_leverage_instead_of_closing_live(
    leverage: int,
    effective: int,
    families: dict[ContractFamily, int],
    gross: Decimal,
    net: Decimal,
) -> None:
    """His LEVERAGE below the core family leverage (50) or below the R1 rule-8 bound
    (gross 1.5 <= leverage x margin 0.6, so below 2.5) tightens the set; it is not refused.
    At the core cap 50 his A7 view leaves it unchanged (D12). Each family takes
    min(core family cap, his LEVERAGE) (D11), and the gross, position and net caps fall to what
    the margin budget lets that leverage use. The LIVE entry is still APPROVED within it."""
    intent, inputs, offline, state, derived, policy = _live()
    assert policy.ceiling is not None
    view = replace(
        policy.ceiling, values={**policy.ceiling.values, CeilingKey.LEVERAGE: D(leverage)}
    )
    assert policy.guard is None or type(policy.guard) is GuardFacts
    live = StaticGuard(view=view, snapshot=policy.guard)
    selection = select_guard(
        LIVE,
        live_ceilings=live,
        live_facts=live,
        virtual_guard=_Forbidden(),
        now_utc_ns=inputs.now_utc_ns,
        max_age_ns=MAX_AGE_NS,
        live_leverage=_bounds(policy),
    )
    limits = assemble_limits(LIVE, offline, selection, state)
    assert type(limits) is RiskLimitSet
    assert limits.max_leverage == effective
    assert _family_leverage(limits) == families
    assert (
        limits.max_gross_exposure_fraction,
        limits.max_net_exposure_fraction,
        limits.max_position_notional_fraction,
    ) == (gross, net, D("0.25"))
    assert limits.max_margin_fraction == D("0.60")
    applied = _applied(policy, selection, intent.instrument_key, inputs.now_utc_ns)
    answer = evaluate(intent, inputs, limits, state, derived, applied)
    assert answer.approval is not None, answer.verdict.reason_codes
    assert answer.approval.target_leverage <= leverage


@pytest.mark.parametrize(
    ("per_trade", "initial", "probe"),
    [
        (D("0.005"), D("0.0025"), D("0.001")),
        (D("0.0025"), D("0.0025"), D("0.001")),
        (D("0.002"), D("0.002"), D("0.001")),
        (D("0.001"), D("0.001"), D("0.001")),
        (D("0.0005"), D("0.0005"), D("0.0005")),
    ],
)
def test_a_tighter_live_per_trade_ceiling_lowers_the_bootstrap_and_probe_sizes(
    per_trade: Decimal, initial: Decimal, probe: Decimal
) -> None:
    """R1 rule 1 (probe <= initial <= per trade): his per-trade ceiling below the core 0.0025
    bootstrap or 0.001 probe size lowers them to it (the ladder already sizes at their min with
    the per-trade limit), instead of refusing every LIVE entry. The composition is shown without
    a state; with the start state, a ceiling below the working 0.005 is first refused at load
    (A6, P4:1611) until the learning governance lowers the working value."""
    _intent, _inputs, offline, state, _derived, policy = _live()
    assert policy.ceiling is not None
    values = {**policy.ceiling.values, CeilingKey.RISK_PER_TRADE: per_trade}
    selection = _fixed(replace(policy.ceiling, values=values))
    limits = assemble_limits(LIVE, offline, selection, None)
    assert type(limits) is RiskLimitSet
    assert (
        limits.max_risk_per_trade_fraction,
        limits.initial_risk_fraction,
        limits.probe_risk_fraction,
    ) == (per_trade, initial, probe)
    loaded = assemble_limits(LIVE, offline, selection, state)
    if per_trade < D("0.005"):
        assert loaded is RiskCode.CLASS_VIOLATION
    else:
        assert loaded == limits


def test_non_live_limit_set_is_the_offline_copy_itself() -> None:
    for book, offline in ((PAPER, make_limits()), (SIMULATION, _other_offline())):
        selection = _virtual_selection(book)
        assert selection.guard is not None
        assert assemble_limits(book, offline, selection, make_state(book=book)) is offline


@pytest.mark.parametrize(
    ("case", "expected", "crypto_spread"),
    [
        (
            "a7-per-trade",
            (
                D("0.1"), D("0.2"), D("0.25"), 7, 8, D("3.5"), (MarginType.ISOLATED,),
                (CRYPTO, COIN_M), D(6_000_000), D("0.001"), 72,
            ),
            D(12),
        ),
        (
            "a7-defaults",
            (
                D("0.1"), D("0.2"), D("0.25"), 50, 10, D(3), (MarginType.ISOLATED,), (CRYPTO,),
                D(5_000_000), D("0.001"), 72,
            ),
            D(10),
        ),
    ],
    ids=["a7-per-trade", "a7-defaults"],
)  # fmt: skip
def test_his_a7_view_above_the_core_caps_keeps_them_and_admits_live_entries(
    case: str, expected: tuple[object, ...], crypto_spread: Decimal
) -> None:
    """D12 (lead default, 2026-10-22), formerly open issue A: a ceiling ABOVE a core cap keeps
    the core cap and never gives CALC_FAILURE. His A7 per-trade 0.10 lies above the independent
    0.010 cluster and 0.015 crypto-family caps; with his whole A7 default view
    (``test_ceilings._ceiling``: 0.10 per trade, 0.20 daily, leverage 50, ...) the set composes
    to the core caps, and a LIVE entry is APPROVED within them."""
    intent, inputs, offline, state, derived, policy = _live()
    assert policy.ceiling is not None
    if case == "a7-per-trade":
        values = {**policy.ceiling.values, CeilingKey.RISK_PER_TRADE: D("0.1")}
        view = replace(policy.ceiling, values=values)
    else:
        view = quiet_ceiling()
        assert (view.values[CeilingKey.RISK_PER_TRADE], view.values[CeilingKey.LEVERAGE]) == (
            D("0.10"),
            D(50),
        )
    assert policy.guard is None or type(policy.guard) is GuardFacts
    live = StaticGuard(view=view, snapshot=policy.guard)
    selection = select_guard(
        LIVE,
        live_ceilings=live,
        live_facts=live,
        virtual_guard=_Forbidden(),
        now_utc_ns=inputs.now_utc_ns,
        max_age_ns=MAX_AGE_NS,
        live_leverage=_bounds(policy),
    )
    limits = assemble_limits(LIVE, offline, selection, state)
    assert type(limits) is RiskLimitSet
    assert {name: getattr(limits, name) for name in _M1_NAMES} == dict(
        zip(_M1_NAMES, expected, strict=True)
    )
    assert limits.family_limits(CRYPTO).max_spread_bps == crypto_spread
    assert _family_leverage(limits) == (
        _leverage_of(7, 7, 7, 7, 7) if case == "a7-per-trade" else _leverage_of(50, 50, 50, 50, 50)
    )
    applied = _applied(policy, selection, intent.instrument_key, inputs.now_utc_ns)
    answer = evaluate(intent, inputs, limits, state, derived, applied)
    assert answer.approval is not None, answer.verdict.reason_codes
    assert answer.verdict.limit_set_hash == limits.content_hash
    assert answer.approval.target_leverage <= limits.max_leverage


@pytest.mark.parametrize(
    "fault",
    [
        "per-trade-above-his-daily",
        "family-without-spread",
        "half-leverage",
        "no-common-family",
        "no-common-margin-type",
    ],
)
def test_live_view_that_cannot_compose_with_the_core_numbers_gives_no_limit_set(
    fault: str,
) -> None:
    """A malformed view, one that contradicts itself, or one with nothing in common with the
    core's allowed lists gives no limit set: CALC_FAILURE. (A ceiling ABOVE a core cap is not
    such a case: D12 keeps the core cap, see the test above.)"""
    _intent, inputs, offline, state, _derived, policy = _live()
    view = policy.ceiling
    assert view is not None
    loaded: RiskState | None = state
    if fault == "no-common-family":
        offline = make_limits({LIMIT_PREFIX + "allowed_families": (CRYPTO,)})
        view = replace(
            view,
            allowed_families=(COIN_M,),
            liquidity=replace(view.liquidity, max_spread_bps={COIN_M: D(14)}),
        )
    elif fault == "no-common-margin-type":
        view = replace(view, values={**view.values, CeilingKey.MARGIN_MODE: MarginMode.CROSSED})
        assert offline.allowed_margin_types == (MarginType.ISOLATED,)
    elif fault == "per-trade-above-his-daily":
        # His own view contradicts itself (R1 rule 3): never tightened into a set. No state:
        # his 0.004 daily is below the working 0.10, which is refused first (CLASS_VIOLATION).
        values = {CeilingKey.RISK_PER_TRADE: D("0.005"), CeilingKey.DAILY_LOSS: D("0.004")}
        view = replace(view, values={**view.values, **values})
        loaded = None
    elif fault == "family-without-spread":
        view = replace(view, allowed_families=(CRYPTO, COIN_M, ContractFamily.TRADIFI_PERPETUAL))
    else:
        view = replace(view, values={**view.values, CeilingKey.LEVERAGE: D("7.5")})
    assert assemble_limits(LIVE, offline, _fixed(view), loaded) is RiskCode.CALC_FAILURE
    assert inputs.book is LIVE


@pytest.mark.parametrize("name", list(WORKING_CEILINGS))
@pytest.mark.parametrize("book", [LIVE, PAPER])
def test_a_working_value_above_its_ceiling_is_a_class_violation_at_load(
    book: RiskBook, name: str
) -> None:
    if book is LIVE:
        view = _composable(quiet_ceiling())
        selection = _fixed(view)
    else:
        selection = _virtual_selection(PAPER)
        assert selection.ceiling is not None
        view = selection.ceiling
    cap = view.values[WORKING_CEILINGS[name]]
    assert type(cap) is Decimal
    start = make_state(book=book)
    at_cap = assemble_limits(book, make_limits(), selection, _with_working(start, name, cap))
    assert type(at_cap) is RiskLimitSet
    above = STEP_ABOVE.next_plus(cap)
    assert above > cap
    refused = assemble_limits(book, make_limits(), selection, _with_working(start, name, above))
    assert refused is RiskCode.CLASS_VIOLATION
    # A state with no working limits above its ceilings composes; None state is not checked.
    assert type(assemble_limits(book, make_limits(), selection, start)) is RiskLimitSet
    assert type(assemble_limits(book, make_limits(), selection, None)) is RiskLimitSet


def test_assemble_limits_refuses_a_selection_or_state_of_another_book() -> None:
    selection = _virtual_selection(PAPER)
    with pytest.raises(ValueError, match="another book"):
        assemble_limits(SIMULATION, make_limits(), selection, None)
    with pytest.raises(ValueError, match="another book"):
        assemble_limits(PAPER, make_limits(), selection, make_state(book=SIMULATION))
    with pytest.raises(TypeError, match="exact offline"):
        assemble_limits(PAPER, make_limits().model_dump(), selection, None)  # type: ignore[arg-type]


@pytest.mark.parametrize("fault", ["nan-ceiling", "infinite-ceiling", "working-of-another-type"])
def test_a_working_check_that_cannot_compare_is_a_calculation_failure(fault: str) -> None:
    selection = _virtual_selection(PAPER)
    assert selection.ceiling is not None
    state = make_state(book=PAPER)
    if fault == "working-of-another-type":
        state = state.model_copy(update={"working": quiet_ceiling()})
    else:
        bad = D("NaN") if fault == "nan-ceiling" else D("Infinity")
        values = {**selection.ceiling.values, CeilingKey.FAST_DAILY_LOSS: bad}
        selection = replace(selection, ceiling=replace(selection.ceiling, values=values))
    assert assemble_limits(PAPER, make_limits(), selection, state) is RiskCode.CALC_FAILURE
    assert assemble_limits(PAPER, make_limits(), selection, None) is not RiskCode.CALC_FAILURE


def test_a_source_answering_another_type_is_unknown() -> None:
    _intent, inputs, _limits, _state, _derived, policy = _live()
    assert policy.ceiling is not None
    assert policy.guard is not None

    class Wrong:
        def ceilings(self) -> CeilingView:
            return dict(policy.ceiling.values)  # type: ignore[return-value, union-attr]

        def facts(self) -> GuardFacts:
            return dict(policy.guard.venues)  # type: ignore[return-value, union-attr]

    wrong = Wrong()
    assert type(policy.guard) is GuardFacts
    right = StaticGuard(view=policy.ceiling, snapshot=policy.guard)
    now = inputs.now_utc_ns
    no_view = select_guard(
        LIVE,
        live_ceilings=wrong,
        live_facts=right,
        virtual_guard=None,
        now_utc_ns=now,
        max_age_ns=MAX_AGE_NS,
    )
    assert (no_view.ceiling, no_view.guard) == (None, None)
    no_facts = select_guard(
        LIVE,
        live_ceilings=right,
        live_facts=wrong,
        virtual_guard=None,
        now_utc_ns=now,
        max_age_ns=MAX_AGE_NS,
    )
    assert no_facts.ceiling is policy.ceiling
    assert no_facts.guard is None
    assert no_facts.note == "guard facts: LIVE unavailable (facts)"
    virtual = StaticVirtualGuard(account=_account(), view=quiet_ceiling(), steps=STEPS)
    paper = select_guard(
        PAPER,
        live_ceilings=None,
        live_facts=wrong,
        virtual_guard=virtual,
        now_utc_ns=NOW_UTC_NS,
        max_age_ns=MAX_AGE_NS,
    )
    assert virtual.canaries == [None]
    assert paper.note == "guard facts: PAPER (sbox unavailable)"


# --- entry cap, leverage bound, authorities and the selection record ------------------------


def test_entry_cap_comes_from_the_selected_view_of_each_book() -> None:
    _intent, inputs, _limits, _state, _derived, policy = _live()
    assert policy.ceiling is not None
    assert policy.guard is not None
    live_view = replace(policy.ceiling, max_slippage_bps={CRYPTO: D(7)})
    virtual_view = replace(quiet_ceiling(), max_slippage_bps={CRYPTO: D(30)})
    assert type(policy.guard) is GuardFacts
    live = StaticGuard(view=live_view, snapshot=policy.guard)
    virtual = StaticVirtualGuard(account=_account(), view=virtual_view, steps=STEPS)
    chosen = {
        book: select_guard(
            book,
            live_ceilings=live,
            live_facts=live,
            virtual_guard=virtual,
            now_utc_ns=inputs.now_utc_ns,
            max_age_ns=MAX_AGE_NS,
        )
        for book in (LIVE, PAPER)
    }
    assert chosen[LIVE].entry_cap_bps(CRYPTO) == D(7)
    assert chosen[PAPER].entry_cap_bps(CRYPTO) == D(30)
    assert chosen[LIVE].entry_cap_bps(COIN_M) is None


def test_leverage_bound_is_unknown_unless_current_for_that_instrument() -> None:
    _intent, _inputs, _limits, _state, _derived, policy = entry_case()
    bound = policy.guard_leverage
    assert bound is not None
    key = bound.key
    other = InstrumentKey(key.segment, "ETHUSDT")
    selection = _virtual_selection(virtual_leverage=StaticLeverage({key: bound, other: bound}))
    assert selection.leverage_bound(key, now_utc_ns=NOW_UTC_NS, max_age_ns=0) == bound
    oldest = NOW_UTC_NS + MAX_AGE_NS
    assert selection.leverage_bound(key, now_utc_ns=oldest, max_age_ns=MAX_AGE_NS) == bound
    assert selection.leverage_bound(key, now_utc_ns=oldest + 1, max_age_ns=MAX_AGE_NS) is None
    assert selection.leverage_bound(key, now_utc_ns=NOW_UTC_NS - 1, max_age_ns=MAX_AGE_NS) is None
    assert selection.leverage_bound(other, now_utc_ns=NOW_UTC_NS, max_age_ns=0) is None
    missing = _virtual_selection(virtual_leverage=StaticLeverage())
    assert missing.leverage_bound(key, now_utc_ns=NOW_UTC_NS, max_age_ns=0) is None
    # A source answering another type (the bound's own fields as a mapping) is unknown.
    dumped: Any = bound.model_dump()
    untyped = _virtual_selection(virtual_leverage=StaticLeverage({key: dumped}))
    assert untyped.leverage_bound(key, now_utc_ns=NOW_UTC_NS, max_age_ns=0) is None
    assert _virtual_selection().leverage_bound(key, now_utc_ns=NOW_UTC_NS, max_age_ns=0) is None
    closed = replace(selection, guard=None, origin=None)
    assert closed.leverage_bound(key, now_utc_ns=NOW_UTC_NS, max_age_ns=0) is None


def test_registered_authorities_come_only_from_an_injected_source() -> None:
    authority = RegisteredAuthority(
        kind=AuthorityKind.PLAN,
        symbols=("BTCUSDT",),
        families=(),
        excluded_symbols=(),
        exclude_venues=(),
        sides=(AuthoritySide.LONG,),
        size_factor=D(1),
        valid_until_utc_ns=NOW_UTC_NS + 60_000_000_000,
    )
    assert dict(registered_authorities_of(None)) == {}
    rows = {"dec_01JA0000000000000000000000": authority}
    copied = registered_authorities_of(StaticAuthorities(rows))
    assert dict(copied) == rows
    with pytest.raises(TypeError):
        copied["dec_x"] = authority  # type: ignore[index]
    facts = _virtual_selection().guard
    assert facts is not None
    assert dict(facts.registered_authorities) == {}
    malformed: list[Mapping[Any, Any]] = [{"": authority}, {"dec_x": object()}, {1: authority}]
    for bad in malformed:
        with pytest.raises(TypeError, match="exact reference"):
            registered_authorities_of(StaticAuthorities(bad))


def test_a_guard_selection_binds_its_facts_origin_book_and_view() -> None:
    selection = _virtual_selection()
    assert selection.guard is not None
    assert selection.origin is not None
    with pytest.raises(ValueError, match="together"):
        replace(selection, origin=None)
    with pytest.raises(ValueError, match="belong to this book"):
        replace(selection, book=SIMULATION)
    with pytest.raises(ValueError, match="belong to this book"):
        replace(selection, ceiling=None)
    with pytest.raises(TypeError, match="names its book"):
        replace(selection, note="")
    with pytest.raises(TypeError, match="exact CeilingView"):
        replace(selection, ceiling=object())  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="RiskBook"):
        select_guard(
            "PAPER",  # type: ignore[arg-type]
            live_ceilings=None,
            live_facts=None,
            virtual_guard=None,
            now_utc_ns=NOW_UTC_NS,
            max_age_ns=MAX_AGE_NS,
        )
    for now, age in ((-1, MAX_AGE_NS), (NOW_UTC_NS, -1), (True, MAX_AGE_NS)):
        with pytest.raises(ValueError, match="nonnegative"):
            select_guard(
                PAPER,
                live_ceilings=None,
                live_facts=None,
                virtual_guard=None,
                now_utc_ns=now,
                max_age_ns=age,
            )
    with pytest.raises(TypeError, match="CanaryOtherVenues"):
        select_guard(
            LIVE,
            live_ceilings=None,
            live_facts=None,
            virtual_guard=None,
            now_utc_ns=NOW_UTC_NS,
            max_age_ns=MAX_AGE_NS,
            canary_other_venues="PAUSE",  # type: ignore[arg-type]
        )


# --- the pinned OFFLINE guard of a dry run (R12) ---------------------------------------------


OFFLINE_FACTS_SHA256 = "2dc25f792cb5788d7e2b9bc173ccafcba2c83f647ff0f72c564f8946b5bf20b7"
"""sha256 of the wire bytes with explicit realized-day and venue-HWM facts."""
OFFLINE_ACCOUNT_HASH = "a49f7e4852b49aa3af63f71d35ed32cfb90c03bb2af13a9bf8a5aa33da02e3dd"


def _offline_projection_oracles() -> tuple[dict[str, object], dict[str, object]]:
    """Independent literal JSON projections; old pins verify the starting leaves first."""
    venue: dict[str, object] = {
        "entry_blocked": False,
        "block_reasons": [],
        "unrestored": False,
        "stale": False,
        "equity_guard_usd": "10000",
        "day_start_equity_usd": "10000",
        "hwm_nav": "1",
        "nav_units": "10000",
        "open_at_risk_usd": "0",
        "pending_entries": 0,
        "headroom_daily_usd": "1000",
        "headroom_drawdown_usd": "1500",
        "daily_latch": False,
        "drawdown_rest_until_ns": None,
        "fast_latch": False,
        "headroom_fast_usd": "200",
        "withdrawal_permission": "NOT_CONNECTED",
        "permission_read_at_ns": None,
        "venue_switch": {"state": "STARTED", "reason": "virtual account"},
        "steps": {
            "risk_per_trade": "0.005",
            "daily_loss": "0.1",
            "drawdown": "0.15",
            "last_up_ns": None,
        },
        "steps_pending": {"daily": None, "drawdown": None},
        "b3_steps": {"daily_loss": "0.1", "drawdown": "0.15"},
        "positions": [],
        "funding_reserve_usd": "0",
        "leverage_in_force": {},
        "canary": {
            "active": False,
            "evidence_venue": None,
            "risk_cap_fraction": None,
            "max_positions_per_venue": 0,
        },
        "state_age_ms": 0,
    }
    old_guard: dict[str, object] = {
        "venues": {"BINANCE": venue},
        "live_on": False,
        "halt": False,
        "total_latch": False,
        "headroom_total_usd": "4000",
        "fast_latch_total": False,
        "headroom_fast_total_usd": "200",
        "sbox_unstable": False,
        "open_count": 0,
        "open_count_max": 10,
        "steps": {"fast": "0.02", "last_up_ns": None},
        "human_resumes": [],
        "registered_authorities": {},
        "gap_exposure_usd": "0",
        "headroom_gap_usd": "4000",
        "gap_budget_on": True,
        "release_suspect": None,
        "ceiling_set_sha256": "a" * 64,
        "consent_id": None,
        "facts_seq": 1,
        "as_of_ns": 1_791_619_201_000_000_000,
    }
    old_venue: dict[str, object] = {
        "venue": "BINANCE",
        "pools": [
            {
                "pool_id": "USDT",
                "wallet_balance": "10000",
                "margin_balance": "10000",
                "usd_price": "1",
                "coin_collateral": False,
            }
        ],
        "positions": [],
        "pending_entries": [],
        "day_start_equity_usd": "10000",
        "hwm_nav": "1",
        "nav_units": "10000",
        "reference_capital_usd": "10000",
        "fast_realized_pnl_usd": "0",
        "daily_latch": False,
        "fast_latch": False,
        "drawdown_rest_until_ns": None,
    }
    old_account: dict[str, object] = {
        "book": "PAPER",
        "venues": [old_venue],
        "as_of_ns": 1_791_619_201_000_000_000,
        "facts_seq": 1,
        "registered_authorities": {},
        "total_latch": False,
        "fast_latch_total": False,
    }

    def digest(value: object) -> str:
        raw = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
        return hashlib.sha256(raw.encode("ascii")).hexdigest()

    assert digest(old_guard) == "9b627e8cba0bbf4849a94e4981513f04dee33838fd8a397e8c992a4a831ccbf4"
    assert digest(old_account) == "f21ab09df3423a2f54afbdb07e04bd22498cc6bbb5e3093cf7630bb10bcf7e79"
    venue.update(
        {
            "total_hwm_nav": "1",
            "total_latch": False,
            "headroom_total_usd": "4000",
            "open_count": 0,
            "gap_exposure_usd": "0",
            "headroom_gap_usd": "4000",
            "realized_day_net_usd": "0",
            "fast_step": "0.02",
        }
    )
    old_venue.update({"realized_day_pnl_usd": "0", "total_hwm_nav": "1"})
    assert digest(old_guard) == OFFLINE_FACTS_SHA256
    assert digest(old_account) == OFFLINE_ACCOUNT_HASH
    return old_guard, old_account


def test_offline_guard_is_pinned_open_labelled_and_approves_the_dry_run_case() -> None:
    intent, inputs, limits, state, derived, policy = entry_case()
    assert policy.ceiling is not None
    assert policy.guard_leverage is not None
    key, bound = intent.instrument_key, policy.guard_leverage
    leverage = StaticLeverage({key: bound})
    account = _account()
    selection = offline_guard_selection(
        account, ceilings=policy.ceiling, steps=STEPS, leverage=leverage
    )
    assert selection.note == OFFLINE_GUARD_NOTE == "guard facts: OFFLINE (dry run)"
    assert selection.book is PAPER
    assert selection.ceiling is policy.ceiling
    # Golden values: a change in the derivation or its encoding moves these literals.
    assert selection.guard is not None
    expected_guard, expected_account = _offline_projection_oracles()
    assert json.loads(wire.encode(selection.guard)) == expected_guard
    assert hashlib.sha256(wire.encode(selection.guard)).hexdigest() == OFFLINE_FACTS_SHA256
    assert selection.origin is not None
    expected_account_bytes = json.dumps(
        expected_account, sort_keys=True, separators=(",", ":"), ensure_ascii=True
    ).encode("ascii")
    assert (
        selection.origin.virtual_account_hash == hashlib.sha256(expected_account_bytes).hexdigest()
    )
    assert selection.origin.virtual_account_hash == OFFLINE_ACCOUNT_HASH
    # The same flat account and view as entry_case: the same facts and virtual origin.
    assert (selection.guard, selection.origin) == (policy.guard, policy.guard_origin)
    facts = selection.guard
    assert selection.origin.source is GuardSource.VIRTUAL_ACCOUNT
    assert selection.origin.canary_source is CanarySource.UNAVAILABLE
    assert selection.origin.canary_other_venues is None
    assert selection.leverage is leverage
    assert selection.leverage_bound(key, now_utc_ns=NOW_UTC_NS, max_age_ns=MAX_AGE_NS) == bound
    open_venue = facts.venues[BINANCE]
    latches = (
        facts.total_latch,
        facts.fast_latch_total,
        open_venue.entry_blocked,
        open_venue.daily_latch,
        open_venue.fast_latch,
    )
    assert latches == (False, False, False, False, False)
    assert facts.as_of_ns == NOW_UTC_NS
    assert facts.ceiling_set_sha256 == policy.ceiling.sha256
    applied = _applied(policy, selection, key, inputs.now_utc_ns)
    assert applied.guard_leverage == bound
    answer = evaluate(intent, inputs, limits, state, derived, applied)
    assert answer.verdict.decision is VerdictDecision.APPROVED, answer.verdict.reason_codes
    # The facts carry the account's own time: a dry run must build its account at its own now.
    # One nanosecond past risk.guard.facts_max_age_ms, L0 closes the PAPER entry (CALC_FAILURE).
    old = offline_guard_selection(
        _account(as_of_ns=inputs.now_utc_ns - policy.max_guard_age_ns - 1),
        ceilings=policy.ceiling,
        steps=STEPS,
        leverage=leverage,
    )
    later = _applied(policy, old, key, inputs.now_utc_ns)
    stale = evaluate(intent, inputs, limits, state, derived, later)
    assert stale.verdict.decision is VerdictDecision.REJECTED
    assert stale.verdict.reason_codes == (RiskCode.CALC_FAILURE,)
    with pytest.raises(ValueError, match="BACKTEST, SIMULATION or PAPER"):
        offline_guard_selection(_account(LIVE), ceilings=policy.ceiling, steps=STEPS)
    with pytest.raises(TypeError, match="exact virtual account"):
        offline_guard_selection(
            _account(),
            ceilings=policy.ceiling,
            steps=STEPS.venues,  # type: ignore[arg-type]
        )


# --- the guard read before the pinned moment (R11-C5) ----------------------------------------


@pytest.mark.parametrize(
    ("offset", "note"),
    [(0, None), (MAX_AGE_NS, None), (MAX_AGE_NS + 1, "stale"), (-1, "stale")],
    ids=["same-moment", "max-age", "one-ns-old", "future-facts"],
)
@pytest.mark.parametrize("book", [LIVE, PAPER])
def test_select_guard_is_the_guard_read_selected_at_the_moment(
    book: RiskBook, offset: int, note: str | None
) -> None:
    """The collector reads the guard first and pins its moment after every read (a virtual
    guard derives its facts at its own clock read); ``read_guard`` then ``GuardRead.select``
    is exactly ``select_guard`` at that moment, the same age rule included."""
    live = StaticGuard()
    sources: dict[str, Any] = {
        "live_ceilings": live,
        "live_facts": live,
        "virtual_guard": StaticVirtualGuard(account=_account(), view=quiet_ceiling(), steps=STEPS),
    }
    read = read_guard(book, **sources)
    assert type(read) is GuardRead
    assert read.reason == ""
    assert read.facts is not None
    moment = read.facts.as_of_ns + offset
    reads = (live.ceiling_reads, live.facts_reads)
    selected = read.select(now_utc_ns=moment, max_age_ns=MAX_AGE_NS)
    # Selecting reads nothing again: the facts are the ones read before the moment.
    assert (live.ceiling_reads, live.facts_reads) == reads
    assert selected == select_guard(book, now_utc_ns=moment, max_age_ns=MAX_AGE_NS, **sources)
    if note is None:
        assert selected.guard is read.facts
    else:
        unavailable = f"guard facts: {book.value} unavailable ({note})"
        assert (selected.guard, selected.note) == (None, unavailable)
    with pytest.raises(ValueError, match="nonnegative integers"):
        read.select(now_utc_ns=-1, max_age_ns=MAX_AGE_NS)


def test_a_guard_read_binds_its_facts_origin_and_reason() -> None:
    read = read_guard(
        PAPER,
        live_ceilings=None,
        live_facts=None,
        virtual_guard=StaticVirtualGuard(account=_account(), view=quiet_ceiling(), steps=STEPS),
    )
    with pytest.raises(ValueError, match="their origin"):
        replace(read, origin=None)
    with pytest.raises(ValueError, match="their origin"):
        replace(read, reason="facts")
    with pytest.raises(ValueError, match="their origin"):
        replace(read, facts=None, origin=None)
    with pytest.raises(TypeError, match="names its book"):
        replace(read, book="PAPER")  # type: ignore[arg-type]
    unknown = read_guard(PAPER, live_ceilings=None, live_facts=None, virtual_guard=None)
    assert (unknown.facts, unknown.reason) == (None, "ceilings")
    selected = unknown.select(now_utc_ns=NOW_UTC_NS, max_age_ns=MAX_AGE_NS)
    assert (selected.ceiling, selected.guard) == (None, None)
    assert selected.note == "guard facts: PAPER unavailable (ceilings)"
