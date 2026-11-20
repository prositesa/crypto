"""Commit-time content admission of native PAPER risk-increasing work.

User decision PRICE-MOVES-LIMIT-ORDERS-20261119: a decision is never invalidated merely
because volatile data (prices, clock samples, data-quality passes) moved after it was judged.
At its commit the decision needs only

1. the facts it was judged on to be still within their maximum age,
2. nothing that NOW forbids trading, judged by CONTENT on the current Root (the current
   global and symbol data-quality verdicts, clock usability, the scope's kill state and the
   guard facts' age), and
3. an entry's limit price within the entry slippage cap of the current price.

Otherwise the work is refused as Stale and nothing is written. Every limit, age and cap here is
the one the judge itself applied (the decision's own v3 context and the owned quality policy);
none is invented or loosened. Pointer identity of the Root is never a reason to refuse: two
Roots that differ only in clock, market or quality publications carry the same financial
content (``same_financial_root``).

The ages of (1) are exactly the judge's (``risk_evaluate``): the mark, the book top, volume and
depth (``liquidity``; not for MOVE_PROTECTION, which the judge exempts), the market-integrity
fact when that gate is active, the symbol and global verdicts, the funding cut of a
non-delivery contract (``_cost_context``), and the guard facts and guard leverage bound
(``guard``/``_guard_inputs``). The judge applies no age to the derived Stage A statistics, so
none is invented here: they are bounded by the verdict's ``valid_until`` (decision time plus the
execution verdict age), as are the slow reference facts the judge ages in minutes or tens of
seconds (instrument filters, schedule, fees, brackets, account, operating facts), whose
overshoot past their own age at the commit is less than that verdict age. The clock sample is
judged by the owned estimate's own usability at the commit moment (2c). Market fences: only the
RISK_LISTING closure is a restriction here; a routine QUALITY or SERIES pass closes and reopens
its own scope, and the published verdicts that survive that window carry the data-quality
judgement (2a/2b).

This module is pure Risk-layer code: it imports only ``trader_domain`` at module level and
``trader.risk`` modules lazily (AR-P-04; no Sys or Store import).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

from trader_domain.clock import NS_PER_MS, ClockOffsetState
from trader_domain.exchange_models import Side
from trader_domain.exec_plan import cap_price
from trader_domain.market_quality import GlobalState, entry_gate_open
from trader_domain.market_source import _SourceFamily
from trader_domain.risk_book import RiskScope
from trader_domain.risk_intent import IntentAction, IntentEffect
from trader_domain.venues import venue_of

if TYPE_CHECKING:
    from trader.risk.memory_store import _Root
    from trader_domain.clock import Clock
    from trader_domain.contract_family import ContractVenue
    from trader_domain.market_quality import GlobalVerdict, SymbolVerdict
    from trader_domain.risk_evaluate import EvaluationPolicy
    from trader_domain.risk_inputs import MarketFacts
    from trader_domain.risk_intent import TradeIntent
    from trader_domain.risk_ports import GateAnswer
    from trader_domain.risk_replay import DecisionContextV3
    from trader_domain.risk_state import RiskState

_GATE_GLOBAL: Final = (GlobalState.OK, GlobalState.DEGRADED)


@dataclass(frozen=True, slots=True)
class CommitMoment:
    """One owned exchange-corrected reading, sampled once where the work commits.

    ``mono_ns`` is the later monotonic end of the bracket (receipt ages are on this axis);
    ``utc_ns`` is the corrected exchange time (event times and validity are on this axis).
    """

    mono_ns: int
    utc_ns: int
    state: ClockOffsetState
    usable: bool


def same_financial_root(left: _Root, right: _Root) -> bool:
    """Whether two Roots carry the same financial content.

    A clock, market or data-quality publication copies the head, books, receipts, contexts and
    records of the Root it replaces; every financial FULL builds new ones. The economic
    coordinate of an ECONOMIC FULL (a PAPER fill) is not in the Root: the native repository's
    ``_financial_coordinate`` carries it.
    """
    return left is right or (
        type(left.head) is str
        and left.head == right.head
        and left.books is right.books
        and left.receipts is right.receipts
        and left.contexts is right.contexts
        and left.records is right.records
    )


def commit_moment(root: _Root, clock: Clock) -> CommitMoment | None:
    """One owned corrected reading of ``clock`` through ``root``'s own offsets; None when the
    clock gives no corrected time (invalidated, no usable sample)."""
    from trader.risk.virtual_account import (  # noqa: PLC0415 - virtual_account imports paper_config
        VirtualGenesisUnavailable,
        _owned_reading,
    )

    try:
        _snapshot, reading, observed, utc = _owned_reading(root, clock)
    except (VirtualGenesisUnavailable, ValueError):
        return None
    estimate = observed.after.estimate
    return CommitMoment(
        reading.monotonic_after_ns, utc, estimate.state, estimate.usable_for_signing
    )


def _executable(answer: GateAnswer) -> bool:
    return answer.verdict.effect is IntentEffect.RISK_INCREASING and (
        answer.approval is not None or answer.protection_approval is not None
    )


def _primary(answer: GateAnswer) -> bool:
    """A PRIMARY risk increase: an entry approval, never a protection widening (OQ6)."""
    return answer.verdict.effect is IntentEffect.RISK_INCREASING and answer.approval is not None


def _fresh(now: int, at: int | None, maximum: int | None) -> bool:
    """The judge's own freshness rule (risk_evaluate ``fresh``): known, not from the future and
    no older than ``maximum``."""
    return at is not None and maximum is not None and 0 <= now - at <= maximum


def _clock_unusable(moment: CommitMoment | None) -> bool:
    """(2c): no corrected time, not usable for signing, or a NO_TRADE offset alarm."""
    return moment is None or not moment.usable or moment.state is ClockOffsetState.NO_TRADE


def _quality_now(
    current: _Root, symbol: str, venue: ContractVenue
) -> tuple[GlobalVerdict, SymbolVerdict | None] | None:
    """The newest published global verdict of ``current`` and the symbol's verdict of that
    same pass: the native pass winner or the legacy published verdicts, whichever is later."""
    market = current.market
    if market is None:
        return None
    candidates: list[tuple[GlobalVerdict, SymbolVerdict | None]] = []
    native = market.native_quality
    winner = None if native is None else native.last_winner
    if winner is not None:
        publication = winner.publication
        row = next(
            (
                item.final
                for item in publication.rows
                if item.snapshot.record.symbol == symbol and item.snapshot.record.venue is venue
            ),
            None,
        )
        candidates.append((publication.global_verdict, row))
    observations = market.observations
    if observations.legacy_global is not None:
        legacy = next(
            (verdict for name, verdict in observations.legacy_verdicts if name == symbol), None
        )
        candidates.append((observations.legacy_global, legacy))
    if not candidates:
        return None
    return max(candidates, key=lambda pair: pair[0].as_of_mono_ns)


def _quality_refusal(
    context: DecisionContextV3, policy: EvaluationPolicy, current: _Root, moment: CommitMoment
) -> str | None:
    """(2a) and (2b): the CURRENT verdicts permit an entry under the judge's own gate rule
    (risk_evaluate ``quality``: no no-trade code, the entry gate open, the symbol neither
    excluded nor provisional), within the judge's verdict age, with no invalidation since.

    A routine pass closes and reopens its own QUALITY scope every second; that window is not a
    restriction, so the published verdicts (which survive it) are read, never the scope fence.
    """
    from trader.risk.market_source import _market_blocked  # noqa: PLC0415 - risk module cycle

    key = context.payload.decision.intent.instrument_key
    maximum = policy.method.verdict_max_age_ms * NS_PER_MS
    found = _quality_now(current, key.symbol, key.segment)
    market = current.market
    if found is None or market is None:
        return "QUALITY_UNAVAILABLE"
    global_now, symbol_now = found
    invalidation = market.observations.last_invalidation
    refused = _global_refusal(
        global_now, None if invalidation is None else invalidation.at_mono_ns, moment, maximum
    ) or _symbol_refusal(global_now, symbol_now, moment, maximum)
    if refused is None and _market_blocked(
        market, _SourceFamily.RISK_LISTING, (key.segment.value,)
    ):
        return "LISTING_CLOSED"
    return refused


def _global_refusal(
    global_now: GlobalVerdict, invalidated_at: int | None, moment: CommitMoment, maximum: int
) -> str | None:
    """The feed as a whole: fresh, not invalidated since, OK or DEGRADED with no code."""
    if not _fresh(moment.mono_ns, global_now.as_of_mono_ns, maximum):
        return "QUALITY_AGED"
    if invalidated_at is not None and invalidated_at >= global_now.as_of_mono_ns:
        return "QUALITY_INVALIDATED"
    if global_now.ntc_codes or global_now.state not in _GATE_GLOBAL:
        return "GLOBAL_NO_TRADE"
    return None


def _symbol_refusal(
    global_now: GlobalVerdict,
    symbol_now: SymbolVerdict | None,
    moment: CommitMoment,
    maximum: int,
) -> str | None:
    """The intent's symbol: fresh, its entry gate open, neither excluded nor provisional."""
    if symbol_now is None or not _fresh(moment.mono_ns, symbol_now.as_of_mono_ns, maximum):
        return "SYMBOL_QUALITY_UNAVAILABLE"
    if (
        symbol_now.ntc_codes
        or symbol_now.excluded
        or symbol_now.provisional
        or not entry_gate_open(symbol_now.state, global_now.state)
    ):
        return "SYMBOL_GATE_CLOSED"
    return None


def _scope_state(current: _Root, intent: TradeIntent) -> RiskState | None:
    book = current.books.get(intent.book)
    if book is None:
        return None
    scope = RiskScope.of_venue(venue_of(intent.venue))
    return next(
        (item for item in book.states if item.book is intent.book and item.scope == scope), None
    )


def _kill_refusal(context: DecisionContextV3, current: _Root) -> str | None:
    """(2d): the scope's CURRENT kill state (status, latch, trips) and working limits are
    those the decision was judged on (the engine's RK-13 ``_kill_state`` content)."""
    decision = context.payload.decision
    intent, then = decision.intent, decision.pre_state
    state = _scope_state(current, intent)
    if (
        state is None
        or (state.status, state.day.latched, state.trips)
        != (then.status, then.day.latched, then.trips)
        or state.working != then.working
    ):
        return "KILL_STATE_CHANGED"
    return None


def _guard_refusal(
    context: DecisionContextV3, policy: EvaluationPolicy, moment: CommitMoment
) -> str | None:
    """(1)/(2d) at the commit: the decision's guard facts and its guard leverage bound are still
    within their own age (risk_evaluate ``guard`` and ``_guard_inputs``, both
    ``max_guard_age_ns``; the engine's ``_guard_kill`` is None when they are not)."""
    guard, bound = policy.guard, policy.guard_leverage
    if (
        guard is None
        or venue_of(context.payload.decision.intent.venue) not in guard.venues
        or not _fresh(moment.utc_ns, guard.as_of_ns, policy.max_guard_age_ns)
        or bound is None
        or not _fresh(moment.utc_ns, bound.as_of_utc_ns, policy.max_guard_age_ns)
    ):
        return "GUARD_FACTS_AGED"
    return None


def _liquidity_refusal(
    context: DecisionContextV3, policy: EvaluationPolicy, market: MarketFacts, now_utc: int
) -> str | None:
    """The judge's ``liquidity`` and ``integrity`` ages (both exempt MOVE_PROTECTION): the book
    top and 24h volume within the price age, the depth snapshot within the gate policy's depth
    age, and the integrity fact within its own age while that gate is active."""
    if context.payload.decision.intent.action is IntentAction.MOVE_PROTECTION:
        return None
    price_age = policy.book_terms.max_price_age_ns
    facts, gate = market.liquidity, policy.gate_policy
    if facts.top is None or not _fresh(now_utc, facts.top.as_of_utc_ns, price_age):
        return "PRICE_FACT_AGED"
    if (
        gate is None
        or facts.volume is None
        or not _fresh(now_utc, facts.volume.as_of_utc_ns, price_age)
        or facts.depth is None
        or not _fresh(now_utc, facts.depth.as_of_utc_ns, gate.depth_snapshot_max_age_ns)
    ):
        return "LIQUIDITY_FACT_AGED"
    if gate.integrity_enabled and (
        market.integrity is None
        or not _fresh(now_utc, market.integrity.as_of_utc_ns, gate.integrity_max_age_ns)
    ):
        return "INTEGRITY_FACT_AGED"
    return None


def _funding_refusal(
    context: DecisionContextV3, policy: EvaluationPolicy, now_utc: int
) -> str | None:
    """The judge's ``_cost_context`` funding cut: a non-delivery contract's funding sample
    within ``max_guard_age_ns`` (a dated delivery contract carries no funding)."""
    key = context.payload.decision.intent.instrument_key
    spec = context.payload.decision.inputs.instrument(key)
    if spec is None:
        return "FUNDING_FACT_AGED"
    if spec.family.is_delivery:
        return None
    funding = next((row for row in policy.funding if row.key == spec.key), None)
    if funding is None or not _fresh(now_utc, funding.as_of_utc_ns, policy.max_guard_age_ns):
        return "FUNDING_FACT_AGED"
    return None


def _facts_refusal(
    context: DecisionContextV3, policy: EvaluationPolicy, answer: GateAnswer, now_utc: int
) -> str | None:
    """(1): the decision's validity and the intent instrument's facts are still within the
    judge's own maximum ages at the commit moment. They are read from the committed context,
    never refreshed or restamped."""
    valid_until = answer.verdict.valid_until_utc_ns
    if valid_until is None or now_utc >= valid_until:
        return "VERDICT_EXPIRED"
    decision = context.payload.decision
    inputs = decision.inputs
    market = inputs.market(decision.intent.instrument_key)
    if market is not None:  # DIAG
        _l = market.liquidity  # DIAG
        print("DIAG-T commit ages_ms decided_at_to_commit=", (now_utc - inputs.now_utc_ns) // 1_000_000,  # DIAG
              "mark=", None if market.mark is None else (now_utc - market.mark.as_of_utc_ns) // 1_000_000,
              "top=", None if _l.top is None else (now_utc - _l.top.as_of_utc_ns) // 1_000_000,
              "volume=", None if _l.volume is None else (now_utc - _l.volume.as_of_utc_ns) // 1_000_000,
              "depth=", None if _l.depth is None else (now_utc - _l.depth.as_of_utc_ns) // 1_000_000,
              "price_max_ms=", policy.book_terms.max_price_age_ns // 1_000_000,
              "quality=", (now_utc - market.quality.as_of_utc_ns) // 1_000_000,
              "global=", (now_utc - inputs.global_quality.as_of_utc_ns) // 1_000_000,
              "verdict_max_ms=", policy.method.verdict_max_age_ms, flush=True)
    verdict_age = policy.method.verdict_max_age_ms * NS_PER_MS
    if market is None or market.mark is None:
        return "PRICE_FACT_MISSING"
    if not _fresh(now_utc, market.mark.as_of_utc_ns, policy.book_terms.max_price_age_ns):
        return "PRICE_FACT_AGED"
    refused = _liquidity_refusal(context, policy, market, now_utc)
    if refused is not None:
        return refused
    if not (
        _fresh(now_utc, market.quality.as_of_utc_ns, verdict_age)
        and _fresh(now_utc, inputs.global_quality.as_of_utc_ns, verdict_age)
    ):
        return "VERDICT_FACT_AGED"
    return _funding_refusal(context, policy, now_utc)


def _slippage_refusal(
    context: DecisionContextV3,
    policy: EvaluationPolicy,
    answer: GateAnswer,
    current: _Root,
    moment: CommitMoment,
) -> str | None:
    """(3): an entry's limit price stays within the entry slippage cap of the current mark.

    The worst entry price is the approval's own limit (risk_evaluate ``_worst_entry_price``);
    the cap is the one that price was set with (the policy's entry slippage and the ceiling's
    family maximum, whichever is lower) and ``cap_price`` is the entry kernel's formula. The
    current mark is the market source's own row, within the owned quality policy's mark age. A
    protection widening is a STOP_MARKET with no limit: (3) does not apply to it.
    """
    approval = answer.approval
    if approval is None:
        return None
    decision = context.payload.decision
    key = decision.intent.instrument_key
    spec = decision.inputs.instrument(key)
    provenance = approval.provenance
    worst = approval.entry_price if provenance is None else provenance.worst_entry_price
    market = current.market
    if spec is None or worst is None or market is None:
        return "PRICE_UNAVAILABLE"
    row = market.observations.instruments.get(key)
    snapshot = None if row is None else row.snapshot
    if (
        snapshot is None
        or snapshot.mark is None
        or not _fresh(
            moment.mono_ns,
            snapshot.mark_received_mono_ns,
            market.observations.quality_policy.max_age_mark_ms * NS_PER_MS,
        )
    ):
        return "PRICE_AGED"
    bps = policy.entry_slippage_bps
    if policy.ceiling is not None:
        bps = min(bps, policy.ceiling.max_slippage_bps[spec.family])
    try:
        cap = cap_price(approval.side, snapshot.mark.mark, bps, spec)
    except ValueError:
        return "PRICE_UNAVAILABLE"
    if (approval.side is Side.BUY and worst > cap) or (approval.side is Side.SELL and worst < cap):
        return "SLIPPAGE_CAP"
    return None


def current_restriction(
    context: DecisionContextV3, answer: GateAnswer, current: _Root, moment: CommitMoment | None
) -> str | None:
    """What NOW forbids an executable PRIMARY risk increase on ``current`` (by content), or None.

    Used where a committed decision is acted on (the TX1 entry lease, claim and Work, and
    inside the TX1 ENTRY FULL): a usable clock, the approval's own validity, the current quality
    verdicts and the scope's kill state. The decision-time fact ages and the guard facts' age
    belong to its commit, and the price band to the entry planner's own cap at dispatch. Only an
    entry ``approval`` is judged (OQ6): a ``protection_approval`` widening, reduce-only, cancel,
    O2 or RESTART work is never restricted here (NO_TRADE never blocks a protective stop), and
    non-executable answers carry nothing to dispatch.
    """
    if not _primary(answer):
        return None
    if moment is None or _clock_unusable(moment):
        return "CLOCK_UNUSABLE"
    valid_until = answer.verdict.valid_until_utc_ns
    if valid_until is None or moment.utc_ns >= valid_until:
        return "VERDICT_EXPIRED"
    policy = context.evaluation_policy()
    return _quality_refusal(context, policy, current, moment) or _kill_refusal(context, current)


def commit_admission(
    context: DecisionContextV3, answer: GateAnswer, current: _Root, moment: CommitMoment | None
) -> str | None:
    """The Stale reason of an executable DECISION at its commit on ``current``, or None.

    Refusals and non-executable answers commit unchanged under the book-stamp CAS (None).
    ``moment`` is sampled once inside the FULL unit; None (no corrected time) refuses.
    """
    if not _executable(answer):
        return None
    if moment is None or _clock_unusable(moment):
        return "CLOCK_UNUSABLE"
    policy = context.evaluation_policy()
    return (
        _facts_refusal(context, policy, answer, moment.utc_ns)
        or _quality_refusal(context, policy, current, moment)
        or _kill_refusal(context, current)
        or _guard_refusal(context, policy, moment)
        or _slippage_refusal(context, policy, answer, current, moment)
    )
