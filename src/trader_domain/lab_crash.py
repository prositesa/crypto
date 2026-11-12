"""P12 BT13 crash-day selector and its frozen hashed crash list (pure L0).

PLAN BT13 ("the crash-day selector, which writes the frozen hashed list"; test "the crash list
is frozen"; mutation "a crash day skipped") and the PLAN crash suite: the days are chosen from
the archive's 1d TRADE ``BarClosed`` events and the ``DataManifest`` epochs BEFORE any candidate
runs, and frozen as one canonical record. Its ``crash_days_hash`` is the value the user sets as
``promo.lab.crash_days_hash``. The days are:

* MANDATORY: 2020-03-12, 2020-03-13, 2021-05-19, 2025-10-10 and 2025-10-11, spelled
  ``YYYY-MM-DD`` like P4 ``risk_stats.CRASH_DAYS`` (whose three days are among them);
* Q17 (readme-answers, default taken "after a coverage check"): 2021-12-04, 2022-05-09..12,
  2022-06-13, 2022-11-08..10 and 2024-08-05;
* the top ``TOP_DAYS_PER_CLAUSE`` UTC days by |BTC 1d return|, BTC being ``BTC_KEY``, the USD-M
  BTCUSDT perpetual;
* the top ``TOP_DAYS_PER_CLAUSE`` UTC days by the cross-sectional median alt 1d return.

DECISION FOR REVIEW (``ALT_MEDIAN_RANKING``): the alt clause ranks the ABSOLUTE median, largest
first, the same reading as the BTC clause, so a broad squeeze and a broad crash are both stress
days. The closed alternative is the signed median, most negative first (``SIGNED_MEDIAN_LOW``).
The record names the reading that produced it, so its hash binds the decision.

Rules:

* only bars with ``available_ns < as_of_ns`` count (no look-ahead);
* a 1d return is ``close_d / close_{d-1} - 1`` under ``LEARN_CTX`` inside ONE epoch, quantized to
  ``learn_stats.OUTPUT_QUANTUM`` so every recorded value is bounded canonical DATA and the record
  reproduces its own order; a missing previous day gives no return, never an interpolation;
* the alt cross-section of day d is every ``ALT_SEGMENT`` / ``ALT_FAMILY`` epoch of the manifest
  listed for the whole day (``InstrumentEpoch.listed_at`` at its first and last nanosecond),
  epochs delisted later included (survivorship), ``BTC_KEY`` excluded. The coin under a key is
  not in the manifest and is never read from a symbol name;
* a MANDATORY or Q17 day without a BTC 1d return before ``as_of_ns`` is KEPT and labelled
  UNCOVERED, never dropped;
* ties break by day ascending, and no input order reaches the output;
* malformed input (another timeframe or kind, a second bar of one instrument and day, a foreign
  or out-of-listing epoch, a zero close) is a typed ``CrashSelectionError``.

Still open: the ledger order "frozen before any candidate run" needs BT8. Pure L0: no I/O, clock,
float, math, entropy, ``hash()`` or ``id()``; not an authenticated producer, grants no permission.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, localcontext
from enum import StrEnum
from itertools import pairwise
from types import MappingProxyType
from typing import Annotated, Final, Self

from pydantic import AfterValidator, Field, StrictInt, StrictStr, model_validator

from trader_domain.candles import CandleKind, Timeframe
from trader_domain.canonical_json import canonical_sha256
from trader_domain.clock import NS_PER_MS
from trader_domain.contract_family import ContractFamily, ContractVenue
from trader_domain.data_manifest import DataManifest, InstrumentEpoch
from trader_domain.lab_vocab import INT64_MAX, LabModel, Nanoseconds, RawDecimal
from trader_domain.learn_stats import LEARN_CTX, OUTPUT_QUANTUM, native_decimal
from trader_domain.replay_events import BarClosed
from trader_domain.risk_records import Sha256Hex, plain_object
from trader_domain.venues import InstrumentKey

MANDATORY_CRASH_DAYS: Final = (
    "2020-03-12",
    "2020-03-13",
    "2021-05-19",
    "2025-10-10",
    "2025-10-11",
)
"""PLAN crash suite: the mandatory UTC days."""
Q17_CRASH_DAYS: Final = (
    "2021-12-04",
    "2022-05-09",
    "2022-05-10",
    "2022-05-11",
    "2022-05-12",
    "2022-06-13",
    "2022-11-08",
    "2022-11-09",
    "2022-11-10",
    "2024-08-05",
)
"""Q17 (readme-answers, default taken): the added UTC days, kept with their coverage label."""
TOP_DAYS_PER_CLAUSE: Final = 10
"""PLAN crash suite: the top 10 days of each data clause."""
BTC_KEY: Final = InstrumentKey(ContractVenue.USD_M, "BTCUSDT")
"""The explicit BTC reference: the USD-M BTCUSDT perpetual."""
BTC_FAMILY: Final = ContractFamily.CRYPTO_PERPETUAL
ALT_SEGMENT: Final = ContractVenue.USD_M
"""The segment of the alt cross-section: the one True row of ``_ALT_SEGMENT_RULE``."""
ALT_FAMILY: Final = ContractFamily.CRYPTO_PERPETUAL
_ALT_SEGMENT_RULE: Final = MappingProxyType(
    {
        ContractVenue.USD_M: True,
        ContractVenue.COIN_M: False,
        ContractVenue.BYBIT_LINEAR: False,
        ContractVenue.OKX_SWAP: False,
        ContractVenue.KRAKEN_PF: False,
    }
)
"""Whether a segment's epochs join the alt cross-section, as a TOTAL per-segment table (rule
VEN-3 of tests/architecture/test_venue_static.py), never a binary branch over ``ContractVenue``
(rule VEN-1); a segment without a row is outside the cross-section and outside the record."""
MAX_RETURN_ADJUSTED: Final = 20
"""Engineering bound, no document id: |return| < 1e21, so a quantized return, the sum of two and
their half all stay exact in the 34 digits of LEARN_CTX (21 integer digits plus 13 decimals)."""

_DAY_MS: Final = Timeframe.D1.milliseconds
_DAY_NS: Final = _DAY_MS * NS_PER_MS
_UNIX_ORDINAL: Final = date(1970, 1, 1).toordinal()
_DAY_TEXT_CHARS: Final = 10
_PAIR: Final = 2


class CrashReason(StrEnum):
    """Why a day is in the crash list; a day lists each of its reasons once, in this order."""

    MANDATORY = "MANDATORY"
    Q17 = "Q17"
    TOP_ABS_BTC_RETURN = "TOP_ABS_BTC_RETURN"
    TOP_ALT_MEDIAN_RETURN = "TOP_ALT_MEDIAN_RETURN"


class Coverage(StrEnum):
    """COVERED exactly when the day's BTC 1d return is computable before ``as_of_ns``."""

    COVERED = "COVERED"
    UNCOVERED = "UNCOVERED"


class AltMedianRanking(StrEnum):
    """The reading of the alt clause: |median| largest first, or the signed median lowest first."""

    ABS_MEDIAN = "ABS_MEDIAN"
    SIGNED_MEDIAN_LOW = "SIGNED_MEDIAN_LOW"


ALT_MEDIAN_RANKING: Final[AltMedianRanking] = AltMedianRanking.ABS_MEDIAN
"""DECISION FOR REVIEW: the alt clause ranks |median| (module docstring)."""


class CrashSelectionCode(StrEnum):
    """Closed refusal codes of the crash-day selector."""

    MALFORMED = "MALFORMED"
    WRONG_TIMEFRAME = "WRONG_TIMEFRAME"
    WRONG_KIND = "WRONG_KIND"
    DUPLICATE_DAY = "DUPLICATE_DAY"
    FOREIGN_EPOCH = "FOREIGN_EPOCH"
    OUT_OF_EPOCH = "OUT_OF_EPOCH"
    ZERO_CLOSE = "ZERO_CLOSE"
    RETURN_OUT_OF_RANGE = "RETURN_OUT_OF_RANGE"


class CrashSelectionError(ValueError):
    """A typed refusal; ``code`` names the refused condition."""

    def __init__(self, code: CrashSelectionCode, message: str) -> None:
        super().__init__(f"{code.value}: {message}")
        self.code = code


def _day_text(day: int) -> str:
    """The ``YYYY-MM-DD`` UTC date of a day counted from 1970-01-01."""
    return date.fromordinal(_UNIX_ORDINAL + day).isoformat()


def _canonical_day(value: str) -> str:
    try:
        parsed = date.fromisoformat(value)
    except ValueError:
        raise ValueError("a crash day is a YYYY-MM-DD UTC date") from None
    if (
        len(value) != _DAY_TEXT_CHARS
        or parsed.isoformat() != value
        or parsed.toordinal() < _UNIX_ORDINAL
    ):
        raise ValueError("a crash day is a YYYY-MM-DD UTC date from 1970-01-01")
    return value


DayText = Annotated[StrictStr, AfterValidator(_canonical_day)]
Rank = Annotated[StrictInt, Field(ge=1, le=TOP_DAYS_PER_CLAUSE)]
Count = Annotated[StrictInt, Field(ge=0, le=INT64_MAX)]

_FIXED_REASON_SET: Final = frozenset({CrashReason.MANDATORY, CrashReason.Q17})
_FIXED_REASONS: Final = MappingProxyType(
    {
        day: tuple(
            reason
            for reason, days in (
                (CrashReason.MANDATORY, MANDATORY_CRASH_DAYS),
                (CrashReason.Q17, Q17_CRASH_DAYS),
            )
            if day in days
        )
        for day in sorted({*MANDATORY_CRASH_DAYS, *Q17_CRASH_DAYS})
    }
)
_FIXED_DAYS: Final = tuple(
    date.fromisoformat(_canonical_day(day)).toordinal() - _UNIX_ORDINAL for day in _FIXED_REASONS
)


def _in_alt_segment(segment: ContractVenue) -> bool:
    """The ``_ALT_SEGMENT_RULE`` row of ``segment``; False for a segment without a row."""
    return _ALT_SEGMENT_RULE.get(segment, False)


def _abs_first(value: Decimal) -> Decimal:
    """Rank key of the BTC clause: the largest |return| first (exact, no context rounding)."""
    return value.copy_abs().copy_negate()


def _alt_first(ranking: AltMedianRanking, value: Decimal) -> Decimal:
    """Rank key of the alt clause under its recorded reading."""
    if ranking is AltMedianRanking.ABS_MEDIAN:
        return _abs_first(value)
    return value


class CrashDay(LabModel):
    """One frozen crash day: its reasons, coverage and the values that selected it."""

    day: DayText
    reasons: tuple[CrashReason, ...]
    coverage: Coverage
    btc_return: RawDecimal | None
    btc_rank: Rank | None
    alt_median_return: RawDecimal | None
    alt_rank: Rank | None
    alt_listed_count: Count
    alt_return_count: Count

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if not self.reasons or tuple(r for r in CrashReason if r in self.reasons) != self.reasons:
            raise ValueError("crash day reasons occur once in catalogue order")
        if (self.coverage is Coverage.COVERED) != (self.btc_return is not None):
            raise ValueError("a day is COVERED exactly when its BTC 1d return is known")
        if (CrashReason.TOP_ABS_BTC_RETURN in self.reasons) != (self.btc_rank is not None) or (
            self.btc_rank is not None and self.btc_return is None
        ):
            raise ValueError("a BTC rank carries its reason and its return")
        if (CrashReason.TOP_ALT_MEDIAN_RETURN in self.reasons) != (self.alt_rank is not None) or (
            self.alt_rank is not None and self.alt_median_return is None
        ):
            raise ValueError("an alt rank carries its reason and its median")
        if self.alt_return_count > self.alt_listed_count or (self.alt_return_count == 0) != (
            self.alt_median_return is None
        ):
            raise ValueError("an alt median comes from listed alts that have a return")
        return self


def _check_clause(
    days: tuple[CrashDay, ...],
    rank_of: Callable[[CrashDay], int | None],
    value_of: Callable[[CrashDay], Decimal | None],
    first: Callable[[Decimal], Decimal],
) -> None:
    """Ranks 1..k follow the value order with day ascending ties; no unranked day outranks."""
    ranked: list[tuple[int, tuple[Decimal, str]]] = []
    unranked: list[tuple[Decimal, str]] = []
    for item in days:
        rank, value = rank_of(item), value_of(item)
        if value is None:
            continue
        key = (first(value), item.day)
        if rank is None:
            unranked.append(key)
        else:
            ranked.append((rank, key))
    ranked.sort()
    if tuple(rank for rank, _ in ranked) != tuple(range(1, len(ranked) + 1)):
        raise ValueError("clause ranks run from 1 once each")
    keys = [key for _, key in ranked]
    if any(previous >= current for previous, current in pairwise(keys)):
        raise ValueError("clause ranks follow the ranked value, ties by day ascending")
    if unranked and (len(keys) < TOP_DAYS_PER_CLAUSE or min(unranked) < keys[-1]):
        raise ValueError("an unranked day cannot outrank a ranked day of its clause")


class CrashDayList(LabModel):
    """The frozen BT13 crash list; ``crash_days_hash`` is ``promo.lab.crash_days_hash``."""

    format_version: Annotated[StrictInt, Field(ge=1, le=1)] = 1
    data_manifest_hash: Sha256Hex
    as_of_ns: Nanoseconds
    btc_key: InstrumentKey
    alt_segment: ContractVenue
    alt_family: ContractFamily
    alt_ranking: AltMedianRanking
    top_days_per_clause: Annotated[StrictInt, Field(ge=1)]
    days: tuple[CrashDay, ...]

    @model_validator(mode="after")
    def _frozen_contents(self) -> Self:
        if (
            self.btc_key != BTC_KEY
            or not _in_alt_segment(self.alt_segment)
            or self.alt_family is not ALT_FAMILY
            or self.top_days_per_clause != TOP_DAYS_PER_CLAUSE
        ):
            raise ValueError("the crash list names the BT13 BTC key, alt scope and clause size")
        days = tuple(item.day for item in self.days)
        if tuple(sorted(set(days))) != days:
            raise ValueError("crash days occur once in ascending order")
        for item in self.days:
            fixed = tuple(reason for reason in item.reasons if reason in _FIXED_REASON_SET)
            if fixed != _FIXED_REASONS.get(item.day, ()):
                raise ValueError("MANDATORY and Q17 reasons belong exactly to their fixed days")
        if not set(_FIXED_REASONS) <= set(days):
            raise ValueError("every MANDATORY and Q17 day is kept, covered or not")
        ranking = self.alt_ranking
        _check_clause(
            self.days, lambda item: item.btc_rank, lambda item: item.btc_return, _abs_first
        )
        _check_clause(
            self.days,
            lambda item: item.alt_rank,
            lambda item: item.alt_median_return,
            lambda value: _alt_first(ranking, value),
        )
        return self

    @property
    def crash_days_hash(self) -> str:
        """The canonical_json SHA-256 of the revalidated record (content identity only)."""
        checked = type(self).model_validate(self)
        return canonical_sha256(plain_object(checked.model_dump(mode="python", warnings="error")))


def _as_of(value: object) -> int:
    if type(value) is not int or not 0 <= value <= INT64_MAX:
        raise CrashSelectionError(
            CrashSelectionCode.MALFORMED, "as_of_ns is a native nonnegative int64"
        )
    return value


def _checked_manifest(manifest: object) -> DataManifest:
    if type(manifest) is not DataManifest:
        raise CrashSelectionError(CrashSelectionCode.MALFORMED, "manifest is a DataManifest")
    try:
        return DataManifest.model_validate(manifest)
    except ValueError:
        raise CrashSelectionError(
            CrashSelectionCode.MALFORMED, "manifest fails its own validators"
        ) from None


def _checked_bar(bar: object) -> BarClosed:
    if type(bar) is not BarClosed:
        raise CrashSelectionError(CrashSelectionCode.MALFORMED, "bars are BarClosed events")
    try:
        checked = BarClosed.model_validate(bar)
    except ValueError:
        raise CrashSelectionError(
            CrashSelectionCode.MALFORMED, "a bar fails its own validators"
        ) from None
    if checked.candle.timeframe is not Timeframe.D1:
        raise CrashSelectionError(CrashSelectionCode.WRONG_TIMEFRAME, "crash days read 1d bars")
    if checked.candle.kind is not CandleKind.TRADE:
        raise CrashSelectionError(CrashSelectionCode.WRONG_KIND, "crash days read TRADE bars")
    if checked.candle.close == 0:
        raise CrashSelectionError(
            CrashSelectionCode.ZERO_CLOSE, "a zero TRADE close is a data fault, not a -100% day"
        )
    return checked


def _checked_bars(bars: object) -> tuple[BarClosed, ...]:
    if type(bars) is not tuple:
        raise CrashSelectionError(CrashSelectionCode.MALFORMED, "bars are a tuple")
    return tuple(_checked_bar(bar) for bar in bars)


def _require_epoch(bar: BarClosed, epoch: InstrumentEpoch | None) -> None:
    if epoch is None or epoch.key != bar.key or epoch.family is not bar.family:
        raise CrashSelectionError(
            CrashSelectionCode.FOREIGN_EPOCH, "a bar names a manifest epoch of its key and family"
        )
    if epoch.key == BTC_KEY and epoch.family is not BTC_FAMILY:
        raise CrashSelectionError(
            CrashSelectionCode.FOREIGN_EPOCH, "the BTC reference is the USD-M BTCUSDT perpetual"
        )
    start = bar.candle.open_time_ms * NS_PER_MS
    if epoch.listed_from_ns >= start + _DAY_NS or (
        epoch.listed_to_ns is not None and start >= epoch.listed_to_ns
    ):
        raise CrashSelectionError(
            CrashSelectionCode.OUT_OF_EPOCH, "a 1d bar overlaps its epoch's listed interval"
        )


def _daily_closes(
    bars: tuple[BarClosed, ...], epochs: dict[str, InstrumentEpoch], as_of: int
) -> dict[str, dict[int, Decimal]]:
    """Epoch id -> UTC day -> close of the bars available strictly before ``as_of``."""
    seen: set[tuple[str, int]] = set()
    closes: dict[str, dict[int, Decimal]] = {}
    for bar in bars:
        _require_epoch(bar, epochs.get(bar.epoch_id))
        day = bar.candle.open_time_ms // _DAY_MS
        if (bar.key.text, day) in seen:
            raise CrashSelectionError(
                CrashSelectionCode.DUPLICATE_DAY, "one 1d bar per instrument and UTC day"
            )
        seen.add((bar.key.text, day))
        if bar.available_ns < as_of:
            closes.setdefault(bar.epoch_id, {})[day] = bar.candle.close
    return closes


def _one_day_return(previous: Decimal, current: Decimal) -> Decimal:
    with localcontext(LEARN_CTX):
        value = native_decimal(current) / native_decimal(previous) - 1
        if value.adjusted() > MAX_RETURN_ADJUSTED:
            raise CrashSelectionError(
                CrashSelectionCode.RETURN_OUT_OF_RANGE, "a 1d return is below 1e21 in magnitude"
            )
        return value.quantize(OUTPUT_QUANTUM)


def _epoch_returns(series: dict[int, Decimal]) -> dict[int, Decimal]:
    """Day -> return of one epoch; a day without its previous day has none (no interpolation)."""
    return {
        day: _one_day_return(series[day - 1], close)
        for day, close in series.items()
        if day - 1 in series
    }


def _alt_member(epoch: InstrumentEpoch) -> bool:
    return (
        _in_alt_segment(epoch.key.segment) and epoch.family is ALT_FAMILY and epoch.key != BTC_KEY
    )


def _listed_whole_day(epoch: InstrumentEpoch, day: int) -> bool:
    start = day * _DAY_NS
    return epoch.listed_at(start) and epoch.listed_at(start + _DAY_NS - 1)


def _alt_sections(
    returns: dict[str, dict[int, Decimal]], alt_epochs: tuple[InstrumentEpoch, ...]
) -> dict[int, list[Decimal]]:
    """Day -> returns of the alt epochs listed for the whole day (delisted later included)."""
    sections: dict[int, list[Decimal]] = {}
    for epoch in alt_epochs:
        for day, value in returns.get(epoch.epoch_id, {}).items():
            if _listed_whole_day(epoch, day):
                sections.setdefault(day, []).append(value)
    return sections


def _median(values: list[Decimal]) -> Decimal:
    ordered = sorted(values)
    middle = len(ordered) // _PAIR
    if len(ordered) % _PAIR:
        return ordered[middle]
    with localcontext(LEARN_CTX):
        return ((ordered[middle - 1] + ordered[middle]) / _PAIR).quantize(OUTPUT_QUANTUM)


def _top(values: dict[int, Decimal], first: Callable[[Decimal], Decimal]) -> dict[int, int]:
    """Day -> rank 1..k of the best ``TOP_DAYS_PER_CLAUSE`` days; ties by day ascending."""
    ordered = sorted(values, key=lambda day: (first(values[day]), day))
    return {day: rank for rank, day in enumerate(ordered[:TOP_DAYS_PER_CLAUSE], start=1)}


@dataclass(frozen=True, slots=True)
class _Selection:
    btc: dict[int, Decimal]
    btc_top: dict[int, int]
    medians: dict[int, Decimal]
    alt_top: dict[int, int]
    sections: dict[int, list[Decimal]]
    alt_epochs: tuple[InstrumentEpoch, ...]

    def crash_day(self, day: int) -> CrashDay:
        text = _day_text(day)
        present = set(_FIXED_REASONS.get(text, ()))
        if day in self.btc_top:
            present.add(CrashReason.TOP_ABS_BTC_RETURN)
        if day in self.alt_top:
            present.add(CrashReason.TOP_ALT_MEDIAN_RETURN)
        btc_return = self.btc.get(day)
        return CrashDay(
            day=text,
            reasons=tuple(reason for reason in CrashReason if reason in present),
            coverage=Coverage.UNCOVERED if btc_return is None else Coverage.COVERED,
            btc_return=btc_return,
            btc_rank=self.btc_top.get(day),
            alt_median_return=self.medians.get(day),
            alt_rank=self.alt_top.get(day),
            alt_listed_count=sum(1 for epoch in self.alt_epochs if _listed_whole_day(epoch, day)),
            alt_return_count=len(self.sections.get(day, ())),
        )


def select_crash_days(
    bars: tuple[BarClosed, ...], manifest: DataManifest, *, as_of_ns: int
) -> CrashDayList:
    """The frozen BT13 crash list of the 1d TRADE bars available strictly before ``as_of_ns``.

    Raises:
        CrashSelectionError: malformed input (see ``CrashSelectionCode``).
    """
    as_of = _as_of(as_of_ns)
    checked = _checked_manifest(manifest)
    epochs = {epoch.epoch_id: epoch for epoch in checked.epochs}
    closes = _daily_closes(_checked_bars(bars), epochs, as_of)
    returns = {epoch_id: _epoch_returns(series) for epoch_id, series in closes.items()}
    btc: dict[int, Decimal] = {}
    for epoch_id, series in returns.items():
        if epochs[epoch_id].key == BTC_KEY:
            btc.update(series)
    alt_epochs = tuple(epoch for epoch in checked.epochs if _alt_member(epoch))
    sections = _alt_sections(returns, alt_epochs)
    medians = {day: _median(values) for day, values in sections.items()}
    ranking = ALT_MEDIAN_RANKING
    selection = _Selection(
        btc=btc,
        btc_top=_top(btc, _abs_first),
        medians=medians,
        alt_top=_top(medians, lambda value: _alt_first(ranking, value)),
        sections=sections,
        alt_epochs=alt_epochs,
    )
    chosen = sorted({*_FIXED_DAYS, *selection.btc_top, *selection.alt_top})
    return CrashDayList(
        data_manifest_hash=checked.data_manifest_hash,
        as_of_ns=as_of,
        btc_key=BTC_KEY,
        alt_segment=ALT_SEGMENT,
        alt_family=ALT_FAMILY,
        alt_ranking=ranking,
        top_days_per_clause=TOP_DAYS_PER_CLAUSE,
        days=tuple(selection.crash_day(day) for day in chosen),
    )
