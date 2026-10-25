"""SurgeDetector and SurgeRecord: the scout's alarm on a sudden move, and the record of every move
that the catch rate counts (L0).

"Did this pair just move hard enough, on enough volume, to look at it now; and which moves must the
catch rate count, whether we traded them or not?" Two separate tests on the kline features of one
pair (``scan_features.KlineFeatures``, scan-grade), judged by ``scan_features.surge_test`` against
exact ``Decimal`` thresholds; this module holds no float (plan PLN-3):

* ALARM: ``|z_60| >= k_alarm`` (default 6) and ``VR_60 >= m_alarm`` (default 5); a PUMP when
  ``z_60 > 0``, a DUMP when below. It is EDGE-triggered per pair: one ``SurgeAlarm`` when the test
  becomes true (or turns to the other direction); it re-arms when the test is false again. An
  unknown feature changes nothing (no alarm, no re-arm). The plan writes ``z_60 >= k_alarm``; the
  alarm here is symmetric and carries the direction, so a consumer that wants pumps only reads
  ``kind`` (decision taken here: a crash of an altcoin is as much a reason to look).
* RECORD: a ``SurgeRecord`` is opened for every move with ``|r_60s| >= pump_sigma x sigma_1m``
  (``learn.shadow.pump_sigma``, 6; that is ``|z_60| >= 6``) AND ``|r_60s| >= cost_multiple x
  C_rt_est`` of the pair (4 x its estimated round-trip cost as a fraction of price), on ANY pair
  and whatever its tier: these records are the catch-rate denominator. One record per pair and
  move: a move of one direction lasts while qualifying pushes keep coming less than ``quiet_ms``
  (60 s) apart; a move of the other direction opens a new record at once.
* DETECTION: a move is DETECTED at the first push of the move at which the alarm test holds in the
  move's direction (the moment the scout would act on it). That push gives ``detect_ms`` (when the
  detector ran, on the exchange-corrected clock) and ``detect_price`` (its close). A record opened
  at such a push carries its detection; otherwise the detector reports a ``SurgeDetection`` at the
  later push and ``with_detection`` records it. A move that never alarms stays undetected (None),
  and its slippage against the detect price is None.

``SurgeRecord`` holds: the pair, the tier at detection, the first qualifying E and the kline T (bar
close time), the receipt time of that push on the exchange-corrected clock with its offset
uncertainty, the detection time and price, then (filled later, each once and in time order)
promotion, first hot frame, send, acknowledgement and first fill, the fill VWAP, the slippage in
bps against the detect price and against the E price (positive = worse for the side traded), the
outcome (OPEN, then TRADED or SKIPPED with its ``MissReason``) and the path marks at +1, +5, +15,
+60 min and +24 h (filled by OP14). The trading steps (send, acknowledgement, fill) need an OPEN
outcome: a SKIPPED record never gets a fill. Prices are ``Decimal``: the scan-grade close is
carried as the shortest decimal text that reads back as the same double (``scan_price``). The
feature values are carried as ``Decimal`` quantised to 1E-9. ``surge_id`` is
``scan_vocab.surge_id_of`` (symbol, kind, first E).

Owner document: .cache/p10-design/PLAN.md (Phases 10-11, 2026-10-15), 4.2 (surge.py:
    SurgeDetector and SurgeRecord), task OP7 (SurgeDetector: the ALARM and the record rule and the
    record's fields: first qualifying E and T, receipt, detection, ..., slippage against the detect
    price and against the E price), task OP8 (SURGE_ALARM frames carry the scan-grade values and the
    kline E and T), task OP14 (exactly one record per symbol and move; the path marks), laws L15
    (labels) and PLN-3 (no float here); docs/spec/readme-answers.md 2026-10-15 "Pumps happen in a
    fraction of a second" (event, receive and detection times recorded for every sudden move).
Filled in: Phase 10 Lane E (task OP7, L0 part), 2026-10-23. Decisions taken here: the symmetric
    alarm with a direction; the move boundary ``quiet_ms``; the slippage sign by the side traded.
    Review round 2 (2026-10-23): detection is the move's first alarming push (it was the first
    qualifying push, so the two slippages were always equal); send, acknowledgement and fill need
    an OPEN outcome; the thresholds, the cost and the alarm values are ``Decimal``.

Pure L0: no I/O, no clock, no randomness.
"""

from dataclasses import dataclass, replace
from decimal import ROUND_HALF_EVEN, Context, Decimal, localcontext
from typing import Final

from trader_domain.contract_family import decimal_text
from trader_domain.exchange_models import PositionDirection
from trader_domain.scan_features import KlineFeatures, SurgeTest, surge_test
from trader_domain.scan_vocab import (
    MissReason,
    SurgeKind,
    SurgeOutcome,
    Tier,
    ValueLabel,
    surge_id_of,
)

DEFAULT_K_ALARM: Final = Decimal(6)
"""OP7: an ALARM when z_60 >= k_alarm (default 6)."""
DEFAULT_M_ALARM: Final = Decimal(5)
"""OP7: ... and VR_60 >= m_alarm (default 5)."""
DEFAULT_PUMP_SIGMA: Final = Decimal(6)
"""OP7: learn.shadow.pump_sigma (6)."""
DEFAULT_COST_MULTIPLE: Final = Decimal(4)
"""OP7: |r_60s| >= 4 x C_rt_est of the pair."""
DEFAULT_QUIET_MS: Final = 60_000
"""Engineering bound, no document id: a move ends after one 60 s window with no qualifying push."""
PATH_HORIZONS_S: Final = (60, 300, 900, 3600, 86_400)
"""OP14: path marks at +1, +5, +15 and +60 min and +24 h."""
BPS: Final = 10_000
SLIPPAGE_QUANTUM: Final = Decimal("1E-4")
"""Slippage in bps to four decimals."""

_CTX: Final = Context(prec=50, rounding=ROUND_HALF_EVEN)


# ---------------------------------------------------------------------------------------------
# Parameters and inputs
# ---------------------------------------------------------------------------------------------


def _whole(value: object, name: str, minimum: int = 0) -> int:
    if type(value) is not int or value < minimum:
        raise ValueError(f"{name} must be an integer of at least {minimum}")
    return value


def _decimal(value: object, name: str, *, positive: bool) -> Decimal:
    if not isinstance(value, Decimal) or not value.is_finite():
        raise ValueError(f"{name} must be a finite Decimal")
    if value < 0 or (positive and value == 0):
        raise ValueError(f"{name} must be {'above' if positive else 'at least'} zero")
    return value


def _price(value: object, name: str) -> Decimal:
    return _decimal(value, name, positive=True)


@dataclass(frozen=True, slots=True, kw_only=True)
class SurgeParams:
    """The detector's parameters (plain frozen values until OP12 binds ParamSpecs)."""

    k_alarm: Decimal = DEFAULT_K_ALARM
    m_alarm: Decimal = DEFAULT_M_ALARM
    pump_sigma: Decimal = DEFAULT_PUMP_SIGMA
    cost_multiple: Decimal = DEFAULT_COST_MULTIPLE
    quiet_ms: int = DEFAULT_QUIET_MS

    def __post_init__(self) -> None:
        """Refuse a threshold that is not a finite Decimal above zero."""
        for name in ("k_alarm", "m_alarm", "pump_sigma", "cost_multiple"):
            _decimal(getattr(self, name), name, positive=True)
        _whole(self.quiet_ms, "quiet_ms", 1)


@dataclass(frozen=True, slots=True, kw_only=True)
class SurgeContext:
    """What the caller knows about the push besides its features."""

    tier: Tier
    round_trip_cost_fraction: Decimal
    """C_rt_est: the pair's estimated round-trip cost as a fraction of price (fees and spread)."""
    receipt_ms: int
    """When the frame arrived, on the exchange-corrected clock."""
    offset_uncertainty_ms: int
    detect_ms: int
    """When the detector ran, on the exchange-corrected clock (at or after the receipt)."""

    def __post_init__(self) -> None:
        """Refuse a value out of range."""
        if not isinstance(self.tier, Tier):
            raise TypeError("tier must be a Tier")
        _decimal(self.round_trip_cost_fraction, "round_trip_cost_fraction", positive=False)
        _whole(self.receipt_ms, "receipt_ms")
        _whole(self.offset_uncertainty_ms, "offset_uncertainty_ms")
        _whole(self.detect_ms, "detect_ms")
        if self.detect_ms < self.receipt_ms:
            raise ValueError("detect_ms is before receipt_ms")


@dataclass(frozen=True, slots=True, kw_only=True)
class SurgeAlarm:
    """One alarm (the SURGE_ALARM frame of OP8): the scan-grade values (1E-9) and the kline E and
    T."""

    symbol: str
    kind: SurgeKind
    tier: Tier
    event_ms: int
    bar_close_ms: int
    z_60: Decimal
    vr_60: Decimal
    r_60s: Decimal
    label: ValueLabel = ValueLabel.SCAN_GRADE


@dataclass(frozen=True, slots=True, kw_only=True)
class SurgeDetection:
    """The detection of a move recorded earlier: the alarming push's time and close."""

    surge_id: str
    detect_ms: int
    detect_price: Decimal


# ---------------------------------------------------------------------------------------------
# The record
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class SurgeRecord:
    """One qualifying move of one pair (the catch-rate denominator); see the module docstring."""

    surge_id: str
    symbol: str
    kind: SurgeKind
    tier: Tier
    first_event_ms: int
    bar_close_ms: int
    receipt_ms: int
    offset_uncertainty_ms: int
    event_price: Decimal
    z_60: Decimal
    r_60s: Decimal
    vr_60: Decimal | None
    detect_ms: int | None = None
    detect_price: Decimal | None = None
    promote_ms: int | None = None
    first_hot_frame_ms: int | None = None
    send_ms: int | None = None
    ack_ms: int | None = None
    first_fill_ms: int | None = None
    fill_vwap: Decimal | None = None
    fill_side: PositionDirection | None = None
    slippage_vs_detect_bps: Decimal | None = None
    slippage_vs_event_bps: Decimal | None = None
    outcome: SurgeOutcome = SurgeOutcome.OPEN
    miss_reason: MissReason | None = None
    path_marks: tuple[tuple[int, Decimal], ...] = ()
    label: ValueLabel = ValueLabel.SCAN_GRADE

    def to_record(self) -> dict[str, object]:
        """The flat record for canonical JSON (Decimals as text, enums as values)."""

        def text(value: Decimal | None) -> str | None:
            return None if value is None else decimal_text(value)

        return {
            "record_kind": "surge",
            "surge_id": self.surge_id,
            "symbol": self.symbol,
            "kind": self.kind.value,
            "tier": self.tier.value,
            "first_event_ms": self.first_event_ms,
            "bar_close_ms": self.bar_close_ms,
            "receipt_ms": self.receipt_ms,
            "offset_uncertainty_ms": self.offset_uncertainty_ms,
            "detect_ms": self.detect_ms,
            "event_price": text(self.event_price),
            "detect_price": text(self.detect_price),
            "z_60": text(self.z_60),
            "r_60s": text(self.r_60s),
            "vr_60": text(self.vr_60),
            "promote_ms": self.promote_ms,
            "first_hot_frame_ms": self.first_hot_frame_ms,
            "send_ms": self.send_ms,
            "ack_ms": self.ack_ms,
            "first_fill_ms": self.first_fill_ms,
            "fill_vwap": text(self.fill_vwap),
            "fill_side": None if self.fill_side is None else self.fill_side.value,
            "slippage_vs_detect_bps": text(self.slippage_vs_detect_bps),
            "slippage_vs_event_bps": text(self.slippage_vs_event_bps),
            "outcome": self.outcome.value,
            "miss_reason": None if self.miss_reason is None else self.miss_reason.value,
            "path_marks": [[horizon, decimal_text(mark)] for horizon, mark in self.path_marks],
            "label": self.label.value,
        }


def _open_record(
    features: KlineFeatures, kind: SurgeKind, test: SurgeTest, context: SurgeContext
) -> SurgeRecord:
    if test.z_60 is None or test.r_60s is None:
        raise ValueError("a record needs z_60 and r_60s")
    detected = test.alarm is kind
    return SurgeRecord(
        surge_id=surge_id_of(features.symbol, kind, features.as_of_ms),
        symbol=features.symbol,
        kind=kind,
        tier=context.tier,
        first_event_ms=features.as_of_ms,
        bar_close_ms=features.bar_close_ms,
        receipt_ms=context.receipt_ms,
        offset_uncertainty_ms=context.offset_uncertainty_ms,
        event_price=test.price,
        z_60=test.z_60,
        r_60s=test.r_60s,
        vr_60=test.vr_60,
        detect_ms=context.detect_ms if detected else None,
        detect_price=test.price if detected else None,
    )


def _after(value: object, earliest: int, name: str) -> int:
    moment = _whole(value, name)
    if moment < earliest:
        raise ValueError(f"{name} is before the step it follows")
    return moment


def _unset(value: object, name: str) -> None:
    if value is not None:
        raise ValueError(f"{name} is already set (each step is recorded once)")


def _open(record: SurgeRecord) -> None:
    if record.outcome is not SurgeOutcome.OPEN:
        raise ValueError("the outcome is already final")


def _anchor(record: SurgeRecord) -> int:
    """The time a later step may not precede: the detection, else the receipt."""
    return record.receipt_ms if record.detect_ms is None else record.detect_ms


def with_detection(record: SurgeRecord, detection: SurgeDetection) -> SurgeRecord:
    """The record with its detection (at or after the receipt, before any later step).

    Raises:
        ValueError: another record's detection, already detected, a later step already recorded,
            before the receipt, or a price that is not a finite Decimal above zero.
    """
    if detection.surge_id != record.surge_id:
        raise ValueError("the detection is of another record")
    _unset(record.detect_ms, "detect_ms")
    if record.promote_ms is not None or record.send_ms is not None:
        raise ValueError("a detection precedes the promotion and the send")
    moment = _after(detection.detect_ms, record.receipt_ms, "detect_ms")
    price = _price(detection.detect_price, "detect_price")
    return replace(record, detect_ms=moment, detect_price=price)


def with_promotion(record: SurgeRecord, promote_ms: int) -> SurgeRecord:
    """The record with its promotion to the hot lane (at or after the detection or the receipt).

    Raises:
        ValueError: already set, or before the detection (the receipt when undetected).
    """
    _unset(record.promote_ms, "promote_ms")
    return replace(record, promote_ms=_after(promote_ms, _anchor(record), "promote_ms"))


def with_first_hot_frame(record: SurgeRecord, first_hot_frame_ms: int) -> SurgeRecord:
    """The record with the first strict hot frame after the promotion.

    Raises:
        ValueError: already set, not promoted, or before the promotion.
    """
    _unset(record.first_hot_frame_ms, "first_hot_frame_ms")
    if record.promote_ms is None:
        raise ValueError("a first hot frame follows a promotion")
    moment = _after(first_hot_frame_ms, record.promote_ms, "first_hot_frame_ms")
    return replace(record, first_hot_frame_ms=moment)


def with_send(record: SurgeRecord, send_ms: int) -> SurgeRecord:
    """The record with the time the entry left for the venue (at or after the detection or the
    receipt).

    Raises:
        ValueError: already set, before the detection (the receipt when undetected), or the
            outcome is final.
    """
    _unset(record.send_ms, "send_ms")
    _open(record)
    return replace(record, send_ms=_after(send_ms, _anchor(record), "send_ms"))


def with_ack(record: SurgeRecord, ack_ms: int) -> SurgeRecord:
    """The record with the venue's acknowledgement (at or after the send).

    Raises:
        ValueError: already set, not sent, before the send, or the outcome is final.
    """
    _unset(record.ack_ms, "ack_ms")
    _open(record)
    if record.send_ms is None:
        raise ValueError("an acknowledgement follows a send")
    return replace(record, ack_ms=_after(ack_ms, record.send_ms, "ack_ms"))


def _slippage(vwap: Decimal, reference: Decimal, side: PositionDirection) -> Decimal:
    with localcontext(_CTX):
        moved = (vwap / reference - 1) * BPS
        signed = moved if side is PositionDirection.LONG else -moved
    return signed.quantize(SLIPPAGE_QUANTUM, rounding=ROUND_HALF_EVEN, context=_CTX)


def with_fill(
    record: SurgeRecord, *, first_fill_ms: int, vwap: Decimal, side: PositionDirection
) -> SurgeRecord:
    """The record with its first fill, the fill VWAP and the two slippages (positive = worse; the
    one against the detect price is None for an undetected move).

    Raises:
        ValueError: already filled, the outcome is final (a SKIPPED record never gets a fill), not
            sent, before the send, a VWAP that is not a finite Decimal above zero, or a side that
            is not LONG or SHORT.
    """
    _unset(record.first_fill_ms, "first_fill_ms")
    _open(record)
    if record.send_ms is None:
        raise ValueError("a fill follows a send")
    moment = _after(first_fill_ms, record.send_ms, "first_fill_ms")
    price = _price(vwap, "vwap")
    if side is not PositionDirection.LONG and side is not PositionDirection.SHORT:
        raise ValueError("side is LONG or SHORT")
    detect = record.detect_price
    return replace(
        record,
        first_fill_ms=moment,
        fill_vwap=price,
        fill_side=side,
        slippage_vs_detect_bps=None if detect is None else _slippage(price, detect, side),
        slippage_vs_event_bps=_slippage(price, record.event_price, side),
    )


def as_traded(record: SurgeRecord) -> SurgeRecord:
    """The record with the outcome TRADED (it needs a fill).

    Raises:
        ValueError: no fill, or the outcome is already final.
    """
    _open(record)
    if record.first_fill_ms is None:
        raise ValueError("TRADED needs a fill")
    return replace(record, outcome=SurgeOutcome.TRADED)


def as_skipped(record: SurgeRecord, reason: MissReason) -> SurgeRecord:
    """The record with the outcome SKIPPED and its reason (never after a fill).

    Raises:
        ValueError: filled, or the outcome is already final.
        TypeError: ``reason`` is not a ``MissReason``.
    """
    value: object = reason
    if not isinstance(value, MissReason):
        raise TypeError("reason must be a MissReason")
    _open(record)
    if record.first_fill_ms is not None:
        raise ValueError("a filled move is TRADED, never SKIPPED")
    return replace(record, outcome=SurgeOutcome.SKIPPED, miss_reason=value)


def with_path_mark(record: SurgeRecord, horizon_s: int, mark: Decimal) -> SurgeRecord:
    """The record with one path mark (a horizon of ``PATH_HORIZONS_S``, each once, in order).

    Raises:
        ValueError: an unknown horizon, a horizon already marked or earlier than the last mark,
            or a mark that is not a finite Decimal above zero.
    """
    if horizon_s not in PATH_HORIZONS_S:
        raise ValueError("the horizon is not one of the OP14 path horizons")
    if record.path_marks and horizon_s <= record.path_marks[-1][0]:
        raise ValueError("path marks are added once each, in horizon order")
    return replace(record, path_marks=(*record.path_marks, (horizon_s, _price(mark, "mark"))))


# ---------------------------------------------------------------------------------------------
# The detector
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class SurgeObservation:
    """What one push gave: a new alarm, a newly opened record, the detection of a move recorded
    earlier, or none of them."""

    alarm: SurgeAlarm | None
    record: SurgeRecord | None
    detection: SurgeDetection | None = None


@dataclass(frozen=True, slots=True)
class _Move:
    kind: SurgeKind
    surge_id: str
    last_qualifying_ms: int
    detected: bool


class SurgeDetector:
    """The alarm and record tests of every pair, with the per-pair edge and move state."""

    __slots__ = ("_alarms", "_moves", "_params")

    def __init__(self, params: SurgeParams | None = None) -> None:
        """No pair seen yet."""
        self._params = params if params is not None else SurgeParams()
        self._alarms: dict[str, SurgeKind] = {}
        self._moves: dict[str, _Move] = {}

    def active_alarm(self, symbol: str) -> SurgeKind | None:
        """The direction whose alarm test held at the pair's last known reading, or None."""
        return self._alarms.get(symbol)

    def _alarm(
        self, features: KlineFeatures, test: SurgeTest, context: SurgeContext
    ) -> SurgeAlarm | None:
        if not test.alarm_known:
            return None
        symbol = features.symbol
        kind = test.alarm
        if kind is None:
            self._alarms.pop(symbol, None)
            return None
        if self._alarms.get(symbol) is kind:
            return None
        self._alarms[symbol] = kind
        if test.z_60 is None or test.vr_60 is None or test.r_60s is None:
            raise ValueError("an alarm needs z_60, VR_60 and r_60s")
        return SurgeAlarm(
            symbol=symbol,
            kind=kind,
            tier=context.tier,
            event_ms=features.as_of_ms,
            bar_close_ms=features.bar_close_ms,
            z_60=test.z_60,
            vr_60=test.vr_60,
            r_60s=test.r_60s,
        )

    def _record(
        self, features: KlineFeatures, test: SurgeTest, context: SurgeContext
    ) -> tuple[SurgeRecord | None, SurgeDetection | None]:
        if not test.record_known:
            return None, None
        symbol, moment = features.symbol, features.as_of_ms
        move = self._moves.get(symbol)
        if move is not None and moment - move.last_qualifying_ms >= self._params.quiet_ms:
            del self._moves[symbol]
            move = None
        kind = test.record
        if kind is None or (move is not None and move.kind is kind):
            detection = None
            if move is not None and not move.detected and test.alarm is move.kind:
                detection = SurgeDetection(
                    surge_id=move.surge_id, detect_ms=context.detect_ms, detect_price=test.price
                )
            if move is not None:
                last = moment if kind is not None else move.last_qualifying_ms
                self._moves[symbol] = _Move(
                    move.kind, move.surge_id, last, move.detected or detection is not None
                )
            return None, detection
        record = _open_record(features, kind, test, context)
        self._moves[symbol] = _Move(kind, record.surge_id, moment, record.detect_ms is not None)
        return record, None

    def observe(self, features: KlineFeatures, context: SurgeContext) -> SurgeObservation:
        """Run both tests on one pair's features (in the pair's E order).

        Raises:
            ValueError: the features are older than the pair's last qualifying push.
        """
        move = self._moves.get(features.symbol)
        if move is not None and features.as_of_ms < move.last_qualifying_ms:
            raise ValueError("features older than the pair's last qualifying push")
        params = self._params
        with localcontext(_CTX):
            min_move = params.cost_multiple * context.round_trip_cost_fraction
        test = surge_test(
            features,
            k_alarm=params.k_alarm,
            m_alarm=params.m_alarm,
            pump_sigma=params.pump_sigma,
            min_move=min_move,
        )
        record, detection = self._record(features, test, context)
        return SurgeObservation(
            alarm=self._alarm(features, test, context), record=record, detection=detection
        )
