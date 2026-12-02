"""The evidence pack: the facts one brain cycle shows every brain, typed, closed and capped (L0).

"Which facts may a brain see, in which exact form, so that every brain of a cycle answers about
the same snapshot and every number it cites can be checked?" One ``EvidencePack`` per cycle (brain
plan task B2). It holds TYPED FIELDS ONLY: prices and statistics as ``Decimal``, enumerations,
integers, closed bars. There is no free text from the exchange or the news in it (a symbol must
match ``^[A-Z0-9]{2,32}$``), no field whose name looks like a secret (the SECRET_NAME rule of the
scope law: key, secret, token, passw, passphrase, credential), no benchmark and no balance: the
``account`` section is ``None`` for the early brain (EB). A float is refused everywhere; a
statistic is a ``Decimal`` with at most nine places (brain plan section 6: "floats only in
statistics, quantised to 1E-9 before any comparison, hash or snapshot"), ``stat_decimal`` makes
one from a float.

Per symbol (``SymbolFacts``): family, venue, the trading session, the book top and its spread,
the mark and index prices with the PERCENT_PRICE band and the tick, funding, the data-quality
verdict and its reason codes, closed bars of five timeframes (or INSUFFICIENT_DATA), and the code
statistics stored for scoring (log returns, ATR14, EWMA sigma_1h, z24, the volume ratio, theta_1h,
theta_4h, the 30-day class counts of 1h and 4h, and the regime bucket; brain plan tasks B2 and
B3). Bars are closed bars only: every series must end at or before ``as_of_exch_ms``.

The SELF-REVIEW (brain plan AMENDMENT 3) is a capped (2 KiB) section built by CODE from the
brain's own record (task B8), never written by an AI: its format mistakes with the exact
validator messages, its late answers, its stated against realised confidence (only from
n_eff >= 30), its confidently wrong predictions and, later, its validated lessons. Missing data is
the literal ``INSUFFICIENT_DATA``, never a guess. Its texts are printable ASCII.

Grounding: every section has an id (``BTCUSDT.mark``, ``BTCUSDT.bars1h``, ``self_review``; at most
40 characters, the bound of a cited id in the output schemas). ``sections`` lists them, and an
answer may cite only these (brain_outputs, UNGROUNDED_OUTPUT otherwise).

The pack reference: ``pack_sha256`` is the SHA-256 of the canonical bytes of the MARKET content
(schema id, ``as_of_exch_ms``, the symbols and the account section); ``pack_ref`` is its short
form ``pk_<16 hex>`` (brain plan C25), printed in the prompt and echoed by every answer. The
self-review is NOT part of that content: every brain of a cycle gets its own self-review on the
same market snapshot, and all their answers must name one pack (task B4 pools on one pack_ref).
The whole pack, self-review included, is at most 64 KiB in canonical form.

``MarketFacts`` is the port through which the composition root (task B8) hands the hub's market
view and closed candles to the pack builder.

Owner document: the brain plan of 2026-10-15, task B2 (evidence pack), C25 (the short pack
    reference), section 5.4 (``ai.early.symbols``: at most 8, ``^[A-Z0-9]{2,32}$``;
    ``ai.pack.bars.*``: 0 to 200 bars per timeframe), section 6 (determinism, fail closed) and
    AMENDMENT 3 (the self-review); master-prompt M§75 (no look-ahead: closed bars only);
    GLOSSARY.md 0.5 (Decimal money, no float).
Filled in: the early brain (brain plan task B2, 2026-10-15), Stage A.

Pure L0: no I/O, no clock, no randomness.
"""

import hashlib
from collections.abc import Sequence
from decimal import ROUND_HALF_EVEN, Context, Decimal
from enum import StrEnum
from itertools import pairwise
from typing import Annotated, Final, Literal, Protocol, Self

from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    StrictInt,
    StrictStr,
    model_validator,
)

from trader_domain.brain_ids import MAX_INT64, PredictionId, pack_ref_of
from trader_domain.candles import Candle, Timeframe
from trader_domain.canonical_json import canonical_bytes
from trader_domain.contract_family import ContractFamily, ContractVenue
from trader_domain.exchange_models import DECIMAL_MAX_DIGITS, to_decimal
from trader_domain.market_models import SymbolSnapshot
from trader_domain.market_quality import Reason, SymbolVerdict, VerdictStatus

PACK_SCHEMA_ID: Final = "brain.pack.v1"
"""The schema id written into every pack; a change of the pack's shape is a new version."""
MAX_PACK_BYTES: Final = 64 * 1024
"""Brain plan task B2: a pack is at most 64 KiB in canonical form."""
MAX_PACK_SYMBOLS: Final = 8
"""Brain plan section 5.4: ``ai.early.symbols`` holds at most 8 symbols."""
PACK_SYMBOL_PATTERN: Final = r"^[A-Z0-9]{2,32}$"
"""Brain plan task B2 and section 5.4: the only symbol text a pack (and so a prompt) may hold."""
MAX_BARS_PER_SERIES: Final = 200
"""Brain plan section 5.4: ``ai.pack.bars.<timeframe>`` ranges over 0..200."""
PACK_TIMEFRAMES: Final = (Timeframe.M5, Timeframe.M15, Timeframe.H1, Timeframe.H4, Timeframe.D1)
"""Brain plan section 5.4: the timeframes of ``ai.pack.bars.*``, one series each, in this order."""
STAT_QUANTUM: Final = Decimal("1E-9")
"""Brain plan section 6: statistics are quantised to 1E-9 before any hash or snapshot."""
MAX_STAT_MAGNITUDE: Final = Decimal(10) ** 12
"""Engineering bound, no document id: no statistic of a pack reaches a trillion."""
MAX_FUNDING_RATE: Final = Decimal(1)
"""Engineering bound, no document id: a funding rate is a fraction far below one (LIVE caps are
a few percent)."""
MAX_DQ_REASONS: Final = 8
"""Engineering bound, no document id: reason codes shown per symbol (a verdict rarely has 3)."""
SELF_REVIEW_MAX_BYTES: Final = 2 * 1024
"""Brain plan AMENDMENT 3: the self-review is capped at 2 KiB (canonical form)."""
MAX_MESSAGE_CHARS: Final = 200
"""Engineering bound, no document id: one validator message as the self-review quotes it (the
messages of ``brain_outputs`` are made to fit)."""
MAX_LESSON_CHARS: Final = 300
"""Brain plan AMENDMENT 3 (e): a validated lesson is at most 300 characters."""
MAX_LAST_MISTAKES: Final = 3
"""Brain plan AMENDMENT 3 (a): the exact validator messages of the last 3 invalid outputs."""
MAX_CONFIDENT_MISSES: Final = 5
"""Brain plan AMENDMENT 3 (d): at most 5 confidently wrong resolved predictions."""
MIN_MISS_CONFIDENCE_PCT: Final = 70
"""Brain plan AMENDMENT 3 (d): "confidently wrong" means a confidence of 0.70 or more."""
MIN_CALIBRATION_N_EFF: Final = 30
"""Brain plan AMENDMENT 3 (c): calibration is shown only when n_eff >= 30."""
MAX_CALIBRATION_BUCKETS: Final = 10
"""Engineering bound, no document id: confidence buckets of ten points each at most."""
MAX_LESSONS: Final = 4
"""Engineering bound, no document id: four lessons of 300 characters fit the 2 KiB cap."""
MAX_REVIEW_COUNT: Final = 100_000
"""Engineering bound, no document id: answers of one brain in 7 days (at most a few hundred)."""
MAX_ROUND_DEADLINE_S: Final = 900
"""Brain plan section 5.4: the longest per-call timeout is the local model's 900 s."""
PERCENT: Final = 100
HORIZONS_S: Final = (900, 3600, 14400)
"""Brain plan section 5.4: ``ai.early.horizons_s`` is a subset of {900, 3600, 14400}."""

INSUFFICIENT_DATA: Final = "INSUFFICIENT_DATA"
"""Brain plan AMENDMENT 3: the literal written where data is missing, never a guess."""
SELF_REVIEW_SECTION: Final = "self_review"
"""The section id of the self-review."""
SECTION_BOOK: Final = "book"
SECTION_MARK: Final = "mark"
SECTION_FUNDING: Final = "funding"
SECTION_SESSION: Final = "session"
SECTION_QUALITY: Final = "quality"
SECTION_STATS: Final = "stats"
SECTION_REGIME: Final = "regime"
SECTION_BARS_PREFIX: Final = "bars"
MAX_SECTION_ID_CHARS: Final = 40
"""The bound of a cited id (``data_used`` and ``ref``) in the output schemas: a 32-character
symbol, a dot and a section name of at most 7 characters."""

_EXACT: Final = Context(prec=4 * DECIMAL_MAX_DIGITS)
"""Wide enough that a product of two exchange numbers is exact."""
_PRINTABLE_ASCII_LOW: Final = 0x20
_PRINTABLE_ASCII_HIGH: Final = 0x7E


# --- vocabularies -------------------------------------------------------------------------------


class PackSession(StrEnum):
    """The trading session of a symbol's market as the pack shows it.

    CONTINUOUS is a crypto underlying (no schedule); the others are the session types of the
    TradFi schedule (market_models.SessionType). UNKNOWN is never read as open.
    """

    CONTINUOUS = "CONTINUOUS"
    PRE_MARKET = "PRE_MARKET"
    REGULAR = "REGULAR"
    AFTER_MARKET = "AFTER_MARKET"
    OVERNIGHT = "OVERNIGHT"
    NO_TRADING = "NO_TRADING"
    UNKNOWN = "UNKNOWN"


class SeriesStatus(StrEnum):
    """Whether a bar series holds bars: OK, INSUFFICIENT_DATA (none usable), NOT_REQUESTED (0)."""

    OK = "OK"
    INSUFFICIENT_DATA = "INSUFFICIENT_DATA"
    NOT_REQUESTED = "NOT_REQUESTED"


class RegimeBucket(StrEnum):
    """Regime bucket v0 (brain plan B3): trend UP, RANGE or DOWN by z24, times volatility."""

    UP_HIGH = "UP_HIGH"
    UP_NORMAL = "UP_NORMAL"
    RANGE_HIGH = "RANGE_HIGH"
    RANGE_NORMAL = "RANGE_NORMAL"
    DOWN_HIGH = "DOWN_HIGH"
    DOWN_NORMAL = "DOWN_NORMAL"


class OutcomeClass(StrEnum):
    """The three classes of a horizon return (brain plan B3: beyond plus or minus theta)."""

    UP = "UP"
    FLAT = "FLAT"
    DOWN = "DOWN"


class RepairOutcome(StrEnum):
    """What became of one invalid output: its single repair call worked, failed, or none ran."""

    REPAIRED = "REPAIRED"
    FAILED = "FAILED"
    NOT_ATTEMPTED = "NOT_ATTEMPTED"


_PACK_VERDICTS: Final = frozenset({VerdictStatus.PASS, VerdictStatus.WARN})
"""Brain plan task B8: a symbol whose verdict is FAIL or UNKNOWN is skipped, never packed."""


# --- field types --------------------------------------------------------------------------------


def _positive(value: Decimal) -> Decimal:
    if value <= 0:
        raise ValueError("must be above zero")
    return value


def _non_negative(value: Decimal) -> Decimal:
    if value < 0:
        raise ValueError("must not be negative")
    return value


def _funding(value: Decimal) -> Decimal:
    if abs(value) > MAX_FUNDING_RATE:
        raise ValueError(f"a funding rate is within plus or minus {MAX_FUNDING_RATE}")
    return value


def _stat(value: Decimal) -> Decimal:
    if value != value.quantize(STAT_QUANTUM, context=_EXACT):
        raise ValueError("a statistic has at most 9 decimal places (stat_decimal)")
    if abs(value) >= MAX_STAT_MAGNITUDE:
        raise ValueError("a statistic is out of range")
    return value


def _printable_ascii(value: str) -> str:
    if any(not _PRINTABLE_ASCII_LOW <= ord(char) <= _PRINTABLE_ASCII_HIGH for char in value):
        raise ValueError("self-review text is printable ASCII only")
    return value


PackDecimal = Annotated[Decimal, BeforeValidator(to_decimal), Field(allow_inf_nan=False)]
"""A Decimal (or its text when a stored pack is read back); a float is refused (GL 0.5)."""
PackPrice = Annotated[PackDecimal, AfterValidator(_positive)]
PackAmount = Annotated[PackDecimal, AfterValidator(_non_negative)]
FundingRate = Annotated[PackDecimal, AfterValidator(_funding)]
SignedStat = Annotated[PackDecimal, AfterValidator(_stat)]
Stat = Annotated[SignedStat, AfterValidator(_non_negative)]
PositiveStat = Annotated[SignedStat, AfterValidator(_positive)]
PackSymbol = Annotated[StrictStr, Field(pattern=PACK_SYMBOL_PATTERN)]
ExchMs = Annotated[StrictInt, Field(ge=0, le=MAX_INT64)]
ReviewCount = Annotated[StrictInt, Field(ge=0, le=MAX_REVIEW_COUNT)]
MessageText = Annotated[
    StrictStr, Field(min_length=1, max_length=MAX_MESSAGE_CHARS), AfterValidator(_printable_ascii)
]
LessonText = Annotated[
    StrictStr, Field(min_length=1, max_length=MAX_LESSON_CHARS), AfterValidator(_printable_ascii)
]
Percent = Annotated[StrictInt, Field(ge=0, le=PERCENT)]
BarRow = tuple[PackPrice, PackPrice, PackPrice, PackPrice, PackAmount]
"""One closed bar: open, high, low, close, volume (the open time follows from the series)."""


def stat_decimal(value: float | Decimal) -> Decimal:
    """A statistic as the pack stores it: quantised to 1E-9, half to even (brain plan section 6).

    The float is read exactly (``Decimal(float)`` has no rounding), then quantised once, so the
    same float gives the same Decimal on every machine.

    Raises:
        TypeError: ``value`` is not a float or a Decimal (a bool or an int is refused).
        ValueError: ``value`` is NaN, infinite or out of the statistics range.
    """
    if isinstance(value, bool) or not isinstance(value, float | Decimal):
        raise TypeError("a statistic is a float or a Decimal")
    number = Decimal(value) if isinstance(value, float) else value
    if not number.is_finite() or abs(number) >= MAX_STAT_MAGNITUDE:
        raise ValueError("a statistic must be finite and in range")
    return number.quantize(STAT_QUANTUM, rounding=ROUND_HALF_EVEN, context=_EXACT)


class PackModel(BaseModel):
    """Base of every pack section: frozen, strict, no unknown field, no float."""

    model_config = ConfigDict(
        frozen=True,
        extra="forbid",
        strict=True,
        allow_inf_nan=False,
        hide_input_in_errors=True,
    )


# --- the market sections of one symbol ------------------------------------------------------------


class BookSection(PackModel):
    """The best bid and ask and their spread in basis points of the mid."""

    bid: PackPrice
    ask: PackPrice
    bid_qty: PackAmount
    ask_qty: PackAmount
    spread_bps: Stat

    @model_validator(mode="after")
    def _not_crossed(self) -> Self:
        if self.bid > self.ask:
            raise ValueError("a crossed book top is never packed")
        return self


class MarkSection(PackModel):
    """The mark and index prices, the PERCENT_PRICE band around the mark, and the tick size.

    ``band_low`` and ``band_high`` are ``mark * multiplierDown`` and ``mark * multiplierUp`` of the
    PERCENT_PRICE filter; both ``None`` when the exchange sets no band (BX-FLT-02).
    """

    mark: PackPrice
    index: PackPrice
    band_low: PackPrice | None
    band_high: PackPrice | None
    tick_size: PackPrice

    @model_validator(mode="after")
    def _band_holds_the_mark(self) -> Self:
        if (self.band_low is None) != (self.band_high is None):
            raise ValueError("band_low and band_high come together")
        low, high = self.band_low, self.band_high
        if low is not None and high is not None and not low <= self.mark <= high:
            raise ValueError("the PERCENT_PRICE band must hold the mark")
        return self


class FundingSection(PackModel):
    """The current funding rate and the next funding time (0 for a delivery contract)."""

    rate: FundingRate
    next_funding_ms: ExchMs


class QualitySection(PackModel):
    """The data-quality verdict of the symbol (PASS or WARN) and its reason codes."""

    verdict: VerdictStatus
    reasons: Annotated[tuple[Reason, ...], Field(max_length=MAX_DQ_REASONS)]

    @model_validator(mode="after")
    def _packable(self) -> Self:
        if self.verdict not in _PACK_VERDICTS:
            raise ValueError("only a PASS or WARN symbol is packed (FAIL and UNKNOWN are skipped)")
        if list(self.reasons) != sorted(set(self.reasons)):
            raise ValueError("reasons are unique and sorted")
        return self


class BarSeries(PackModel):
    """The closed bars of one timeframe, oldest first, consecutive from ``first_open_ms``."""

    timeframe: Timeframe
    status: SeriesStatus
    first_open_ms: ExchMs | None
    rows: Annotated[tuple[BarRow, ...], Field(max_length=MAX_BARS_PER_SERIES)]

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if self.timeframe not in PACK_TIMEFRAMES:
            raise ValueError("not a timeframe of the pack")
        has_bars = self.status is SeriesStatus.OK
        if has_bars != bool(self.rows) or has_bars != (self.first_open_ms is not None):
            raise ValueError("an OK series has bars and a first open time; the others have none")
        if self.first_open_ms is not None and self.first_open_ms % self.timeframe.milliseconds:
            raise ValueError("first_open_ms is not on a bar boundary of the timeframe")
        for open_, high, low, close, _volume in self.rows:
            if not low <= min(open_, close) or not max(open_, close) <= high:
                raise ValueError("a bar is not consistent (low <= open, close <= high)")
        return self

    @property
    def end_ms(self) -> int | None:
        """One millisecond after the close of the last bar, or None for a series without bars."""
        if self.first_open_ms is None:
            return None
        return self.first_open_ms + len(self.rows) * self.timeframe.milliseconds


class ClassCounts(PackModel):
    """How many closed horizons of the last 30 days ended UP, FLAT and DOWN (climatology)."""

    up: Annotated[StrictInt, Field(ge=0, le=MAX_INT64)]
    flat: Annotated[StrictInt, Field(ge=0, le=MAX_INT64)]
    down: Annotated[StrictInt, Field(ge=0, le=MAX_INT64)]

    @model_validator(mode="after")
    def _counted(self) -> Self:
        if self.up + self.flat + self.down == 0:
            raise ValueError("climatology needs at least one counted horizon")
        return self


class SymbolStats(PackModel):
    """The statistics code computed for a symbol, stored for scoring (brain plan B2 and B3)."""

    ret_1h: SignedStat
    ret_4h: SignedStat
    ret_24h: SignedStat
    atr14_1h: Stat
    sigma_1h: PositiveStat
    z24: SignedStat
    vol_ratio: Stat
    theta_1h: PositiveStat
    theta_4h: PositiveStat
    clim_1h: ClassCounts
    clim_4h: ClassCounts


class SymbolFacts(PackModel):
    """Everything the pack shows about one symbol; each field below ``venue`` is a section."""

    symbol: PackSymbol
    family: ContractFamily
    venue: ContractVenue
    session: PackSession
    book: BookSection
    mark: MarkSection
    funding: FundingSection
    quality: QualitySection
    bars: tuple[BarSeries, ...]
    stats: SymbolStats | None
    regime: RegimeBucket | None

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if not self.family.is_known:
            raise ValueError("a symbol of an UNKNOWN family is never packed")
        if tuple(series.timeframe for series in self.bars) != PACK_TIMEFRAMES:
            raise ValueError("bars hold one series per pack timeframe, in the pack's order")
        if (self.stats is None) != (self.regime is None):
            raise ValueError("stats and regime are both present or both INSUFFICIENT_DATA")
        return self

    def section_ids(self) -> tuple[str, ...]:
        """The ids an answer may cite for this symbol (``<symbol>.<section>``)."""
        names = [SECTION_BOOK, SECTION_MARK, SECTION_FUNDING, SECTION_SESSION, SECTION_QUALITY]
        names += [SECTION_BARS_PREFIX + series.timeframe.value for series in self.bars]
        if self.stats is not None:
            names += [SECTION_STATS, SECTION_REGIME]
        return tuple(f"{self.symbol}.{name}" for name in names)


# --- the self-review (brain plan AMENDMENT 3) ---------------------------------------------------


class FormatMistake(PackModel):
    """One invalid output: the exact validator message and what its repair call gave."""

    message: MessageText
    repair: RepairOutcome


class InvalidOutputs(PackModel):
    """(a) Invalid outputs in the last 7 days and the messages of the last three."""

    count_7d: ReviewCount
    last: Annotated[tuple[FormatMistake, ...], Field(max_length=MAX_LAST_MISTAKES)]

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if len(self.last) > self.count_7d:
            raise ValueError("more messages than invalid outputs")
        return self


class LateAnswers(PackModel):
    """(b) Answers and late answers in the last 7 days, and the current round deadline."""

    answers_7d: ReviewCount
    late_7d: ReviewCount
    round_deadline_s: Annotated[StrictInt, Field(ge=1, le=MAX_ROUND_DEADLINE_S)]

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if self.late_7d > self.answers_7d:
            raise ValueError("more late answers than answers")
        return self


class CalibrationBucket(PackModel):
    """One confidence bucket: the stated and the realised hit rate, in percent, over ``n``."""

    low_pct: Percent
    high_pct: Percent
    stated_pct: Percent
    realised_pct: Percent
    n: Annotated[StrictInt, Field(ge=1, le=MAX_REVIEW_COUNT)]

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if not self.low_pct <= self.stated_pct <= self.high_pct or self.low_pct >= self.high_pct:
            raise ValueError("a bucket is low_pct < high_pct and holds its stated_pct")
        return self


class Calibration(PackModel):
    """(c) Stated against realised hit rates, shown only from n_eff >= 30."""

    n_eff: Annotated[StrictInt, Field(ge=MIN_CALIBRATION_N_EFF, le=MAX_REVIEW_COUNT)]
    buckets: Annotated[
        tuple[CalibrationBucket, ...], Field(min_length=1, max_length=MAX_CALIBRATION_BUCKETS)
    ]

    @model_validator(mode="after")
    def _ordered(self) -> Self:
        for first, second in pairwise(self.buckets):
            if first.high_pct > second.low_pct:
                raise ValueError("buckets are ascending and do not overlap")
        return self


class ConfidentMiss(PackModel):
    """(d) One resolved prediction that was confidently wrong, as facts (no vendor names)."""

    prediction_id: PredictionId
    symbol: PackSymbol
    horizon_s: StrictInt
    stated: OutcomeClass
    stated_pct: Annotated[StrictInt, Field(ge=1, le=98)]
    confidence_pct: Annotated[StrictInt, Field(ge=MIN_MISS_CONFIDENCE_PCT, le=PERCENT)]
    actual: OutcomeClass

    @model_validator(mode="after")
    def _a_miss(self) -> Self:
        if self.horizon_s not in HORIZONS_S:
            raise ValueError(f"horizon_s is one of {HORIZONS_S}")
        if self.stated is self.actual:
            raise ValueError("a miss has an actual outcome other than the stated one")
        return self


class SelfReview(PackModel):
    """The brain's own record, built by code for the (provider, account, role) being called.

    Each section is its data or the literal ``INSUFFICIENT_DATA``. Canonical size <= 2 KiB.
    """

    invalid_outputs: InvalidOutputs | Literal["INSUFFICIENT_DATA"]
    late_answers: LateAnswers | Literal["INSUFFICIENT_DATA"]
    calibration: Calibration | Literal["INSUFFICIENT_DATA"]
    confident_misses: (
        Annotated[tuple[ConfidentMiss, ...], Field(max_length=MAX_CONFIDENT_MISSES)]
        | Literal["INSUFFICIENT_DATA"]
    )
    lessons: (
        Annotated[tuple[LessonText, ...], Field(max_length=MAX_LESSONS)]
        | Literal["INSUFFICIENT_DATA"]
    )

    @model_validator(mode="after")
    def _capped(self) -> Self:
        size = len(canonical_bytes(self.model_dump(mode="python")))
        if size > SELF_REVIEW_MAX_BYTES:
            raise ValueError(f"a self-review is {size} bytes; at most {SELF_REVIEW_MAX_BYTES}")
        return self


class OmittedByBudgetV1(PackModel):
    """Known DATA was omitted for a byte cap; this is never a model/quota budget."""

    state: Literal["OMITTED_BY_BUDGET"]
    reason: Literal["SELF_REVIEW_BYTE_CAP", "EVIDENCE_PACK_BYTE_CAP"]


class ScopedCalibrationV2(PackModel):
    """One target/horizon's existing confidence table, never pooled across scopes."""

    target_version: Annotated[StrictInt, Field(ge=1, le=MAX_INT64)]
    horizon_s: StrictInt
    calibration: Calibration | Literal["INSUFFICIENT_DATA"]

    @model_validator(mode="after")
    def _known_horizon(self) -> Self:
        if self.horizon_s not in HORIZONS_S:
            raise ValueError(f"horizon_s is one of {HORIZONS_S}")
        return self


class SelfReviewV2(PackModel):
    """The same sections with an explicit byte-omission arm and versioned codec."""

    schema_id: Literal["brain.self_review.v2"]
    invalid_outputs: InvalidOutputs | Literal["INSUFFICIENT_DATA"] | OmittedByBudgetV1
    late_answers: LateAnswers | Literal["INSUFFICIENT_DATA"] | OmittedByBudgetV1
    calibration: (
        Calibration
        | Annotated[tuple[ScopedCalibrationV2, ...], Field(min_length=1)]
        | Literal["INSUFFICIENT_DATA"]
        | OmittedByBudgetV1
    )
    confident_misses: (
        Annotated[tuple[ConfidentMiss, ...], Field(max_length=MAX_CONFIDENT_MISSES)]
        | Literal["INSUFFICIENT_DATA"]
        | OmittedByBudgetV1
    )
    lessons: (
        Annotated[tuple[LessonText, ...], Field(max_length=MAX_LESSONS)]
        | Literal["INSUFFICIENT_DATA"]
        | OmittedByBudgetV1
    )

    @model_validator(mode="after")
    def _capped(self) -> Self:
        if isinstance(self.calibration, tuple):
            scopes = [(row.target_version, row.horizon_s) for row in self.calibration]
            if scopes != sorted(set(scopes)):
                raise ValueError("self-review calibration scopes are unique and ascending")
        size = len(canonical_bytes(self.model_dump(mode="python")))
        if size > SELF_REVIEW_MAX_BYTES:
            raise ValueError(f"a self-review is {size} bytes; at most {SELF_REVIEW_MAX_BYTES}")
        return self


type PerCallSelfReview = SelfReview | SelfReviewV2


# --- the pack -----------------------------------------------------------------------------------

_CONTENT_FIELDS: Final = frozenset({"schema_id", "as_of_exch_ms", "symbols", "account"})
"""The fields whose canonical bytes ``pack_sha256`` hashes (not pack_ref, sections, self_review)."""


def section_ids_of(symbols: Sequence[SymbolFacts], *, has_self_review: bool) -> tuple[str, ...]:
    """Every id an answer may cite, sorted: the symbols' sections, then ``self_review`` if any."""
    ids = [section for facts in symbols for section in facts.section_ids()]
    if has_self_review:
        ids.append(SELF_REVIEW_SECTION)
    return tuple(sorted(ids))


def _content_bytes(as_of_exch_ms: object, symbols: Sequence[SymbolFacts]) -> bytes:
    return canonical_bytes(
        {
            "schema_id": PACK_SCHEMA_ID,
            "as_of_exch_ms": as_of_exch_ms,
            "symbols": [facts.model_dump(mode="python") for facts in symbols],
            "account": None,
        }
    )


class EvidencePack(PackModel):
    """The evidence pack v1 of one cycle (brain plan task B2). Build it with ``seal``."""

    schema_id: Literal["brain.pack.v1"]
    as_of_exch_ms: ExchMs
    pack_ref: Annotated[StrictStr, Field(pattern=r"^pk_[0-9a-f]{16}$")]
    symbols: Annotated[tuple[SymbolFacts, ...], Field(min_length=1, max_length=MAX_PACK_SYMBOLS)]
    account: None
    """Brain plan task B2: no account section for the early brain (no balance, no benchmark)."""
    self_review: SelfReview | SelfReviewV2 | None
    sections: tuple[str, ...]

    @model_validator(mode="after")
    def _sealed(self) -> Self:
        names = [facts.symbol for facts in self.symbols]
        if names != sorted(set(names)):
            raise ValueError("symbols are unique and in ascending order")
        for facts in self.symbols:
            for series in facts.bars:
                end = series.end_ms
                if end is not None and end > self.as_of_exch_ms:
                    raise ValueError(f"{facts.symbol} {series.timeframe}: a bar is not closed")
        expected = section_ids_of(self.symbols, has_self_review=self.self_review is not None)
        if self.sections != expected:
            raise ValueError("sections are not the section ids of the pack")
        if self.pack_ref != pack_ref_of(self.content_sha256()):
            raise ValueError("pack_ref is not the short reference of the pack's content")
        size = len(canonical_bytes(self.model_dump(mode="python")))
        if size > MAX_PACK_BYTES:
            raise ValueError(f"the pack is {size} bytes; at most {MAX_PACK_BYTES}")
        return self

    @classmethod
    def seal(
        cls,
        *,
        as_of_exch_ms: int,
        symbols: Sequence[SymbolFacts],
        self_review: PerCallSelfReview | None = None,
    ) -> Self:
        """The pack of these facts, with its ``pack_ref`` and ``sections`` computed.

        Raises:
            TypeError: a symbol is not a ``SymbolFacts``.
            pydantic.ValidationError: the pack breaks a rule (see the module docstring).
            CanonicalJsonError: ``as_of_exch_ms`` has no canonical form (a float).
        """
        facts = tuple(symbols)
        if not all(isinstance(item, SymbolFacts) for item in facts):
            raise TypeError("symbols must be SymbolFacts")
        digest = hashlib.sha256(_content_bytes(as_of_exch_ms, facts)).hexdigest()
        return cls(
            schema_id=PACK_SCHEMA_ID,
            as_of_exch_ms=as_of_exch_ms,
            pack_ref=pack_ref_of(digest),
            symbols=facts,
            account=None,
            self_review=self_review,
            sections=section_ids_of(facts, has_self_review=self_review is not None),
        )

    def content_sha256(self) -> str:
        """The SHA-256 of the market content (the pack without its self-review): ``pack_sha256``."""
        return hashlib.sha256(_content_bytes(self.as_of_exch_ms, self.symbols)).hexdigest()

    def symbol_names(self) -> tuple[str, ...]:
        """The symbols of the pack, ascending."""
        return tuple(facts.symbol for facts in self.symbols)

    def facts_of(self, symbol: str) -> SymbolFacts | None:
        """The facts of ``symbol``, or None when the pack does not hold it."""
        return next((facts for facts in self.symbols if facts.symbol == symbol), None)


def pack_sha256(pack: EvidencePack) -> str:
    """The digest a ``BrainCallRequest`` names (``pack_sha256``): the pack's market content."""
    return pack.content_sha256()


def pack_bytes(pack: EvidencePack) -> bytes:
    """The canonical bytes of the whole pack (self-review included): what a prompt embeds."""
    return canonical_bytes(pack.model_dump(mode="python"))


# --- the port of the pack builder ---------------------------------------------------------------


class MarketFacts(Protocol):
    """What the pack builder (task B8) reads: the hub's view and its closed candles.

    The composition root adapts ``MarketView`` and ``MarketHub.candles`` to it. Every call is
    synchronous and returns immutable values; a symbol the hub does not know has no snapshot and an
    EXCLUDED verdict, never an exception.
    """

    def snapshot(self, symbol: str) -> SymbolSnapshot | None:
        """The latest snapshot of ``symbol``, or None."""
        ...

    def verdict(self, symbol: str) -> SymbolVerdict:
        """The data-quality verdict of ``symbol`` (EXCLUDED when unknown)."""
        ...

    def closed_candles(
        self, symbol: str, timeframe: Timeframe, count: int, until_exch_ms: int
    ) -> tuple[Candle, ...]:
        """At most ``count`` CLOSED bars of ``symbol`` ending at or before ``until_exch_ms``."""
        ...
