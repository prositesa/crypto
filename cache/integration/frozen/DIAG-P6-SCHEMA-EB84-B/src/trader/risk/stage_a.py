"""Associate actual Stage A originals with a fully anchored stored decision.

This is pure arithmetic association, not source/clock authentication, an entry
certificate or a consuming repository. Directly constructed DTOs are untrusted.
A future owner must retain and revalidate its own actual producer association;
matching outputs cannot authenticate bars that the statistics did not consume.
Existing replay, clock, method and statistics behavior is unchanged.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal

from pydantic import BaseModel

from trader_domain.candles import Candle, CandleKind, CandleSource, Timeframe, parse_timeframe
from trader_domain.clock import NS_PER_MS
from trader_domain.contract_family import ContractFamily, ContractVenue, UnderlyingKind
from trader_domain.risk_evaluate import derive_inputs
from trader_domain.risk_inputs import SeriesCompleteness
from trader_domain.risk_limits import RiskMethod
from trader_domain.risk_replay import (
    DecisionContextV2,
    DecisionContextV3,
    decode_decision_context,
)
from trader_domain.risk_stats import BarClock, CoinSeries
from trader_domain.venues import InstrumentKey


@dataclass(frozen=True, slots=True, kw_only=True)
class DecisionBars:
    """One original mapping row, including an explicitly empty or unused tuple."""

    key: InstrumentKey
    bars: tuple[Candle, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class StageACapture:
    """Detached originals; construction alone grants no validity or owner authority."""

    context_bytes: bytes
    context_hash: str
    release_sha256: str
    record_bytes: bytes
    series: tuple[CoinSeries, ...]
    decision_bars: tuple[DecisionBars, ...]
    timeframe: Timeframe
    bar_clock: BarClock
    method: RiskMethod
    instrument_references: tuple[tuple[InstrumentKey, InstrumentKey], ...] | None = None


def _original_fields(value: BaseModel, expected: type[BaseModel]) -> dict[str, object]:
    """Reject erased/extra fields BEFORE a public validator could repair a graph."""
    if type(value) is not expected:
        raise ValueError("an exact original model type is required")
    raw: dict[str, object] = dict(value.__dict__)
    if (
        any(type(name) is not str for name in raw)
        or set(raw) != set(expected.model_fields)
        or value.__pydantic_extra__ is not None
        or value.__pydantic_private__ is not None
    ):
        raise ValueError("the original model must have exactly its complete declared fields")
    return raw


def _decimal(value: Decimal) -> Decimal:
    if type(value) is not Decimal or not value.is_finite():
        raise ValueError("an original number must be a finite native Decimal")
    parts = value.as_tuple()
    if not isinstance(parts.exponent, int):
        raise TypeError("an original Decimal must have a finite exponent")
    return Decimal((parts.sign, parts.digits, parts.exponent))


def _method(value: RiskMethod) -> RiskMethod:
    raw = _original_fields(value, RiskMethod)
    for name, field in RiskMethod.model_fields.items():
        if type(raw[name]) is not field.annotation:
            raise ValueError("RiskMethod original scalar types, including EWMA, must be exact")
        if type(raw[name]) is Decimal:
            original = raw[name]
            if not isinstance(original, Decimal):
                raise TypeError("a native Decimal is required")
            raw[name] = _decimal(original)
    # Validate the ORIGINAL native EWMA against its actual half-life. Never use
    # from_values here: that would synthesize a missing or forged original factor.
    return RiskMethod.model_validate(raw, strict=True)


def _key(value: InstrumentKey) -> InstrumentKey:
    if type(value) is not InstrumentKey:
        raise ValueError("an exact original InstrumentKey is required")
    if type(value.segment) is not ContractVenue or type(value.symbol) is not str:
        raise ValueError("instrument-key original scalar types must be exact")
    return InstrumentKey(segment=value.segment, symbol=value.symbol)


_CANDLE_SCALARS: tuple[tuple[str, type[object]], ...] = (
    ("symbol", str),
    ("open_time_ms", int),
    ("close_time_ms", int),
    ("trades", int),
    ("closed", bool),
    ("open", Decimal),
    ("high", Decimal),
    ("low", Decimal),
    ("close", Decimal),
    ("volume", Decimal),
    ("quote_volume", Decimal),
    ("taker_buy_volume", Decimal),
    ("taker_buy_quote_volume", Decimal),
)


def _candle(value: Candle) -> Candle:
    if type(value) is not Candle:
        raise ValueError("an exact original Candle is required")
    if (
        type(value.timeframe) is not Timeframe
        or type(value.kind) is not CandleKind
        or type(value.source) is not CandleSource
    ):
        raise ValueError("candle original enum types must be exact")
    # VALIDATE-AT-BOUNDARY-20261121: a Candle is a frozen dataclass whose constructor
    # already checked its integer/string/bool fields, finite price/volume bounds and
    # OHLC/bucket relations. Its exact field types are checked here and the same
    # immutable bar is kept (measured DIAG-PERSIST-3993f00c-B: rebuilding ~2,500 bars
    # re-ran that validation, 0.15 s of a 0.57 s profiled collection).
    if any(type(getattr(value, name)) is not kind for name, kind in _CANDLE_SCALARS):
        raise ValueError("candle original scalar types must be exact")
    return value


def _bars(value: tuple[Candle, ...]) -> tuple[Candle, ...]:
    if type(value) is not tuple:
        raise ValueError("original bars must be an exact tuple")
    return tuple(_candle(bar) for bar in value)


def _completeness(value: SeriesCompleteness | None) -> SeriesCompleteness | None:
    if value is None:
        return None
    raw = _original_fields(value, SeriesCompleteness)
    expected: dict[str, type[object]] = {
        "symbol": str,
        "timeframe": Timeframe,
        "bar_count": int,
        "gap_count": int,
        "incomplete": bool,
        "as_of_utc_ns": int,
    }
    if any(type(raw[name]) is not kind for name, kind in expected.items()):
        raise ValueError("completeness original scalar types must be exact")
    if any(
        raw[name] is not None and type(raw[name]) is not int
        for name in ("first_open_ms", "last_open_ms")
    ):
        raise ValueError("original completeness open times must be exact integers or None")
    return SeriesCompleteness.model_validate(raw, strict=True)


def _series(value: tuple[CoinSeries, ...]) -> tuple[CoinSeries, ...]:
    if type(value) is not tuple:
        raise ValueError("original series must be an exact tuple")
    copied: list[CoinSeries] = []
    for item in value:
        if (
            type(item) is not CoinSeries
            or type(item.coin) is not str
            or type(item.family) is not ContractFamily
            or type(item.underlying) is not UnderlyingKind
        ):
            raise ValueError("statistics series require exact original identities and types")
        copied.append(
            CoinSeries(
                coin=item.coin,
                key=_key(item.key),
                family=item.family,
                underlying=item.underlying,
                bars_1h=_bars(item.bars_1h),
                bars_1d=_bars(item.bars_1d),
                completeness_1h=_completeness(item.completeness_1h),
            )
        )
    if len({item.coin for item in copied}) != len(copied) or len(
        {item.key for item in copied}
    ) != len(copied):
        raise ValueError("original series cannot repeat a coin or instrument")
    return tuple(copied)


def _decision_rows(
    value: Mapping[InstrumentKey, tuple[Candle, ...]], timeframe: Timeframe
) -> tuple[DecisionBars, ...]:
    if not isinstance(value, Mapping):
        raise TypeError("decision bars require an original mapping")
    copied: list[DecisionBars] = []
    for key, bars in value.items():
        owned_key, owned_bars = _key(key), _bars(bars)
        if any(
            bar.symbol != owned_key.symbol or bar.timeframe is not timeframe for bar in owned_bars
        ):
            raise ValueError("every mapped bar must match its original key and decision timeframe")
        copied.append(DecisionBars(key=owned_key, bars=owned_bars))
    if len({row.key for row in copied}) != len(copied):
        raise ValueError("original decision mapping cannot repeat an instrument")
    return tuple(copied)


def _clock(value: BarClock, timeframe: Timeframe) -> BarClock:
    if (
        type(value) is not BarClock
        or type(value.exchange_now_ms) is not int
        or type(value.uncertainty_ms) is not int
    ):
        raise ValueError("the original BarClock must contain exact integer readings")
    copied = BarClock(exchange_now_ms=value.exchange_now_ms, uncertainty_ms=value.uncertainty_ms)
    # Reuse the public clock/candle value-domain checks even if an empty input
    # would never ask a statistics kernel to consume this clock.
    copied.last_closed(timeframe)
    return copied


def _references(
    value: Mapping[InstrumentKey, InstrumentKey] | None,
) -> tuple[tuple[InstrumentKey, InstrumentKey], ...] | None:
    if value is None:
        return None
    if not isinstance(value, Mapping):
        raise TypeError("instrument references require an original mapping or None")
    copied: list[tuple[InstrumentKey, InstrumentKey]] = []
    seen: set[InstrumentKey] = set()
    for target, reference in value.items():
        owned_target, owned_reference = _key(target), _key(reference)
        if owned_target in seen:
            raise ValueError("original instrument references cannot repeat an actual instrument")
        seen.add(owned_target)
        copied.append((owned_target, owned_reference))
    return tuple(copied)


def capture_stage_a_from_context(  # noqa: PLR0913 - required external anchors and originals
    context_bytes: bytes,
    *,
    expected_context_hash: str,
    expected_release_sha256: str,
    expected_record_bytes: bytes,
    series: tuple[CoinSeries, ...],
    decision_bars: Mapping[InstrumentKey, tuple[Candle, ...]],
    timeframe: Timeframe,
    bar_clock: BarClock,
    method: RiskMethod,
    instrument_references: Mapping[InstrumentKey, InstrumentKey] | None = None,
    decoded: DecisionContextV2 | DecisionContextV3 | None = None,
) -> StageACapture:
    """Own actual originals, replay all anchors, derive ONCE and compare FULL outputs.

    Missing/empty/unused mappings and supplied bar order remain distinct. The
    actual supplied uncertainty is retained; this API does not authenticate a
    clock bracket or retrofit a stronger uncertainty into earlier derived data.
    Native statistics unavailability propagates without a fabricated verdict.
    ``decoded`` is the caller's own decode of these same bytes (decoded once,
    DECODE-ONCE-AT-BOUNDARY-20261121); the replay below still checks every anchor.
    """
    if type(context_bytes) is not bytes or type(expected_record_bytes) is not bytes:
        raise ValueError("Stage A association requires actual canonical stored bytes")
    if type(timeframe) is not Timeframe:
        raise ValueError("an exact original decision Timeframe is required")
    try:
        owned_method = _method(method)
        owned_series = _series(series)
        owned_rows = _decision_rows(decision_bars, timeframe)
        owned_clock = _clock(bar_clock, timeframe)
        owned_references = _references(instrument_references)
    except AttributeError as exc:
        raise ValueError("the Stage A original graph has missing fields") from exc
    context = (
        decode_decision_context(context_bytes, expected_context_hash=expected_context_hash)
        if decoded is None
        else decoded
    )
    context.replay(
        expected_context_hash=expected_context_hash,
        expected_release_sha256=expected_release_sha256,
        expected_record_bytes=expected_record_bytes,
    )
    original = context.payload.decision
    expected = original.derived.restore()
    if (
        owned_method != original.policy.method.restore()
        or owned_method != expected.cvar_model.method
    ):
        raise ValueError("actual Stage A method differs from stored policy or full derived method")
    if parse_timeframe(original.intent.timeframe) is not timeframe:
        raise ValueError("actual Stage A timeframe differs from its same-evaluation context")
    if owned_clock.exchange_now_ms != original.inputs.now_utc_ns // NS_PER_MS:
        raise ValueError("actual Stage A clock differs from its same-evaluation context")
    actual = derive_inputs(
        owned_series,
        decision_bars={row.key: row.bars for row in owned_rows},
        timeframe=timeframe,
        clock=owned_clock,
        method=owned_method,
        instrument_references=None if owned_references is None else dict(owned_references),
    )
    # These are complete validated typed kernel/restore graphs. Dataclass and
    # mapping equality includes metadata omitted by derived_hash, while native
    # Decimal equality preserves numerical zero/exponent equivalence.
    if actual != expected:
        raise ValueError("actual Stage A outputs differ from complete stored derived inputs")
    return StageACapture(
        context_bytes=context_bytes,
        context_hash=context.context_hash,
        release_sha256=context.payload.release_sha256,
        record_bytes=expected_record_bytes,
        series=owned_series,
        decision_bars=owned_rows,
        timeframe=timeframe,
        bar_clock=owned_clock,
        method=owned_method,
        instrument_references=owned_references,
    )
