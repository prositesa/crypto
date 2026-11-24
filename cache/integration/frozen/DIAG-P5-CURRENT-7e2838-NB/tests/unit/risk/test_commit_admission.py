"""The commit-time content admission (PRICE-MOVES-LIMIT-ORDERS-20261119, slice W2-S06).

The answers are REAL L0 approvals on the R9 entry case and the quality verdicts are REAL
Phase 3 aggregates. The decision context, the current Root and its market rows are thin
structural stand-ins that expose exactly the fields ``commit_admission`` reads, filled with the
same real case DATA (the predicate is pure: it reads, it never calls back into them).

Every test names the mutant of the predicate that turns it RED (lesson 81). Design cases:
(a) symbol gate closed, (b) global NO_TRADE, (c) clock unusable, (d) kill state or guard
facts, (f) a re-materialized pass with identical verdict content commits, (g) a price move
within the slippage cap commits, (h) beyond it refuses, (i) a fact older than its maximum age
refuses. (e) configuration/limits are the Store's ``check_executable`` content equality, and
(j)/(k) the native Work/accounting checks: both live in the functional receiver tests. The
judge's own fact ages (funding cut, volume, depth, integrity, guard bound) each have a row, and
the native PAPER pass-winner branch of the current quality and the RISK_LISTING fence too.
"""

from __future__ import annotations

from dataclasses import replace
from types import MappingProxyType, SimpleNamespace
from typing import TYPE_CHECKING, Any, cast

import pytest

from tests.unit.domain.market_support import make_record
from tests.unit.domain.quality_support import NOW, symbol_verdict
from tests.unit.risk.engine_support import entry_case
from tests.unit.risk.gate_support import global_verdict
from trader.risk.commit_admission import (
    CommitMoment,
    commit_admission,
    current_restriction,
    same_financial_root,
)
from trader.risk.market_source import _FenceIndex, _FencePoint
from trader.risk.memory_store import _Root
from trader_domain.clock import NS_PER_MS, ClockOffsetState
from trader_domain.exchange_models import Side
from trader_domain.exec_plan import cap_price
from trader_domain.market_quality import (
    Admission,
    DataState,
    GlobalState,
    GlobalVerdict,
    InputKind,
    SymbolRequirements,
    SymbolVerdict,
    aggregate_symbol,
)
from trader_domain.market_source import MarketControlKind, OwnedInvalidation, _SourceFamily
from trader_domain.risk_evaluate import evaluate
from trader_domain.risk_inputs import IntegrityFact
from trader_domain.risk_intent import IntentAction, IntentEffect, RiskBook

if TYPE_CHECKING:
    from decimal import Decimal

    from tests.unit.risk.engine_support import EngineCase
    from trader_domain.risk_ports import GateAnswer

MARK_AGE_MS = 5_000


def _case() -> tuple[EngineCase, GateAnswer]:
    case = entry_case()
    answer = evaluate(*case)
    assert answer.approval is not None
    assert answer.verdict.effect is IntentEffect.RISK_INCREASING
    return case, answer


def _context(case: EngineCase, **policy_changes: Any) -> Any:
    intent, inputs, _limits, state, _derived, policy = case
    chosen = replace(policy, **policy_changes)
    return SimpleNamespace(
        payload=SimpleNamespace(
            decision=SimpleNamespace(intent=intent, inputs=inputs, pre_state=state)
        ),
        evaluation_policy=lambda: chosen,
    )


def _symbol(
    feed: GlobalVerdict,
    *,
    state: DataState = DataState.FRESH,
    admission: Admission | None = None,
    provisional: bool = False,
) -> SymbolVerdict:
    """A real Phase 3 symbol aggregate of the case's symbol under ``feed`` (its book top at
    ``state``), provisional (no global verdict applied) or re-scored under ``admission``."""
    base = symbol_verdict(
        states={InputKind.BOOK_TOP: state}, global_verdict=None if provisional else feed
    )
    if admission is None:
        return base
    return aggregate_symbol(
        make_record(),
        admission,
        list(base.inputs),
        SymbolRequirements(book=True, candles=True),
        feed,
        NOW,
    )


def _mark(case: EngineCase) -> Decimal:
    intent, inputs = case[0], case[1]
    market = inputs.market(intent.instrument_key)
    assert market is not None
    assert market.mark is not None
    return market.mark.mark_price


def _root(
    case: EngineCase,
    *,
    feed: GlobalVerdict | None = None,
    symbol: SymbolVerdict | None = None,
    mark: Decimal | None = None,
    mark_at: int = NOW,
    invalidation: OwnedInvalidation | None = None,
    state: object | None = None,
) -> Any:
    intent, _inputs, _limits, pre, _derived, _policy = case
    key = intent.instrument_key
    chosen = global_verdict(GlobalState.OK) if feed is None else feed
    row = _symbol(chosen) if symbol is None else symbol
    price = _mark(case) if mark is None else mark
    observations = SimpleNamespace(
        legacy_global=chosen,
        legacy_verdicts=((key.symbol, row),),
        last_invalidation=invalidation,
        instruments=MappingProxyType(
            {
                key: SimpleNamespace(
                    snapshot=SimpleNamespace(
                        mark=SimpleNamespace(mark=price), mark_received_mono_ns=mark_at
                    )
                )
            }
        ),
        quality_policy=SimpleNamespace(max_age_mark_ms=MARK_AGE_MS),
    )
    return SimpleNamespace(
        books=MappingProxyType(
            {RiskBook.PAPER: SimpleNamespace(states=(pre if state is None else state,))}
        ),
        market=SimpleNamespace(native_quality=None, observations=observations, fences=None),
    )


def _moment(case: EngineCase, *, after_ns: int = NS_PER_MS, **change: Any) -> CommitMoment:
    """One owned reading shortly after the decision (UTC) and its pass (monotonic)."""
    return CommitMoment(
        mono_ns=change.pop("mono_ns", NOW + after_ns),
        utc_ns=change.pop("utc_ns", case[1].now_utc_ns + after_ns),
        state=change.pop("state", ClockOffsetState.OK),
        usable=change.pop("usable", True),
    )


def _admit(case: EngineCase, answer: GateAnswer, root: Any, moment: CommitMoment | None) -> object:
    return commit_admission(_context(case), answer, root, moment)


def test_unmoved_approval_commits() -> None:
    """Positive control of every rule below (mutant: any rule always refusing -> RED)."""
    case, answer = _case()
    assert _admit(case, answer, _root(case), _moment(case)) is None


def test_non_executable_answers_commit_unchanged_whatever_the_current_state() -> None:
    """A refusal carries nothing to dispatch: it commits under the stamp CAS alone (mutant:
    apply the predicate to every answer -> RED)."""
    case, answer = _case()
    refused = cast(
        "GateAnswer",
        SimpleNamespace(verdict=answer.verdict, approval=None, protection_approval=None),
    )
    closed = _root(case, feed=global_verdict(GlobalState.NO_TRADE))
    assert _admit(case, refused, closed, None) is None
    assert current_restriction(_context(case), refused, closed, None) is None


@pytest.mark.parametrize(
    "moment",
    ["absent", "not-signing", "no-trade"],
)
def test_an_unusable_clock_is_stale(moment: str) -> None:
    """(c) No corrected time, a clock that cannot sign, or a NO_TRADE offset alarm (mutant:
    drop ``_clock_unusable`` -> RED)."""
    case, answer = _case()
    chosen = {
        "absent": None,
        "not-signing": _moment(case, usable=False),
        "no-trade": _moment(case, state=ClockOffsetState.NO_TRADE),
    }[moment]
    assert _admit(case, answer, _root(case), chosen) == "CLOCK_UNUSABLE"
    assert current_restriction(_context(case), answer, _root(case), chosen) == "CLOCK_UNUSABLE"


def test_a_degraded_clock_still_commits() -> None:
    """DEGRADED is usable (BX-CFG-03); only NO_TRADE refuses (mutant: refuse DEGRADED)."""
    case, answer = _case()
    assert _admit(case, answer, _root(case), _moment(case, state=ClockOffsetState.DEGRADED)) is None


def _aged_decision(case: EngineCase) -> EngineCase:
    """The case whose own mark and global quality feed were exactly at their maximum ages when
    judged (the judge accepted them) and are therefore past them at the commit moment."""
    intent, inputs = case[0], case[1]
    market = inputs.market(intent.instrument_key)
    assert market is not None
    assert market.mark is not None
    old_mark = market.mark.model_copy(
        update={"as_of_utc_ns": inputs.now_utc_ns - case[5].book_terms.max_price_age_ns}
    )
    old_feed = inputs.global_quality.model_copy(
        update={"as_of_utc_ns": inputs.now_utc_ns - case[5].method.verdict_max_age_ms * NS_PER_MS}
    )
    aged = inputs.model_copy(
        update={
            "markets": tuple(
                row.model_copy(update={"mark": old_mark}) if row.key == market.key else row
                for row in inputs.markets
            ),
            "global_quality": old_feed,
        }
    )
    return (intent, aged, *case[2:])


def test_a_decision_fresh_when_judged_and_aged_at_the_commit_still_commits() -> None:
    """FACT-AGE-AT-DECISION-20261121: a decision's own facts are judged at the decision, not
    again at the commit. Facts at their maximum age when judged and past it at the commit still
    commit when the CURRENT state permits; the verdict's own validity and every current
    restriction still refuse: a closed current gate, an unusable clock, a stale CURRENT price.
    Measured: commit latency alone aged them (quality verdict 3002 ms against 3000 ms at a
    commit, DIAG-PATHNEXT-a9c65c5d-B). Mutant: judge the decision's fact ages at the commit
    again -> the first assertion turns RED."""
    case, answer = _case()
    aged = _aged_decision(case)
    assert _admit(aged, answer, _root(case), _moment(case)) is None
    valid_until = answer.verdict.valid_until_utc_ns
    assert valid_until is not None
    expired = _moment(case, utc_ns=valid_until)
    assert _admit(aged, answer, _root(case), expired) == "VERDICT_EXPIRED"
    feed = global_verdict(GlobalState.OK)
    closed = _root(case, feed=feed, symbol=_symbol(feed, state=DataState.STALE))
    assert _admit(aged, answer, closed, _moment(case)) == "SYMBOL_GATE_CLOSED"
    unusable = _moment(case, usable=False)
    assert _admit(aged, answer, _root(case), unusable) == "CLOCK_UNUSABLE"
    stale_price = _root(case, mark_at=NOW - MARK_AGE_MS * NS_PER_MS)
    assert _admit(aged, answer, stale_price, _moment(case)) == "PRICE_AGED"


@pytest.mark.parametrize("closure", ["stale-top", "excluded", "provisional"])
def test_a_symbol_whose_current_gate_closed_is_stale(closure: str) -> None:
    """(a) The CURRENT symbol verdict closes its entry gate (mutant: drop the symbol gate)."""
    case, answer = _case()
    feed = global_verdict(GlobalState.OK)
    symbol = {
        "stale-top": _symbol(feed, state=DataState.STALE),
        "excluded": _symbol(feed, admission=Admission.EXCLUDED),
        "provisional": _symbol(feed, provisional=True),
    }[closure]
    root = _root(case, feed=feed, symbol=symbol)
    assert _admit(case, answer, root, _moment(case)) == "SYMBOL_GATE_CLOSED"
    assert current_restriction(_context(case), answer, root, _moment(case)) == "SYMBOL_GATE_CLOSED"


@pytest.mark.parametrize("state", [GlobalState.NO_TRADE, GlobalState.UNKNOWN])
def test_a_global_no_trade_is_stale(state: GlobalState) -> None:
    """(b) A global NO_TRADE (an MD-08 FAIL is one) or UNKNOWN feed (mutant: drop the global
    gate -> RED)."""
    case, answer = _case()
    feed = global_verdict(state)
    root = _root(case, feed=feed, symbol=_symbol(global_verdict(GlobalState.OK)))
    assert _admit(case, answer, root, _moment(case)) == "GLOBAL_NO_TRADE"


def test_a_degraded_feed_still_commits() -> None:
    """DEGRADED keeps the entry gate open (entry_gate_open; mutant: refuse DEGRADED)."""
    case, answer = _case()
    feed = global_verdict(GlobalState.DEGRADED)
    assert _admit(case, answer, _root(case, feed=feed, symbol=_symbol(feed)), _moment(case)) is None


def test_quality_must_be_current_and_not_invalidated_since() -> None:
    """A verdict older than the judge's age, an invalidation after it, or no published
    verdict at all is Stale (mutant: drop either check -> RED)."""
    case, answer = _case()
    maximum = case[5].method.verdict_max_age_ms * NS_PER_MS
    late = _moment(case, mono_ns=NOW + maximum + 1)
    assert _admit(case, answer, _root(case, mark_at=NOW + maximum), late) == "QUALITY_AGED"
    invalidated = OwnedInvalidation(reason="RESUME", at_mono_ns=NOW, symbols=1, epoch=1)
    root = _root(case, invalidation=invalidated)
    assert _admit(case, answer, root, _moment(case)) == "QUALITY_INVALIDATED"
    bare = _root(case)
    bare.market.observations.legacy_global = None
    assert _admit(case, answer, bare, _moment(case)) == "QUALITY_UNAVAILABLE"
    bare.market = None
    assert _admit(case, answer, bare, _moment(case)) == "QUALITY_UNAVAILABLE"


def test_a_rematerialized_pass_with_identical_content_commits() -> None:
    """(f) A NEW pass object with the same verdict content commits: no pass identity,
    publication id or row object is compared (mutant: compare pass identity -> RED)."""
    case, answer = _case()
    first = _root(case)
    later_feed = global_verdict(GlobalState.OK, monotonic_ns=NOW + NS_PER_MS)
    later = _root(case, feed=later_feed, symbol=_symbol(later_feed))
    assert later.market.observations.legacy_global is not first.market.observations.legacy_global
    moment = _moment(case, after_ns=2 * NS_PER_MS)
    assert _admit(case, answer, first, moment) is None
    assert _admit(case, answer, later, moment) is None


def test_a_changed_kill_state_or_aged_guard_facts_are_stale() -> None:
    """(d) The scope's kill latch, or guard facts older than their age at the commit (mutant:
    drop ``_kill_refusal`` -> RED)."""
    case, answer = _case()
    pre = case[3]
    latched = pre.model_copy(update={"day": pre.day.model_copy(update={"latched": True})})
    root = _root(case, state=latched)
    assert _admit(case, answer, root, _moment(case)) == "KILL_STATE_CHANGED"
    assert current_restriction(_context(case), answer, root, _moment(case)) == "KILL_STATE_CHANGED"
    policy = case[5]
    assert policy.guard is not None
    edge = case[1].now_utc_ns - policy.max_guard_age_ns
    aged_guard = _context(case, guard=replace(policy.guard, as_of_ns=edge))
    assert commit_admission(aged_guard, answer, _root(case), _moment(case)) == "GUARD_FACTS_AGED"
    # The decision-time guard age belongs to the commit, not to its later dispatch (mutant:
    # judge the guard age in current_restriction -> RED).
    assert current_restriction(aged_guard, answer, _root(case), _moment(case)) is None


def _cap_bps(case: EngineCase) -> Decimal:
    policy, spec = case[5], case[1].instrument(case[0].instrument_key)
    assert spec is not None
    bps = policy.entry_slippage_bps
    if policy.ceiling is not None:
        bps = min(bps, policy.ceiling.max_slippage_bps[spec.family])
    return bps


def test_a_price_move_within_the_slippage_cap_commits_and_beyond_it_is_stale() -> None:
    """(g)/(h) The approved limit stays within the entry slippage cap of the CURRENT mark,
    with the entry kernel's own ``cap_price`` (mutant: skip the cap -> (h) RED; refuse any
    move -> (g) RED)."""
    case, answer = _case()
    approval = answer.approval
    assert approval is not None
    assert approval.provenance is not None
    worst = approval.provenance.worst_entry_price
    spec = case[1].instrument(case[0].instrument_key)
    assert spec is not None
    bps = _cap_bps(case)
    sign = 1 if approval.side is Side.BUY else -1
    within = worst / (1 + sign * bps / (2 * 10_000))
    beyond = worst / (1 + sign * 2 * bps / 10_000)
    cap_within = cap_price(approval.side, within, bps, spec)
    cap_beyond = cap_price(approval.side, beyond, bps, spec)
    assert (worst <= cap_within) if sign > 0 else (worst >= cap_within)
    assert (worst > cap_beyond) if sign > 0 else (worst < cap_beyond)
    assert _admit(case, answer, _root(case, mark=within), _moment(case)) is None
    assert _admit(case, answer, _root(case, mark=beyond), _moment(case)) == "SLIPPAGE_CAP"
    # Dispatch-time restriction leaves the price to the entry planner's own cap.
    assert (
        current_restriction(_context(case), answer, _root(case, mark=beyond), _moment(case)) is None
    )


def test_a_missing_or_aged_current_price_is_stale() -> None:
    """The current mark must be the market row's own, within the quality policy's mark age
    (mutant: accept an aged mark -> RED)."""
    case, answer = _case()
    aged = _root(case, mark_at=NOW - MARK_AGE_MS * NS_PER_MS)
    assert _admit(case, answer, aged, _moment(case)) == "PRICE_AGED"
    edge = _root(case, mark_at=NOW + NS_PER_MS - MARK_AGE_MS * NS_PER_MS)
    assert _admit(case, answer, edge, _moment(case)) is None
    missing = _root(case)
    missing.market.observations.instruments = MappingProxyType({})
    assert _admit(case, answer, missing, _moment(case)) == "PRICE_AGED"


def test_a_protection_widening_has_no_limit_to_cap() -> None:
    """(3) does not apply to a STOP_MARKET widening (no limit); its restrictions still do
    (mutant: apply the cap to protection_approval -> RED)."""
    case, answer = _case()
    widening = cast(
        "GateAnswer",
        SimpleNamespace(verdict=answer.verdict, approval=None, protection_approval=object()),
    )
    far = _mark(case) * 10
    assert _admit(case, widening, _root(case, mark=far), _moment(case)) is None
    closed = _root(case, feed=global_verdict(GlobalState.NO_TRADE))
    assert _admit(case, widening, closed, _moment(case)) == "GLOBAL_NO_TRADE"


def test_commit_admission_pins_its_subject_constants() -> None:
    """Independent literals for the subject constants the rows above use."""
    assert GlobalState.NO_TRADE.value == "NO_TRADE"
    assert GlobalState.UNKNOWN.value == "UNKNOWN"
    assert NS_PER_MS == 1_000_000
    assert _SourceFamily.RISK_LISTING.value == "RISK_LISTING"
    assert MarketControlKind.LISTING_CHANGED.value == "LISTING_CHANGED"
    assert IntentAction.MOVE_PROTECTION.value == "MOVE_PROTECTION"


def test_same_financial_root_compares_content_and_ignores_volatile_children() -> None:
    """Head, books, receipts, contexts and records decide; clock and market never do
    (mutant: compare the Root pointer, or drop a field -> RED)."""
    record = b"r"

    def child() -> Any:
        return MappingProxyType({})

    def volatile() -> Any:
        return object()

    base = _Root("a" * 64, child(), child(), child(), (record,), volatile(), volatile())
    assert same_financial_root(base, base)
    assert same_financial_root(base, replace(base, clock=volatile(), market=volatile()))
    changes: tuple[dict[str, Any], ...] = (
        {"head": "b" * 64},
        {"books": child()},
        {"receipts": child()},
        {"contexts": child()},
        {"records": (record,)},
    )
    for change in changes:
        assert not same_financial_root(base, replace(base, **change))


def _with_market(case: EngineCase, **liquidity: Any) -> EngineCase:
    """The case with the intent instrument's liquidity facts changed (``integrity`` is a market
    field, the rest are liquidity fields)."""
    intent, inputs = case[0], case[1]
    integrity = liquidity.pop("integrity", None)
    markets = tuple(
        row.model_copy(
            update={
                "liquidity": row.liquidity.model_copy(update=liquidity),
                **({} if integrity is None else {"integrity": integrity}),
            }
        )
        if row.key == intent.instrument_key
        else row
        for row in inputs.markets
    )
    return (intent, inputs.model_copy(update={"markets": markets}), *case[2:])


@pytest.mark.parametrize("fact", ["funding", "volume", "depth", "bound", "integrity"])
def test_a_judged_fact_past_its_age_only_at_the_commit(fact: str) -> None:
    """Each fact sits exactly at its own maximum age at the decision (the judge accepted it)
    and one millisecond past it at the commit. FACT-AGE-AT-DECISION-20261121: the decision's
    own funding, volume, depth and integrity facts are not judged again at the commit (it
    commits); the guard leverage bound belongs to the guard facts' age, which the commit still
    judges (2d).

    Mutants: judge a decision fact's age at the commit again (funding/volume/depth/integrity
    RED); drop the bound age from ``_guard_refusal`` (bound RED)."""
    case, answer = _case()
    intent, inputs, policy = case[0], case[1], case[5]
    now = inputs.now_utc_ns
    market = inputs.market(intent.instrument_key)
    spec = inputs.instrument(intent.instrument_key)
    gate = policy.gate_policy
    assert market is not None
    assert spec is not None
    assert gate is not None
    assert not spec.family.is_delivery
    assert market.liquidity.volume is not None
    assert market.liquidity.depth is not None
    assert policy.guard_leverage is not None
    price_age, guard_age = policy.book_terms.max_price_age_ns, policy.max_guard_age_ns
    if fact == "funding":
        funding = tuple(
            row.model_copy(update={"as_of_utc_ns": now - guard_age}) for row in policy.funding
        )
        context, expected = _context(case, funding=funding), None
    elif fact == "volume":
        volume = market.liquidity.volume.model_copy(update={"as_of_utc_ns": now - price_age})
        context, expected = _context(_with_market(case, volume=volume)), None
    elif fact == "depth":
        depth_age = gate.depth_snapshot_max_age_ns
        depth = market.liquidity.depth.model_copy(update={"as_of_utc_ns": now - depth_age})
        context, expected = _context(_with_market(case, depth=depth)), None
    elif fact == "bound":
        bound = policy.guard_leverage.model_copy(update={"as_of_utc_ns": now - guard_age})
        context, expected = _context(case, guard_leverage=bound), "GUARD_FACTS_AGED"
    else:
        integrity_age = 4_000 * NS_PER_MS
        active = replace(gate, integrity_enabled=True, integrity_max_age_ns=integrity_age)
        current = IntegrityFact(
            symbol=intent.instrument_key.symbol, flagged=False, as_of_utc_ns=now
        )
        fresh = _context(_with_market(case, integrity=current), gate_policy=active)
        assert commit_admission(fresh, answer, _root(case), _moment(case)) is None
        old = current.model_copy(update={"as_of_utc_ns": now - integrity_age})
        context = _context(_with_market(case, integrity=old), gate_policy=active)
        expected = None
    assert commit_admission(context, answer, _root(case), _moment(case)) == expected
    # The dispatch-time restriction never re-judges a decision-time age.
    assert current_restriction(context, answer, _root(case), _moment(case)) is None


def _protection_case(case: EngineCase) -> EngineCase:
    """The case as a MOVE_PROTECTION widening with no book top (the judge's ``liquidity`` and
    ``integrity`` exempt it)."""
    moved = case[0].model_copy(update={"action": IntentAction.MOVE_PROTECTION})
    no_top = _with_market(case, top=None)
    return (moved, *no_top[1:])


def test_a_protection_widening_needs_no_book_top_and_is_never_a_dispatch_restriction() -> None:
    """A protection widening is judged by the judge's own rule: no liquidity age (the judge
    skips ``liquidity`` for MOVE_PROTECTION), and ``current_restriction`` never judges a
    ``protection_approval`` (OQ6: NO_TRADE never blocks a protective stop). The decision's own
    book top is a decision-time fact (FACT-AGE-AT-DECISION-20261121): the commit does not judge
    it for either action.

    Mutants: apply the liquidity ages to MOVE_PROTECTION (first row RED); judge every
    executable answer in ``current_restriction`` (the last two rows RED)."""
    case, answer = _case()
    widening = cast(
        "GateAnswer",
        SimpleNamespace(verdict=answer.verdict, approval=None, protection_approval=object()),
    )
    protection = _protection_case(case)
    assert _admit(protection, widening, _root(case), _moment(case)) is None
    # On an entry the judge refuses a missing top at the decision (LIQUIDITY_UNKNOWN); the
    # commit does not judge the decision's own facts again.
    entry_no_top = _with_market(case, top=None)
    assert _admit(entry_no_top, answer, _root(case), _moment(case)) is None
    closed = _root(case, feed=global_verdict(GlobalState.NO_TRADE))
    assert current_restriction(_context(case), answer, closed, _moment(case)) == "GLOBAL_NO_TRADE"
    assert current_restriction(_context(protection), widening, closed, _moment(case)) is None
    assert current_restriction(_context(protection), widening, closed, None) is None


def _native_winner(case: EngineCase, *, final: SymbolVerdict, provisional: SymbolVerdict) -> Any:
    """A native PAPER pass winner newer than the legacy verdicts, its symbol row's ``final`` and
    ``provisional`` verdicts given (``_quality_now`` must read ``final``)."""
    key = case[0].instrument_key
    feed = global_verdict(GlobalState.OK, monotonic_ns=NOW + NS_PER_MS)
    row = SimpleNamespace(
        snapshot=SimpleNamespace(record=SimpleNamespace(symbol=key.symbol, venue=key.segment)),
        final=final,
        provisional=provisional,
    )
    return SimpleNamespace(
        last_winner=SimpleNamespace(publication=SimpleNamespace(rows=(row,), global_verdict=feed))
    )


def test_the_native_pass_winner_decides_when_it_is_newer_than_the_legacy_verdicts() -> None:
    """Native PAPER publishes its pass winner: its symbol row's FINAL verdict decides (the
    legacy verdicts are older and open in both rows).

    Mutants: drop the native candidate (closed row RED); read ``provisional`` instead of
    ``final`` (both rows RED)."""
    case, answer = _case()
    later = global_verdict(GlobalState.OK, monotonic_ns=NOW + NS_PER_MS)
    opened = _symbol(later)
    shut = _symbol(later, state=DataState.STALE)
    moment = _moment(case, after_ns=2 * NS_PER_MS)
    closed = _root(case)
    closed.market.native_quality = _native_winner(case, final=shut, provisional=opened)
    assert _admit(case, answer, closed, moment) == "SYMBOL_GATE_CLOSED"
    assert current_restriction(_context(case), answer, closed, moment) == "SYMBOL_GATE_CLOSED"
    open_root = _root(case)
    open_root.market.native_quality = _native_winner(case, final=opened, provisional=shut)
    assert _admit(case, answer, open_root, moment) is None


def test_a_closed_risk_listing_fence_is_stale() -> None:
    """A closed RISK_LISTING fence of the intent's segment refuses; the same scope reopened
    commits (mutants: drop the fence check -> first rows RED; refuse any fence -> last RED)."""
    case, answer = _case()
    segment = (case[0].instrument_key.segment.value,)
    key = (_SourceFamily.RISK_LISTING, segment)
    shut = _FencePoint(closed=True, cause=MarketControlKind.LISTING_CHANGED, sequence=1)
    closed = _root(case)
    closed.market.fences = _FenceIndex(MappingProxyType({key: shut}), 1)
    assert _admit(case, answer, closed, _moment(case)) == "LISTING_CLOSED"
    assert current_restriction(_context(case), answer, closed, _moment(case)) == "LISTING_CLOSED"
    reopened = _root(case)
    repair = _FencePoint(closed=False, cause=None, sequence=2)
    reopened.market.fences = _FenceIndex(MappingProxyType({key: repair}), 2)
    assert _admit(case, answer, reopened, _moment(case)) is None
