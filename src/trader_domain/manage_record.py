"""OP18 record fields (L0): one finished trade's management observations mapped to the LE2
learning record values (``TradePath``, the ``TradeTiming.entry_to_stop_window_ms`` input) and a
small exit summary.

Owner document: the Phase 10-11 plan of 2026-10-15 (.cache/p10-design/PLAN.md), task OP18 Files
    "TrainingExample fields (the LE2 recorder): regime v0 and v1 at entry and exit, exit_source,
    MFE and MAE times, the entry-to-stop window, partials, funding paid and received, protection
    incidents, the 24 h path" and hand-off HLE-01 (the TrainingExample fields of OP18 go to the
    learning lead); the learning plan (.cache/learning-design/PLAN.md) LE2 "path block: MFE_R and
    MAE_R with times; barrier label; post-exit excursion at 1 h, 4 h and 24 h; PATH_COMPLETE" and
    "timing ... entry_to_stop_window_ms"; the P5 plan "the entry-to-stop window (first fill to
    protection VERIFIED)".
Filled in: Phase 11 (AR-P-11), the L0 mapper of OP18's record fields only. Not here, by the
    slice's scope: the regime v0/v1 fields, the recorder that writes a ``TrainingExample``, the
    runtime that collects these observations, and OP18 acceptance.

The definitions (``s`` is +1 for a long and -1 for a short; ``R`` is ``manage_eval.r_multiple``
over the ``ExitProfile`` fixed at entry, kept as an exact ``Fraction`` and turned into a record
Decimal only by ``ExactRatio.display`` of ``learn_records``, never through a float):

* ``mfe_r``/``mae_r`` are the R of the final ``ManageState``'s best and worst marks, with their
  times. They are recorded only when the caller observed the whole in-trade mark path; with a
  gap they are ``None`` (an extreme seen through a gap is only a bound), never zero.
* The barrier label compares the first touch of TP1 (the profile's first target anchor) with the
  first touch of the stop FIXED AT ENTRY on the observed mark path: the earlier one wins, a tie
  is ``STOP_FIRST`` (the same convention as ``brain_targets``: both in one instant is ambiguous and
  scored as the stop), neither is ``NONE``, and an incomplete mark path is ``UNKNOWN``. The
  touches are checked against the extremes: a touch the extremes never reached, or an extreme
  beyond a barrier with no touch, is refused.
* ``post_exit_{1h,4h,24h}_r`` is the excursion after the final exit, ``R(mark) - R(final exit
  price)``, from the first mark at or after ``exit + window`` and no later than
  ``POST_EXIT_MARK_MAX_LAG_NS`` after it; an unknown mark is ``None``. Marks out of time order
  or stale (beyond that bound) are refused, never taken as the window's excursion.
* ``path_complete`` is True only when the in-trade mark path and all three post-exit marks are
  observed.
* ``entry_to_stop_window_ms`` is ``(protection VERIFIED - first fill) / 1e6`` exactly, ``None``
  when the protection was never verified.
* Funding is the signed ``CashEvent`` list (positive received, negative paid) summed per asset;
  ``None`` (unknown) stays ``None``.

SCHEMA GAP for the learning lead (HLE-01): ``TrainingExample`` holds no ``exit_source`` and no
partial-exit list (``learn_records`` is not edited here). ``ExitSummary`` carries them until the
LE2 schema adds them.

Times are the exchange's nanoseconds; times out of order are refused. Pure: no I/O, no clock, no
randomness, no float.
"""

from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from fractions import Fraction
from itertools import pairwise
from typing import Final, Literal

from trader_domain.exchange_models import Asset
from trader_domain.lab_vocab import LabModel, Nanoseconds, Ref
from trader_domain.learn_records import (
    CashEvent,
    ExactRatio,
    LearningRecordDecimal,
    NonNegative,
    Positive,
    TradePath,
)
from trader_domain.manage_eval import r_multiple, side_sign
from trader_domain.manage_vocab import ExitProfile, ManageState, TpKind
from trader_domain.risk_money import _exact_decimal

NS_PER_MS: Final = 1_000_000
HOUR_NS: Final = 3600 * 1_000_000_000
POST_EXIT_WINDOWS_NS: Final = (HOUR_NS, 4 * HOUR_NS, 24 * HOUR_NS)
"""The three post-exit windows of LE2: 1 h, 4 h and 24 h."""
POST_EXIT_MARK_MAX_LAG_NS: Final = 15 * 60 * 1_000_000_000
"""How long after its window's end a post-exit mark may be taken (15 min, a closed bound): a later
mark does not measure that window, so the caller passes ``None`` (path incomplete) instead. It is
well under the 3 h gap between the 1 h and 4 h windows, so marks within it stay in window order."""
SCHEMA_GAPS: Final = ("exit_source", "partials")
"""HLE-01: OP18 fields the TrainingExample schema does not hold yet (carried by ExitSummary)."""


class ExitSource(StrEnum):
    """Who ended the trade."""

    CODE_RULE = "CODE_RULE"
    REVIEW = "REVIEW"
    GUARD = "GUARD"
    MANUAL_STOP = "MANUAL_STOP"


type BarrierLabel = Literal["TP_FIRST", "STOP_FIRST", "NONE", "UNKNOWN"]
"""``TradePath.barrier_label``'s four literals."""


# ---------------------------------------------------------------------------------------------
# Input checks
# ---------------------------------------------------------------------------------------------


def _positive(value: object, what: str) -> Decimal:
    if not isinstance(value, Decimal) or not value.is_finite() or value <= 0:
        raise ValueError(f"{what} must be a finite Decimal above zero")
    return value


def _time(value: object, what: str) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        raise ValueError(f"{what} is an exchange time in ns (an integer of at least 0)")
    return value


def _optional_time(value: object, what: str) -> int | None:
    return None if value is None else _time(value, what)


def _member(value: object, kind: type, what: str) -> None:
    if not isinstance(value, kind):
        raise TypeError(f"{what} is a {kind.__name__}")


def _ref(value: object, what: str) -> str:
    if not isinstance(value, str) or not value:
        raise ValueError(f"{what} is a non-empty reference")
    return value


@dataclass(frozen=True, slots=True, kw_only=True)
class ExitFill:
    """One reducing fill (a partial or the final exit): its event, quantity, price and time."""

    event_ref: str
    quantity: Decimal
    price: Decimal
    at_ns: int

    def __post_init__(self) -> None:
        """A reference, a quantity and a price above zero, a time."""
        _ref(self.event_ref, "the exit event")
        _positive(self.quantity, "the exit quantity")
        _positive(self.price, "the exit price")
        _time(self.at_ns, "the exit time")


@dataclass(frozen=True, slots=True, kw_only=True)
class PostExitMark:
    """The first mark observed at or after the end of one post-exit window."""

    at_ns: int
    mark: Decimal

    def __post_init__(self) -> None:
        """A time and a mark above zero."""
        _time(self.at_ns, "the post-exit mark time")
        _positive(self.mark, "the post-exit mark")


@dataclass(frozen=True, slots=True, kw_only=True)
class ManageObservation:
    """Everything the record of one finished trade is built from, all explicit.

    ``state`` is the final ``ManageState`` (its fill time, best and worst marks and their times);
    ``mark_path_complete`` says the caller saw every mark from the fill to the final exit;
    ``tp_touch_ns``/``stop_touch_ns`` are the first touches of TP1 and of the entry stop on that
    path; ``exit_fills`` are every reducing fill in time order, the last being the final exit;
    ``funding`` and ``protection_incident_refs`` are ``None`` when unknown; ``post_exit`` holds
    the 1 h, 4 h and 24 h marks, each ``None`` when unknown."""

    profile: ExitProfile
    state: ManageState
    mark_path_complete: bool
    tp_touch_ns: int | None
    stop_touch_ns: int | None
    protection_verified_ns: int | None
    exit_source: ExitSource
    exit_fills: tuple[ExitFill, ...]
    funding: tuple[CashEvent, ...] | None
    protection_incident_refs: tuple[str, ...] | None
    post_exit: tuple[PostExitMark | None, PostExitMark | None, PostExitMark | None]

    def __post_init__(self) -> None:
        """Native members, and every time in order (fill <= touches/extremes <= exit)."""
        _member(self.profile, ExitProfile, "the exit profile")
        _member(self.state, ManageState, "the management state")
        _member(self.mark_path_complete, bool, "mark_path_complete")
        _member(self.exit_source, ExitSource, "the exit source")
        self._check_fills()
        self._check_times()
        self._check_funding()
        if self.protection_incident_refs is not None:
            if not isinstance(self.protection_incident_refs, tuple):
                raise TypeError("protection incident references are a tuple")
            for ref in self.protection_incident_refs:
                _ref(ref, "a protection incident")
        self._check_post_exit()

    def _check_post_exit(self) -> None:
        marks: object = self.post_exit
        if not isinstance(marks, tuple) or len(marks) != len(POST_EXIT_WINDOWS_NS):
            raise ValueError("post-exit marks are a tuple of three (1 h, 4 h, 24 h)")
        present: list[PostExitMark] = []
        for mark in self.post_exit:
            if mark is None:
                continue
            if not isinstance(mark, PostExitMark):
                raise TypeError("a post-exit mark is a PostExitMark")
            present.append(mark)
        if any(first.at_ns > second.at_ns for first, second in pairwise(present)):
            raise ValueError("the post-exit marks are in time order (1 h, 4 h, 24 h)")
        exit_ns = self.exit_ns
        for window, mark in zip(POST_EXIT_WINDOWS_NS, self.post_exit, strict=True):
            if mark is None:
                continue
            if mark.at_ns < exit_ns + window:
                raise ValueError("a post-exit mark lies before the end of its window")
            if mark.at_ns > exit_ns + window + POST_EXIT_MARK_MAX_LAG_NS:
                raise ValueError("a post-exit mark is stale: too long after the end of its window")

    def _check_fills(self) -> None:
        fills: object = self.exit_fills
        if not isinstance(fills, tuple) or not fills:
            raise ValueError("at least one exit fill, as a tuple")
        for fill in self.exit_fills:
            if not isinstance(fill, ExitFill):
                raise TypeError("an exit fill is an ExitFill")
        if any(first.at_ns > second.at_ns for first, second in pairwise(self.exit_fills)):
            raise ValueError("exit fills are in time order")
        if self.exit_fills[0].at_ns < self.state.fill_ns:
            raise ValueError("an exit fill lies before the entry fill")
        refs = tuple(fill.event_ref for fill in self.exit_fills)
        if len(set(refs)) != len(refs):
            raise ValueError("each exit fill event occurs once")
        if sum((Fraction(fill.quantity) for fill in self.exit_fills), Fraction()) != Fraction(
            self.profile.quantity
        ):
            raise ValueError("the exit fills close exactly the entry quantity")

    def _check_times(self) -> None:
        fill_ns = self.state.fill_ns
        exit_ns = self.exit_ns
        if not fill_ns <= self.state.best_at_ns <= exit_ns:
            raise ValueError("the best mark lies between the fill and the exit")
        if not fill_ns <= self.state.worst_at_ns <= exit_ns:
            raise ValueError("the worst mark lies between the fill and the exit")
        verified = _optional_time(self.protection_verified_ns, "the protection VERIFIED time")
        if verified is not None and verified < fill_ns:
            raise ValueError("the protection is verified after the first fill")
        for touch, what in ((self.tp_touch_ns, "TP1"), (self.stop_touch_ns, "the stop")):
            at_ns = _optional_time(touch, f"the {what} touch time")
            if at_ns is not None and not fill_ns <= at_ns <= exit_ns:
                raise ValueError(f"the {what} touch lies between the fill and the exit")

    def _check_funding(self) -> None:
        if self.funding is None:
            return
        if not isinstance(self.funding, tuple):
            raise TypeError("funding events are a tuple")
        refs: set[str] = set()
        for event in self.funding:
            checked = CashEvent.model_validate(event)
            if checked.liquidity != "FUNDING":
                raise ValueError("a funding event has FUNDING liquidity")
            if not self.state.fill_ns <= checked.at_ns <= self.exit_ns:
                raise ValueError("a funding event lies between the fill and the exit")
            if checked.event_ref in refs:
                raise ValueError("each funding event occurs once")
            refs.add(checked.event_ref)

    @property
    def exit_ns(self) -> int:
        """The time of the final exit fill."""
        return self.exit_fills[-1].at_ns


# ---------------------------------------------------------------------------------------------
# Output values
# ---------------------------------------------------------------------------------------------


class ExitPartial(LabModel):
    """One reducing fill as recorded: its quantity, price, time and R."""

    event_ref: Ref
    quantity: Positive
    price: Positive
    at_ns: Nanoseconds
    r: LearningRecordDecimal


class FundingTotal(LabModel):
    """Funding of one asset over the trade: paid and received, each zero or more."""

    asset: Asset
    paid: NonNegative
    received: NonNegative


class ExitSummary(LabModel):
    """The OP18 exit fields the TrainingExample schema does not hold yet (SCHEMA_GAPS), plus the
    funding totals and protection incidents of the same observation."""

    exit_source: ExitSource
    exit_ns: Nanoseconds
    final_exit: ExitPartial
    partials: tuple[ExitPartial, ...]
    funding: tuple[FundingTotal, ...] | None
    protection_incident_refs: tuple[Ref, ...] | None


class ManageRecordFields(LabModel):
    """The mapped record: the path block, the timing input and the exit summary."""

    path: TradePath
    entry_to_stop_window_ms: NonNegative | None
    exit: ExitSummary


# ---------------------------------------------------------------------------------------------
# The mapping
# ---------------------------------------------------------------------------------------------


def record_r(value: Fraction) -> Decimal:
    """An exact R as a record Decimal (``ExactRatio.display``, prec 34), never a float."""
    if not isinstance(value, Fraction):
        raise TypeError("an R is an exact Fraction")
    return ExactRatio.of(value).display()


def barrier_label(
    *, complete: bool, tp_touch_ns: int | None, stop_touch_ns: int | None
) -> BarrierLabel:
    """The barrier label: UNKNOWN without the whole path, the earlier touch, STOP_FIRST on a tie,
    NONE when neither barrier was touched."""
    if not complete:
        return "UNKNOWN"
    if tp_touch_ns is None and stop_touch_ns is None:
        return "NONE"
    if stop_touch_ns is None:
        return "TP_FIRST"
    if tp_touch_ns is None or stop_touch_ns <= tp_touch_ns:
        return "STOP_FIRST"
    return "TP_FIRST"


def entry_to_stop_window_ms(first_fill_ns: int, verified_ns: int | None) -> Decimal | None:
    """First fill to protection VERIFIED, in exact milliseconds; ``None`` when never verified.

    Raises:
        ValueError: the verification lies before the fill.
    """
    fill = _time(first_fill_ns, "the first fill time")
    verified = _optional_time(verified_ns, "the protection VERIFIED time")
    if verified is None:
        return None
    if verified < fill:
        raise ValueError("the protection is verified after the first fill")
    return record_r(Fraction(verified - fill, NS_PER_MS))


def _tp1_reached(profile: ExitProfile, best_mark: Decimal) -> bool | None:
    """Whether the best mark reached TP1's anchor; ``None`` when the profile has no ladder."""
    if not profile.take_profits:
        return None
    target = profile.take_profits[0]
    if target.kind is TpKind.R_MULTIPLE:
        return r_multiple(profile, best_mark) >= Fraction(target.value)
    sign = side_sign(profile.side)
    return sign * (Fraction(best_mark) - Fraction(target.value)) >= 0


def _check_touches(observation: ManageObservation) -> None:
    """Touches and extremes agree on the whole observed path (refused otherwise)."""
    profile, state = observation.profile, observation.state
    tp_touch, stop_touch = observation.tp_touch_ns, observation.stop_touch_ns
    reached = _tp1_reached(profile, state.best_mark)
    if reached is None and tp_touch is not None:
        raise ValueError("a TP1 touch without a take-profit ladder")
    if reached is not None and reached != (tp_touch is not None):
        raise ValueError("the TP1 touch and the best mark disagree")
    if tp_touch is not None and tp_touch > state.best_at_ns:
        raise ValueError("the TP1 touch lies after the best mark that reached it")
    stopped = r_multiple(profile, state.worst_mark) <= -1
    if stopped != (stop_touch is not None):
        raise ValueError("the stop touch and the worst mark disagree")
    if stop_touch is not None and stop_touch > state.worst_at_ns:
        raise ValueError("the stop touch lies after the worst mark that reached it")


def _partial(profile: ExitProfile, fill: ExitFill) -> ExitPartial:
    return ExitPartial(
        event_ref=fill.event_ref,
        quantity=fill.quantity,
        price=fill.price,
        at_ns=fill.at_ns,
        r=record_r(r_multiple(profile, fill.price)),
    )


def _funding_totals(events: tuple[CashEvent, ...] | None) -> tuple[FundingTotal, ...] | None:
    if events is None:
        return None
    paid: dict[str, Fraction] = {}
    received: dict[str, Fraction] = {}
    for event in events:
        paid.setdefault(event.asset, Fraction())
        received.setdefault(event.asset, Fraction())
        if event.amount < 0:
            paid[event.asset] -= Fraction(event.amount)
        else:
            received[event.asset] += Fraction(event.amount)
    return tuple(
        FundingTotal(
            asset=asset, paid=_exact_decimal(paid[asset]), received=_exact_decimal(received[asset])
        )
        for asset in sorted(paid)
    )


def _post_exit_r(
    profile: ExitProfile, final_price: Decimal, mark: PostExitMark | None
) -> Decimal | None:
    if mark is None:
        return None
    return record_r(r_multiple(profile, mark.mark) - r_multiple(profile, final_price))


def trade_path(observation: ManageObservation) -> TradePath:
    """The LE2 path block of one finished trade (``TradePath``, through its own validators).

    Raises:
        ValueError: the extremes lie on the wrong side of the entry, or touches and extremes
            disagree.
    """
    profile, state = observation.profile, observation.state
    complete = observation.mark_path_complete
    mfe = r_multiple(profile, state.best_mark)
    mae = r_multiple(profile, state.worst_mark)
    if mfe < 0 or mae > 0:
        raise ValueError("the best mark is never worse, the worst never better, than the entry")
    if complete:
        _check_touches(observation)
    final_price = observation.exit_fills[-1].price
    post = tuple(_post_exit_r(profile, final_price, mark) for mark in observation.post_exit)
    return TradePath(
        mfe_r=record_r(mfe) if complete else None,
        mfe_at_ns=state.best_at_ns if complete else None,
        mae_r=record_r(mae) if complete else None,
        mae_at_ns=state.worst_at_ns if complete else None,
        barrier_label=barrier_label(
            complete=complete,
            tp_touch_ns=observation.tp_touch_ns,
            stop_touch_ns=observation.stop_touch_ns,
        ),
        post_exit_1h_r=post[0],
        post_exit_4h_r=post[1],
        post_exit_24h_r=post[2],
        path_complete=complete and all(value is not None for value in post),
    )


def exit_summary(observation: ManageObservation) -> ExitSummary:
    """The exit source, the final exit and the partials before it, funding and incidents."""
    profile = observation.profile
    fills = tuple(_partial(profile, fill) for fill in observation.exit_fills)
    return ExitSummary(
        exit_source=observation.exit_source,
        exit_ns=observation.exit_ns,
        final_exit=fills[-1],
        partials=fills[:-1],
        funding=_funding_totals(observation.funding),
        protection_incident_refs=observation.protection_incident_refs,
    )


def manage_record(observation: ManageObservation) -> ManageRecordFields:
    """Map one finished trade's management observations to its record fields."""
    if not isinstance(observation, ManageObservation):
        raise TypeError("a ManageObservation is required")
    return ManageRecordFields(
        path=trade_path(observation),
        entry_to_stop_window_ms=entry_to_stop_window_ms(
            observation.state.fill_ns, observation.protection_verified_ns
        ),
        exit=exit_summary(observation),
    )
