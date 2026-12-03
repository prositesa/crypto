"""Pure FN5 market read arithmetic for the Phase 17 portal: countdown, chips, spread, book (L0).

"How long until the next funding, is this contract close to its delivery, what is the spread in
basis points, and what does the book look like grouped by a price step?" The FN5 Markets list and
the read side of the Trade page show these figures; the server computes them here and the browser
only displays them (PLAN FN3: no money figure is computed in JS beyond display). The module reads
no clock, does no I/O and holds no configuration value: every time is an integer of exchange
milliseconds that the caller supplies, and every bound that is a configurable risk limit (the
listing cooldown, the time to delivery) is a caller argument in milliseconds.

Owner document: .cache/p17-design/PLAN.md FN5 (Markets list and Trade page, read side: the
    funding rate and the countdown to ``T`` of ``!markPrice@arr``, the NEXT funding time, never a
    fixed 8 h; the eligibility chips; the book of 20 levels with grouping and the spread in bps;
    the chart timeframes 1m to 1d; the quarterly delivery chip) and law 6 (honesty in the portal:
    a missing number is shown as missing with its reason, never as a guess).

Phase 3 contracts consumed, unchanged: ``MarkPriceTick.next_funding_ms`` is the field ``T``, the
NEXT funding time; zero does not identify a delivery contract (market_models, wire finding W7), so
the family decides and zero only means "no funding time". ``ContractRecord.delivery_ms`` of a live
perpetual is a far-future sentinel, so the delivery chip asks the family first. ``BookView`` lists
every level up to its frontier and nothing beyond it, so a grouped bucket that would reach past
the frontier is left out instead of being shown short. ``Timeframe`` is the closed set of chart
intervals.

A figure that cannot be computed is a closed reason, never a number: an UNKNOWN or NOT_APPLICABLE
countdown, a refused spread, a refused grouping. Prices and quantities are exact Decimals worked
on exact rationals; no float is involved. The ages of open interest and the other figures use
``portal_view.AgeState``: this module adds no staleness rule. The chips are a closed set of seven,
and each one HOLDS, is CLEAR or is UNKNOWN with a closed reason: an input nobody knows is never
shown as clear (law 6), because the Phase 4 risk engine refuses an entry in every such case (a
contract of an UNKNOWN family included). Three derive from L0 facts here (delivery within the
window, session closed up to the pre-close horizon, listing cooldown), each against the caller's
CURRENT risk limit; the chips carry the delivery window they applied, so the label shows the real
limit. Four are facts the caller supplies, None until their owners deliver them, because their
owners are later work and this module invents no source for them: below the volume floor and
managed by the brain (P10 ``scan.top``), reduce-only and locked for you (FN6, the manual order
path). No display text lives here; the labels come with the i18n catalogue.
"""

import math
from dataclasses import dataclass
from decimal import ROUND_HALF_EVEN, Context, Decimal
from enum import StrEnum
from fractions import Fraction
from types import MappingProxyType
from typing import Final

from trader_domain.candles import Timeframe
from trader_domain.contract_family import (
    ContractFamily,
    ContractRecord,
    SessionGroup,
    UnderlyingKind,
)
from trader_domain.market_models import MarkPriceTick, SessionState, SessionType, TradingSchedule
from trader_domain.order_book import BookTopView, BookView, Level
from trader_domain.portal_view import CALCULATION_PRECISION

HOUR_MS: Final = 3_600_000
DELIVERY_CHIP_MS: Final = 48 * HOUR_MS
"""PLAN FN5 "48 h before delivery": only the registered default of the risk limit
``risk.limits.min_time_to_delivery_s`` (172 800 s) in milliseconds. No reading uses it: the chip
takes the CURRENT limit from the caller (``delivery_chip``'s ``window_ms``) and
``EligibilityChips.delivery_window_ms`` carries the window actually applied, which is what the
label shows, so a tightened limit (72 h) is labelled 72 h, never 48 h."""
MAX_BOOK_LEVELS: Final = 20
"""PLAN FN5 "the book (20 levels, grouping, spread in bps)": at most 20 grouped levels per side."""
BPS_PER_UNIT: Final = 10_000
_SPREAD_SCALE: Final = 2 * BPS_PER_UNIT
"""``(ask - bid) / mid x 10000`` with ``mid = (ask + bid) / 2`` is ``20000 x (ask - bid) / (ask +
bid)``: the definition of ``market_models.BookTop.spread_bps`` and ``risk_inputs``."""
_DECIMAL_BASE_PRIMES: Final = (2, 5)

CHART_TIMEFRAMES: Final = (
    Timeframe.M1,
    Timeframe.M3,
    Timeframe.M5,
    Timeframe.M15,
    Timeframe.M30,
    Timeframe.H1,
    Timeframe.H4,
    Timeframe.D1,
)
"""PLAN FN5 "the chart: timeframes 1m 3m 5m 15m 30m 1h 4h 1d", the whole of ``Timeframe``."""


# ---------------------------------------------------------------------------------------------
# Checked inputs and exact numbers
# ---------------------------------------------------------------------------------------------


def _time(value: object, what: str) -> int:
    if type(value) is not int or value < 0:
        raise ValueError(f"{what} must be a native int of at least 0")
    return value


def _finite(value: object, what: str) -> Decimal:
    if type(value) is not Decimal:
        raise TypeError(f"{what} must be a native Decimal")
    if not value.is_finite():
        raise ValueError(f"{what} must be finite")
    return value


def _record(record: object) -> ContractRecord:
    if type(record) is not ContractRecord:
        raise TypeError("a ContractRecord is required")
    return record


def _terminating(value: Fraction) -> Decimal | None:
    """``value`` as its exact Decimal, or None when it has no finite decimal expansion."""
    rest = value.denominator
    powers: list[int] = []
    for prime in _DECIMAL_BASE_PRIMES:
        power = 0
        while rest % prime == 0:
            rest //= prime
            power += 1
        powers.append(power)
    if rest != 1:
        return None
    twos, fives = powers
    scale = max(twos, fives)
    numerator = value.numerator * 2 ** (scale - twos) * 5 ** (scale - fives)
    return Decimal(f"{numerator}E{-scale}")


def _exact(value: Fraction) -> Decimal:
    """``value`` as its exact Decimal; a value with no finite decimal form is refused."""
    exact = _terminating(value)
    if exact is None:
        raise ValueError("the value has no finite decimal form")
    return exact


def _display(value: Fraction) -> Decimal:
    """Exact when ``value`` terminates; else rounded once, ROUND_HALF_EVEN, to at least
    ``CALCULATION_PRECISION`` significant digits (the ``portal_view`` display rule)."""
    exact = _terminating(value)
    if exact is not None:
        return exact
    precision = max(
        CALCULATION_PRECISION, len(str(abs(value.numerator))), len(str(value.denominator))
    )
    context = Context(prec=precision, rounding=ROUND_HALF_EVEN)
    return context.divide(Decimal(value.numerator), Decimal(value.denominator))


# ---------------------------------------------------------------------------------------------
# Funding countdown
# ---------------------------------------------------------------------------------------------


class CountdownStatus(StrEnum):
    """Whether a funding countdown runs, is unknown now, or never applies to the contract."""

    COUNTING = "COUNTING"
    UNKNOWN = "UNKNOWN"
    NOT_APPLICABLE = "NOT_APPLICABLE"


class FundingReason(StrEnum):
    """Why no countdown is shown; each reason belongs to exactly one status.

    NO_FUNDING_TIME: ``T`` is 0 (a delivery contract, a SETTLING or PENDING_TRADING perpetual;
        zero alone names none of them). FUNDING_TIME_REACHED: ``T`` is at or before now, the tick
        that carries the next ``T`` has not arrived. FAMILY_UNKNOWN: a family this code does not
        know. DELIVERY_CONTRACT: a dated delivery contract pays no funding.
    """

    NO_FUNDING_TIME = "NO_FUNDING_TIME"
    FUNDING_TIME_REACHED = "FUNDING_TIME_REACHED"
    FAMILY_UNKNOWN = "FAMILY_UNKNOWN"
    DELIVERY_CONTRACT = "DELIVERY_CONTRACT"

    @property
    def status(self) -> CountdownStatus:
        """UNKNOWN for a missing or past funding time and an unknown family, else NOT_APPLICABLE."""
        return _REASON_STATUS[self]


_REASON_STATUS: Final = MappingProxyType(
    {
        FundingReason.NO_FUNDING_TIME: CountdownStatus.UNKNOWN,
        FundingReason.FUNDING_TIME_REACHED: CountdownStatus.UNKNOWN,
        FundingReason.FAMILY_UNKNOWN: CountdownStatus.UNKNOWN,
        FundingReason.DELIVERY_CONTRACT: CountdownStatus.NOT_APPLICABLE,
    }
)


@dataclass(frozen=True, slots=True)
class FundingCountdown:
    """Milliseconds until the next funding time ``T``, or the closed reason there is none.

    ``remaining_ms`` is ``T - now`` and above zero while the countdown runs; it is None exactly
    when ``reason`` is set.
    """

    remaining_ms: int | None
    reason: FundingReason | None

    def __post_init__(self) -> None:
        """Refuse a countdown that is neither a positive time nor a closed reason."""
        remaining: object = self.remaining_ms
        reason: object = self.reason
        if remaining is None:
            if type(reason) is not FundingReason:
                raise ValueError("a countdown without a time needs its closed reason")
        elif type(remaining) is not int or remaining <= 0 or reason is not None:
            raise ValueError("a running countdown is a positive native int without a reason")

    @property
    def status(self) -> CountdownStatus:
        """COUNTING while a time remains, else the status of the reason."""
        if self.reason is None:
            return CountdownStatus.COUNTING
        return self.reason.status


def funding_countdown(tick: MarkPriceTick, family: ContractFamily, now_ms: int) -> FundingCountdown:
    """The countdown to ``T``, the NEXT funding time the tick carries, at ``now_ms``.

    Never a fixed 8 h interval: symbols fund every 1, 4 or 8 h and the exchange moves ``T``, so
    the remaining time is ``T - now_ms`` and nothing else. A delivery family pays no funding
    (NOT_APPLICABLE, whatever ``T`` says). An unknown family, a ``T`` of zero and a ``T`` at or
    before ``now_ms`` are UNKNOWN.

    Raises:
        TypeError: ``tick`` is not a ``MarkPriceTick`` or ``family`` not a ``ContractFamily``.
        ValueError: ``now_ms`` is not a native int of at least 0.
    """
    checked_tick: object = tick
    checked_family: object = family
    if type(checked_tick) is not MarkPriceTick or type(checked_family) is not ContractFamily:
        raise TypeError("a MarkPriceTick and a ContractFamily are required")
    now = _time(now_ms, "now_ms")
    next_funding = tick.next_funding_ms
    if family.is_delivery:
        return FundingCountdown(remaining_ms=None, reason=FundingReason.DELIVERY_CONTRACT)
    if not family.is_known:
        return FundingCountdown(remaining_ms=None, reason=FundingReason.FAMILY_UNKNOWN)
    if next_funding == 0:
        return FundingCountdown(remaining_ms=None, reason=FundingReason.NO_FUNDING_TIME)
    if next_funding <= now:
        return FundingCountdown(remaining_ms=None, reason=FundingReason.FUNDING_TIME_REACHED)
    return FundingCountdown(remaining_ms=next_funding - now, reason=None)


# ---------------------------------------------------------------------------------------------
# Eligibility chips
# ---------------------------------------------------------------------------------------------


class EligibilityChip(StrEnum):
    """The seven eligibility chips of the FN5 Markets list, in the plan's order."""

    BELOW_VOLUME_FLOOR = "BELOW_VOLUME_FLOOR"
    LISTING_COOLDOWN = "LISTING_COOLDOWN"
    SESSION_CLOSED = "SESSION_CLOSED"
    DELIVERY_WITHIN_48H = "DELIVERY_WITHIN_48H"
    REDUCE_ONLY = "REDUCE_ONLY"
    LOCKED_FOR_YOU = "LOCKED_FOR_YOU"
    MANAGED_BY_BRAIN = "MANAGED_BY_BRAIN"


class ChipState(StrEnum):
    """A chip HOLDS, is CLEAR, or is UNKNOWN; an UNKNOWN chip is never shown as CLEAR."""

    HOLDS = "HOLDS"
    CLEAR = "CLEAR"
    UNKNOWN = "UNKNOWN"


class ChipReason(StrEnum):
    """Why a chip is UNKNOWN. The risk engine refuses an entry in every one of these cases.

    NOT_SUPPLIED: the owner of a caller fact has not delivered it (None). NO_SCHEDULE_KEY: the
        underlying keeps a trading schedule but has none of the six schedule keys (a PREMARKET or
        an unknown underlying). NO_SESSION_SOURCE: no ``tradingSession`` state and no schedule.
        NO_CURRENT_SESSION: no session of the underlying's group contains now (a state of another
        group, a state that has ended or not begun, a schedule without one). NO_NEXT_SESSION: an
        open session ends at or before the pre-close horizon (now plus the caller's
        ``tradfi_pre_close_cutoff_s``) and no session of the group contains its end, so what the
        market does before the horizon is not in the source (a ``tradingSession`` state tells only
        the current session; a schedule with a gap). SESSION_AMBIGUOUS: more than one session of
        the group covers one instant from now to the horizon. SESSION_TYPE_UNKNOWN: a session on
        the way from now to the horizon has the type UNKNOWN. NO_ONBOARD_DATE: the record has no
        ``onboard_ms`` (risk: LIQUIDITY_UNKNOWN). FAMILY_UNKNOWN: the record's family is UNKNOWN
        (``classify_contract``: a CURRENT_MONTH, NEXT_MONTH or PERPETUAL_DELIVERING type, an
        underlying or a pair its family does not allow), so whether it delivers is not known
        although it may carry a real, near ``delivery_ms`` (risk: FAMILY_NOT_ALLOWED).
        NO_DELIVERY_DATE: a delivery contract without ``delivery_ms`` (risk: DELIVERY_TOO_CLOSE).
    """

    NOT_SUPPLIED = "NOT_SUPPLIED"
    NO_SCHEDULE_KEY = "NO_SCHEDULE_KEY"
    NO_SESSION_SOURCE = "NO_SESSION_SOURCE"
    NO_CURRENT_SESSION = "NO_CURRENT_SESSION"
    NO_NEXT_SESSION = "NO_NEXT_SESSION"
    SESSION_AMBIGUOUS = "SESSION_AMBIGUOUS"
    SESSION_TYPE_UNKNOWN = "SESSION_TYPE_UNKNOWN"
    NO_ONBOARD_DATE = "NO_ONBOARD_DATE"
    FAMILY_UNKNOWN = "FAMILY_UNKNOWN"
    NO_DELIVERY_DATE = "NO_DELIVERY_DATE"


@dataclass(frozen=True, slots=True)
class ChipReading:
    """One chip at one moment: HOLDS, CLEAR, or UNKNOWN with its closed reason.

    ``reason`` is set exactly when ``state`` is UNKNOWN.
    """

    state: ChipState
    reason: ChipReason | None = None

    def __post_init__(self) -> None:
        """Refuse a reading that is not a closed state, or an UNKNOWN without its reason."""
        state: object = self.state
        reason: object = self.reason
        if type(state) is not ChipState:
            raise ValueError("a chip reading has a closed ChipState")
        if state is ChipState.UNKNOWN:
            if type(reason) is not ChipReason:
                raise ValueError("an UNKNOWN chip reading needs its closed reason")
        elif reason is not None:
            raise ValueError("only an UNKNOWN chip reading carries a reason")


_HOLDS: Final = ChipReading(ChipState.HOLDS)
_CLEAR: Final = ChipReading(ChipState.CLEAR)


def _unknown(reason: ChipReason) -> ChipReading:
    return ChipReading(ChipState.UNKNOWN, reason)


@dataclass(frozen=True, slots=True, kw_only=True)
class CallerChipFacts:
    """The four chip facts that no L0 record holds, as their owners deliver them.

    ``below_volume_floor`` and ``managed_by_brain``: P10 ``scan.top``. ``reduce_only`` and
    ``locked_for_you``: FN6 (the manual order path). Each is a native bool once its owner delivers
    it and None until then; a None fact is an UNKNOWN chip (NOT_SUPPLIED), never a clear one. This
    module derives none of them.
    """

    below_volume_floor: bool | None
    reduce_only: bool | None
    locked_for_you: bool | None
    managed_by_brain: bool | None

    def __post_init__(self) -> None:
        """Refuse a fact that is neither a native bool nor None."""
        facts: tuple[object, ...] = (
            self.below_volume_floor,
            self.reduce_only,
            self.locked_for_you,
            self.managed_by_brain,
        )
        if any(fact is not None and type(fact) is not bool for fact in facts):
            raise TypeError("every caller chip fact is a native bool, or None until supplied")


def _supplied(fact: object) -> ChipReading:
    """The reading of one validated caller fact: None is UNKNOWN, never CLEAR."""
    if fact is None:
        return _unknown(ChipReason.NOT_SUPPLIED)
    return _HOLDS if fact is True else _CLEAR


_SESSION_SOURCES: Final = frozenset({SessionState, TradingSchedule})
_ROUND_THE_CLOCK: Final = frozenset({UnderlyingKind.COIN, UnderlyingKind.INDEX})
"""The underlyings without a trading schedule, as the risk session gate reads them
(``risk_evaluate._ROUND_THE_CLOCK``)."""
_OPEN_SESSIONS: Final = frozenset(
    {
        SessionType.PRE_MARKET,
        SessionType.REGULAR,
        SessionType.AFTER_MARKET,
        SessionType.OVERNIGHT,
    }
)
"""The session types in which the risk session gate admits an entry; NO_TRADING holds the chip
and UNKNOWN is an UNKNOWN chip. A test pins it to the set literal of ``risk_evaluate``'s session
gate, read from that gate's own source."""


def delivery_chip(record: ContractRecord, now_ms: int, window_ms: int) -> ChipReading:
    """HOLDS from ``delivery_ms - window_ms`` on, for a delivery family only.

    ``window_ms`` is the caller's: the CURRENT risk limit ``min_time_to_delivery_s`` x 1000
    (``DELIVERY_CHIP_MS``, 48 h, is only its registered default). The risk engine admits an entry
    only while ``delivery - now > window`` (DELIVERY_TOO_CLOSE otherwise), so the chip holds once
    ``now_ms >= delivery_ms - window_ms``, the delivery instant and after it included. The family
    decides first. An UNKNOWN family is UNKNOWN (FAMILY_UNKNOWN), never CLEAR: a monthly or a
    PERPETUAL_DELIVERING contract is UNKNOWN to ``classify_contract`` yet carries a real, possibly
    near ``delivery_ms``, and the risk engine refuses it (FAMILY_NOT_ALLOWED). No known perpetual
    shows the chip: ``delivery_ms`` of a live perpetual is a far-future sentinel and a SETTLING
    perpetual carries its settlement time (CLEAR). A delivery contract without ``delivery_ms`` is
    UNKNOWN (NO_DELIVERY_DATE): the risk engine refuses it.

    Raises:
        TypeError: ``record`` is not a ``ContractRecord``.
        ValueError: ``now_ms`` or ``window_ms`` is not a native int of at least 0.
    """
    checked = _record(record)
    now = _time(now_ms, "now_ms")
    window = _time(window_ms, "window_ms")
    family = checked.family
    if not family.is_known:
        return _unknown(ChipReason.FAMILY_UNKNOWN)
    if not family.is_delivery:
        return _CLEAR
    delivery = checked.delivery_ms
    if delivery is None:
        return _unknown(ChipReason.NO_DELIVERY_DATE)
    return _HOLDS if now >= delivery - window else _CLEAR


def _session_reading(
    group: SessionGroup, sessions: SessionState | TradingSchedule, now: int, horizon: int
) -> ChipReading:
    """The reading of the sessions of ``group`` from ``now`` to the pre-close ``horizon``.

    The risk session gate admits an entry only when open sessions of the group, each starting
    where the one before it ends, cover every instant from ``now`` to beyond ``horizon``. The walk
    takes the one session that contains ``now``, then the one that contains the end of each open
    session while that end is not beyond ``horizon``. A NO_TRADING session on the way HOLDS (the
    market is closed now or closes before the horizon); an open chain that reaches beyond the
    horizon is CLEAR. No session at ``now`` (NO_CURRENT_SESSION) or at a later end
    (NO_NEXT_SESSION), a second session covering any instant of a step up to the horizon
    (SESSION_AMBIGUOUS) and a session of type UNKNOWN on the way (SESSION_TYPE_UNKNOWN) are
    UNKNOWN. Every step moves past the end of one session, so the walk ends.
    """
    source = sessions.sessions if isinstance(sessions, TradingSchedule) else (sessions,)
    rows = tuple(row for row in source if row.group is group)
    moment = now
    while True:
        current = [row for row in rows if row.contains(moment)]
        if not current:
            first = moment == now
            return _unknown(ChipReason.NO_CURRENT_SESSION if first else ChipReason.NO_NEXT_SESSION)
        end = current[0].end_ms
        inside = [row for row in rows if moment < row.start_ms < end and row.start_ms <= horizon]
        if len(current) > 1 or inside:
            return _unknown(ChipReason.SESSION_AMBIGUOUS)
        kind = current[0].session_type
        if kind is SessionType.NO_TRADING:
            return _HOLDS
        if kind not in _OPEN_SESSIONS:
            return _unknown(ChipReason.SESSION_TYPE_UNKNOWN)
        moment = end
        if moment > horizon:
            return _CLEAR


def session_closed(
    record: ContractRecord,
    sessions: SessionState | TradingSchedule | None,
    now_ms: int,
    pre_close_cutoff_ms: int,
) -> ChipReading:
    """HOLDS when the underlying's market group is closed at ``now_ms`` or closes by the horizon.

    The horizon is ``now_ms + pre_close_cutoff_ms``; ``pre_close_cutoff_ms`` is the caller's: the
    CURRENT risk limit ``tradfi_pre_close_cutoff_s`` x 1000. This is the risk session gate's rule
    (SESSION_CLOSED): an entry needs open sessions of the group, each starting where the one before
    it ends, from now to beyond the horizon. So the chip HOLDS when the group is in a NO_TRADING
    session at ``now_ms``, or when its open sessions end at or before the horizon and a NO_TRADING
    session follows; it is CLEAR when the open sessions reach beyond the horizon. The contracts the
    risk session gate skips (not TradFi, on a coin or index underlying) are CLEAR. ``sessions`` is
    the latest ``tradingSession`` state or the REST ``TradingSchedule``; a caller whose source is
    older than its age limit passes None. A scheduled underlying without a schedule key, no
    source, and a source that cannot tell (no session at ``now_ms``, none after an open session
    that ends by the horizon, two at one instant, a session of type UNKNOWN) are UNKNOWN with their
    reason: the risk engine refuses an entry in every one of them (SESSION_CLOSED).

    Raises:
        TypeError: ``record`` is not a ``ContractRecord`` or ``sessions`` not a source or None.
        ValueError: ``now_ms`` or ``pre_close_cutoff_ms`` is not a native int of at least 0.
    """
    checked = _record(record)
    source: object = sessions
    if source is not None and type(source) not in _SESSION_SOURCES:
        raise TypeError("sessions is a SessionState, a TradingSchedule or None")
    now = _time(now_ms, "now_ms")
    cutoff = _time(pre_close_cutoff_ms, "pre_close_cutoff_ms")
    if (
        checked.family is not ContractFamily.TRADIFI_PERPETUAL
        and checked.underlying in _ROUND_THE_CLOCK
    ):
        return _CLEAR
    group = checked.session_group
    if group is SessionGroup.NONE:
        return _unknown(ChipReason.NO_SCHEDULE_KEY)
    if sessions is None:
        return _unknown(ChipReason.NO_SESSION_SOURCE)
    return _session_reading(group, sessions, now, now + cutoff)


def listing_cooldown(record: ContractRecord, now_ms: int, cooldown_ms: int) -> ChipReading:
    """HOLDS while ``now_ms`` is before ``onboard_ms + cooldown_ms``.

    ``cooldown_ms`` is the caller's: the CURRENT risk limit ``new_listing_cooldown_hours`` in
    milliseconds. The risk engine admits an entry once ``now - onboard >= cooldown``, so the chip
    ends at that instant. A record without ``onboard_ms`` is UNKNOWN (NO_ONBOARD_DATE): the risk
    engine refuses such a contract as LIQUIDITY_UNKNOWN.

    Raises:
        TypeError: ``record`` is not a ``ContractRecord``.
        ValueError: ``now_ms`` or ``cooldown_ms`` is not a native int of at least 0.
    """
    checked = _record(record)
    now = _time(now_ms, "now_ms")
    cooldown = _time(cooldown_ms, "cooldown_ms")
    onboard = checked.onboard_ms
    if onboard is None:
        return _unknown(ChipReason.NO_ONBOARD_DATE)
    return _HOLDS if now < onboard + cooldown else _CLEAR


@dataclass(frozen=True, slots=True, kw_only=True)
class EligibilityChips:
    """The reading of every chip of one record at one moment, one per ``EligibilityChip``.

    ``held`` lists the chips that hold and ``unknown`` the chips that cannot be told, with their
    reasons, both in the order of ``EligibilityChip``; a chip in neither is clear. The browser shows
    an UNKNOWN chip as missing with its reason (law 6), never as clear. ``delivery_window_ms`` is
    the window the delivery chip was read against (the caller's CURRENT ``min_time_to_delivery_s``
    x 1000): the label of DELIVERY_WITHIN_48H shows it, so a tightened limit is never labelled with
    the 48 h default.
    """

    readings: tuple[ChipReading, ...]
    delivery_window_ms: int

    def __post_init__(self) -> None:
        """Refuse anything but one ChipReading per chip, in the order of ``EligibilityChip``, and
        an applied window that is not a native int of at least 0."""
        readings: object = self.readings
        if (
            type(readings) is not tuple
            or len(readings) != len(EligibilityChip)
            or any(type(reading) is not ChipReading for reading in readings)
        ):
            raise ValueError("eligibility chips hold one ChipReading per EligibilityChip")
        window: object = self.delivery_window_ms
        if type(window) is not int or window < 0:
            raise ValueError("the applied delivery window is a native int of at least 0")

    def reading(self, chip: EligibilityChip) -> ChipReading:
        """The reading of ``chip``."""
        return self.readings[list(EligibilityChip).index(chip)]

    @property
    def held(self) -> tuple[EligibilityChip, ...]:
        """The chips that hold, in the order of ``EligibilityChip``."""
        return tuple(
            chip
            for chip, reading in zip(EligibilityChip, self.readings, strict=True)
            if reading.state is ChipState.HOLDS
        )

    @property
    def unknown(self) -> tuple[tuple[EligibilityChip, ChipReason], ...]:
        """The chips that cannot be told and their reasons, in the order of ``EligibilityChip``."""
        pairs: list[tuple[EligibilityChip, ChipReason]] = []
        for chip, reading in zip(EligibilityChip, self.readings, strict=True):
            reason = reading.reason
            if reason is not None:
                pairs.append((chip, reason))
        return tuple(pairs)


def eligibility_chips(
    record: ContractRecord,
    now_ms: int,
    *,
    sessions: SessionState | TradingSchedule | None,
    listing_cooldown_ms: int,
    delivery_window_ms: int,
    pre_close_cutoff_ms: int,
    facts: CallerChipFacts,
) -> EligibilityChips:
    """The reading of every chip of ``record`` at ``now_ms``.

    Three are derived here (listing cooldown, session closed up to the pre-close horizon, delivery
    within the window), from the caller's current risk limits in milliseconds; the other four are
    the caller's ``facts``, a None fact being UNKNOWN (NOT_SUPPLIED). The result carries the
    delivery window it applied.
    """
    checked: object = facts
    if type(checked) is not CallerChipFacts:
        raise TypeError("a CallerChipFacts is required")
    readings = {
        EligibilityChip.BELOW_VOLUME_FLOOR: _supplied(facts.below_volume_floor),
        EligibilityChip.LISTING_COOLDOWN: listing_cooldown(record, now_ms, listing_cooldown_ms),
        EligibilityChip.SESSION_CLOSED: session_closed(
            record, sessions, now_ms, pre_close_cutoff_ms
        ),
        EligibilityChip.DELIVERY_WITHIN_48H: delivery_chip(record, now_ms, delivery_window_ms),
        EligibilityChip.REDUCE_ONLY: _supplied(facts.reduce_only),
        EligibilityChip.LOCKED_FOR_YOU: _supplied(facts.locked_for_you),
        EligibilityChip.MANAGED_BY_BRAIN: _supplied(facts.managed_by_brain),
    }
    return EligibilityChips(
        readings=tuple(readings[chip] for chip in EligibilityChip),
        delivery_window_ms=delivery_window_ms,
    )


# ---------------------------------------------------------------------------------------------
# Spread
# ---------------------------------------------------------------------------------------------


class SpreadReason(StrEnum):
    """Why a top has no spread figure.

    ZERO_TOP: a price or a quantity of the top is zero (or below). CROSSED_TOP: the bid is at or
    above the ask, crossed or locked (MD-23).
    """

    ZERO_TOP = "ZERO_TOP"
    CROSSED_TOP = "CROSSED_TOP"


@dataclass(frozen=True, slots=True)
class SpreadBps:
    """The spread of a top in basis points of its mid, or the closed reason there is none."""

    bps: Decimal | None
    reason: SpreadReason | None

    def __post_init__(self) -> None:
        """Refuse a spread that is neither a positive finite Decimal nor a closed reason."""
        value: object = self.bps
        reason: object = self.reason
        if value is None:
            if type(reason) is not SpreadReason:
                raise ValueError("a spread without a figure needs its closed reason")
        elif (
            type(value) is not Decimal or not value.is_finite() or value <= 0 or reason is not None
        ):
            raise ValueError("a spread figure is a positive finite Decimal without a reason")


def spread_bps(top: BookTopView) -> SpreadBps:
    """``(ask - bid) / mid`` in basis points, ``mid = (ask + bid) / 2``, as an exact Decimal.

    The figure ``20000 x (ask - bid) / (ask + bid)`` is computed on exact rationals: a terminating
    result is exact and any other is rounded once, ROUND_HALF_EVEN, to at least
    ``CALCULATION_PRECISION`` significant digits; no float is involved. A top with a zero price or
    quantity is ZERO_TOP and a crossed or locked top is CROSSED_TOP; neither becomes a number.

    Raises:
        TypeError: ``top`` is not a ``BookTopView`` or one of its figures is not a Decimal.
        ValueError: a figure of ``top`` is not finite.
    """
    checked: object = top
    if type(checked) is not BookTopView:
        raise TypeError("a BookTopView is required")
    figures = (
        _finite(top.bid, "bid"),
        _finite(top.bid_quantity, "bid_quantity"),
        _finite(top.ask, "ask"),
        _finite(top.ask_quantity, "ask_quantity"),
    )
    if min(figures) <= 0:
        return SpreadBps(bps=None, reason=SpreadReason.ZERO_TOP)
    if top.bid >= top.ask:
        return SpreadBps(bps=None, reason=SpreadReason.CROSSED_TOP)
    bid = Fraction(top.bid)
    ask = Fraction(top.ask)
    return SpreadBps(bps=_display(_SPREAD_SCALE * (ask - bid) / (ask + bid)), reason=None)


# ---------------------------------------------------------------------------------------------
# Grouped book
# ---------------------------------------------------------------------------------------------


class BookReason(StrEnum):
    """Why a view was not grouped.

    CROSSED_VIEW: its best bid is at or above its best ask. STEP_ABOVE_BID: a bid the grouping
    would list is below one ``step``, so its bucket ``floor(price / step) x step`` would be priced
    0: the step is too coarse for this book, and no grouped level is ever shown at price 0.
    """

    CROSSED_VIEW = "CROSSED_VIEW"
    STEP_ABOVE_BID = "STEP_ABOVE_BID"


@dataclass(frozen=True, slots=True)
class GroupedBook:
    """A book view summed into price buckets of ``step``, best first, at most 20 per side.

    A bid joins the bucket ``floor(price / step) x step`` and an ask the bucket ``ceil(price /
    step) x step``: a grouped bid never rises and a grouped ask never falls, so an uncrossed view
    never gives a crossed or locked grouped top. Quantities are exact Decimal sums. A bucket is
    listed only when all of it lies inside the view's frontier; ``group_book`` never lists a bid
    bucket priced 0 (it refuses the grouping, STEP_ABOVE_BID). ``complete_bid`` (``complete_ask``)
    is True only when the view's side is complete and every bucket of it is listed. When
    ``reason`` is set nothing is listed and nothing is claimed complete.
    """

    step: Decimal
    bids: tuple[Level, ...]
    asks: tuple[Level, ...]
    complete_bid: bool
    complete_ask: bool
    reason: BookReason | None = None

    def __post_init__(self) -> None:
        """Refuse a grouping that lists too much, claims a refused side or has a crossed top."""
        if self.reason is not None:
            if self.bids or self.asks or self.complete_bid or self.complete_ask:
                raise ValueError("a refused grouping lists nothing and claims nothing")
            return
        if len(self.bids) > MAX_BOOK_LEVELS or len(self.asks) > MAX_BOOK_LEVELS:
            raise ValueError(f"a grouped side lists at most {MAX_BOOK_LEVELS} levels")
        if self.bids and self.asks and self.bids[0][0] >= self.asks[0][0]:
            raise ValueError("a grouped top is never crossed or locked")


def _check_side(
    levels: tuple[Level, ...], frontier: Decimal | None, *, complete: bool, is_bid: bool
) -> None:
    """Refuse a side no book view holds: flags at odds, a bad level, levels not best first."""
    flag: object = complete
    if type(flag) is not bool or flag is not (frontier is None):
        raise ValueError("the complete flag and the frontier of a side disagree")
    if frontier is not None and _finite(frontier, "frontier") <= 0:
        raise ValueError("a frontier is a positive price")
    previous: Decimal | None = None
    for price, quantity in levels:
        if _finite(price, "price") <= 0 or _finite(quantity, "quantity") <= 0:
            raise ValueError("a listed level has a positive price and quantity")
        if previous is not None and (price >= previous if is_bid else price <= previous):
            raise ValueError("the levels of a side are listed best first, once each")
        previous = price


def _known(boundary: Fraction, edge: Fraction, *, is_bid: bool) -> bool:
    """True when the far boundary of a bucket lies inside the frontier ``edge``: then every level
    of the bucket is listed (a bid bucket ends at its floor, an ask bucket at its ceiling)."""
    return boundary >= edge if is_bid else boundary <= edge


def _group_side(
    levels: tuple[Level, ...], step: Fraction, frontier: Decimal | None, *, is_bid: bool
) -> list[tuple[int, Fraction]]:
    """The buckets of one side as (index, summed quantity), best first, each wholly known."""
    edge = None if frontier is None else Fraction(frontier)
    sums: dict[int, Fraction] = {}
    for price, quantity in levels:
        ratio = Fraction(price) / step
        index = math.floor(ratio) if is_bid else math.ceil(ratio)
        if edge is None or _known(index * step, edge, is_bid=is_bid):
            sums[index] = sums.get(index, Fraction(0)) + Fraction(quantity)
    return sorted(sums.items(), reverse=is_bid)


def _levels_of(buckets: list[tuple[int, Fraction]], step: Fraction) -> tuple[Level, ...]:
    return tuple((_exact(index * step), _exact(quantity)) for index, quantity in buckets)


def _refused(step: Decimal, reason: BookReason) -> GroupedBook:
    return GroupedBook(
        step=step, bids=(), asks=(), complete_bid=False, complete_ask=False, reason=reason
    )


def group_book(view: BookView, step: Decimal, levels: int = MAX_BOOK_LEVELS) -> GroupedBook:
    """``view`` grouped into buckets of ``step``, at most ``levels`` (1 to 20) per side.

    A bucket that would reach past the view's frontier is left out (the view does not know every
    level in it), so the grouping never claims depth beyond the frontier. A view whose best bid is
    at or above its best ask is refused as CROSSED_VIEW (no usable order book produces one). A
    grouping that would list a bid below one ``step`` (its bucket priced 0) is refused as
    STEP_ABOVE_BID; a bid below one step that the frontier or the level count leaves out is not
    listed, so it refuses nothing.

    Raises:
        TypeError: ``view`` is not a ``BookView`` or ``step`` not a Decimal.
        ValueError: ``step`` is not above zero, ``levels`` is not a native int from 1 to 20, or
            the view is malformed (a non-positive level, levels not best first, a complete flag
            at odds with its frontier).
    """
    checked: object = view
    if type(checked) is not BookView:
        raise TypeError("a BookView is required")
    if _finite(step, "step") <= 0:
        raise ValueError("step must be above zero")
    count = _time(levels, "levels")
    if not 1 <= count <= MAX_BOOK_LEVELS:
        raise ValueError(f"levels must be from 1 to {MAX_BOOK_LEVELS}")
    _check_side(view.bids, view.bid_frontier, complete=view.complete_bid, is_bid=True)
    _check_side(view.asks, view.ask_frontier, complete=view.complete_ask, is_bid=False)
    if view.bids and view.asks and view.bids[0][0] >= view.asks[0][0]:
        return _refused(step, BookReason.CROSSED_VIEW)
    size = Fraction(step)
    bids = _group_side(view.bids, size, view.bid_frontier, is_bid=True)
    asks = _group_side(view.asks, size, view.ask_frontier, is_bid=False)
    listed_bids = bids[:count]
    if listed_bids and listed_bids[-1][0] <= 0:
        return _refused(step, BookReason.STEP_ABOVE_BID)
    return GroupedBook(
        step=step,
        bids=_levels_of(listed_bids, size),
        asks=_levels_of(asks[:count], size),
        complete_bid=view.complete_bid and len(bids) <= count,
        complete_ask=view.complete_ask and len(asks) <= count,
    )
