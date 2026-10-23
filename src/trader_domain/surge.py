"""SurgeDetector and SurgeRecord: the scout's alarm on a sudden move, and the record of every move
that the catch rate counts (L0).

"Did this pair just move hard enough, on enough volume, to look at it now; and which moves must the
catch rate count, whether we traded them or not?" Two separate tests on the kline features of one
pair (``scan_features.KlineFeatures``, scan-grade):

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

``SurgeRecord`` holds: the pair, the tier at detection, the first qualifying E and the kline T (bar
close time), the receipt time on the exchange-corrected clock with its offset uncertainty, the
detection time, then (filled later, each once and in time order) promotion, first hot frame, send,
acknowledgement and first fill, the fill VWAP, the slippage in bps against the detect price and
against the E price (positive = worse for the side traded), the outcome (OPEN, then TRADED or
SKIPPED with its ``MissReason``) and the path marks at +1, +5, +15, +60 min and +24 h (filled by
OP14). Prices are ``Decimal``: the scan-grade close is carried as the shortest decimal text that
reads back as the same double (``repr``), which is the exchange's own text for every price of at
most 15 significant digits. The feature values are carried as ``Decimal`` quantised to 1E-9.
``surge_id`` is ``scan_vocab.surge_id_of`` (symbol, kind, first E).

Owner document: .cache/p10-design/PLAN.md (Phases 10-11, 2026-10-15), 4.2 (surge.py:
    SurgeDetector and SurgeRecord), task OP7 (SurgeDetector: the ALARM and the record rule and the
    record's fields), task OP8 (SURGE_ALARM frames carry the scan-grade values and the kline E and
    T), task OP14 (exactly one record per symbol and move; the path marks), law L15 (labels).
Filled in: Phase 10 Lane E (task OP7, L0 part), 2026-10-23. Decisions taken here: the symmetric
    alarm with a direction; the move boundary ``quiet_ms``; the slippage sign by the side traded.

Pure L0: no I/O, no clock, no randomness.
"""

import math
from dataclasses import dataclass, replace
from decimal import ROUND_HALF_EVEN, Context, Decimal, localcontext
from typing import Final

from trader_domain.contract_family import decimal_text
from trader_domain.exchange_models import PositionDirection
from trader_domain.scan_features import KlineFeatures
from trader_domain.scan_vocab import (
    MissReason,
    SurgeKind,
    SurgeOutcome,
    Tier,
    ValueLabel,
    surge_id_of,
)

DEFAULT_K_ALARM: Final = 6.0
"""OP7: an ALARM when z_60 >= k_alarm (default 6)."""
DEFAULT_M_ALARM: Final = 5.0
"""OP7: ... and VR_60 >= m_alarm (default 5)."""
DEFAULT_PUMP_SIGMA: Final = 6.0
"""OP7: learn.shadow.pump_sigma (6)."""
DEFAULT_COST_MULTIPLE: Final = 4.0
"""OP7: |r_60s| >= 4 x C_rt_est of the pair."""
DEFAULT_QUIET_MS: Final = 60_000
"""Engineering bound, no document id: a move ends after one 60 s window with no qualifying push."""
PATH_HORIZONS_S: Final = (60, 300, 900, 3600, 86_400)
"""OP14: path marks at +1, +5, +15 and +60 min and +24 h."""
BPS: Final = 10_000
FEATURE_QUANTUM: Final = Decimal("1E-9")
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


def _float(value: object, name: str, *, positive: bool) -> float:
    if type(value) is not float or not math.isfinite(value):
        raise ValueError(f"{name} must be a finite float")
    if value < 0 or (positive and value == 0):
        raise ValueError(f"{name} must be {'above' if positive else 'at least'} zero")
    return value


@dataclass(frozen=True, slots=True, kw_only=True)
class SurgeParams:
    """The detector's parameters (plain frozen values until OP12 binds ParamSpecs)."""

    k_alarm: float = DEFAULT_K_ALARM
    m_alarm: float = DEFAULT_M_ALARM
    pump_sigma: float = DEFAULT_PUMP_SIGMA
    cost_multiple: float = DEFAULT_COST_MULTIPLE
    quiet_ms: int = DEFAULT_QUIET_MS

    def __post_init__(self) -> None:
        """Refuse a threshold that is not a finite float above zero."""
        for name in ("k_alarm", "m_alarm", "pump_sigma", "cost_multiple"):
            _float(getattr(self, name), name, positive=True)
        _whole(self.quiet_ms, "quiet_ms", 1)


@dataclass(frozen=True, slots=True, kw_only=True)
class SurgeContext:
    """What the caller knows about the push besides its features."""

    tier: Tier
    round_trip_cost_fraction: float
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
        _float(self.round_trip_cost_fraction, "round_trip_cost_fraction", positive=False)
        _whole(self.receipt_ms, "receipt_ms")
        _whole(self.offset_uncertainty_ms, "offset_uncertainty_ms")
        _whole(self.detect_ms, "detect_ms")
        if self.detect_ms < self.receipt_ms:
            raise ValueError("detect_ms is before receipt_ms")


@dataclass(frozen=True, slots=True, kw_only=True)
class SurgeAlarm:
    """One alarm (the SURGE_ALARM frame of OP8): the scan-grade values and the kline E and T."""

    symbol: str
    kind: SurgeKind
    tier: Tier
    event_ms: int
    bar_close_ms: int
    z_60: float
    vr_60: float
    r_60s: float
    label: ValueLabel = ValueLabel.SCAN_GRADE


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
    detect_ms: int
    event_price: Decimal
    detect_price: Decimal
    z_60: Decimal
    r_60s: Decimal
    vr_60: Decimal | None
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


def _scan_decimal(value: float) -> Decimal:
    """A scan-grade price as the shortest decimal text that reads back as the same double."""
    return Decimal(repr(value))


def _feature(value: float) -> Decimal:
    return Decimal(value).quantize(FEATURE_QUANTUM, rounding=ROUND_HALF_EVEN, context=_CTX)


def _open_record(features: KlineFeatures, kind: SurgeKind, context: SurgeContext) -> SurgeRecord:
    if features.z_60 is None or features.r_60s is None:
        raise ValueError("a record needs z_60 and r_60s")
    price = _scan_decimal(features.close)
    return SurgeRecord(
        surge_id=surge_id_of(features.symbol, kind, features.as_of_ms),
        symbol=features.symbol,
        kind=kind,
        tier=context.tier,
        first_event_ms=features.as_of_ms,
        bar_close_ms=features.bar_close_ms,
        receipt_ms=context.receipt_ms,
        offset_uncertainty_ms=context.offset_uncertainty_ms,
        detect_ms=context.detect_ms,
        event_price=price,
        detect_price=price,
        z_60=_feature(features.z_60),
        r_60s=_feature(features.r_60s),
        vr_60=None if features.vr_60 is None else _feature(features.vr_60),
    )


def _after(value: object, earliest: int, name: str) -> int:
    moment = _whole(value, name)
    if moment < earliest:
        raise ValueError(f"{name} is before the step it follows")
    return moment


def _unset(value: object, name: str) -> None:
    if value is not None:
        raise ValueError(f"{name} is already set (each step is recorded once)")


def with_promotion(record: SurgeRecord, promote_ms: int) -> SurgeRecord:
    """The record with its promotion to the hot lane (at or after detection).

    Raises:
        ValueError: already set, or before the detection.
    """
    _unset(record.promote_ms, "promote_ms")
    return replace(record, promote_ms=_after(promote_ms, record.detect_ms, "promote_ms"))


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
    """The record with the time the entry left for the venue (at or after detection).

    Raises:
        ValueError: already set, before the detection, or the outcome is final.
    """
    _unset(record.send_ms, "send_ms")
    if record.outcome is not SurgeOutcome.OPEN:
        raise ValueError("the outcome is already final")
    return replace(record, send_ms=_after(send_ms, record.detect_ms, "send_ms"))


def with_ack(record: SurgeRecord, ack_ms: int) -> SurgeRecord:
    """The record with the venue's acknowledgement (at or after the send).

    Raises:
        ValueError: already set, not sent, or before the send.
    """
    _unset(record.ack_ms, "ack_ms")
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
    """The record with its first fill, the fill VWAP and the two slippages (positive = worse).

    Raises:
        ValueError: already filled, not sent, before the send, a VWAP that is not a finite Decimal
            above zero, or a side that is not LONG or SHORT.
    """
    _unset(record.first_fill_ms, "first_fill_ms")
    if record.send_ms is None:
        raise ValueError("a fill follows a send")
    moment = _after(first_fill_ms, record.send_ms, "first_fill_ms")
    price: object = vwap
    if not isinstance(price, Decimal) or not price.is_finite() or price <= 0:
        raise ValueError("vwap must be a finite Decimal above zero")
    if side is not PositionDirection.LONG and side is not PositionDirection.SHORT:
        raise ValueError("side is LONG or SHORT")
    return replace(
        record,
        first_fill_ms=moment,
        fill_vwap=vwap,
        fill_side=side,
        slippage_vs_detect_bps=_slippage(vwap, record.detect_price, side),
        slippage_vs_event_bps=_slippage(vwap, record.event_price, side),
    )


def as_traded(record: SurgeRecord) -> SurgeRecord:
    """The record with the outcome TRADED (it needs a fill).

    Raises:
        ValueError: no fill, or the outcome is already final.
    """
    if record.outcome is not SurgeOutcome.OPEN:
        raise ValueError("the outcome is already final")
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
    if record.outcome is not SurgeOutcome.OPEN:
        raise ValueError("the outcome is already final")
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
    level: object = mark
    if not isinstance(level, Decimal) or not level.is_finite() or level <= 0:
        raise ValueError("mark must be a finite Decimal above zero")
    return replace(record, path_marks=(*record.path_marks, (horizon_s, mark)))


# ---------------------------------------------------------------------------------------------
# The detector
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class SurgeObservation:
    """What one push gave: a new alarm, a newly opened record, both or neither."""

    alarm: SurgeAlarm | None
    record: SurgeRecord | None


@dataclass(frozen=True, slots=True)
class _Move:
    kind: SurgeKind
    surge_id: str
    last_qualifying_ms: int


def _kind_of(value: float) -> SurgeKind:
    return SurgeKind.PUMP if value > 0 else SurgeKind.DUMP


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

    def _alarm(self, features: KlineFeatures, context: SurgeContext) -> SurgeAlarm | None:
        z_60, vr_60, r_60s = features.z_60, features.vr_60, features.r_60s
        if z_60 is None or vr_60 is None or r_60s is None:
            return None
        symbol = features.symbol
        if abs(z_60) < self._params.k_alarm or vr_60 < self._params.m_alarm:
            self._alarms.pop(symbol, None)
            return None
        kind = _kind_of(z_60)
        if self._alarms.get(symbol) is kind:
            return None
        self._alarms[symbol] = kind
        return SurgeAlarm(
            symbol=symbol,
            kind=kind,
            tier=context.tier,
            event_ms=features.as_of_ms,
            bar_close_ms=features.bar_close_ms,
            z_60=z_60,
            vr_60=vr_60,
            r_60s=r_60s,
        )

    def _record(self, features: KlineFeatures, context: SurgeContext) -> SurgeRecord | None:
        z_60, r_60s = features.z_60, features.r_60s
        if z_60 is None or r_60s is None:
            return None
        symbol, moment = features.symbol, features.as_of_ms
        move = self._moves.get(symbol)
        if move is not None and moment - move.last_qualifying_ms >= self._params.quiet_ms:
            del self._moves[symbol]
            move = None
        cost = self._params.cost_multiple * context.round_trip_cost_fraction
        if abs(z_60) < self._params.pump_sigma or abs(r_60s) < cost:
            return None
        kind = _kind_of(r_60s)
        if move is not None and move.kind is kind:
            self._moves[symbol] = _Move(kind, move.surge_id, moment)
            return None
        record = _open_record(features, kind, context)
        self._moves[symbol] = _Move(kind, record.surge_id, moment)
        return record

    def observe(self, features: KlineFeatures, context: SurgeContext) -> SurgeObservation:
        """Run both tests on one pair's features (in the pair's E order).

        Raises:
            ValueError: the features are older than the pair's last qualifying push.
        """
        move = self._moves.get(features.symbol)
        if move is not None and features.as_of_ms < move.last_qualifying_ms:
            raise ValueError("features older than the pair's last qualifying push")
        return SurgeObservation(
            alarm=self._alarm(features, context), record=self._record(features, context)
        )
