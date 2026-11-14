"""Retained native Stage A originals, the guard and limits each book may use, and the production
collector of the risk inputs (R11).

Stage A originals are historical values, never ENTRY authority.

Guard selection (task R11-C4; P4 AMENDMENT 8 section 6 R11 with M1 and M2, AMENDMENT 6): a LIVE
book reads his ceilings, the guard facts and the leverage bound only from the injected safe-box
sources; every other book uses its own virtual guard, and PAPER copies nothing from the safe box
but the canary block. A failed, stale or mismatched read is unknown: it closes risk-increasing
intents in L0 and is never replaced by a favorable default or by the core offline copy. Reading a
source grants no signing, ENTRY or LIVE authority.

The collector (task R11-C5; P4:1124, AMENDMENT 5 R11 at P4:1602): ``RiskCollector`` gathers the
RiskInputs of the candidate and of every instrument of the book from every connected venue, with
their original source times, plus the limits, the policy, Stage A and the guard; it pins the
decision moment once, from the owned clock, after every read. A reduction reads its own venue's
account and nothing else (INV-20). The collector reads only; it writes, reserves and sends nothing.

The AGGREGATE scope (multi-venue task MV14b; P4:1603): with more than one connected venue, an
entry's packet also carries the AGGREGATE scope of the book (``risk_evaluate.AggregateContext``):
the aggregate keys, every connected venue, the book's state slots, his manual trades, the FAST
budget across venues and the venues whose withdraw-permission pause he cleared
(``AggregateFactsReader``). L0 then decides min(VENUE layer, AGGREGATE layer). Without the
aggregate keys such an entry is not collected (fail closed). With one connected venue there is no
scope, so every answer is the P4 answer byte for byte.
"""

import asyncio
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from decimal import Context, Decimal, Inexact, InvalidOperation, Overflow
from fractions import Fraction
from types import FunctionType, MappingProxyType
from typing import TYPE_CHECKING, ClassVar, Final, Protocol, runtime_checkable

from trader.risk.market_source import OwnedMarketController, _market_blocked
from trader.risk.memory_store import (
    AdmissionStamp,
    BookSnapshot,
    NativeRiskRepository,
    is_native_repository,
)
from trader.risk.native_paper import _native_quote_consumer_operation
from trader.risk.paper_config import NativePaperConfigurationOwner, PaperConfigurationUnavailable
from trader.risk.stage_a import DecisionBars, StageACapture, capture_stage_a_from_context
from trader.risk.virtual_account import VirtualGenesisUnavailable, _owned_reading
from trader_domain.candles import Timeframe
from trader_domain.clock import NS_PER_MS, Clock
from trader_domain.contract_family import ContractFamily, ContractVenue, SessionGroup
from trader_domain.exchange_models import MarginType
from trader_domain.guard_wire import (
    CanaryFacts,
    CeilingKey,
    CeilingView,
    GuardFacts,
    MarginMode,
    RegisteredAuthority,
    decode,
    encode,
)
from trader_domain.market_models import HubQuoteStatistics24hRead
from trader_domain.market_quality import GlobalState
from trader_domain.market_source import OwnedRiskListing, _copy_market_value, _SourceFamily
from trader_domain.paper_config import (
    NativePaperConfigActivation,
    NativePaperConfigView,
    PaperConfigActivation,
    PaperConfigAvailability,
    PaperConfigView,
    PaperFeeSelection,
)
from trader_domain.paper_financial import PaperNativeProjection
from trader_domain.risk_aggregate import AggregatePolicy, CoinHolding, FastBudget
from trader_domain.risk_book import BookTerms, RiskScope
from trader_domain.risk_ceilings import (
    PaperAccount,
    PaperNativeGuardFacts,
    PaperSteps,
    native_guard_record,
    native_paper_guard_facts,
    paper_guard_snapshot,
)
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_evaluate import (
    AggregateContext,
    DerivedInputs,
    EvaluationPolicy,
    GatePolicy,
    classify_effect,
)
from trader_domain.risk_inputs import (
    AccountState,
    BracketTable,
    CanaryOtherVenues,
    CanarySource,
    CoinMappingFacts,
    DepthSample,
    FeeRates,
    FundingSample,
    GlobalQuality,
    GuardLeverageBound,
    GuardOrigin,
    GuardSource,
    InstrumentRiskSpec,
    IntegrityFact,
    LiquidityFacts,
    LiquiditySource,
    LiveAuthorization,
    MarketFacts,
    MarkSample,
    NativePaperDataSource,
    OperatingFacts,
    PaperAccountState,
    PriceImpact,
    ReservationView,
    RiskInputs,
    SeriesCompleteness,
    SettlementSourceView,
    SymbolQuality,
    TopSample,
    TradeOutcome,
    VenueActivationFacts,
    VenueAuthorization,
    VenueOperatingFacts,
    VolumeSample,
    synthetic_paper_table,
)
from trader_domain.risk_intent import IntentEffect, LiveStage, RiskBook, TradeIntent
from trader_domain.risk_limits import (
    LIMIT_DIRECTIONS,
    LIMIT_FAMILIES,
    LIMIT_PREFIX,
    LimitDirection,
    RiskLimitSet,
    RiskMethod,
    family_key,
)
from trader_domain.risk_ports import (
    AccountReader,
    BracketReader,
    CandleReader,
    CeilingSource,
    DepthSource,
    FeeSource,
    GuardFactsSource,
    GuardUnavailable,
    InstrumentSource,
    IntegritySource,
    NativePaperReader,
    OutcomeReader,
    SessionCalendar,
)
from trader_domain.risk_replay import decode_decision_context
from trader_domain.risk_reservations import reservation_views
from trader_domain.risk_state import RiskState, WorkingLimits
from trader_domain.risk_stats import BarClock, CoinSeries, clusters
from trader_domain.settlement import BasisState, SettlementLimits, basis_state
from trader_domain.venue_liquidation import VenueMarginTerms
from trader_domain.venues import InstrumentKey, VenueId, venue_of

if TYPE_CHECKING:
    from trader.risk.engine import PreviewPacket


class NativeStageAUnavailable(ValueError):  # noqa: N818 - same owned-source Unavailable vocabulary
    """An original native dependency is absent, unsupported or changed."""


@dataclass(frozen=True, slots=True, kw_only=True)
class NativeStageA:
    """Retained source originals and their derived graph; not an admission token."""

    series: tuple[CoinSeries, ...]
    decision_bars: tuple[DecisionBars, ...]
    instrument_references: tuple[tuple[InstrumentKey, InstrumentKey], ...]
    mappings: tuple[CoinMappingFacts, ...]
    bar_clock: BarClock
    timeframe: Timeframe
    method: RiskMethod
    derived: DerivedInputs
    now_utc_ns: int

    def capture_context(
        self,
        context_bytes: bytes,
        *,
        expected_context_hash: str,
        expected_release_sha256: str,
        expected_record_bytes: bytes,
    ) -> StageACapture:
        """Associate this same collection with a later real stored decision."""
        captured = capture_stage_a_from_context(
            context_bytes,
            expected_context_hash=expected_context_hash,
            expected_release_sha256=expected_release_sha256,
            expected_record_bytes=expected_record_bytes,
            series=self.series,
            decision_bars={row.key: row.bars for row in self.decision_bars},
            timeframe=self.timeframe,
            bar_clock=self.bar_clock,
            method=self.method,
            instrument_references=dict(self.instrument_references),
        )
        stored = decode_decision_context(
            context_bytes, expected_context_hash=expected_context_hash
        ).payload.decision.inputs
        actual = {row.key: row for row in self.mappings}
        if stored.now_utc_ns != self.now_utc_ns or any(
            stored.coin_mapping(key) != value for key, value in actual.items()
        ):
            raise NativeStageAUnavailable("stored decision differs from native mapping/time")
        return captured


# ---------------------------------------------------------------------------------------------
# Guard and ceiling selection by book (R11-C4)
# ---------------------------------------------------------------------------------------------

OFFLINE_GUARD_NOTE: Final = "guard facts: OFFLINE (dry run)"
"""The label of the pinned guard of a ctl dry run (P4 AMENDMENT 8 section 6, R12)."""

_DECIMAL_CEILINGS: Final = (
    (CeilingKey.RISK_PER_TRADE, "max_risk_per_trade_fraction"),
    (CeilingKey.DAILY_LOSS, "daily_loss_fraction"),
    (CeilingKey.DRAWDOWN_FLATTEN, "max_drawdown_fraction"),
    (CeilingKey.LIQ_BUFFER_MULT, "min_liq_buffer_ratio"),
)
"""M1: the CeilingKey values that are R1 limit keys of the same meaning. TOTAL_LOSS,
DRAWDOWN_REST_S and FAST_DAILY_LOSS have no R1 limit key; R8 and the fences read them."""
_WHOLE_CEILINGS: Final = (
    (CeilingKey.LEVERAGE, "max_leverage"),
    (CeilingKey.OPEN_POSITIONS, "max_open_positions"),
)
_EXACT: Final = Context(prec=400, traps=[Inexact, InvalidOperation, Overflow])


def ceiling_bound_limit_keys() -> frozenset[str]:
    """Every risk.limits.* key his ceilings bound (M1): the keys ``_live_values`` bounds. Since
    P5 AMENDMENT 5 they are edited on the safe-box page only, never through core.sock."""
    names = [name for _, name in _DECIMAL_CEILINGS + _WHOLE_CEILINGS] + [
        "allowed_margin_types",
        "allowed_families",
        "min_quote_volume_24h",
        "max_notional_share_of_volume_24h",
        "new_listing_cooldown_hours",
    ]
    keys = {LIMIT_PREFIX + name for name in names}
    for family in LIMIT_FAMILIES:
        keys.add(family_key(family, "max_leverage"))
        keys.add(family_key(family, "max_spread_bps"))
    return frozenset(keys)


@runtime_checkable
class AuthoritySource(Protocol):
    """Registered brain authorities for a non-LIVE book's virtual guard (M2, decision D7).

    LIVE takes them from the safe box's GuardFacts only. Until the brain journal exists none is
    injected, so an AI-origin entry on PAPER or SIMULATION has no registered authority.
    """

    def registered_authorities(self) -> Mapping[str, RegisteredAuthority]:
        """Every registered authority, by its reference."""
        ...


@runtime_checkable
class LeverageBoundSource(Protocol):
    """The guard.leverage_bound answer of the book's own guard, one instrument at a time."""

    def leverage_bound(self, key: InstrumentKey) -> GuardLeverageBound:
        """Return the original bound, or raise GuardUnavailable when none can be read."""
        ...


@runtime_checkable
class VirtualGuardSource(Protocol):
    """A non-LIVE book's own virtual guard (task R11-C3): its ceilings and its derived facts.

    ``guard_snapshot`` derives the facts from the book's current virtual account and returns
    their origin with them. ``canary`` is the canary block copied from the last safe-box facts
    (PAPER only), or None when there is none; ``canary_other_venues`` is SI28's
    canary.other_venues policy that scopes that copied canary the way G16 scopes a live one
    (P4:1766), None when no canary is copied. The origin records both exactly as given.
    """

    def ceilings(self) -> CeilingView:
        """Return the view the facts are derived with, or raise GuardUnavailable."""
        ...

    def guard_snapshot(
        self,
        canary: Mapping[VenueId, CanaryFacts] | None,
        canary_other_venues: CanaryOtherVenues | None,
    ) -> tuple[GuardFacts, GuardOrigin]:
        """Return the current facts and their origin, or raise GuardUnavailable."""
        ...


@dataclass(frozen=True, slots=True, kw_only=True)
class GuardSelection:
    """The ceiling view, guard facts and leverage-bound source one book may use.

    ``guard`` and ``origin`` are present together or absent together; absent is unknown and
    closes risk-increasing intents in L0. A reduction needs nothing from here (INV-20).
    ``note`` names the source for the record and the ctl render.
    """

    book: RiskBook
    ceiling: CeilingView | None
    guard: GuardFacts | PaperNativeGuardFacts | None
    origin: GuardOrigin | None
    leverage: LeverageBoundSource | None
    note: str

    def __post_init__(self) -> None:
        if type(self.book) is not RiskBook or type(self.note) is not str or not self.note:
            raise TypeError("a guard selection names its book and its source")
        if self.ceiling is not None and type(self.ceiling) is not CeilingView:
            raise TypeError("ceiling must be an exact CeilingView")
        if (self.guard is None) != (self.origin is None):
            raise ValueError("guard facts and their origin are selected together")
        if self.guard is not None and (
            (
                type(self.guard) is not GuardFacts
                and not (type(self.guard) is PaperNativeGuardFacts and self.book is RiskBook.PAPER)
            )
            or type(self.origin) is not GuardOrigin
            or self.origin.book is not self.book
            or self.ceiling is None
        ):
            raise ValueError("selected facts belong to this book and its ceiling view")

    def entry_cap_bps(self, family: ContractFamily) -> Decimal | None:
        """P5's exec.entry.max_slippage_bps.<family> as the selected view holds it (P4:1732)."""
        if self.ceiling is None:
            return None
        return self.ceiling.max_slippage_bps.get(family)

    def leverage_bound(
        self, key: InstrumentKey, *, now_utc_ns: int, max_age_ns: int
    ) -> GuardLeverageBound | None:
        """The selected guard's bound for ``key``; None (unknown) when there are no facts, or
        the bound is unreadable, of another instrument or older than ``max_age_ns``."""
        if self.guard is None:
            return None
        return self.judge_leverage(
            _read_bound(self.leverage, key), key, now_utc_ns=now_utc_ns, max_age_ns=max_age_ns
        )

    def judge_leverage(
        self,
        bound: GuardLeverageBound | None,
        key: InstrumentKey,
        *,
        now_utc_ns: int,
        max_age_ns: int,
    ) -> GuardLeverageBound | None:
        """``bound`` (read before the pin with ``GuardRead.read_leverage``) at the pinned
        moment: None when there are no facts, or it is of another instrument, from after
        ``now_utc_ns`` or older than ``max_age_ns``."""
        if (
            self.guard is None
            or bound is None
            or bound.key != key
            or not 0 <= now_utc_ns - bound.as_of_utc_ns <= max_age_ns
        ):
            return None
        return bound


def _read_bound(
    source: LeverageBoundSource | None, key: InstrumentKey
) -> GuardLeverageBound | None:
    """One read of ``source`` for ``key``; None when there is no source, it raises
    GuardUnavailable or it answers another type."""
    if source is None:
        return None
    try:
        bound = source.leverage_bound(key)
    except GuardUnavailable:
        return None
    return None if type(bound) is not GuardLeverageBound else bound


def _unavailable(book: RiskBook, ceiling: CeilingView | None, reason: str) -> GuardSelection:
    return GuardSelection(
        book=book,
        ceiling=ceiling,
        guard=None,
        origin=None,
        leverage=None,
        note=f"guard facts: {book.value} unavailable ({reason})",
    )


def _moment(now_utc_ns: object, max_age_ns: object) -> None:
    for value in (now_utc_ns, max_age_ns):
        if type(value) is not int or value < 0:
            raise ValueError("now_utc_ns and max_age_ns are nonnegative integers")


@dataclass(frozen=True, slots=True, kw_only=True)
class GuardRead:
    """What the sources of one book answered, before the decision moment is pinned (R11-C5).

    A virtual guard derives its facts at its own clock read, so the collector reads the guard
    first, pins its moment after every read, and only then judges the facts' age with
    ``select``: facts read after the pin would lie in the decision's future. The candidate's
    leverage bound is read here too (``read_leverage``) and judged at the pin
    (``GuardSelection.judge_leverage``), for a producer may stamp it at its read. ``reason`` is
    '' when facts were read and names what is unknown otherwise; ``note`` names a usable source.
    """

    book: RiskBook
    ceiling: CeilingView | None
    facts: GuardFacts | PaperNativeGuardFacts | None
    origin: GuardOrigin | None
    leverage: LeverageBoundSource | None
    note: str
    reason: str

    def __post_init__(self) -> None:
        if (
            type(self.book) is not RiskBook
            or type(self.note) is not str
            or not self.note
            or type(self.reason) is not str
        ):
            raise TypeError("a guard read names its book, its source and what is unknown")
        if (self.facts is None) != (self.origin is None) or (self.facts is None) != bool(
            self.reason
        ):
            raise ValueError("facts come with their origin, and a missing pair with its reason")
        if self.ceiling is not None and type(self.ceiling) is not CeilingView:
            raise TypeError("ceiling must be an exact CeilingView")

    def read_leverage(self, key: InstrumentKey) -> GuardLeverageBound | None:
        """The bound of ``key`` read now, before the pin; None when no facts were read or the
        bound is unreadable. Its age is judged at the pin, never here."""
        return None if self.facts is None else _read_bound(self.leverage, key)

    def select(self, *, now_utc_ns: int, max_age_ns: int) -> GuardSelection:
        """The selection at the pinned moment: facts older than ``max_age_ns``, from after
        ``now_utc_ns`` or citing another ceiling set than the view are unknown."""
        _moment(now_utc_ns, max_age_ns)
        facts, ceiling = self.facts, self.ceiling
        if self.reason or facts is None or ceiling is None:
            return _unavailable(self.book, ceiling, self.reason or "facts")
        reason = _current(facts, ceiling, now_utc_ns, max_age_ns)
        if reason:
            return _unavailable(self.book, ceiling, reason)
        return GuardSelection(
            book=self.book,
            ceiling=ceiling,
            guard=facts,
            origin=self.origin,
            leverage=self.leverage,
            note=self.note,
        )


def _unknown(book: RiskBook, ceiling: CeilingView | None, reason: str) -> GuardRead:
    return GuardRead(
        book=book,
        ceiling=ceiling,
        facts=None,
        origin=None,
        leverage=None,
        note=f"guard facts: {book.value}",
        reason=reason,
    )


def _read_ceiling(source: CeilingSource | VirtualGuardSource | None) -> CeilingView | None:
    if source is None:
        return None
    try:
        view = source.ceilings()
    except GuardUnavailable:
        return None
    return view if type(view) is CeilingView else None


def _current(
    facts: GuardFacts | PaperNativeGuardFacts,
    ceiling: CeilingView,
    now_utc_ns: int,
    max_age_ns: int,
) -> str:
    """Why ``facts`` cannot be used with ``ceiling`` at ``now_utc_ns``, or '' when they can."""
    if not 0 <= now_utc_ns - facts.as_of_ns <= max_age_ns:
        return "stale"
    if facts.ceiling_set_sha256 != ceiling.sha256:
        return "ceiling hash differs"
    return ""


def _last_canary(source: GuardFactsSource) -> Mapping[VenueId, CanaryFacts] | None:
    """Copy only the canary block of the last safe-box facts (P4 AMENDMENT 8, R10, V)."""
    try:
        facts = source.facts()
    except GuardUnavailable:
        return None
    if type(facts) is not GuardFacts:
        return None
    canary = {venue: venue_facts.canary for venue, venue_facts in facts.venues.items()}
    if any(type(item) is not CanaryFacts for item in canary.values()):
        return None
    return MappingProxyType(canary)


def _select_live(
    *,
    live_ceilings: CeilingSource | None,
    live_facts: GuardFactsSource | None,
    live_leverage: LeverageBoundSource | None,
    canary_other_venues: CanaryOtherVenues | None,
) -> GuardRead:
    book = RiskBook.LIVE
    ceiling = _read_ceiling(live_ceilings)
    if ceiling is None:
        return _unknown(book, None, "ceilings")
    if live_facts is None:
        return _unknown(book, ceiling, "facts")
    try:
        facts = live_facts.facts()
    except GuardUnavailable:
        return _unknown(book, ceiling, "facts")
    if type(facts) is not GuardFacts:
        return _unknown(book, ceiling, "facts")
    origin = GuardOrigin(
        book=book,
        source=GuardSource.SBOX_CLIENT,
        virtual_account_hash=None,
        canary_source=CanarySource.SBOX_LAST,
        canary_other_venues=canary_other_venues,
    )
    return GuardRead(
        book=book,
        ceiling=ceiling,
        facts=facts,
        origin=origin,
        leverage=live_leverage,
        note="guard facts: LIVE",
        reason="",
    )


def _select_virtual(
    book: RiskBook,
    *,
    live_facts: GuardFactsSource | None,
    virtual_guard: VirtualGuardSource | None,
    virtual_leverage: LeverageBoundSource | None,
    canary_other_venues: CanaryOtherVenues | None,
) -> GuardRead:
    ceiling = _read_ceiling(virtual_guard)
    if virtual_guard is None or ceiling is None:
        return _unknown(book, None, "ceilings")
    canary = None
    if book is RiskBook.PAPER and live_facts is not None:
        canary = _last_canary(live_facts)
    scope = None if canary is None else canary_other_venues
    try:
        snapshot = virtual_guard.guard_snapshot(canary, scope)
    except GuardUnavailable:
        return _unknown(book, ceiling, "facts")
    facts, origin = snapshot
    if (
        type(facts) is not GuardFacts
        or type(origin) is not GuardOrigin
        or origin.book is not book
        or origin.source is not GuardSource.VIRTUAL_ACCOUNT
        or (origin.canary_source is CanarySource.SBOX_LAST) != (canary is not None)
        or origin.canary_other_venues is not scope
    ):
        return _unknown(book, ceiling, "facts of another source")
    note = f"guard facts: {book.value}"
    if origin.canary_source is CanarySource.UNAVAILABLE:
        note += " (sbox unavailable)"
    return GuardRead(
        book=book,
        ceiling=ceiling,
        facts=facts,
        origin=origin,
        leverage=virtual_leverage,
        note=note,
        reason="",
    )


def read_guard(
    book: RiskBook,
    *,
    live_ceilings: CeilingSource | None,
    live_facts: GuardFactsSource | None,
    virtual_guard: VirtualGuardSource | None,
    live_leverage: LeverageBoundSource | None = None,
    virtual_leverage: LeverageBoundSource | None = None,
    canary_other_venues: CanaryOtherVenues | None = None,
) -> GuardRead:
    """Read the guard of ``book`` from the sources its book allows; ``select`` judges its age.

    The reads and the source rules of ``select_guard``, without the moment: the collector
    (task R11-C5) reads here, pins its decision moment after every read, then selects.
    """
    if type(book) is not RiskBook:
        raise TypeError("book must be a RiskBook")
    if canary_other_venues is not None and type(canary_other_venues) is not CanaryOtherVenues:
        raise TypeError("canary_other_venues must be a CanaryOtherVenues or None")
    if book is RiskBook.LIVE:
        return _select_live(
            live_ceilings=live_ceilings,
            live_facts=live_facts,
            live_leverage=live_leverage,
            canary_other_venues=canary_other_venues,
        )
    return _select_virtual(
        book,
        live_facts=live_facts,
        virtual_guard=virtual_guard,
        virtual_leverage=virtual_leverage,
        canary_other_venues=canary_other_venues,
    )


def select_guard(  # noqa: PLR0913 - the two source families of A8 R11, the clock and the age
    book: RiskBook,
    *,
    live_ceilings: CeilingSource | None,
    live_facts: GuardFactsSource | None,
    virtual_guard: VirtualGuardSource | None,
    now_utc_ns: int,
    max_age_ns: int,
    live_leverage: LeverageBoundSource | None = None,
    virtual_leverage: LeverageBoundSource | None = None,
    canary_other_venues: CanaryOtherVenues | None = None,
) -> GuardSelection:
    """Read the guard of ``book`` from the sources its book allows (P4 AMENDMENT 8 R11).

    LIVE: the injected safe-box sources only (sbox_client, SI9). Facts that cannot be read,
    are older than ``max_age_ns`` (risk.guard.facts_max_age_ms) or cite another ceiling set
    than the view are not selected, so L0 answers NTC.GUARD_UNAVAILABLE. A per-venue
    unrestored or stale flag stays in the facts and closes that venue (NTC.GUARD_BLOCKED).
    Every other book: its own virtual guard, never a live ceiling, fact or bound; PAPER reads
    the live facts for their canary block only (R10), the other books not at all.

    ``canary_other_venues`` is SI28's canary.other_venues policy, supplied by the collector
    (task R11-C5): it scopes an active canary on LIVE and the canary PAPER copies. None (no
    policy) leaves an active canary blocking every venue, the evidence venue included.

    Call it for a risk-increasing intent only: a reduction needs no guard (INV-20). It is
    ``read_guard`` followed by ``GuardRead.select`` at ``now_utc_ns``.
    """
    if type(book) is not RiskBook:
        raise TypeError("book must be a RiskBook")
    _moment(now_utc_ns, max_age_ns)
    return read_guard(
        book,
        live_ceilings=live_ceilings,
        live_facts=live_facts,
        virtual_guard=virtual_guard,
        live_leverage=live_leverage,
        virtual_leverage=virtual_leverage,
        canary_other_venues=canary_other_venues,
    ).select(now_utc_ns=now_utc_ns, max_age_ns=max_age_ns)


def offline_guard_selection(
    account: PaperAccount,
    *,
    ceilings: CeilingView,
    steps: PaperSteps,
    leverage: LeverageBoundSource | None = None,
) -> GuardSelection:
    """The pinned guard of a ctl dry run (R12, P4:1781), labelled OFFLINE_GUARD_NOTE.

    The facts are derived once from the given virtual account with no safe-box canary, at the
    account's own time; a flat funded account gives open facts. PaperAccount refuses LIVE.
    """
    if (
        type(account) is not PaperAccount
        or type(ceilings) is not CeilingView
        or type(steps) is not PaperSteps
    ):
        raise TypeError("an offline guard needs an exact virtual account, ceilings and steps")
    facts, origin = paper_guard_snapshot(
        account,
        ceilings,
        steps,
        None,
        canary_source=CanarySource.UNAVAILABLE,
        canary_other_venues=None,
    )
    return GuardSelection(
        book=account.book,
        ceiling=ceilings,
        guard=facts,
        origin=origin,
        leverage=leverage,
        note=OFFLINE_GUARD_NOTE,
    )


def _offline_preview_read(selection: object, book: RiskBook) -> GuardRead:
    """Detach an explicit R12 selection; callers classify reductions before entering here."""
    if (
        type(selection) is not GuardSelection
        or book not in {RiskBook.PAPER, RiskBook.SIMULATION}
        or selection.book is not book
        or selection.note != OFFLINE_GUARD_NOTE
        or type(selection.ceiling) is not CeilingView
        or type(selection.guard) is not GuardFacts
        or type(selection.origin) is not GuardOrigin
        or selection.origin.book is not book
        or selection.origin.source is not GuardSource.VIRTUAL_ACCOUNT
        or selection.origin.canary_source is not CanarySource.UNAVAILABLE
    ):
        raise ValueError("an offline preview needs its own complete PAPER/SIMULATION selection")
    return GuardRead(
        book=book,
        ceiling=decode(CeilingView, encode(selection.ceiling)),
        facts=decode(GuardFacts, encode(selection.guard)),
        origin=GuardOrigin.model_validate_json(selection.origin.model_dump_json()),
        leverage=selection.leverage,
        note=OFFLINE_GUARD_NOTE,
        reason="",
    )


def registered_authorities_of(
    source: AuthoritySource | None,
) -> Mapping[str, RegisteredAuthority]:
    """The authorities a non-LIVE virtual guard registers (M2): none without a source (D7)."""
    if source is None:
        return MappingProxyType({})
    copied: dict[str, RegisteredAuthority] = {}
    for ref, authority in source.registered_authorities().items():
        if type(ref) is not str or not ref or type(authority) is not RegisteredAuthority:
            raise TypeError("a registered authority is an exact reference and record")
        copied[ref] = authority
    return MappingProxyType(copied)


def _working_code(state: RiskState, ceiling: CeilingView) -> RiskCode | None:
    """SYS.CLASS_VIOLATION when a working value exceeds his ceiling (A6, P4:1611)."""
    working = state.working
    if type(working) is not WorkingLimits:
        return RiskCode.CALC_FAILURE
    rows = (
        (working.risk_per_trade, CeilingKey.RISK_PER_TRADE),
        (working.daily_loss, CeilingKey.DAILY_LOSS),
        (working.drawdown, CeilingKey.DRAWDOWN_FLATTEN),
        (working.fast, CeilingKey.FAST_DAILY_LOSS),
        (working.daily_pending, CeilingKey.DAILY_LOSS),
        (working.drawdown_pending, CeilingKey.DRAWDOWN_FLATTEN),
    )
    code = None
    for value, key in rows:
        cap = ceiling.values[key]
        if type(cap) is not Decimal or not cap.is_finite():
            return RiskCode.CALC_FAILURE
        if value is not None and Fraction(value) > Fraction(cap):
            code = RiskCode.CLASS_VIOLATION
    return code


def _whole(value: object) -> int | None:
    if type(value) is not Decimal or not value.is_finite() or value != value.to_integral_value():
        return None
    return int(value)


def _finite(value: object) -> Decimal | None:
    return value if type(value) is Decimal and value.is_finite() else None


def _number(value: object) -> Fraction | None:
    """An exact int or a finite Decimal as a Fraction; None for anything else."""
    if type(value) is int:
        return Fraction(value)
    finite = _finite(value)
    return None if finite is None else Fraction(finite)


def _tightened(values: dict[str, object]) -> dict[str, object] | None:
    """Lower the core numbers that his tighter ceilings bound, so the set composes as a min().

    Each value can only fall, and only to a bound decide() already applies: the ladder sizes at
    min(initial, per trade) and min(probe, ...) (R1 rule 1; risk_sizing.py:357, 406), and a
    gross cap above leverage x margin can never be used, since the margin it needs would exceed
    the budget (rule 8), nor a position or net cap above the gross cap (rule 7). A ceiling ABOVE
    a core cap never reaches here: D12 keeps the core cap (``_tighter``).
    """
    per_trade, initial, probe, margin, gross, position, net = (
        _finite(values[LIMIT_PREFIX + name])
        for name in (
            "max_risk_per_trade_fraction",
            "initial_risk_fraction",
            "probe_risk_fraction",
            "max_margin_fraction",
            "max_gross_exposure_fraction",
            "max_position_notional_fraction",
            "max_net_exposure_fraction",
        )
    )
    leverage = values[LIMIT_PREFIX + "max_leverage"]
    if (
        per_trade is None
        or initial is None
        or probe is None
        or margin is None
        or gross is None
        or position is None
        or net is None
        or type(leverage) is not int
    ):
        return None
    try:
        usable = _EXACT.multiply(margin, Decimal(leverage))
    except ArithmeticError:
        return None
    initial = min(initial, per_trade)
    gross = min(gross, usable)
    values.update(
        {
            LIMIT_PREFIX + "initial_risk_fraction": initial,
            LIMIT_PREFIX + "probe_risk_fraction": min(probe, initial),
            LIMIT_PREFIX + "max_gross_exposure_fraction": gross,
            LIMIT_PREFIX + "max_position_notional_fraction": min(position, gross),
            LIMIT_PREFIX + "max_net_exposure_fraction": min(net, gross),
        }
    )
    return values


def _tighter(key: str, core: object, his: object) -> object | None:
    """D12: the tighter of the core number and his ceiling for ``key``, in its LIMIT_DIRECTIONS
    sense (the lower of two caps, the higher of two floors, the common part of two allowed
    lists); his number when the core's is not strictly tighter. None: nothing is common, or the
    two cannot be compared."""
    direction = LIMIT_DIRECTIONS[key]
    if direction is LimitDirection.SUBSET_IS_TIGHTER:
        if type(core) is not tuple or type(his) is not tuple:
            return None
        common = tuple(member for member in core if member in his)
        return common or None
    core_value, his_value = _number(core), _number(his)
    if core_value is None or his_value is None or type(core) is not type(his):
        return None
    if direction is LimitDirection.LOWER_IS_TIGHTER:
        return core if core_value < his_value else his
    if direction is LimitDirection.HIGHER_IS_TIGHTER:
        return core if core_value > his_value else his
    return None


def _live_values(offline: RiskLimitSet, ceiling: CeilingView) -> dict[str, object] | None:
    """The offline set's values, each M1 key bounded by the view's (P4:1686-1688; D11, D12).

    D12 (lead default, 2026-10-22): his ceiling bounds every M1 key and a ceiling above a core
    cap keeps the core cap, so the effective value is the tighter of the two (``_tighter``) and
    his A7 view composes with the core numbers instead of closing LIVE. D11: each family's
    leverage cap is min(core family cap, his LEVERAGE); A7 gives one leverage ceiling for every
    family. A core number can only tighten his ceiling, never loosen it.
    risk.limits.max_notional_share_of_depth (an AMENDMENT 1 liquidity key) has no CeilingView
    field: it stays the offline copy's until the view carries it (a spec gap reported for the
    lead's decision).
    """
    values = offline.to_values()
    his: dict[str, object] = {}
    for key, name in _DECIMAL_CEILINGS:
        his[LIMIT_PREFIX + name] = ceiling.values[key]
    for key, name in _WHOLE_CEILINGS:
        whole = _whole(ceiling.values[key])
        if whole is None:
            return None
        his[LIMIT_PREFIX + name] = whole
    leverage = his[LIMIT_PREFIX + "max_leverage"]
    for family in LIMIT_FAMILIES:
        his[family_key(family, "max_leverage")] = leverage
    mode = ceiling.values[CeilingKey.MARGIN_MODE]
    if type(mode) is not MarginMode:
        return None
    liquidity = ceiling.liquidity
    his.update(
        {
            LIMIT_PREFIX + "allowed_margin_types": (MarginType(mode.value),),
            LIMIT_PREFIX + "allowed_families": tuple(ceiling.allowed_families),
            LIMIT_PREFIX + "min_quote_volume_24h": liquidity.min_quote_volume_24h,
            LIMIT_PREFIX
            + "max_notional_share_of_volume_24h": liquidity.max_notional_share_of_volume_24h,
            LIMIT_PREFIX + "new_listing_cooldown_hours": liquidity.new_listing_cooldown_hours,
        }
    )
    # A family he does not allow is refused before its spread is read (FAMILY_NOT_ALLOWED);
    # its offline number only fills the schema. An allowed family needs his spread ceiling.
    for family in ceiling.allowed_families:
        spread = liquidity.max_spread_bps.get(family)
        if spread is None:
            return None
        his[family_key(family, "max_spread_bps")] = spread
    for name, bound in his.items():
        effective = _tighter(name, values[name], bound)
        if effective is None:
            return None
        values[name] = effective
    return _tightened(values)


def assemble_limits(
    book: RiskBook,
    offline: RiskLimitSet,
    selection: GuardSelection,
    state: RiskState | None,
) -> RiskLimitSet | RiskCode:
    """The limit set of ``book`` (P4 AMENDMENT 8 R11, M1; AMENDMENT 6).

    His ceilings and his other class-H numbers bound the core numbers on LIVE (the tighter of
    the two on every M1 key, D11 and D12) and the core offline copy serves every other book
    (P4:1689); the core working limits come from ``state`` and the guard steps from the
    selected facts, and L0 applies min(working, guard step, ceiling). A working value above his
    ceiling is refused at load (SYS.CLASS_VIOLATION). Without a view the answer is the book's
    guard code (NTC.GUARD_UNAVAILABLE on LIVE, CALC_FAILURE otherwise, as in L0). On LIVE a
    tighter ceiling lowers the core numbers it bounds, and a looser one keeps the core cap; a
    malformed view, one that contradicts itself (R1 rule 3) or one with nothing in common with
    the core lists is CALC_FAILURE. Never call it for a reduction.
    """
    if type(book) is not RiskBook or type(offline) is not RiskLimitSet:
        raise TypeError("assemble_limits needs a RiskBook and an exact offline RiskLimitSet")
    if type(selection) is not GuardSelection or selection.book is not book:
        raise ValueError("the guard selection belongs to another book")
    if state is not None and (type(state) is not RiskState or state.book is not book):
        raise ValueError("the risk state belongs to another book")
    ceiling = selection.ceiling
    if ceiling is None:
        return RiskCode.GUARD_UNAVAILABLE if book is RiskBook.LIVE else RiskCode.CALC_FAILURE
    code = None if state is None else _working_code(state, ceiling)
    if code is not None:
        return code
    if book is not RiskBook.LIVE:
        return offline
    values = _live_values(offline, ceiling)
    if values is None:
        return RiskCode.CALC_FAILURE
    try:
        return RiskLimitSet.from_values(values, status=offline.status)
    except ValueError:
        return RiskCode.CALC_FAILURE


# ---------------------------------------------------------------------------------------------
# The production collector (R11-C5)
# ---------------------------------------------------------------------------------------------

_UNREAD_MOMENT: Final = 0
"""The moment of the classification view (classify_effect reads the accounts and nothing else;
that view is never returned), and of a reduction whose owned clock has no usable time."""


class CollectorUnavailable(ValueError):  # noqa: N818 - same owned-source Unavailable vocabulary
    """No honest view can be collected: the book moved since its stamp, a port answered another
    instrument or venue, or no owned moment can be read. The engine answers CALC_FAILURE."""


def _optional(value: object, kind: type) -> bool:
    return value is None or type(value) is kind


def _exact(value: object, kind: type) -> bool:
    return type(value) is kind


def _serves(value: object, port: type) -> bool:
    """True when ``value`` has every method of the runtime-checkable Protocol ``port``."""
    return isinstance(value, port)


def _callable_or_none(value: object) -> bool:
    return value is None or callable(value)


@dataclass(frozen=True, slots=True, kw_only=True)
class MarketQuote:
    """The hub's view of one instrument besides its depth, series, sessions and integrity
    (D-16; AMENDMENTS 1 and 2): mark, last trade, data-quality verdict and the measured
    liquidity parts, each with its original time. ``quality`` names the instrument."""

    mark: MarkSample | None
    last_price: Decimal | None
    last_price_as_of_utc_ns: int | None
    quality: SymbolQuality
    source: LiquiditySource
    volume: VolumeSample | None
    top: TopSample | None
    impact: PriceImpact | None

    def __post_init__(self) -> None:
        if not (
            _exact(self.quality, SymbolQuality)
            and _exact(self.source, LiquiditySource)
            and _optional(self.mark, MarkSample)
            and _optional(self.last_price, Decimal)
            and _optional(self.last_price_as_of_utc_ns, int)
            and _optional(self.volume, VolumeSample)
            and _optional(self.top, TopSample)
            and _optional(self.impact, PriceImpact)
        ):
            raise TypeError("a market quote holds exact L0 parts")


@runtime_checkable
class QuoteReader(Protocol):
    """The hub's quote of each instrument of one venue (a Phase 3 MarketView projection)."""

    def quote(self, key: InstrumentKey) -> MarketQuote | None:
        """The quote of the instrument ``key``, or None when the hub has none."""
        ...


@runtime_checkable
class FundingReader(Protocol):
    """Both observed funding rates of each perpetual of one venue (the G6F fence input)."""

    def funding(self, key: InstrumentKey) -> FundingSample | None:
        """The funding observation of ``key``, or None when none was observed."""
        ...


@runtime_checkable
class VenueStatusReader(Protocol):
    """One venue's own facts around the engine (MV1): its link and account state, and its LIVE
    activation (read on a LIVE book only)."""

    def operating(self, venue: VenueId) -> VenueOperatingFacts | None:
        """The operating facts of ``venue``, or None when they are not known."""
        ...

    def activation(self, venue: VenueId) -> VenueActivationFacts | None:
        """The observed LIVE activation of ``venue``, or None."""
        ...


@runtime_checkable
class OperatingReader(Protocol):
    """The facts of the machine around the engine that are of no one venue."""

    def operating(self) -> OperatingFacts | None:
        """The global operating facts, or None when they are not known."""
        ...

    def global_quality(self) -> GlobalQuality | None:
        """The data-quality verdict of the whole feed, or None when it is not known."""
        ...


@runtime_checkable
class LiveAuthorizationSource(Protocol):
    """His M77 LIVE consent and each venue's authorization (D-15; producer P5 H5-10)."""

    def live_authorization(self) -> LiveAuthorization | None:
        """The one global consent, or None."""
        ...

    def venue_authorization(self, venue: VenueId) -> VenueAuthorization | None:
        """The authorization of ``venue``, or None."""
        ...


@runtime_checkable
class DecisionClock(Protocol):
    """The owned exchange-corrected clock the collector pins its decision moment with."""

    def now_utc_ns(self) -> int | None:
        """The corrected time now, or None when no usable corrected time exists."""
        ...


@runtime_checkable
class AggregateFactsReader(Protocol):
    """The AGGREGATE facts no venue port carries (multi-venue plan 4.4, task MV14b): his manual
    positions and orders on every venue (Phase 5's manual intake marks them), the FAST budget
    across venues (the fast layer's count and day loss) and the venues whose withdraw-permission
    pause of the other venues he cleared with his one tap (rule C26). Without this reader his
    manual trades are none, the FAST budget is unknown (L0 refuses a fast entry) and no pause is
    cleared."""

    def manual(self, book: RiskBook) -> tuple[CoinHolding, ...]:
        """His manual positions and orders of ``book`` on every venue."""
        ...

    def fast_budget(self, book: RiskBook) -> FastBudget | None:
        """The FAST budget of ``book`` across venues, or None when unknown."""
        ...

    def pause_cleared(self, book: RiskBook) -> tuple[VenueId, ...]:
        """The venues whose withdraw-permission pause of the others he cleared."""
        ...


@runtime_checkable
class SettlementReader(Protocol):
    """KR12 original settlement facts; no refresh, account mutation or credential path."""

    def settlement(self, book: RiskBook) -> SettlementSourceView | None:
        """Original observed quote/history of this book, None when unavailable."""
        ...


_VENUE_PORTS: Final = (
    ("account", AccountReader),
    ("instruments", InstrumentSource),
    ("brackets", BracketReader),
    ("fees", FeeSource),
    ("candles", CandleReader),
    ("depth", DepthSource),
    ("sessions", SessionCalendar),
    ("quotes", QuoteReader),
    ("funding", FundingReader),
    ("status", VenueStatusReader),
)


@dataclass(frozen=True, slots=True, kw_only=True)
class VenueSources:
    """The read ports of ONE connected venue (P4 AMENDMENT 5 R11; MV1).

    Its account, listing, brackets, fees, bars, depth and schedule (risk_ports.py:122-205), and
    the facts those ports do not carry: the hub's quote of each instrument, the funding
    observations, the venue's own operating and activation facts, and the integrity verdict
    (None until its producer exists). Only Binance is connected today; another venue is one
    more entry of the collector's mapping (MV21 builds the registry).
    """

    account: AccountReader
    instruments: InstrumentSource
    brackets: BracketReader
    fees: FeeSource
    candles: CandleReader
    depth: DepthSource
    sessions: SessionCalendar
    quotes: QuoteReader
    funding: FundingReader
    status: VenueStatusReader
    integrity: IntegritySource | None = None

    def __post_init__(self) -> None:
        for name, port in _VENUE_PORTS:
            if not _serves(getattr(self, name), port):
                raise TypeError(f"{name} is not the read port its slot names")
        if self.integrity is not None and not _serves(self.integrity, IntegritySource):
            raise TypeError("integrity is not an IntegritySource")


def _book_ports(ports: object, port: type, what: str) -> Mapping[RiskBook, object]:
    """A detached read-only copy of a per-book port mapping; LIVE never has a virtual port."""
    if ports is None:
        return MappingProxyType({})
    if not isinstance(ports, Mapping):
        raise TypeError(f"the {what}s are a mapping by book")
    copied: dict[RiskBook, object] = {}
    for book, value in ports.items():
        if type(book) is not RiskBook or book is RiskBook.LIVE or not _serves(value, port):
            raise TypeError(f"a {what} serves one non-LIVE book")
        copied[book] = value
    return MappingProxyType(copied)


@dataclass(frozen=True, slots=True, kw_only=True)
class GuardSources:
    """The guard sources of every book (P4 AMENDMENT 8 R11; ``read_guard``).

    The safe-box ports are read on LIVE, and on PAPER for the canary block only; each virtual
    book has its own guard and leverage bound (build_risk_engine wires
    trader.risk.paper_leverage.PaperLeverageBound). The safe-box client is SI9's; an absent
    source is unknown, so L0 closes the entries it would serve and opens nothing.
    """

    live_ceilings: CeilingSource | None = None
    live_facts: GuardFactsSource | None = None
    live_leverage: LeverageBoundSource | None = None
    virtual: Mapping[RiskBook, VirtualGuardSource] | None = None
    virtual_leverage: Mapping[RiskBook, LeverageBoundSource] | None = None

    def __post_init__(self) -> None:
        for value, port in (
            (self.live_ceilings, CeilingSource),
            (self.live_facts, GuardFactsSource),
            (self.live_leverage, LeverageBoundSource),
        ):
            if value is not None and not _serves(value, port):
                raise TypeError("a safe-box source is the read port its slot names")
        guards = _book_ports(self.virtual, VirtualGuardSource, "virtual guard")
        bounds = _book_ports(self.virtual_leverage, LeverageBoundSource, "virtual bound")
        object.__setattr__(self, "virtual", guards)
        object.__setattr__(self, "virtual_leverage", bounds)


@dataclass(frozen=True, slots=True, kw_only=True)
class PolicyTerms:
    """The settings-derived numbers of EvaluationPolicy (risk_evaluate.py:287-322), one set for
    every intent; the composition root builds them from the configuration (task R11-C6).

    The per-intent fields are the collector's: the funding observations, the reference equity
    (F-R7-3), the code of the limit composition, the ceiling view, the guard facts and origin,
    the leverage bound, and a virtual book's configured paper fee model (its selection and its
    activation time). ``book_terms`` holds the configured ages; an entry's stress moves and
    clusters are the collection's own Stage A statistics (``_collected_book_terms``).
    ``canary_other_venues`` is SI28's canary.other_venues policy (C4 open item F). The swing
    level and the TradFi reopening move have no producer yet: a plan without a swing skips that
    stop term (risk_sizing.py:51-53) and a TradFi entry is refused STATS_UNAVAILABLE.
    """

    method: RiskMethod
    book_terms: BookTerms
    intent_ttl_ns: int
    verdict_max_age_ns: int
    max_guard_age_ns: int
    authority_margin_ns: int
    stop_slippage_bps: Decimal
    entry_slippage_bps: Decimal
    funding_intervals: int
    live_stage: LiveStage
    downward_multipliers: tuple[Decimal, ...]
    fence_margin: Decimal
    fast: bool
    engine_version: str
    gate_policy: GatePolicy | None
    venue_terms: VenueMarginTerms | None = None
    canary_other_venues: CanaryOtherVenues | None = None
    settlement_limits: SettlementLimits | None = None
    settlement_total_loss_fraction: Decimal | None = None

    def __post_init__(self) -> None:
        if not (
            _exact(self.method, RiskMethod)
            and _exact(self.book_terms, BookTerms)
            and _exact(self.live_stage, LiveStage)
            and _exact(self.fast, bool)
            and _exact(self.engine_version, str)
            and _exact(self.downward_multipliers, tuple)
            and _optional(self.gate_policy, GatePolicy)
            and _optional(self.venue_terms, VenueMarginTerms)
            and _optional(self.canary_other_venues, CanaryOtherVenues)
        ):
            raise TypeError("policy terms hold exact settings-derived values")
        # The ranges are EvaluationPolicy's own: build one once so a bad term fails here.
        self.policy(
            funding=(),
            reference_equity=None,
            gate_codes=(),
            ceiling=None,
            guard=None,
            guard_origin=None,
            guard_leverage=None,
        )

    def policy(  # noqa: PLR0913 - the per-intent fields of EvaluationPolicy
        self,
        *,
        funding: tuple[FundingSample, ...],
        reference_equity: Decimal | None,
        gate_codes: tuple[RiskCode, ...],
        ceiling: CeilingView | None,
        guard: GuardFacts | PaperNativeGuardFacts | None,
        guard_origin: GuardOrigin | None,
        guard_leverage: GuardLeverageBound | None,
        paper_fee_selection: PaperFeeSelection | None = None,
        paper_fee_effective_at_utc_ns: int | None = None,
        book_terms: BookTerms | None = None,
    ) -> EvaluationPolicy:
        """The policy of one intent: these terms with its own per-intent fields; ``book_terms``
        is the collection's (None keeps the configured ones). A configured paper fee model
        cannot be aged by observation: EvaluationPolicy refuses it with terms whose
        gate_policy.fee_max_age_ns is set (ValueError; the engine answers CALC_FAILURE)."""
        return EvaluationPolicy(
            method=self.method,
            book_terms=self.book_terms if book_terms is None else book_terms,
            intent_ttl_ns=self.intent_ttl_ns,
            verdict_max_age_ns=self.verdict_max_age_ns,
            max_guard_age_ns=self.max_guard_age_ns,
            authority_margin_ns=self.authority_margin_ns,
            stop_slippage_bps=self.stop_slippage_bps,
            entry_slippage_bps=self.entry_slippage_bps,
            funding_intervals=self.funding_intervals,
            funding=funding,
            live_stage=self.live_stage,
            reference_equity=reference_equity,
            gate_codes=gate_codes,
            downward_multipliers=self.downward_multipliers,
            ceiling=ceiling,
            guard=guard,
            guard_leverage=guard_leverage,
            fence_margin=self.fence_margin,
            fast=self.fast,
            dry_run=False,
            reservation_id=None,
            venue_terms=self.venue_terms,
            engine_version=self.engine_version,
            gate_policy=self.gate_policy,
            guard_origin=guard_origin,
            paper_fee_selection=paper_fee_selection,
            paper_fee_effective_at_utc_ns=paper_fee_effective_at_utc_ns,
            settlement_limits=self.settlement_limits,
            settlement_total_loss_fraction=self.settlement_total_loss_fraction,
        )


def _collected_book_terms(terms: PolicyTerms, stage_a: NativeStageA | None) -> BookTerms:
    """The book terms of one collection, an entry or a whole book (risk_book.py BookTerms): the
    configured ages with the stress move of each coin and side, and the clusters of the
    correlation matrix at the method's ``cluster_rho``, both from the Stage A graph this same
    collection retained. On an entry L0 checks both against that graph (risk_evaluate.py
    ``_statistics_context``); without Stage A they stay the configured terms', and L0 answers
    STATS_UNAVAILABLE. A book collection without Stage A is refused (``collect_book``)."""
    if stage_a is None:
        return terms.book_terms
    derived = stage_a.derived
    return replace(
        terms.book_terms,
        stress_moves=derived.stress_moves,
        clusters=clusters(derived.cvar_model.matrix, threshold=terms.method.cluster_rho),
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class _Read:
    """Everything one collection read besides the accounts and the ledger."""

    venue_operating: tuple[VenueOperatingFacts, ...] = ()
    activations: tuple[VenueActivationFacts, ...] = ()
    authorizations: tuple[VenueAuthorization, ...] = ()
    instruments: tuple[InstrumentRiskSpec, ...] = ()
    brackets: tuple[BracketTable, ...] = ()
    fees: tuple[FeeRates, ...] = ()
    markets: tuple[MarketFacts, ...] = ()
    funding: tuple[FundingSample, ...] = ()
    operating: OperatingFacts | None = None
    quality: GlobalQuality | None = None
    outcomes: tuple[TradeOutcome, ...] = ()
    live_authorization: LiveAuthorization | None = None
    settlement: SettlementSourceView | None = None
    settlement_limits: SettlementLimits | None = None


def _require(condition: bool, what: str) -> None:  # noqa: FBT001 - one checked condition
    if not condition:
        raise CollectorUnavailable(what)


def _of_key(value: object, kind: type, key: InstrumentKey) -> bool:
    """None, or an exact ``kind`` that names the instrument ``key``."""
    return value is None or (type(value) is kind and getattr(value, "key", None) == key)


def _inputs(
    book: RiskBook,
    now_utc_ns: int,
    accounts: tuple[AccountState | PaperAccountState, ...],
    reservations: tuple[ReservationView, ...],
    read: _Read,
    mappings: tuple[CoinMappingFacts, ...],
    native_paper: NativePaperDataSource | None = None,
) -> RiskInputs:
    """The RiskInputs of one collection; a global fact that was not read is UNKNOWN at the
    moment (L0 reads None as failing), never a favorable default."""
    operating = read.operating
    if operating is None:
        operating = OperatingFacts(
            as_of_utc_ns=now_utc_ns,
            ai_available=None,
            db_ok=None,
            audit_ok=None,
            malformed_ai_response=None,
        )
    quality = read.quality
    if quality is None:
        quality = GlobalQuality(state=GlobalState.UNKNOWN, ntc_codes=(), as_of_utc_ns=now_utc_ns)
    settlement = (
        read.settlement
        if any(
            account.venue_id is VenueId.KRAKEN
            and any(pool.asset == "USD" for pool in account.pools)
            for account in accounts
        )
        else None
    )
    basis = None
    if settlement is not None:
        basis = BasisState.UNKNOWN
        if settlement.history is not None and read.settlement_limits is not None:
            history = settlement.history
            _require(history.as_of_utc_ns <= now_utc_ns, "settlement history is from the future")
            basis = basis_state(
                settlement.quote,
                now_utc_ns // 1_000_000,
                read.settlement_limits,
                history.held,
                history.since_ms,
            ).state
    return RiskInputs(
        book=book,
        now_utc_ns=now_utc_ns,
        accounts=accounts,
        native_paper=native_paper,
        operating=operating,
        venue_operating=read.venue_operating,
        venue_authorizations=read.authorizations,
        global_quality=quality,
        instruments=read.instruments,
        brackets=read.brackets,
        fees=read.fees,
        markets=read.markets,
        reservations=reservations,
        outcomes=read.outcomes,
        live_authorization=read.live_authorization,
        venue_activations=read.activations,
        coin_mappings=mappings,
        settlement=None if settlement is None else settlement.quote,
        basis=basis,
        settlement_history=None if settlement is None else settlement.history,
    )


def _book_keys(
    accounts: tuple[AccountState | PaperAccountState, ...],
    reservations: tuple[ReservationView, ...],
    candidate: InstrumentKey | None,
) -> tuple[InstrumentKey, ...]:
    """The candidate and every instrument of the book: positions, working entries and
    reservations of every venue (P4:1124)."""
    keys: set[InstrumentKey] = set() if candidate is None else {candidate}
    for account in accounts:
        keys.update(row.key for row in account.positions)
        keys.update(row.key for row in account.working_entries)
    keys.update(row.key for row in reservations)
    return tuple(sorted(keys))


_InstrumentFacts = tuple[
    InstrumentRiskSpec | None,
    tuple[BracketTable, ...],
    FeeRates | None,
    MarketFacts | None,
    FundingSample | None,
]


class RiskCollector:
    """The production PreviewSource of the risk engine (engine.py:49-58; task R11-C5).

    One collection gathers the RiskInputs of the candidate AND of every instrument of the book
    (positions, working entries, reservations) from every connected venue, with their original
    source times (P4:1124; AMENDMENT 5 R11, P4:1602), the limit set (``assemble_limits``), the
    policy (``PolicyTerms``), Stage A (the injected producer, kept as NativeStageA) and the
    guard (``read_guard``). A venue without an account read contributes nothing: L0 applies
    rule MV-0 to what is there and no zero account is ever synthesized. The reservations are
    the stored ledger's views at the engine's stamp; a moved book is refused. A PAPER or
    SIMULATION policy carries the book's configured paper fee model (``_fee_model``).

    A reduction reads its own venue's account and nothing else: no stored state or ledger, no
    market, guard, limit, statistic or policy, so nothing those sources do can block it
    (INV-20; ``read_guard`` and ``assemble_limits`` are never called for it). Its moment is one
    read of the owned clock, or the unread moment 0 when the clock has no usable time.

    The decision moment of an entry is pinned ONCE, after every read (the guard and the
    candidate's leverage bound included): Stage A's own owned-clock reading when Stage A is
    collected (the engine binds the two), else one read of the owned ``DecisionClock``; the
    facts and the bound are judged at it. Source times are never restamped and host time is
    never read here.

    With more than one connected venue, an entry's packet carries the AGGREGATE scope of its
    book (``_aggregate_scope``): ``aggregate`` (the values of the aggregate keys,
    ``AggregatePolicy.from_values``; without them the entry is refused CollectorUnavailable),
    every connected venue (one whose account cannot be read stays named, so L0 refuses
    NTC.VENUE_STATE_UNKNOWN: what it holds is unknown), the stored state slots of the book (the
    engine binds its own) and ``aggregate_facts``. A reduction never carries it. A
    code of the limit composition (SYS.CLASS_VIOLATION, NTC.GUARD_UNAVAILABLE, CALC_FAILURE) is
    routed into the verdict through EvaluationPolicy.gate_codes, with the offline set as its
    carrier: a gate code closes the entry in L0 before any sizing, so the carrier never
    approves. The collector writes, reserves and sends nothing.
    """

    def __init__(  # noqa: PLR0913 - the injected read ports of one composition root
        self,
        repository: NativeRiskRepository,
        *,
        venues: Mapping[VenueId, VenueSources],
        operating: OperatingReader,
        clock: DecisionClock,
        terms: PolicyTerms,
        offline_limits: RiskLimitSet,
        guards: GuardSources | None = None,
        stage_a: Callable[[TradeIntent], NativeStageA] | None = None,
        outcomes: OutcomeReader | None = None,
        authorization: LiveAuthorizationSource | None = None,
        book_stage_a: Callable[[RiskBook], NativeStageA] | None = None,
        aggregate: AggregatePolicy | None = None,
        aggregate_facts: AggregateFactsReader | None = None,
        settlement: SettlementReader | None = None,
        native_paper: NativePaperReader | None = None,
        operating_guard: Callable[[OperatingReader], None] | None = None,
    ) -> None:
        """``book_stage_a`` retains the Stage A graph of a whole book (no candidate) for
        ``collect_book``; no producer is wired yet, so without one ``collect_book`` refuses.
        ``aggregate`` and ``aggregate_facts`` form the AGGREGATE scope (class docstring)."""
        if not is_native_repository(repository):
            raise TypeError("the collector reads one exact memory repository")
        if not all(
            _exact(venue, VenueId) and _exact(sources, VenueSources)
            for venue, sources in venues.items()
        ):
            raise TypeError("venues maps each VenueId to its exact VenueSources")
        if not (
            _serves(operating, OperatingReader)
            and _serves(clock, DecisionClock)
            and _exact(terms, PolicyTerms)
            and _exact(offline_limits, RiskLimitSet)
            and _optional(guards, GuardSources)
            and _callable_or_none(stage_a)
            and _callable_or_none(book_stage_a)
            and (outcomes is None or _serves(outcomes, OutcomeReader))
            and (authorization is None or _serves(authorization, LiveAuthorizationSource))
            and _optional(aggregate, AggregatePolicy)
            and (aggregate_facts is None or _serves(aggregate_facts, AggregateFactsReader))
            and (settlement is None or _serves(settlement, SettlementReader))
            and (native_paper is None or _serves(native_paper, NativePaperReader))
            and _callable_or_none(operating_guard)
        ):
            raise TypeError("the collector's ports are the read ports their slots name")
        self._repository = repository
        # The routing tie order of VenueId (Binance, then Bybit, then OKX).
        self._venues: Mapping[VenueId, VenueSources] = MappingProxyType(
            {venue: venues[venue] for venue in VenueId if venue in venues}
        )
        self._operating = operating
        self._operating_guard = operating_guard
        self._clock = clock
        self._terms = terms
        self._offline = offline_limits
        self._guards = GuardSources() if guards is None else guards
        self._stage_a = stage_a
        self._outcomes = outcomes
        self._authorization = authorization
        self._book_stage_a = book_stage_a
        self._aggregate = aggregate
        self._aggregate_facts = aggregate_facts
        self._settlement = settlement
        self._native_paper_reader = native_paper

    def settlement_view(self, book: RiskBook) -> SettlementSourceView | None:
        """Original FX view for KR12 notices even without a USD account; never an input grant."""
        view = None if self._settlement is None else self._settlement.settlement(book)
        _require(_optional(view, SettlementSourceView), "settlement source answered another type")
        return None if view is None else SettlementSourceView.model_validate(view.model_dump())

    async def collect(self, intent: TradeIntent, expected: AdmissionStamp) -> "PreviewPacket":
        """The packet of ``intent`` at the engine's stamp ``expected`` (engine.py:56)."""
        return await self._collect(intent, expected)

    async def collect_preview(
        self, intent: TradeIntent, expected: AdmissionStamp, *, offline_guard: GuardSelection
    ) -> "PreviewPacket":
        """An explicit offline dry-run guard, selected before limits and policy are composed.

        An actual reduction ignores this entry-only input completely (INV-20). Ordinary collect,
        executable evaluation and recheck retain their configured guard sources.
        """
        return await self._collect(intent, expected, offline_guard=offline_guard)

    async def _collect(
        self,
        intent: TradeIntent,
        expected: AdmissionStamp,
        *,
        offline_guard: GuardSelection | None = None,
    ) -> "PreviewPacket":
        from trader.risk.engine import PreviewPacket  # noqa: PLC0415 - the engine imports this module

        if type(intent) is not TradeIntent or type(expected) is not AdmissionStamp:
            raise TypeError("collect needs an exact TradeIntent and AdmissionStamp")
        book = intent.book
        # The intent's own venue first: classify_effect and a reduction read nothing else.
        venue = venue_of(intent.venue)
        projection = await self._capture_native_paper(book, expected)
        native = None if projection is None else projection.source
        native_accounts = None if projection is None else projection.accounts
        native_reservations = (
            () if projection is None else reservation_views(projection.reservation_ledger).views
        )
        own = (
            {venue: self._account(book, venue)}
            if native_accounts is None
            else {row.venue_id: row for row in native_accounts}
        )
        known = tuple(account for account in own.values() if account is not None)
        _require(
            native is None or offline_guard is None,
            "native PAPER same-cut collection cannot mix an offline guard",
        )
        view = _inputs(book, _UNREAD_MOMENT, known, native_reservations, _Read(), (), native)
        if classify_effect(intent, view) is IntentEffect.RISK_REDUCING:
            # INV-20 (P4:268): the position and reduce-only validity only. No stored state,
            # ledger, entry source or other venue is read (the engine checks its stamp itself:
            # engine.py _stamp and the root identity), and no clock state can refuse it.
            return PreviewPacket(
                intent=intent,
                expected=expected,
                inputs=_inputs(
                    book, self._reduction_moment(), known, native_reservations, _Read(), (), native
                ),
                limits=None,
                policy=None,
                derived=None,
                stage_a=None,
            )
        snapshot = self._snapshot(book, expected)
        preview_guard = (
            None if offline_guard is None else _offline_preview_read(offline_guard, book)
        )
        reservations = reservation_views(snapshot.ledger).views
        _require(
            native is None or reservations == native_reservations,
            "native PAPER financial and risk reservation cuts differ",
        )
        accounts = self._accounts(book, own) if native_accounts is None else native_accounts
        terms, guards = self._terms, self._guards
        read = await self._read(
            book, _book_keys(accounts, reservations, intent.instrument_key), accounts
        )
        scope = self._aggregate_scope(book, snapshot)
        fees = self._fee_model(book)
        virtual = guards.virtual or {}
        bounds = guards.virtual_leverage or {}
        guard = (
            preview_guard
            if preview_guard is not None
            else self._native_paper_guard(native, guards, terms, bounds)
            if native is not None
            else read_guard(
                book,
                live_ceilings=guards.live_ceilings,
                live_facts=guards.live_facts,
                virtual_guard=virtual.get(book),
                live_leverage=guards.live_leverage,
                virtual_leverage=bounds.get(book),
                canary_other_venues=terms.canary_other_venues,
            )
        )
        bound = guard.read_leverage(intent.instrument_key)
        stage_a = self._stage_a_of(intent)
        now = self._pin() if stage_a is None else stage_a.now_utc_ns
        selection = guard.select(now_utc_ns=now, max_age_ns=terms.max_guard_age_ns)
        venue_scope = RiskScope.of_venue(venue_of(intent.venue))
        state = next((item for item in snapshot.states if item.scope == venue_scope), None)
        composed = assemble_limits(book, self._offline, selection, state)
        codes: tuple[RiskCode, ...] = ()
        if isinstance(composed, RiskCode):
            limits, codes = self._offline, (composed,)
        else:
            limits = composed
        policy = terms.policy(
            funding=read.funding,
            reference_equity=self._reference(book, state),
            gate_codes=codes,
            ceiling=selection.ceiling,
            guard=selection.guard,
            guard_origin=selection.origin,
            guard_leverage=selection.judge_leverage(
                bound, intent.instrument_key, now_utc_ns=now, max_age_ns=terms.max_guard_age_ns
            ),
            paper_fee_selection=None if fees is None else fees[0],
            paper_fee_effective_at_utc_ns=None if fees is None else fees[1],
            book_terms=_collected_book_terms(terms, stage_a),
        )
        if not any(
            account.venue_id is VenueId.KRAKEN
            and any(pool.asset == "USD" for pool in account.pools)
            for account in accounts
        ):
            policy = replace(policy, settlement_limits=None, settlement_total_loss_fraction=None)
        mappings = () if stage_a is None else stage_a.mappings
        return PreviewPacket(
            intent=intent,
            expected=expected,
            inputs=_inputs(book, now, accounts, reservations, read, mappings, native),
            limits=limits,
            policy=policy,
            derived=None,
            stage_a=stage_a,
            aggregate=scope,
        )

    def _aggregate_scope(self, book: RiskBook, snapshot: BookSnapshot) -> AggregateContext | None:
        """The AGGREGATE scope of an entry of ``book`` (class docstring); None with one
        connected venue (the P4 answer, byte for byte).

        Raises:
            CollectorUnavailable: more than one connected venue without the aggregate keys (an
                entry is never decided on the VENUE layer alone while another venue is
                connected: fail closed), the facts reader answered another type, or the facts do
                not form a scope (a cleared venue that is not connected, a repeated holding).
        """
        if len(self._venues) <= 1:
            return None
        policy = self._aggregate
        if policy is None:
            raise CollectorUnavailable("more than one connected venue needs the aggregate keys")
        facts = self._aggregate_facts
        manual = () if facts is None else facts.manual(book)
        fast = None if facts is None else facts.fast_budget(book)
        cleared = () if facts is None else facts.pause_cleared(book)
        _require(
            type(manual) is tuple
            and all(type(item) is CoinHolding for item in manual)
            and _optional(fast, FastBudget)
            and type(cleared) is tuple,
            "an aggregate source answered another type",
        )
        try:
            return AggregateContext(
                policy=policy,
                venues=tuple(self._venues),
                states=snapshot.states,
                manual=manual,
                fast=fast,
                pause_cleared=cleared,
            )
        except (TypeError, ValueError) as exc:
            raise CollectorUnavailable("the AGGREGATE facts do not form a scope") from exc

    async def collect_book(
        self, book: RiskBook, expected: AdmissionStamp
    ) -> tuple[RiskInputs, BookTerms]:
        """The inputs of every instrument of ``book`` and the book terms (for Portfolio, C9).

        The reads of an entry without a candidate, guard or limits, then the statistics of an
        entry (G3): the stress move of each coin and side and the clusters at the method's
        ``cluster_rho`` (``_collected_book_terms``), from the Stage A graph of the whole book
        that ``book_stage_a`` retains after every other read. As on an entry, its own
        owned-clock reading pins the moment and its coin mappings name each instrument's coin;
        the configured terms give the ages only. No producer, an unavailable one, or a record
        or a graph of another method (L0 checks both on an entry: engine.py ``_derived``,
        risk_evaluate.py ``_statistics_context``) is refused (CollectorUnavailable): the
        configured or an empty set of statistics is never presented as the book's own. The
        ledger and the accounts are read at ``expected`` before the awaited reads; a book that
        moved during them is refused, so no older ledger is joined to later facts.
        """
        if type(book) is not RiskBook or type(expected) is not AdmissionStamp:
            raise TypeError("collect_book needs an exact RiskBook and AdmissionStamp")
        producer = self._book_stage_a
        if producer is None:
            raise CollectorUnavailable("no statistics source of the whole book")
        snapshot = self._snapshot(book, expected)
        reservations = reservation_views(snapshot.ledger).views
        native = await self._capture_native_paper(book, expected)
        if native is not None:
            _require(
                reservations == reservation_views(native.reservation_ledger).views,
                "native PAPER financial and risk reservation cuts differ",
            )
        accounts = self._accounts(book, {}) if native is None else native.accounts
        read = await self._read(book, _book_keys(accounts, reservations, None), accounts)
        try:
            stage_a = producer(book)
        except NativeStageAUnavailable as exc:
            raise CollectorUnavailable("the statistics of the book are unavailable") from exc
        current = self._repository.read(book)
        _require(
            current is not None and current.stamp == expected,
            "the book moved during the collection",
        )
        _require(type(stage_a) is NativeStageA, "Stage A answered another type")
        _require(stage_a.method == self._terms.method, "the statistics are of another method")
        _require(
            stage_a.derived.cvar_model.method == self._terms.method,
            "the statistics graph is of another method",
        )
        inputs = _inputs(
            book,
            stage_a.now_utc_ns,
            accounts,
            reservations,
            read,
            stage_a.mappings,
            None if native is None else native.source,
        )
        return inputs, _collected_book_terms(self._terms, stage_a)

    async def _capture_native_paper(
        self, book: RiskBook, expected: AdmissionStamp
    ) -> PaperNativeProjection | None:
        if book is not RiskBook.PAPER:
            return None
        from trader.risk.native_paper import NativePaperRiskRepository  # noqa: PLC0415 -- Exact same original paper.db owner, no generic async reader.
        from trader_domain.paper_financial import (  # noqa: PLC0415 - pure late source dependency
            native_paper_projection,
        )

        if type(self._repository) is NativePaperRiskRepository:
            repository = self._repository
            source = await repository.capture_source_async(expected)
            _require(self._repository is repository, "native PAPER collector owner changed")
            current = repository.read(book)
            _require(
                current is not None and current.stamp == expected,
                "native PAPER book moved during source capture",
            )
            projection = native_paper_projection(source)
        else:
            # Original V1 reader branch is synchronous and unchanged. It does
            # not acquire the new native service worker or a donated cut.
            if self._native_paper_reader is None:
                return None
            projection = native_paper_projection(self._native_paper_reader.capture_source())
        _require(
            {row.venue_id for row in projection.accounts} <= set(self._venues),
            "native PAPER source lacks configured venue read ports",
        )
        return projection

    @staticmethod
    def _native_paper_guard(
        native: NativePaperDataSource,
        guards: GuardSources,
        terms: PolicyTerms,
        bounds: Mapping[RiskBook, LeverageBoundSource],
    ) -> GuardRead:
        from trader_domain.paper_financial import (  # noqa: PLC0415 - pure late source dependency
            native_paper_projection,
        )

        projection = native_paper_projection(native)
        canary = None if guards.live_facts is None else _last_canary(guards.live_facts)
        native_facts = native_paper_guard_facts(native, canary)
        native_guard_record(native_facts)
        return GuardRead(
            book=RiskBook.PAPER,
            ceiling=projection.policy.ceilings,
            facts=native_facts,
            origin=GuardOrigin(
                book=RiskBook.PAPER,
                source=GuardSource.VIRTUAL_ACCOUNT,
                virtual_account_hash=native_facts.virtual_account_hash,
                canary_source=CanarySource.UNAVAILABLE
                if canary is None
                else CanarySource.SBOX_LAST,
                canary_other_venues=None if canary is None else terms.canary_other_venues,
            ),
            leverage=bounds.get(RiskBook.PAPER),
            note="native PAPER same-cut GR1",
            reason="",
        )

    def _snapshot(self, book: RiskBook, expected: AdmissionStamp) -> BookSnapshot:
        snapshot = self._repository.read(book)
        if snapshot is None or snapshot.stamp != expected or expected.book is not book:
            raise CollectorUnavailable("the book moved since its stamp")
        return snapshot

    def _account(self, book: RiskBook, venue: VenueId) -> AccountState | PaperAccountState | None:
        """The legacy per-venue account; native PAPER is captured once as a complete source.

        None for a venue that is not connected or whose legacy account cannot be read
        (MV-0: unknown, never a synthesized zero account). A native account cannot
        enter through this legacy slot without its complete same-cut originals.
        """
        sources = self._venues.get(venue)
        account = None if sources is None else sources.account.account(book, venue)
        _require(
            account is None or (type(account) is AccountState and account.venue_id is venue),
            "an account reader answered another venue",
        )
        return account

    def _accounts(
        self, book: RiskBook, known: Mapping[VenueId, AccountState | PaperAccountState | None]
    ) -> tuple[AccountState | PaperAccountState, ...]:
        """Every connected venue's account in VenueId order, reusing the reads in ``known``."""
        found = (
            known[venue] if venue in known else self._account(book, venue) for venue in self._venues
        )
        return tuple(account for account in found if account is not None)

    def _pin(self) -> int:
        now = self._clock.now_utc_ns()
        if type(now) is not int or now < 0:
            raise CollectorUnavailable("no owned exchange-corrected moment")
        return now

    def _reduction_moment(self) -> int:
        """One read of the owned clock, or the unread moment when it has no usable time: L0
        decides a reduction from the position alone and reads no moment (risk_evaluate.py
        evaluate), so an unusable clock never refuses it (INV-20)."""
        now = self._clock.now_utc_ns()
        return now if type(now) is int and now >= 0 else _UNREAD_MOMENT

    def _fee_model(self, book: RiskBook) -> tuple[PaperFeeSelection, int] | None:  # noqa: PLR0911 -- Preserve the original legacy reader and add its explicit native branch.
        """The configured paper fee model of a virtual book (P4:1334): the selection its ACTIVE
        paper configuration activated and that activation's original time, which every
        configured FeeRates row carries (``PaperConfigurationOwner.fee_rates``). L0's
        model_fees_match checks each collected fee row against it, and the commit of a PAPER or
        SIMULATION increase requires it (memory_store.py). None on LIVE and BACKTEST, and for a
        book without an ACTIVE configuration, whose configured fee rows are unknown too."""
        if book not in (RiskBook.PAPER, RiskBook.SIMULATION):
            return None
        owner = self._repository.paper_configuration(book)
        if owner is None:
            return None
        if type(owner) is NativePaperConfigurationOwner:
            native = owner.capture()
            native_activation = native.activation
            if (
                type(native) is not NativePaperConfigView
                or native.book is not book
                or native.availability is not PaperConfigAvailability.ACTIVE
                or type(native_activation) is not NativePaperConfigActivation
            ):
                return None
            return native_activation.selection, native_activation.final_time.activation_utc_ns
        try:
            view = owner.capture()
        except PaperConfigurationUnavailable:
            return None
        if (
            type(view) is not PaperConfigView
            or view.book is not book
            or view.availability is not PaperConfigAvailability.ACTIVE
        ):
            return None
        activation = view.activation
        if type(activation) is not PaperConfigActivation:
            return None
        return activation.payload.selection, activation.final_time.activation_utc_ns

    def _stage_a_of(self, intent: TradeIntent) -> NativeStageA | None:
        producer = self._stage_a
        if producer is None:
            return None
        try:
            retained = producer(intent)
        except NativeStageAUnavailable:
            return None
        _require(type(retained) is NativeStageA, "Stage A answered another type")
        return retained

    def _reference(self, book: RiskBook, state: RiskState | None) -> Decimal | None:
        """F-R7-3: the virtual starting equity of an ephemeral book, else the stored state's
        reference capital, else unknown."""
        owner = self._repository.virtual_account(book)
        receipt = None if owner is None else owner.capture()
        if receipt is not None:
            return receipt.genesis.starting_equity_usd
        return None if state is None else state.ledger.reference_capital

    def _venue_facts(
        self,
        live: bool,  # noqa: FBT001 - the LIVE switch of one read
    ) -> tuple[
        tuple[VenueOperatingFacts, ...],
        tuple[VenueActivationFacts, ...],
        tuple[VenueAuthorization, ...],
    ]:
        """Each venue's operating facts; on LIVE also its activation and authorization (the
        LIVE switches, which non-live books never read)."""
        operating: list[VenueOperatingFacts] = []
        activations: list[VenueActivationFacts] = []
        authorizations: list[VenueAuthorization] = []
        source = self._authorization
        for venue, sources in self._venues.items():
            facts = sources.status.operating(venue)
            activation = sources.status.activation(venue) if live else None
            authorization = (
                source.venue_authorization(venue) if live and source is not None else None
            )
            _require(
                all(
                    value is None or (type(value) is kind and value.venue_id is venue)
                    for value, kind in (
                        (facts, VenueOperatingFacts),
                        (activation, VenueActivationFacts),
                        (authorization, VenueAuthorization),
                    )
                ),
                "a venue source answered another venue",
            )
            if facts is not None:
                operating.append(facts)
            if activation is not None:
                activations.append(activation)
            if authorization is not None:
                authorizations.append(authorization)
        return tuple(operating), tuple(activations), tuple(authorizations)

    async def _read(
        self,
        book: RiskBook,
        keys: tuple[InstrumentKey, ...],
        accounts: tuple[AccountState | PaperAccountState, ...],
    ) -> _Read:
        live = book is RiskBook.LIVE
        operating, activations, authorizations = self._venue_facts(live)
        parts = [await self._instrument(key) for key in keys]
        if self._operating_guard is not None:
            self._operating_guard(self._operating)
        global_facts = self._operating.operating()
        if self._operating_guard is not None:
            self._operating_guard(self._operating)
        quality = self._operating.global_quality()
        outcomes = () if self._outcomes is None else tuple(self._outcomes.outcomes(book))
        source = self._authorization
        consent = source.live_authorization() if live and source is not None else None
        # Entry packets without an actual USD pool retain their old read dependencies.
        # The separate settlement observer explicitly reads FX for no-key notices.
        needs_fx = any(
            account.venue_id is VenueId.KRAKEN
            and any(pool.asset == "USD" for pool in account.pools)
            for account in accounts
        )
        settlement = self.settlement_view(book) if needs_fx else None
        _require(
            _optional(global_facts, OperatingFacts)
            and _optional(quality, GlobalQuality)
            and _optional(consent, LiveAuthorization)
            and all(type(item) is TradeOutcome for item in outcomes),
            "a global source answered another type",
        )
        _require(
            _optional(settlement, SettlementSourceView), "settlement source answered another type"
        )
        return _Read(
            venue_operating=operating,
            activations=activations,
            authorizations=authorizations,
            instruments=tuple(part[0] for part in parts if part[0] is not None),
            brackets=tuple(table for part in parts for table in part[1]),
            fees=tuple(part[2] for part in parts if part[2] is not None),
            markets=tuple(part[3] for part in parts if part[3] is not None),
            funding=tuple(part[4] for part in parts if part[4] is not None),
            settlement=settlement,
            settlement_limits=self._terms.settlement_limits,
            operating=global_facts,
            quality=quality,
            outcomes=outcomes,
            live_authorization=consent,
        )

    async def _instrument(self, key: InstrumentKey) -> _InstrumentFacts:
        """Every fact of one instrument from its own venue's ports, each checked to name it."""
        sources = self._venues.get(venue_of(key.segment))
        if sources is None:
            return None, (), None, None, None  # a venue that is not connected: unknown
        spec = sources.instruments.instrument(key)
        tables = tuple(sources.brackets.bracket_tables(key))
        fees = sources.fees.fee_rates(key)
        funding = sources.funding.funding(key)
        _require(
            _of_key(spec, InstrumentRiskSpec, key)
            and all(type(table) is BracketTable and table.key == key for table in tables)
            and _of_key(fees, FeeRates, key)
            and _of_key(funding, FundingSample, key),
            "a port answered another instrument",
        )
        if type(sources.quotes) is NativeMarketQuotes:
            quote_owner = sources.quotes
            refresh = _native_market_quote_operation(self._repository, quote_owner, "refresh")
            await refresh(quote_owner, key)
            quote_operation = _native_market_quote_operation(self._repository, quote_owner, "quote")
            quote = quote_operation(quote_owner, key)
        else:
            quote = sources.quotes.quote(key)
        if quote is None:
            return spec, tables, fees, None, funding  # no verdict: the market is unknown
        _require(type(quote) is MarketQuote and quote.quality.key == key, "a quote of another key")
        depth = await sources.depth.depth(key)
        series = sources.candles.completeness(key, Timeframe.H1)
        sessions, sessions_at = None, None
        if spec is not None and spec.session_group is not SessionGroup.NONE:
            sessions = sources.sessions.segments(spec.session_group)
            sessions_at = sources.sessions.as_of_utc_ns()
            if sessions is None or sessions_at is None:
                sessions, sessions_at = None, None
        integrity = None if sources.integrity is None else sources.integrity.integrity(key)
        _require(
            _optional(depth, DepthSample)
            and _optional(series, SeriesCompleteness)
            and _optional(integrity, IntegrityFact)
            and (series is None or series.timeframe is Timeframe.H1),
            "a market port answered another type",
        )
        market = MarketFacts(
            symbol=key.symbol,
            venue=key.segment,
            mark=quote.mark,
            last_price=quote.last_price,
            last_price_as_of_utc_ns=quote.last_price_as_of_utc_ns,
            quality=quote.quality,
            liquidity=LiquidityFacts(
                symbol=key.symbol,
                source=quote.source,
                volume=quote.volume,
                top=quote.top,
                depth=depth,
                impact=quote.impact,
            ),
            series=series,
            sessions=sessions,
            sessions_as_of_utc_ns=sessions_at,
            integrity=integrity,
        )
        return spec, tables, fees, market, funding


# --- pure projections of the owned sources into the read ports -------------------------------


class OwnedInstruments:
    """InstrumentSource over the repository's owned native risk listings (market_source.py:323).

    The answer is the retained native filter row of the key's listing segment, copied, with
    its original HOST_UTC_UNMAPPED time (never restamped). A segment whose private RISK_LISTING
    scope is closed (a refresh in flight or failed) answers None, unlike the historical
    ``capture_risk_listing``; so does a segment of another venue (the native source is Binance
    only). VirtualAccount (an AccountReader) and PaperConfigurationOwner.fee_rates (a
    FeeSource) are the other owned projections; they serve their ports as they are.
    """

    def __init__(self, controller: OwnedMarketController) -> None:
        if type(controller) is not OwnedMarketController:
            raise TypeError("the repository's own market controller is required")
        self._controller = controller

    def instrument(self, key: InstrumentKey) -> InstrumentRiskSpec | None:
        """The retained filters of ``key``, or None (unknown)."""
        if type(key) is not InstrumentKey:
            raise TypeError("an exact InstrumentKey is required")
        if venue_of(key.segment) is not VenueId.BINANCE:
            return None
        market = self._controller._capture().market  # noqa: SLF001 - same-root owned projection
        if market is None or _market_blocked(
            market, _SourceFamily.RISK_LISTING, (key.segment.value,)
        ):
            return None
        owned = market.observations.risk_listings.get(key.segment)
        if owned is None:
            return None
        return _copy_market_value(owned, OwnedRiskListing).listing.spec(key.symbol)


class SyntheticBrackets:
    """BracketReader of the virtual books: the synthetic paper table of each instrument's
    family (D-11). The table carries no time, and L0 admits it on BACKTEST, SIMULATION and
    PAPER only (``bracket_admissible``), so it never sizes LIVE."""

    def __init__(self, instruments: InstrumentSource) -> None:
        if not isinstance(instruments, InstrumentSource):
            raise TypeError("an InstrumentSource names each instrument's family")
        self._instruments = instruments

    def bracket_tables(self, key: InstrumentKey) -> tuple[BracketTable, ...]:
        """The synthetic table of ``key``'s family, or none when the instrument is unknown."""
        spec = self._instruments.instrument(key)
        if spec is None:
            return ()
        table = synthetic_paper_table(key, spec.family)
        return () if table is None else (table,)


class RepositoryClock:
    """DecisionClock over the repository's owned clock: one bracket read of its fixed clock,
    projected through the root's own Binance offsets, the same corrected point the ephemeral
    account read is stamped with (DECISION D3). None when no stable corrected observation
    exists; uncorrected host time is never an answer."""

    def __init__(self, repository: NativeRiskRepository) -> None:
        if not is_native_repository(repository):
            raise TypeError("the repository's own clock is required")
        self._repository = repository
        self._clock = repository._clock_controller._clock  # noqa: SLF001 - fixed native owner

    def now_utc_ns(self) -> int | None:
        """The owned exchange-corrected time now, or None."""
        root = self._repository._capture_root()  # noqa: SLF001 - pointer capture only
        try:
            return _owned_reading(root, self._clock)[3]
        except VirtualGenesisUnavailable:
            return None


# Original operations frozen at defining-module completion for native PAPER profile DATA.
# No constructor, read, dispatch or authority is created by these references.
_PAPER_PROFILE_INSTRUMENT = OwnedInstruments.instrument

# Original decision-clock metadata, not a new clock or a permission producer.
_NATIVE_REPOSITORY_CLOCK_CLASS = RepositoryClock
_NATIVE_REPOSITORY_CLOCK_LAYOUT = tuple(
    (base, tuple(vars(base).items())) for base in RepositoryClock.__mro__
)
_NATIVE_REPOSITORY_CLOCK_METHODS = tuple(
    (name, method, method.__code__, method.__globals__)
    for name, method in (
        ("__init__", RepositoryClock.__init__),
        ("now_utc_ns", RepositoryClock.now_utc_ns),
    )
)


class NativeQuoteUnavailableError(RuntimeError):
    """An original native public quote dependency is unavailable or changed."""


class NativeQuoteInputs(Protocol):
    """Only public quote DATA and borrowed-read retirement; never entry permission."""

    _source: object
    _hub: object
    _repository: NativeRiskRepository
    _clock: Clock
    _corrected: RepositoryClock
    _cache: dict[str, HubQuoteStatistics24hRead]
    _tickets: dict[str, int]
    _refresh_sequence: int
    _pending: dict[asyncio.Future[None], asyncio.Task[object]]
    _closed: bool

    def __init__(
        self,
        source: object,
        hub: object | None,
        repository: NativeRiskRepository,
        clock: Clock,
    ) -> None: ...
    async def refresh(self, key: InstrumentKey) -> None: ...
    def quote(self, key: InstrumentKey) -> MarketQuote | None: ...
    def revoke(self) -> None: ...
    async def quiesce(self) -> None: ...


class _NativeQuoteConstructor(Protocol):
    def __call__(
        self,
        source: object,
        hub: object | None,
        repository: NativeRiskRepository,
        clock: Clock,
    ) -> NativeQuoteInputs: ...


def _native_quote_defined_function(candidate: object) -> FunctionType:
    """Type-check only the defining completion's newly created Python functions."""
    if type(candidate) is not FunctionType:
        raise NativeQuoteUnavailableError("NATIVE_QUOTES_ORIGINAL_CALLBACK_REQUIRED")
    return candidate


def _native_quote_view_callbacks(
    validate: FunctionType,
    defined: Callable[[object], FunctionType] = _native_quote_defined_function,
) -> tuple[FunctionType, ...]:
    raw_type, raw_vars, raw_get = type, vars, object.__getattribute__
    function_kind, property_kind = FunctionType, property
    error = NativeQuoteUnavailableError

    def view(self: NativeQuoteInputs, reading: HubQuoteStatistics24hRead) -> object:
        validate(self, reading)
        selected = raw_vars(raw_type(self._hub)).get("view")
        if raw_type(selected) is not property_kind or raw_type(selected.fget) is not function_kind:
            raise error("NATIVE_QUOTES_ORIGINAL_CALLBACK_REQUIRED")
        result: object = selected.fget(self._hub)
        return result

    def symbol(
        self: NativeQuoteInputs, actual_view: object, name: str, reading: HubQuoteStatistics24hRead
    ) -> object:
        validate(self, reading)
        if raw_get(self._hub, "__dict__").get("_view") is not actual_view:
            raise error("NATIVE_QUOTES_OWNER_CHANGED")
        selected = raw_vars(raw_type(actual_view)).get("symbol")
        if raw_type(selected) is not function_kind:
            raise error("NATIVE_QUOTES_ORIGINAL_CALLBACK_REQUIRED")
        result: object = selected(actual_view, name)
        return result

    def verdict(
        self: NativeQuoteInputs, actual_view: object, name: str, reading: HubQuoteStatistics24hRead
    ) -> object:
        validate(self, reading)
        if raw_get(self._hub, "__dict__").get("_view") is not actual_view:
            raise error("NATIVE_QUOTES_OWNER_CHANGED")
        selected = raw_vars(raw_type(actual_view)).get("verdict")
        if raw_type(selected) is not function_kind:
            raise error("NATIVE_QUOTES_ORIGINAL_CALLBACK_REQUIRED")
        result: object = selected(actual_view, name)
        return result

    return tuple(defined(fn) for fn in (view, symbol, verdict))


def _native_quote_source_callbacks(
    originals: FunctionType,
    defined: Callable[[object], FunctionType] = _native_quote_defined_function,
    views: Callable[[FunctionType], tuple[FunctionType, ...]] = _native_quote_view_callbacks,
) -> tuple[FunctionType, ...]:
    async def read(self: NativeQuoteInputs, name: str) -> HubQuoteStatistics24hRead:
        operation = originals(self._repository, self, "refresh")
        result: HubQuoteStatistics24hRead = await operation(self._source, name)
        return result

    def validate(self: NativeQuoteInputs, reading: HubQuoteStatistics24hRead) -> None:
        operation = originals(self._repository, self, "quote")
        operation(self._source, reading)

    return (defined(read), defined(validate), *views(defined(validate)))


def _native_quote_sources(
    defined: Callable[[object], FunctionType] = _native_quote_defined_function,
    callbacks: Callable[[FunctionType], tuple[FunctionType, ...]] = _native_quote_source_callbacks,
) -> tuple[FunctionType, ...]:
    function_kind = FunctionType
    error = NativeQuoteUnavailableError
    clock_kind = _NATIVE_REPOSITORY_CLOCK_CLASS
    utc = vars(clock_kind)["now_utc_ns"]

    def originals(repository: NativeRiskRepository, self: object, name: str) -> FunctionType:
        # The genuine Native->Store->issued Source chain authenticates the
        # lower defining self BEFORE it selects any caller fields/callbacks.
        selected = _native_quote_consumer_operation(repository, self, name)
        if type(selected) is not function_kind:
            raise error("NATIVE_QUOTES_ORIGINAL_CALLBACK_REQUIRED")
        return selected

    read, validate, view, symbol, verdict = callbacks(defined(originals))
    if type(utc) is not function_kind:
        raise error("NATIVE_QUOTES_ORIGINAL_CALLBACK_REQUIRED")
    return tuple(defined(fn) for fn in (originals, read, validate, view, symbol, verdict, utc))


def _native_quote_initializer(
    originals: FunctionType,
    defined: Callable[[object], FunctionType] = _native_quote_defined_function,
) -> FunctionType:
    corrected_kind = RepositoryClock

    def initialize(
        self: NativeQuoteInputs,
        source: object,
        hub: object | None,
        repository: NativeRiskRepository,
        clock: Clock,
    ) -> None:
        originals(repository, (source, hub, repository, clock), "quote")
        if hub is None:
            hub = object.__getattribute__(source, "__dict__").get("_hub")
        self._source, self._hub, self._repository, self._clock = source, hub, repository, clock
        self._corrected = corrected_kind(repository)
        self._cache = {}
        self._tickets = {}
        self._refresh_sequence = 0
        self._pending = {}
        self._closed = False

    return defined(initialize)


def _native_quote_refresher(
    current: FunctionType,
    read: FunctionType,
    validate: FunctionType,
    defined: Callable[[object], FunctionType] = _native_quote_defined_function,
) -> FunctionType:
    raw_type, every, paired = type, all, zip
    key_kind, segment = InstrumentKey, ContractVenue.USD_M
    error, loop, active_task = (
        NativeQuoteUnavailableError,
        asyncio.get_running_loop,
        asyncio.current_task,
    )

    async def refresh(self: NativeQuoteInputs, key: InstrumentKey) -> None:
        if current(self, allow_closed=False) is None:
            raise error("NATIVE_QUOTES_NATIVE_SOURCE_UNAVAILABLE")
        if raw_type(key) is not key_kind:
            raise error("NATIVE_QUOTES_INSTRUMENT_REQUIRED")
        if key.segment is not segment:
            return
        name = key.symbol
        tickets, cache = self._tickets, self._cache
        self._refresh_sequence += 1
        ticket = self._refresh_sequence
        tickets[name] = ticket
        cache.pop(name, None)
        pending = self._pending
        completed = loop().create_future()
        task = active_task()
        if task is None:
            raise error("NATIVE_QUOTES_ACTUAL_ASYNC_TASK_REQUIRED")
        pending[completed] = task
        check = current
        expected = (
            check.__code__,
            check.__globals__,
            check.__closure__,
            tuple(cell.cell_contents for cell in check.__closure__ or ()),
            check.__defaults__,
            check.__kwdefaults__,
        )
        try:
            reading = await read(self, name)
            if (
                check.__code__ is not expected[0]
                or check.__globals__ is not expected[1]
                or check.__closure__ is not expected[2]
                or not every(
                    cell.cell_contents is value
                    for cell, value in paired(check.__closure__ or (), expected[3], strict=True)
                )
                or check.__defaults__ is not expected[4]
                or check.__kwdefaults__ is not expected[5]
            ):
                raise error("NATIVE_QUOTES_ORIGINAL_CHECK_REQUIRED")
            if check(self, allow_closed=False) is None:
                raise error("NATIVE_QUOTES_NATIVE_SOURCE_UNAVAILABLE")
            validate(self, reading)
            if tickets.get(name) != ticket:
                raise error("NATIVE_QUOTES_REFRESH_SUPERSEDED")
            statistics = reading.observation.statistics
            if statistics.symbol != name or statistics.venue is not key.segment:
                raise error("NATIVE_QUOTES_INSTRUMENT_CHANGED")
            cache[name] = reading
        finally:
            pending.pop(completed, None)
            if tickets.get(name) == ticket:
                tickets.pop(name, None)
            if not completed.done():
                completed.set_result(None)

    return defined(refresh)


def _native_quote_reader(
    current: FunctionType,
    validate: FunctionType,
    view: FunctionType,
    symbol: FunctionType,
    verdict: FunctionType,
    utc: FunctionType,
    defined: Callable[[object], FunctionType] = _native_quote_defined_function,
) -> FunctionType:
    raw_type, key_kind, segment = type, InstrumentKey, ContractVenue.USD_M
    factor = NS_PER_MS
    quote_kind, mark_kind, volume_kind, top_kind = MarketQuote, MarkSample, VolumeSample, TopSample
    quality_of, liquidity_source = SymbolQuality.of, LiquiditySource.MARKET_VIEW

    def receipt_utc(now: int, after: int, received: int | None) -> int | None:
        # The owned reading occurs no later than `after`: this is conservative,
        # never a fresh-now timestamp or a younger receipt than the actual one.
        if received is None or received < 0 or received > after:
            return None
        converted = now - (after - received)
        return None if converted < 0 else converted

    def quote(self: NativeQuoteInputs, key: InstrumentKey) -> MarketQuote | None:
        if (
            current(self, allow_closed=False) is None
            or raw_type(key) is not key_kind
            or key.segment is not segment
        ):
            return None
        reading = self._cache.get(key.symbol)
        if reading is None:
            return None
        validate(self, reading)
        before = self._clock.monotonic_ns()
        now = utc(self._corrected)
        after = self._clock.monotonic_ns()
        statistics = reading.observation.statistics
        at = statistics.close_ms * factor
        if (
            now is None
            or after < before
            or reading.completed_mono_ns > before
            or statistics.symbol != key.symbol
            or statistics.venue is not key.segment
            or at > now
        ):
            return None
        actual_view = view(self, reading)
        snapshot = symbol(self, actual_view, key.symbol, reading)
        quality = verdict(self, actual_view, key.symbol, reading)
        if (
            snapshot is None
            or snapshot.record.venue is not key.segment
            or snapshot.record.symbol != key.symbol
        ):
            return None
        quality_at = receipt_utc(now, after, quality.as_of_mono_ns)
        if quality_at is None:
            return None
        mark_at = receipt_utc(now, after, snapshot.mark_received_mono_ns)
        top_at = receipt_utc(now, after, snapshot.top_received_mono_ns)
        mark, top = snapshot.mark, snapshot.top
        return quote_kind(
            mark=None
            if mark is None or mark_at is None
            else mark_kind(
                mark_price=mark.mark,
                index_price=mark.index,
                funding_rate=mark.funding_rate,
                next_funding_ms=mark.next_funding_ms,
                as_of_utc_ns=mark_at,
            ),
            last_price=statistics.last_price,
            last_price_as_of_utc_ns=at,
            quality=quality_of(quality, venue=key.segment, as_of_utc_ns=quality_at),
            source=liquidity_source,
            volume=volume_kind(quote_volume_24h=statistics.quote_volume, as_of_utc_ns=at),
            top=None
            if top is None or top_at is None
            else top_kind(best_bid=top.bid, best_ask=top.ask, as_of_utc_ns=top_at),
            impact=None,
        )

    return defined(quote)


def _native_quote_retirement(
    current: FunctionType,
    defined: Callable[[object], FunctionType] = _native_quote_defined_function,
) -> tuple[FunctionType, FunctionType]:
    shield, gather, tuple_of = asyncio.shield, asyncio.gather, tuple

    def revoke(self: NativeQuoteInputs) -> None:
        current(self, allow_closed=True)
        self._closed = True
        self._cache.clear()

    async def quiesce(self: NativeQuoteInputs) -> None:
        current(self, allow_closed=True)
        self._closed = True
        self._cache.clear()
        pending = tuple_of(self._pending)
        if pending:
            await shield(gather(*pending))
        current(self, allow_closed=True)

    return defined(revoke), defined(quiesce)


def _native_quote_selector(
    current: FunctionType,
    current_role: tuple[object, ...],
    kind: type[NativeQuoteInputs],
    defined: Callable[[object], FunctionType] = _native_quote_defined_function,
) -> FunctionType:
    raw_type, raw_vars, every, paired, function_kind = type, vars, all, zip, FunctionType
    error = NativeQuoteUnavailableError

    def operation(
        repository: NativeRiskRepository | None, self: NativeQuoteInputs, name: str
    ) -> FunctionType:
        if raw_type(name) is not str:
            raise error("NATIVE_QUOTES_UNKNOWN_OPERATION")
        if name not in ("revoke", "quiesce"):
            if repository is None:
                raise error("NATIVE_QUOTES_ORIGINAL_REPOSITORY_REQUIRED")
            _native_quote_consumer_operation(repository, self, name)
        if (
            current.__code__ is not current_role[0]
            or current.__globals__ is not current_role[1]
            or current.__closure__ is not current_role[2]
            or not every(
                cell.cell_contents is value
                for cell, value in paired(current.__closure__ or (), current_role[3], strict=True)
            )
            or current.__defaults__ is not current_role[4]
            or current.__kwdefaults__ is not current_role[5]
        ):
            raise error("NATIVE_QUOTES_ORIGINAL_CHECK_REQUIRED")
        current(self, allow_closed=name in ("revoke", "quiesce"))
        if name not in ("refresh", "quote", "revoke", "quiesce"):
            raise error("NATIVE_QUOTES_UNKNOWN_OPERATION")
        selected: object = raw_vars(kind)[name]
        if raw_type(selected) is not function_kind:
            raise error("NATIVE_QUOTES_ORIGINAL_CALLBACK_REQUIRED")
        return selected

    return defined(operation)


def _native_quote_constructor(
    kind: type[NativeQuoteInputs],
    originals: FunctionType,
    defined: Callable[[object], FunctionType] = _native_quote_defined_function,
) -> FunctionType:
    raw_vars, every, paired, size = vars, all, zip, len
    error, function_kind = NativeQuoteUnavailableError, FunctionType
    methods = tuple(
        raw_vars(kind)[name] for name in ("__init__", "refresh", "quote", "revoke", "quiesce")
    )
    functions = (
        originals,
        *methods,
        *(
            cell.cell_contents
            for method in methods
            for cell in method.__closure__ or ()
            if type(cell.cell_contents) is function_kind
        ),
    )
    layout, mro = tuple(raw_vars(kind).items()), kind.__mro__
    roles = tuple(
        (
            fn,
            fn.__code__,
            fn.__globals__,
            fn.__closure__,
            tuple(cell.cell_contents for cell in fn.__closure__ or ()),
            fn.__defaults__,
            fn.__kwdefaults__,
        )
        for fn in functions
    )

    def construct(
        source: object,
        hub: object | None,
        repository: NativeRiskRepository,
        clock: Clock,
    ) -> NativeQuoteInputs:
        originals(repository, (source, hub, repository, clock), "quote")
        if (
            kind.__mro__ != mro
            or size(raw_vars(kind)) != size(layout)
            or not every(raw_vars(kind).get(name) is value for name, value in layout)
            or not every(
                fn.__code__ is code
                and fn.__globals__ is home
                and fn.__closure__ is cells
                and size(fn.__closure__ or ()) == size(values)
                and every(
                    cell.cell_contents is value
                    for cell, value in paired(fn.__closure__ or (), values, strict=True)
                )
                and fn.__defaults__ is defaults
                and fn.__kwdefaults__ is keywords
                for fn, code, home, cells, values, defaults, keywords in roles
            )
        ):
            raise error("NATIVE_QUOTES_ORIGINAL_CALLBACK_REQUIRED")
        originals(repository, (source, hub, repository, clock), "quote")
        return kind(source, hub, repository, clock)

    return defined(construct)


def _native_quote_exports(
    kind: type[NativeQuoteInputs],
    current: FunctionType,
    current_role: tuple[object, ...],
    originals: FunctionType,
    constructing: Callable[..., FunctionType] = _native_quote_constructor,
    selecting: Callable[..., FunctionType] = _native_quote_selector,
) -> tuple[FunctionType, FunctionType]:
    """Complete the two fixed exports; builders are not live runtime dispatchers."""
    select = selecting(current, current_role, kind)
    return constructing(kind, originals), select


def _complete_native_market_quotes(
    capture: Callable[[], tuple[FunctionType, ...]] = _native_quote_sources,
    initializing: Callable[[FunctionType], FunctionType] = _native_quote_initializer,
    refreshing: Callable[
        [FunctionType, FunctionType, FunctionType], FunctionType
    ] = _native_quote_refresher,
    quoting: Callable[..., FunctionType] = _native_quote_reader,
    retiring: Callable[
        [FunctionType], tuple[FunctionType, FunctionType]
    ] = _native_quote_retirement,
    exporting: Callable[..., tuple[FunctionType, FunctionType]] = _native_quote_exports,
    defining: Callable[[object], FunctionType] = _native_quote_defined_function,
) -> tuple[
    type[NativeQuoteInputs],
    _NativeQuoteConstructor,
    Callable[[NativeRiskRepository | None, NativeQuoteInputs, str], FunctionType],
]:
    raw_type, raw_vars, every, paired, size = type, vars, all, zip, len
    error = NativeQuoteUnavailableError
    originals, read, validate, view, symbol, verdict, utc = capture()
    initialize = initializing(originals)

    class NativeMarketQuotes:
        """Actual Hub snapshot DATA, in the instrument's original quote currency.

        closeTime is the exchange rolling-window end. The reported price does
        not assert that a trade occurred at closeTime. Receipt ages retain the
        actual Hub monotonic observations and the owned corrected UTC bracket.
        """

        __slotnames__: ClassVar[list[str]]
        _source: object
        _hub: object
        _repository: NativeRiskRepository
        _clock: Clock
        _corrected: RepositoryClock
        _cache: dict[str, HubQuoteStatistics24hRead]
        _tickets: dict[str, int]
        _refresh_sequence: int
        _pending: dict[asyncio.Future[None], asyncio.Task[object]]
        _closed: bool

        __slots__ = (
            "_cache",
            "_clock",
            "_closed",
            "_corrected",
            "_hub",
            "_pending",
            "_refresh_sequence",
            "_repository",
            "_source",
            "_tickets",
        )

        def __init__(
            self,
            source: object,
            hub: object | None,
            repository: NativeRiskRepository,
            clock: Clock,
        ) -> None:
            initialize(self, source, hub, repository, clock)

        async def refresh(self, key: InstrumentKey) -> None:
            current(self, allow_closed=False)
            await refresh(self, key)

        def quote(self, key: InstrumentKey) -> MarketQuote | None:
            current(self, allow_closed=False)
            result: MarketQuote | None = quote(self, key)
            return result

        def revoke(self) -> None:
            revoke(self)

        async def quiesce(self) -> None:
            await quiesce(self)

    kind = NativeMarketQuotes
    originals_role = (
        originals,
        originals.__code__,
        originals.__globals__,
        originals.__closure__,
        tuple(cell.cell_contents for cell in originals.__closure__ or ()),
        originals.__defaults__,
        originals.__kwdefaults__,
    )

    def current(self: NativeQuoteInputs, *, allow_closed: bool = False) -> object:
        # No self fields or Source getters precede the original metadata fence.
        for fn, code, home, cells, values, defaults, keywords in (
            local_roles if allow_closed else roles
        ):
            if (
                fn.__code__ is not code
                or fn.__globals__ is not home
                or fn.__closure__ is not cells
                or fn.__defaults__ is not defaults
                or fn.__kwdefaults__ is not keywords
                or size(fn.__closure__ or ()) != size(values)
                or not every(
                    cell.cell_contents is value
                    for cell, value in paired(fn.__closure__ or (), values, strict=True)
                )
            ):
                raise error("NATIVE_QUOTES_ORIGINAL_CALLBACK_REQUIRED")
        if (
            raw_type(self) is not kind
            or kind.__mro__ != mro
            or size(raw_vars(kind)) != size(layout)
            or not every(raw_vars(kind).get(name) is value for name, value in layout)
        ):
            raise error("NATIVE_QUOTES_ORIGINAL_OWNER_REQUIRED")
        if allow_closed:
            return None  # Retirement only joins original local borrows; no Source admission/read.
        selected = originals(self._repository, self, "quote")
        if self._closed:
            raise error("NATIVE_QUOTES_OWNER_CLOSED")
        return selected

    current_function = defining(current)
    refresh = refreshing(current_function, read, validate)
    quote = quoting(current_function, validate, view, symbol, verdict, utc)
    revoke, quiesce = retiring(current_function)
    kind.__slotnames__ = list(kind.__slots__)
    layout, mro = tuple(raw_vars(kind).items()), kind.__mro__
    functions = (
        initialize,
        refresh,
        quote,
        revoke,
        quiesce,
        *(raw_vars(kind)[name] for name in ("__init__", "refresh", "quote", "revoke", "quiesce")),
    )
    local_roles = tuple(
        (
            fn,
            fn.__code__,
            fn.__globals__,
            fn.__closure__,
            tuple(cell.cell_contents for cell in fn.__closure__ or ()),
            fn.__defaults__,
            fn.__kwdefaults__,
        )
        for fn in functions
    )
    roles = (
        originals_role,
        *(
            (
                fn,
                fn.__code__,
                fn.__globals__,
                fn.__closure__,
                tuple(cell.cell_contents for cell in fn.__closure__ or ()),
                fn.__defaults__,
                fn.__kwdefaults__,
            )
            for fn in (read, validate, view, symbol, verdict, utc)
        ),
        *local_roles,
    )
    current_role = (
        current.__code__,
        current.__globals__,
        current.__closure__,
        tuple(cell.cell_contents for cell in current.__closure__ or ()),
        current.__defaults__,
        current.__kwdefaults__,
    )

    construct, operation = exporting(kind, current_function, current_role, originals)
    return kind, construct, operation


NativeMarketQuotes, _native_market_quotes, _native_market_quote_operation = (
    _complete_native_market_quotes()
)
del (
    _complete_native_market_quotes,
    _native_quote_sources,
    _native_quote_source_callbacks,
    _native_quote_view_callbacks,
    _native_quote_initializer,
    _native_quote_refresher,
    _native_quote_reader,
    _native_quote_retirement,
    _native_quote_selector,
    _native_quote_constructor,
    _native_quote_defined_function,
    _native_quote_exports,
)
