"""The aggregate layer of the risk engine across venues: its pure rules (L0, multi-venue MV14a).

Owner document: the multi-venue plan of 2026-10-16 (.cache/mv-design/PLAN.md section 4.4 "Risk
    Engine across venues", rule MV-0, conflict C8, questions Q10 and Q11, task MV14) and its
    amendments; the Phase 4 plan of 2026-10-15, AMENDMENT 5 ("MV14 adds the AGGREGATE layer") and
    AMENDMENT 7 (each exchange stops alone: the escalation and contagion rules of MV14 and their
    keys are removed, so nothing of them is here).
Filled in: multi-venue task MV14a (the pure layer and its keys). Task MV14b composes it into
    ``decide`` (min of the venue layer and this layer) and into the application; task MV14c adds
    the MVP properties to the three P4 property files. The amounts here are USD as ``risk_book``
    forms them (a USDT stable asset at 1:1, a coin pool at its fresh index). KR12 adds explicit
    Kraken component facts and adverse USD conversion before aggregate arithmetic, while its
    separate trip projection uses the original last-fresh price or par. A native USD pool
    without those original facts still fails closed; no generic USD/USDT parity is introduced.

What is here, each rule only ever SHRINKS what the venue layer approves (a refusal, never a size):

* Rule MV-0 (``venue_standings``, ``aggregate_equity``): a venue whose reconciled account snapshot
  is older than ``recon.account_max_age_ms`` (or not reconciled, or from the future), or whose
  state is UNKNOWN, is STALE: it contributes 0 to ``E_agg``, while its exposure still counts in
  full at its last reconciled quantities (the rows of its real last snapshot,
  ``risk_book.book_exposures``). A stale venue is never replaced by a synthesized zero account:
  that would erase what it holds. The state is a LIVE switch, which non-live books never read
  (``VenueActivationFacts``; the venue layer's ``activation`` gate and the R11 collector alike):
  on a LIVE book it is UNKNOWN when the venue's activation facts are missing, say UNKNOWN, or are
  older than ``max_state_age_ns`` or from the future; on any other book it is never UNKNOWN.
  Refusing an entry on the stale venue ITSELF is the venue layer's (risk_evaluate: its account
  gate gives CALC_FAILURE or RECONCILIATION_PENDING, its LIVE activation gate
  VENUE_STATE_UNKNOWN); this layer adds no code of its own for it, so a verdict with Binance alone
  keeps exactly its P4 codes. A connected venue whose account could not be read is absent from
  the inputs (R11 collector: never a synthesized zero account), so what it holds is not in
  ``coin_holdings``; carrying its last reconciled snapshot into the inputs is a hand-off to
  MV14b/R11.
* The one-bet rule (``AggregateRule.ONE_BET``, conflict C8, Q10): with
  ``risk.limits.agg.one_venue_per_underlying`` true, a risk-increasing intent on a coin is refused
  while ANOTHER venue holds a position, a working (or UNKNOWN) entry or a reservation of that coin,
  whatever its side: a hedge on another venue is a second bet, never a credit
  (``RISK.UNDERLYING_HELD_ON_OTHER_VENUE``). The holding venue itself is the venue layer's (an ADD
  routes there).
* The manual lock (``AggregateRule.MANUAL_LOCK``, Q11): a non-MANUAL risk-increasing intent is
  refused while one of his manual positions or orders holds the same coin on ANY venue
  (``LockScope.UNDERLYING``, the default of ``exec.manual.lock_scope``) or the same instrument
  (``LockScope.SYMBOL``). The catalogue has no manual-lock code yet (Phase 5 appends
  ``RISK.SYMBOL_LOCKED_MANUAL``); until then the rule gives ``RISK.POSITION_CONFLICT``, and
  ``RULE_CODES`` is the one row to change.
* His switch of each venue (``venue.<venue>.trading_enabled``): OFF refuses new entries on that
  venue only (``RISK.VENUE_NOT_ACTIVE``); its positions stay protected and managed.
* The FAST budget across venues (readme :150; ``FastBudget``): fast-path entries count their open
  positions and their realised loss of the UTC day over every venue together; at the count limit
  (``RISK.LIMIT_OPEN_POSITIONS``) or at the loss cap (``RISK.LIMIT_DAILY_LOSS``) a fast entry is
  refused until the next day.
* NAV ledger flows across venue activation and removal (``activate_venue``, ``remove_venue``,
  ``venue_flow``): a flow F changes units by F / NAV and R by F and never NAV, drawdown or R - E
  (``risk_state.NavLedger.flow``). COMPUTED golden of the plan: 600 USD falls to 570 (NAV 19/20,
  drawdown 1/20); a 200 USD venue is connected: NAV stays 19/20 and the drawdown 1/20.

What is NOT here, by the plan: sizing on ``E_agg`` (risk per trade is 0.5% of the E_v of the venue
that pays; margin cannot move between venues) and any hedge credit across venues. ``E_agg`` is the
equity the aggregate CAPS are fractions of (MV14b), nothing else. A risk-reducing intent is never
refused here (INV-20): ``candidate_of`` gives it no candidate before it reads the instrument or the
coin map, and ``aggregate_refusals`` passes it before it reads any other input. No I/O, no clock,
no configuration value: the values come from the composition root through
``AggregatePolicy.from_values``, which reads every key by its exact name.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from decimal import ROUND_HALF_EVEN, Context, Decimal, DivisionByZero, Inexact, InvalidOperation
from enum import StrEnum
from fractions import Fraction
from math import ceil, floor
from types import MappingProxyType
from typing import Final

from trader_domain.risk_book import (
    BookTerms,
    Exposure,
    RiskScope,
    equity_for_sizing,
    equity_marked,
    instrument_coin,
)
from trader_domain.risk_codes import RiskCode, catalogue_order
from trader_domain.risk_inputs import (
    NativeAccountState,
    RiskInputs,
    SettlementPool,
    VenueStateName,
)
from trader_domain.risk_intent import IntentEffect, IntentOrigin, RiskBook, TradeIntent
from trader_domain.risk_limits import (
    AGGREGATE_KEYS,
    MANUAL_LOCK_SCOPE_KEY,
    ONE_VENUE_PER_UNDERLYING_KEY,
    LockScope,
    venue_switch_key,
)
from trader_domain.risk_money import MONEY_QUANTUM
from trader_domain.risk_state import NavLedger, Rational, StateError
from trader_domain.settlement import (
    BasisReading,
    FxRole,
    SettlementAsset,
    SettlementLimits,
    SettlementQuote,
    basis_state,
    fx_factor,
    quote_is_fresh,
    to_aggregate_unit,
)
from trader_domain.venues import InstrumentKey, VenueId, coin_key

__all__ = [
    "RULE_CODES",
    "AggregateCandidate",
    "AggregateEquity",
    "AggregateError",
    "AggregatePolicy",
    "AggregateRefusal",
    "AggregateRule",
    "CoinHolding",
    "FastBudget",
    "FastUse",
    "VenueLedgers",
    "VenueStanding",
    "activate_settlement_venue",
    "activate_venue",
    "aggregate_equity",
    "aggregate_refusals",
    "candidate_of",
    "coin_holdings",
    "refusal_codes",
    "remove_venue",
    "venue_flow",
    "venue_standings",
]

_EXACT: Final = Context(
    prec=400, rounding=ROUND_HALF_EVEN, traps=[InvalidOperation, DivisionByZero, Inexact]
)
"""Sums of USD amounts (traps ``Inexact``: a sum of Decimals at 400 digits is exact)."""
_VENUE_ORDER: Final = MappingProxyType({venue: index for index, venue in enumerate(VenueId)})


class AggregateError(ValueError):
    """An input of the aggregate layer that cannot be used: ``code`` is ``RISK.CALC_FAILURE``
    (the caller turns it into a refusal, never into an approval)."""

    code: Final = RiskCode.CALC_FAILURE


def _flag(value: object, what: str) -> bool:
    if type(value) is not bool:
        raise AggregateError(f"{what} is a bool")
    return value


def _count(value: object, what: str, *, minimum: int) -> int:
    if type(value) is not int or value < minimum:
        raise AggregateError(f"{what} is an int of at least {minimum}")
    return value


def _amount(value: object, what: str) -> Decimal:
    if type(value) is not Decimal or not value.is_finite() or value < 0:
        raise AggregateError(f"{what} is a finite Decimal of at least zero")
    return value


def _venue(value: object) -> VenueId:
    if type(value) is not VenueId:
        raise AggregateError("a venue is a VenueId")
    return value


def _total(values: Iterable[Decimal]) -> Decimal:
    total = Decimal(0)
    for value in values:
        total = _EXACT.add(total, value)
    return total


def _in_venue_order(venues: Iterable[VenueId]) -> tuple[VenueId, ...]:
    return tuple(sorted(set(venues), key=_VENUE_ORDER.__getitem__))


def _money_down(value: Fraction) -> Decimal:
    return _EXACT.multiply(Decimal(floor(value / Fraction(MONEY_QUANTUM))), MONEY_QUANTUM)


def _money_away(value: Fraction) -> Decimal:
    count = value / Fraction(MONEY_QUANTUM)
    return _EXACT.multiply(Decimal(floor(count) if count < 0 else ceil(count)), MONEY_QUANTUM)


def settlement_reading(inputs: RiskInputs, limits: SettlementLimits) -> BasisReading:
    """Recompute the retained KR1 basis at this explicit corrected decision moment."""
    history = inputs.settlement_history
    if history is None or history.as_of_utc_ns > inputs.now_utc_ns:
        raise AggregateError("settlement history is unknown or from the future")
    reading = basis_state(
        inputs.settlement, inputs.now_utc_ns // 1_000_000, limits, history.held, history.since_ms
    )
    if inputs.settlement_basis is not reading.state:
        raise AggregateError("the recorded basis differs from its original quote/history")
    return reading


def settlement_last_price(inputs: RiskInputs, limits: SettlementLimits) -> Decimal | None:
    """A fresh current quote, else the explicitly retained last fresh one; never retimestamp."""
    if inputs.settlement is not None and quote_is_fresh(
        inputs.settlement, inputs.now_utc_ns // 1_000_000, limits
    ):
        return inputs.settlement.usdt_usd
    history = inputs.settlement_history
    return None if history is None or history.last_fresh is None else history.last_fresh.usdt_usd


def pool_equity_agg(
    rows: SettlementPool,
    quote: SettlementQuote | None,
    p_last: Decimal | None,
    now_ms: int,
    limits: SettlementLimits,
) -> Decimal:
    """KR12 component equity: USDT haircut quantity plus the adverse USD residual.

    ``rows`` keeps the original account totals AND currency rows: rows alone cannot give
    marginEquity/open losses. A negative residual is a positive LOSS converted and negated,
    so adverse rounding never improves equity. The live haircut is never a code constant.
    """
    rows = SettlementPool.model_validate(rows.model_dump())
    usdt = Fraction(0)
    collateral = Fraction(0)
    for row in rows.currencies:
        if row.asset is SettlementAsset.USDT:
            collateral += Fraction(row.collateral)
            if row.quantity:
                usdt += Fraction(row.quantity) * Fraction(row.collateral) / Fraction(row.value)
    residual = _EXACT.subtract(
        min(rows.collateral_value, rows.margin_equity),
        _total(row.collateral for row in rows.currencies if row.asset is SettlementAsset.USDT),
    )
    role = FxRole.EQUITY if residual >= 0 else FxRole.LOSS
    converted = to_aggregate_unit(
        residual.copy_abs(), SettlementAsset.USD, role, quote, p_last, now_ms, limits
    )
    signed = Fraction(converted) if residual >= 0 else -Fraction(converted)
    return _money_down(usdt + signed)


def pool_equity_last(rows: SettlementPool, p_last: Decimal | None) -> Decimal:
    """Total-loss valuation at the last fresh p (par before the first), without forging age."""
    rows = SettlementPool.model_validate(rows.model_dump())
    price = Fraction(1) if p_last is None else Fraction(p_last)
    if price <= 0:
        raise AggregateError("last fresh p is positive")
    usdt = sum(
        (
            Fraction(row.quantity) * Fraction(row.collateral) / Fraction(row.value)
            for row in rows.currencies
            if row.asset is SettlementAsset.USDT and row.quantity
        ),
        Fraction(0),
    )
    collateral = sum(
        (Fraction(row.collateral) for row in rows.currencies if row.asset is SettlementAsset.USDT),
        Fraction(0),
    )
    residual = Fraction(min(rows.collateral_value, rows.margin_equity)) - collateral
    factor = min(Fraction(1), 1 / price) if residual >= 0 else max(Fraction(1), 1 / price)
    return _money_down(usdt + residual * factor)


def aggregate_exposures(
    rows: Iterable[Exposure], inputs: RiskInputs, limits: SettlementLimits | None
) -> tuple[Exposure, ...]:
    """Convert native USD-settled exposure/loss terms only; preserve all other row identities."""
    converted = []
    for row in rows:
        if row.venue is not VenueId.KRAKEN:
            converted.append(row)
            continue
        if limits is None:
            raise AggregateError("USD aggregate exposure needs settlement limits")
        factor = fx_factor(
            SettlementAsset.USD,
            FxRole.LOSS,
            inputs.settlement,
            settlement_last_price(inputs, limits),
            inputs.now_utc_ns // 1_000_000,
            limits,
        )
        converted.append(
            replace(
                row,
                notional=_money_away(Fraction(row.notional) * factor),
                delta=_money_away(Fraction(row.delta) * factor),
                risk=_money_away(Fraction(row.risk) * factor),
                margin=_money_away(Fraction(row.margin) * factor),
                stress=_money_away(Fraction(row.stress) * factor),
            )
        )
    return tuple(converted)


@dataclass(frozen=True, slots=True)
class SettlementValuation:
    """Different purposes: adverse entry headroom and last-known-price total-stop equity."""

    approval_equity: Decimal
    trip_equity: Decimal
    estimated_account: bool
    fresh: tuple[VenueId, ...]
    stale: tuple[VenueId, ...]


def aggregate_valuation(
    inputs: RiskInputs, terms: BookTerms, limits: SettlementLimits, *, max_state_age_ns: int
) -> SettlementValuation:
    """KR12 dual valuation. Quote staleness alone never marks account equity estimated."""
    settlement_reading(inputs, limits)
    last = settlement_last_price(inputs, limits)
    marked, sized = [], []
    fresh: list[VenueId] = []
    stale: list[VenueId] = []
    for account in inputs.accounts:
        current = _account_fresh(
            account, inputs.now_utc_ns, terms.max_account_age_ns
        ) and not _state_unknown(inputs, account.venue_id, max_state_age_ns)
        (fresh if current else stale).append(account.venue_id)
        if account.settlement_pool is not None:
            marked.append(pool_equity_last(account.settlement_pool, last))
            if current:
                sized.append(
                    pool_equity_agg(
                        account.settlement_pool,
                        inputs.settlement,
                        last,
                        inputs.now_utc_ns // 1_000_000,
                        limits,
                    )
                )
        else:
            # Keep original stale snapshots; projection changes neither their time nor values.
            single = inputs.model_copy(update={"accounts": (account,)})
            marked.append(equity_marked(single, RiskScope.aggregate(), terms).value)
            if current:
                sized.append(equity_for_sizing(inputs, RiskScope.of_venue(account.venue_id), terms))
    return SettlementValuation(
        _total(sized), _total(marked), bool(stale), _in_venue_order(fresh), _in_venue_order(stale)
    )


# ---------------------------------------------------------------------------------------------
# The policy: the values of the aggregate keys
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class AggregatePolicy:
    """The values of the aggregate keys (``risk_limits.AGGREGATE_KEYS``), from the composition root.

    ``one_venue_per_underlying`` is ``risk.limits.agg.one_venue_per_underlying``, ``lock_scope``
    is ``exec.manual.lock_scope`` and ``trading_enabled`` holds ``venue.<venue>.trading_enabled``
    for EVERY ``VenueId`` member (a venue appended to ``VenueId`` needs its switch here). Build it
    with ``from_values``; nothing is defaulted.

    Raises (on construction):
        AggregateError: a value of another type (a bool is exactly a bool, the scope exactly a
            ``LockScope`` member), or a switch table that is not total over ``VenueId``.
    """

    one_venue_per_underlying: bool
    lock_scope: LockScope
    trading_enabled: Mapping[VenueId, bool]

    def __post_init__(self) -> None:
        """Check the exact types and freeze the switch table in ``VenueId`` order."""
        _flag(self.one_venue_per_underlying, ONE_VENUE_PER_UNDERLYING_KEY)
        if type(self.lock_scope) is not LockScope:
            raise AggregateError(f"{MANUAL_LOCK_SCOPE_KEY} is a LockScope member")
        table: object = self.trading_enabled
        if not isinstance(table, Mapping) or set(table) != set(VenueId):
            raise AggregateError("the venue switches name every VenueId member, and only them")
        switches = {venue: _flag(table[venue], venue_switch_key(venue)) for venue in VenueId}
        object.__setattr__(self, "trading_enabled", MappingProxyType(switches))

    @classmethod
    def from_values(cls, values: Mapping[str, object]) -> "AggregatePolicy":
        """Read every aggregate key by its exact name from ``values`` (key name -> value, the
        registry's values); other keys are ignored.

        Raises:
            AggregateError: an aggregate key is missing (the message names them) or a value is
                of another type.
        """
        missing = [key for key in AGGREGATE_KEYS if key not in values]
        if missing:
            raise AggregateError("aggregate keys missing: " + ", ".join(missing))
        scope = values[MANUAL_LOCK_SCOPE_KEY]
        if type(scope) is not LockScope:
            raise AggregateError(f"{MANUAL_LOCK_SCOPE_KEY} is a LockScope member")
        return cls(
            one_venue_per_underlying=_flag(
                values[ONE_VENUE_PER_UNDERLYING_KEY], ONE_VENUE_PER_UNDERLYING_KEY
            ),
            lock_scope=scope,
            trading_enabled={
                venue: _flag(values[venue_switch_key(venue)], venue_switch_key(venue))
                for venue in VenueId
            },
        )

    def to_values(self) -> dict[str, object]:
        """Every value under its key name, in ``AGGREGATE_KEYS`` order (inverse of
        ``from_values``)."""
        values: dict[str, object] = {
            ONE_VENUE_PER_UNDERLYING_KEY: self.one_venue_per_underlying,
            MANUAL_LOCK_SCOPE_KEY: self.lock_scope,
        }
        values.update({venue_switch_key(venue): self.enabled(venue) for venue in VenueId})
        return values

    def enabled(self, venue: VenueId) -> bool:
        """True when his switch of ``venue`` is ON."""
        return self.trading_enabled[_venue(venue)]


# ---------------------------------------------------------------------------------------------
# Rule MV-0: which venues are fresh, and the aggregate equity
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class VenueStanding:
    """One venue that has an account snapshot in the inputs: FRESH with its ``E_v``
    (``risk_book.equity_for_sizing`` of the venue), or STALE with no equity (rule MV-0: it
    contributes nothing, and its exposure is still counted from its snapshot).

    Raises (on construction):
        AggregateError: a fresh venue without an equity of at least zero, or a stale venue with
            one.
    """

    venue: VenueId
    fresh: bool
    equity: Decimal | None

    def __post_init__(self) -> None:
        """Check that a fresh venue, and only a fresh venue, carries its equity."""
        _venue(self.venue)
        if _flag(self.fresh, "fresh"):
            _amount(self.equity, "the equity of a fresh venue")
        elif self.equity is not None:
            raise AggregateError("a stale venue contributes no equity (rule MV-0)")


def _account_fresh(account: NativeAccountState, now_utc_ns: int, max_age_ns: int) -> bool:
    """Reconciled and no older than ``max_age_ns``, never from the future (``risk_book``'s rule
    for an account, which ``test_risk_aggregate`` pins against ``equity_for_sizing``)."""
    return account.reconciled and 0 <= now_utc_ns - account.as_of_utc_ns <= max_age_ns


def _state_unknown(inputs: RiskInputs, venue: VenueId, max_state_age_ns: int) -> bool:
    """MV-0's UNKNOWN state: a LIVE switch, so never on another book (module docstring); on LIVE,
    missing facts, the state UNKNOWN, or facts older than ``max_state_age_ns`` or from the future
    (only UNKNOWN among the states: PAUSED, DRILL and the rest are known and judged by the venue
    layer)."""
    if inputs.book is not RiskBook.LIVE:
        return False
    facts = inputs.activation_of(venue)
    if facts is None:
        return True
    age = inputs.now_utc_ns - facts.as_of_utc_ns
    return facts.state is VenueStateName.UNKNOWN or not 0 <= age <= max_state_age_ns


def venue_standings(
    inputs: RiskInputs,
    terms: BookTerms,
    *,
    max_state_age_ns: int,
    settlement_limits: SettlementLimits | None = None,
) -> tuple[VenueStanding, ...]:
    """The standing of every venue that has an account snapshot in ``inputs``, in ``VenueId``
    order (rule MV-0). A venue without a snapshot is not part of the book and has no standing.

    ``terms.max_account_age_ns`` is ``recon.account_max_age_ms``; ``max_state_age_ns`` is the age
    the venue's activation facts may have (the venue layer's operating age).

    Raises:
        AggregateError: a negative state age.
        BookError: CALC_FAILURE when a fresh venue's equity cannot be formed (a coin pool without
            a fresh index), as ``equity_for_sizing``.
    """
    _count(max_state_age_ns, "the state age", minimum=0)
    standings: list[VenueStanding] = []
    for venue in VenueId:
        account = inputs.account(venue)
        if account is None:
            continue
        fresh = _account_fresh(
            account, inputs.now_utc_ns, terms.max_account_age_ns
        ) and not _state_unknown(inputs, venue, max_state_age_ns)
        equity = equity_for_sizing(inputs, RiskScope.of_venue(venue), terms) if fresh else None
        if fresh and account.settlement_pool is not None:
            if settlement_limits is None:
                raise AggregateError("aggregate USD equity needs explicit settlement limits")
            settlement_reading(inputs, settlement_limits)
            equity = pool_equity_agg(
                account.settlement_pool,
                inputs.settlement,
                settlement_last_price(inputs, settlement_limits),
                inputs.now_utc_ns // 1_000_000,
                settlement_limits,
            )
        standings.append(VenueStanding(venue=venue, fresh=fresh, equity=equity))
    return tuple(standings)


@dataclass(frozen=True, slots=True)
class AggregateEquity:
    """``E_agg``, the sum of ``E_v`` over the fresh venues (rule MV-0), with the fresh and the
    stale venues in ``VenueId`` order. It is the equity of the AGGREGATE caps only, never of a
    size (plan 4.4: "Rejected alternative: sizing on E_agg")."""

    value: Decimal
    fresh: tuple[VenueId, ...]
    stale: tuple[VenueId, ...]


def aggregate_equity(standings: Iterable[VenueStanding]) -> AggregateEquity:
    """``E_agg`` of ``standings``: a stale venue contributes 0.

    Raises:
        AggregateError: an item is not a ``VenueStanding``, or two name one venue.
    """
    items = tuple(standings)
    if any(type(item) is not VenueStanding for item in items):
        raise AggregateError("an item is not a VenueStanding")
    venues = [item.venue for item in items]
    if len(set(venues)) != len(venues):
        raise AggregateError("a venue has one standing")
    fresh = [item for item in items if item.fresh]
    return AggregateEquity(
        _total(item.equity for item in fresh if item.equity is not None),
        _in_venue_order(item.venue for item in fresh),
        _in_venue_order(item.venue for item in items if not item.fresh),
    )


# ---------------------------------------------------------------------------------------------
# What the book holds of each coin, and the candidate
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class CoinHolding:
    """One bet the book holds: an instrument (its segment names its venue) and its coin.

    Raises (on construction):
        AggregateError: ``key`` is not an ``InstrumentKey`` or ``coin`` is not a coin key.
    """

    key: InstrumentKey
    coin: str

    def __post_init__(self) -> None:
        """Check the key and the coin."""
        if type(self.key) is not InstrumentKey:
            raise AggregateError("a holding names an InstrumentKey")
        try:
            coin_key(self.coin)
        except ValueError:
            raise AggregateError("a holding names a coin key") from None

    @property
    def venue(self) -> VenueId:
        """The venue of the instrument."""
        return self.key.venue


def coin_holdings(exposures: Iterable[Exposure]) -> tuple[CoinHolding, ...]:
    """The bets among the rows of a book (``risk_book.book_exposures`` over EVERY venue, the
    stale ones included at their last reconciled snapshot): each position, working entry (an
    UNKNOWN one included) and reservation, by its instrument and its coin. A COLLATERAL row is a
    wallet, not a bet, and a CANDIDATE row is not part of the book (conflict C8 names positions,
    entries and reservations).

    Raises:
        AggregateError: an item is not an ``Exposure``.
    """
    holdings: list[CoinHolding] = []
    for row in exposures:
        if type(row) is not Exposure:
            raise AggregateError("an item is not an Exposure")
        key = row.key
        if row.counted and key is not None:
            holdings.append(CoinHolding(key, row.underlying))
    return tuple(holdings)


@dataclass(frozen=True, slots=True, kw_only=True)
class AggregateCandidate:
    """What the aggregate layer judges of an intent: its instrument (the venue it routes to), its
    coin, whose decision it is, its effect (``IntentEffect``, the engine's classification) and
    whether it is a fast-path entry (one armed by the brains for the fast layer, readme :150).

    Raises (on construction):
        AggregateError: a field of another type, or a coin that is not a coin key.
    """

    key: InstrumentKey
    coin: str
    origin: IntentOrigin
    effect: IntentEffect
    fast: bool

    def __post_init__(self) -> None:
        """Check the exact types."""
        if type(self.key) is not InstrumentKey:
            raise AggregateError("a candidate names an InstrumentKey")
        try:
            coin_key(self.coin)
        except ValueError:
            raise AggregateError("a candidate names a coin key") from None
        if type(self.origin) is not IntentOrigin or type(self.effect) is not IntentEffect:
            raise AggregateError("a candidate has an IntentOrigin and an IntentEffect")
        _flag(self.fast, "fast")

    @property
    def venue(self) -> VenueId:
        """The venue the intent trades on."""
        return self.key.venue


def candidate_of(
    intent: TradeIntent, inputs: RiskInputs, *, effect: IntentEffect, fast: bool
) -> AggregateCandidate | None:
    """The candidate of a risk-increasing ``intent``: its instrument and the confirmed coin of that
    instrument in ``inputs`` (``risk_book.instrument_coin``), its origin, and the ``effect`` and
    ``fast`` mark the caller classified.

    None for a risk-reducing intent: the layer never judges a reduction (INV-20), so neither its
    instrument nor the coin map is read, and a held instrument whose map row turned UNMAPPED,
    CONFLICT or ALIAS_SUSPECT can still be closed (the venue layer's rule: "reductions bypass all
    facts", risk_evaluate). The composition (MV14b) judges nothing else of this layer for None.

    Raises:
        AggregateError: ``effect`` is not an ``IntentEffect``, or the inputs do not hold the
            instrument of a risk-increasing intent.
        BookError: CALC_FAILURE when the instrument of a risk-increasing intent has no confirmed
            coin (``instrument_coin``).
    """
    if type(effect) is not IntentEffect:
        raise AggregateError("the effect is an IntentEffect")
    if effect is IntentEffect.RISK_REDUCING:
        return None
    spec = inputs.instrument(intent.instrument_key)
    if spec is None:
        raise AggregateError("the instrument of the intent is not known")
    return AggregateCandidate(
        key=spec.key,
        coin=instrument_coin(inputs, spec),
        origin=intent.origin,
        effect=effect,
        fast=fast,
    )


# ---------------------------------------------------------------------------------------------
# The FAST budget across venues
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class FastUse:
    """What the fast path holds on one venue: its fast trades that are open, working or reserved,
    and its fast-path loss of the current UTC day in USD (a loss is at least zero).

    Raises (on construction):
        AggregateError: a negative count or loss, or a field of another type.
    """

    venue: VenueId
    trades: int
    day_loss_usd: Decimal

    def __post_init__(self) -> None:
        """Check the exact types."""
        _venue(self.venue)
        _count(self.trades, "the fast trades", minimum=0)
        _amount(self.day_loss_usd, "the fast-path loss of the day")


@dataclass(frozen=True, slots=True, kw_only=True)
class FastBudget:
    """The FAST budget of readme :150 counted across venues (plan 4.4 (d)): at most
    ``max_trades`` fast trades over every venue together, and a daily fast-path loss cap
    of ``daily_loss_fraction`` of ``day_start_equity_usd`` (the summed day-start equity the caller
    chose as the base; a loss cap, never a size). ``uses`` holds each venue's use, at most one per
    venue; a venue without a row has no fast trade and no fast loss. No value is defaulted here:
    the caller passes the working limits (P4 AMENDMENTS 6 and 7).

    Raises (on construction):
        AggregateError: a count below 1, a fraction outside (0, 1], a negative base, two uses of
            one venue, or a field of another type.
    """

    max_trades: int
    daily_loss_fraction: Decimal
    day_start_equity_usd: Decimal
    uses: tuple[FastUse, ...]

    def __post_init__(self) -> None:
        """Check the limits and the uses."""
        _count(self.max_trades, "the fast trade limit", minimum=1)
        fraction = _amount(self.daily_loss_fraction, "the fast loss fraction")
        if not 0 < fraction <= 1:
            raise AggregateError("the fast loss fraction lies in (0, 1]")
        _amount(self.day_start_equity_usd, "the day-start equity")
        uses: object = self.uses
        if not isinstance(uses, tuple) or any(type(use) is not FastUse for use in uses):
            raise AggregateError("the uses are a tuple of FastUse")
        venues = [use.venue for use in self.uses]
        if len(set(venues)) != len(venues):
            raise AggregateError("a venue has one fast use")

    @property
    def trades(self) -> int:
        """The fast trades of every venue together."""
        return sum(use.trades for use in self.uses)

    @property
    def day_loss_usd(self) -> Decimal:
        """The fast-path loss of the day over every venue together."""
        return _total(use.day_loss_usd for use in self.uses)

    @property
    def loss_cap_usd(self) -> Fraction:
        """The daily fast-path loss cap in USD, exact."""
        return Fraction(self.daily_loss_fraction) * Fraction(self.day_start_equity_usd)

    def venues_in_use(self) -> tuple[VenueId, ...]:
        """The venues with a fast trade or a fast loss, in ``VenueId`` order."""
        return _in_venue_order(use.venue for use in self.uses if use.trades or use.day_loss_usd)


# ---------------------------------------------------------------------------------------------
# The refusals of the aggregate layer
# ---------------------------------------------------------------------------------------------


class AggregateRule(StrEnum):
    """A rule of the aggregate layer that refuses a risk-increasing intent, in the order the rules
    are judged and listed. A stale candidate venue has no rule here: the venue layer refuses it
    (module docstring, rule MV-0)."""

    VENUE_SWITCH_OFF = "VENUE_SWITCH_OFF"
    ONE_BET = "ONE_BET"
    MANUAL_LOCK = "MANUAL_LOCK"
    FAST_POSITIONS = "FAST_POSITIONS"
    FAST_LOSS = "FAST_LOSS"


RULE_CODES: Final = MappingProxyType(
    {
        AggregateRule.VENUE_SWITCH_OFF: RiskCode.VENUE_NOT_ACTIVE,
        AggregateRule.ONE_BET: RiskCode.UNDERLYING_HELD_ON_OTHER_VENUE,
        # Phase 5 appends RISK.SYMBOL_LOCKED_MANUAL; this row then names it (module docstring).
        AggregateRule.MANUAL_LOCK: RiskCode.POSITION_CONFLICT,
        AggregateRule.FAST_POSITIONS: RiskCode.LIMIT_OPEN_POSITIONS,
        AggregateRule.FAST_LOSS: RiskCode.LIMIT_DAILY_LOSS,
    }
)
"""The reason code each rule gives (a total table over ``AggregateRule``)."""


@dataclass(frozen=True, slots=True)
class AggregateRefusal:
    """A rule that refuses the candidate, and the venues whose state makes it hold (the
    candidate's venue for its switch; the venues that hold the coin; the venues of the fast trades
    and losses), in ``VenueId`` order."""

    rule: AggregateRule
    venues: tuple[VenueId, ...]

    @property
    def code(self) -> RiskCode:
        """The reason code of the rule (``RULE_CODES``)."""
        return RULE_CODES[self.rule]


def _held_elsewhere(
    candidate: AggregateCandidate, holdings: Iterable[CoinHolding]
) -> tuple[VenueId, ...]:
    return _in_venue_order(
        item.venue
        for item in holdings
        if item.coin == candidate.coin and item.venue is not candidate.venue
    )


def _manual_lock(
    candidate: AggregateCandidate, scope: LockScope, manual: Iterable[CoinHolding]
) -> tuple[VenueId, ...]:
    if candidate.origin is IntentOrigin.MANUAL:
        return ()
    if scope is LockScope.UNDERLYING:
        return _in_venue_order(item.venue for item in manual if item.coin == candidate.coin)
    return _in_venue_order(item.venue for item in manual if item.key == candidate.key)


def _holdings(items: Iterable[CoinHolding], what: str) -> tuple[CoinHolding, ...]:
    rows = tuple(items)
    if any(type(row) is not CoinHolding for row in rows):
        raise AggregateError(f"an item of the {what} is not a CoinHolding")
    return rows


def aggregate_refusals(
    candidate: AggregateCandidate,
    *,
    policy: AggregatePolicy,
    holdings: Iterable[CoinHolding],
    manual: Iterable[CoinHolding],
    fast: FastBudget,
) -> tuple[AggregateRefusal, ...]:
    """Every rule of the aggregate layer that refuses ``candidate``, in ``AggregateRule`` order;
    empty when the layer lets it through (the venue layer still judges it: decide takes the
    minimum of the two, MV14b).

    ``holdings`` are the bets of the book over EVERY venue, the stale ones included
    (``coin_holdings``); ``manual`` the positions and orders of his manual trades (Phase 5's
    manual intake marks them); ``fast`` the FAST budget. Whether the candidate's own venue is
    fresh is the venue layer's to judge (rule MV-0 in the module docstring).

    A risk-reducing intent is never refused (INV-20): the empty tuple, before any input is read.

    Raises:
        AggregateError: an input of the wrong type.
    """
    if type(candidate) is not AggregateCandidate:
        raise AggregateError("the candidate is an AggregateCandidate")
    if candidate.effect is IntentEffect.RISK_REDUCING:
        return ()
    if type(policy) is not AggregatePolicy or type(fast) is not FastBudget:
        raise AggregateError("the policy and the fast budget have their own types")
    held = _holdings(holdings, "holdings")
    locked = _holdings(manual, "manual trades")
    venue = candidate.venue
    found: list[AggregateRefusal] = []
    if not policy.enabled(venue):
        found.append(AggregateRefusal(AggregateRule.VENUE_SWITCH_OFF, (venue,)))
    elsewhere = _held_elsewhere(candidate, held)
    if policy.one_venue_per_underlying and elsewhere:
        found.append(AggregateRefusal(AggregateRule.ONE_BET, elsewhere))
    lockers = _manual_lock(candidate, policy.lock_scope, locked)
    if lockers:
        found.append(AggregateRefusal(AggregateRule.MANUAL_LOCK, lockers))
    if candidate.fast:
        if fast.trades >= fast.max_trades:
            found.append(AggregateRefusal(AggregateRule.FAST_POSITIONS, fast.venues_in_use()))
        if Fraction(fast.day_loss_usd) >= fast.loss_cap_usd:
            found.append(AggregateRefusal(AggregateRule.FAST_LOSS, fast.venues_in_use()))
    return tuple(found)


def refusal_codes(refusals: Iterable[AggregateRefusal]) -> tuple[RiskCode, ...]:
    """The reason codes of ``refusals``, without repeats, in catalogue order (a verdict's order).

    Raises:
        AggregateError: an item is not an ``AggregateRefusal``.
    """
    items = tuple(refusals)
    if any(type(item) is not AggregateRefusal for item in items):
        raise AggregateError("an item is not an AggregateRefusal")
    return catalogue_order(item.code for item in items)


# ---------------------------------------------------------------------------------------------
# NAV ledger flows across venue activation and removal
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class VenueLedgers:
    """The NAV ledger of one venue and the AGGREGATE ledger, after the same event."""

    venue: NavLedger
    aggregate: NavLedger


def _ledger(value: object, what: str) -> NavLedger:
    if type(value) is not NavLedger:
        raise AggregateError(f"{what} is a NavLedger")
    return value


def activate_venue(aggregate: NavLedger | None, *, equity: Decimal) -> VenueLedgers:
    """A venue joins with ``equity`` (its marked equity at activation, in the aggregate unit): its
    own ledger starts at NAV 1, and the aggregate ledger takes ``equity`` as a flow, so its NAV,
    drawdown and ``R - E`` do not move (plan 4.4); the first venue starts the aggregate ledger.

    Raises:
        AggregateError: an equity that is not a Decimal above zero, or an aggregate that is not a
            ``NavLedger``.
        StateError: the aggregate's NAV is zero (a flow cannot be unitised).
    """
    amount = _amount(equity, "the equity of an activated venue")
    if amount == 0:
        raise AggregateError("a venue is activated with equity above zero")
    venue = NavLedger.start(amount)
    if aggregate is None:
        return VenueLedgers(venue, NavLedger.start(amount))
    return VenueLedgers(venue, _ledger(aggregate, "the aggregate").flow(amount))


def activate_settlement_venue(
    aggregate: NavLedger | None,
    *,
    rows: SettlementPool,
    quote: SettlementQuote | None,
    p_last: Decimal | None,
    now_ms: int,
    limits: SettlementLimits,
) -> VenueLedgers:
    """KR12 financial activation projection; configuration owns the native state slot.

    Original component facts determine USD venue capital, adverse aggregate reference and
    p_last/par aggregate NAV units. This pure operation grants no activation/admission right
    and creates no repository slot. Existing same-unit activation/flow/removal stay unchanged.
    """
    rows = SettlementPool.model_validate(rows.model_dump())
    venue_usd = min(rows.collateral_value, rows.margin_equity)
    reference = pool_equity_agg(rows, quote, p_last, now_ms, limits)
    last = quote.usdt_usd if quote is not None and quote_is_fresh(quote, now_ms, limits) else p_last
    units = pool_equity_last(rows, last)
    if min(venue_usd, reference, units) <= 0:
        raise AggregateError("settlement activation has positive original capital in both units")
    venue = NavLedger.start(venue_usd)
    if aggregate is not None:
        whole = _ledger(aggregate, "the aggregate").flow(units, reference_delta=reference)
    else:
        whole = NavLedger(
            equity=units,
            reference_capital=reference,
            units=Rational.of(units),
            nav=Rational.of(1),
            hwm_nav=Rational.of(1),
            hwm_closed_nav=Rational.of(1),
        )
    return VenueLedgers(venue, whole)


def remove_venue(aggregate: NavLedger, *, venue: NavLedger) -> NavLedger | None:
    """A venue leaves with its marked equity (its ledger's ``equity``, in the aggregate unit): the
    aggregate takes minus that equity as a flow, so its NAV, drawdown and ``R - E`` do not move.
    None when the venue held every unit of the aggregate: the aggregate ledger retires with it.

    Raises:
        AggregateError: an argument that is not a ``NavLedger``, or a venue that holds more than
            the aggregate.
        StateError: the aggregate's NAV is zero (a flow cannot be unitised).
    """
    whole = _ledger(aggregate, "the aggregate")
    amount = _ledger(venue, "the venue").equity
    if whole.nav.fraction <= 0:
        raise StateError("a flow cannot be unitised at zero NAV")
    remaining = whole.units.fraction - Fraction(amount) / whole.nav.fraction
    if remaining < 0:
        raise AggregateError("a venue cannot leave with more than the aggregate holds")
    if remaining == 0:
        return None
    return whole.flow(-amount)


def venue_flow(ledgers: VenueLedgers, amount: Decimal) -> VenueLedgers:
    """A deposit (``amount`` above zero) or a withdrawal (below zero) on one venue: the venue's
    ledger and the aggregate ledger take the same flow, neither NAV nor drawdown nor ``R - E``
    moves in either.

    Raises:
        AggregateError: ``ledgers`` is not a ``VenueLedgers`` or ``amount`` is not a finite
            Decimal.
        StateError: a NAV of zero.
    """
    if type(ledgers) is not VenueLedgers:
        raise AggregateError("the ledgers are VenueLedgers")
    if type(amount) is not Decimal or not amount.is_finite():
        raise AggregateError("a flow is a finite Decimal")
    return VenueLedgers(
        _ledger(ledgers.venue, "the venue").flow(amount),
        _ledger(ledgers.aggregate, "the aggregate").flow(amount),
    )
