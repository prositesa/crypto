"""The evidence pack: typed facts, closed bars, caps, the self-review and the pack reference.

Brain plan task B2 and AMENDMENT 3. The field-name pin keeps every secret-shaped, benchmark and
balance name out of the pack (mutation M58: a secret-named value can only reach a prompt through a
field, and the pack has no field for one); the caps are tested at the byte boundary.
"""

import hashlib
from collections.abc import Callable
from decimal import Decimal
from typing import Any, Final, get_args

import pytest
from pydantic import BaseModel, ValidationError

from tests.architecture.rules.scope import SECRET_NAME
from tests.unit.brain.pack_builders import (
    AS_OF_MS,
    bar_series,
    evidence_pack,
    symbol_facts,
    symbol_stats,
)
from trader_domain.brain_catalog import ProviderId, Role
from trader_domain.brain_ids import cycle_id_of, pack_ref_of, prediction_id_of
from trader_domain.brain_pack import (
    INSUFFICIENT_DATA,
    MAX_PACK_BYTES,
    PACK_TIMEFRAMES,
    SELF_REVIEW_MAX_BYTES,
    BarSeries,
    BookSection,
    Calibration,
    CalibrationBucket,
    ClassCounts,
    ConfidentMiss,
    EvidencePack,
    FormatMistake,
    FundingSection,
    InvalidOutputs,
    LateAnswers,
    MarketFacts,
    MarkSection,
    OutcomeClass,
    QualitySection,
    RepairOutcome,
    ScopedCalibrationV2,
    SelfReview,
    SeriesStatus,
    SymbolFacts,
    pack_bytes,
    pack_sha256,
    stat_decimal,
)
from trader_domain.candles import Candle, Timeframe
from trader_domain.canonical_json import canonical_bytes
from trader_domain.contract_family import ContractFamily
from trader_domain.market_models import SymbolSnapshot
from trader_domain.market_quality import Reason, SymbolVerdict, VerdictStatus

PACK: Final = evidence_pack()
MISS: Final = prediction_id_of(
    cycle_id_of(AS_OF_MS), "BTCUSDT", ProviderId.CLAUDE_CLI, "claude-sonnet-4-5", Role.FORECASTER
)

# Every field name the pack can carry, at any depth (task B2: "a pack field-name pin").
PACK_FIELD_NAMES: Final = frozenset(
    {
        "account", "actual", "answers_7d", "as_of_exch_ms", "ask", "ask_qty", "atr14_1h",
        "band_high", "band_low", "bars", "bid", "bid_qty", "book", "buckets", "calibration",
        "clim_1h", "clim_4h", "confidence_pct", "confident_misses", "count_7d", "down", "family",
        "first_open_ms", "flat", "funding", "high_pct", "horizon_s", "index", "invalid_outputs",
        "last", "late_7d", "late_answers", "lessons", "low_pct", "mark", "message", "n", "n_eff",
        "next_funding_ms", "pack_ref", "prediction_id", "quality", "rate", "realised_pct",
        "reason", "reasons", "regime", "repair", "ret_1h", "ret_24h", "ret_4h",
        "round_deadline_s", "rows",
        "schema_id", "sections", "self_review", "session", "sigma_1h", "spread_bps", "stated",
        "stated_pct", "stats", "status", "symbol", "symbols", "theta_1h", "theta_4h", "tick_size",
        "state", "target_version", "timeframe", "up", "venue", "verdict", "vol_ratio", "z24",
    }
)  # fmt: skip
FORBIDDEN_WORDS: Final = ("bench", "balance", "equity", "pnl", "wallet", "target", "news")


def _models(annotation: object) -> list[type[BaseModel]]:
    found: list[type[BaseModel]] = []
    if isinstance(annotation, type) and issubclass(annotation, BaseModel):
        found.append(annotation)
    for argument in get_args(annotation):
        found += _models(argument)
    return found


def _field_names(model: type[BaseModel], seen: set[type[BaseModel]]) -> set[str]:
    if model in seen:
        return set()
    seen.add(model)
    names = set(model.model_fields)
    for field in model.model_fields.values():
        for inner in _models(field.annotation):
            names |= _field_names(inner, seen)
    return names


# --- the field-name pin (M58) -----------------------------------------------------------------


def test_the_pack_carries_exactly_the_pinned_field_names() -> None:
    assert _field_names(EvidencePack, set()) == PACK_FIELD_NAMES


def test_no_pack_field_looks_like_a_secret_a_benchmark_or_a_balance() -> None:
    assert sorted(name for name in PACK_FIELD_NAMES if SECRET_NAME.search(name)) == []
    for word in FORBIDDEN_WORDS:
        names = [name for name in PACK_FIELD_NAMES if word in name]
        assert names == (["target_version"] if word == "target" else []), word
    # This is the score-label definition in per-callee review DATA. The market
    # graph keeps the original prohibition on trading targets and free text.
    assert "target_version" in ScopedCalibrationV2.model_fields
    assert all("target" not in name for name in _field_names(SymbolFacts, set()))
    metadata = {"state", "reason", "target_version"}
    assert metadata.isdisjoint(EvidencePack.model_fields)
    assert metadata.isdisjoint(_field_names(SymbolFacts, set()))
    assert metadata.isdisjoint(_field_names(SelfReview, set()))


def test_the_account_section_is_empty_for_the_early_brain() -> None:
    assert PACK.account is None
    data = PACK.model_dump(mode="python")
    data["account"] = {"balance": "1000"}
    with pytest.raises(ValidationError):
        EvidencePack.model_validate(data)


# --- the pack reference -----------------------------------------------------------------------


def test_the_pack_ref_is_the_short_reference_of_the_market_content() -> None:
    content = {
        "schema_id": "brain.pack.v1",
        "as_of_exch_ms": AS_OF_MS,
        "symbols": [facts.model_dump(mode="python") for facts in PACK.symbols],
        "account": None,
    }
    digest = hashlib.sha256(canonical_bytes(content)).hexdigest()
    assert pack_sha256(PACK) == digest
    assert PACK.pack_ref == pack_ref_of(digest)
    assert PACK.pack_ref.startswith("pk_")
    assert len(PACK.pack_ref) == 19


def test_golden_pack_reference_and_bytes() -> None:
    assert PACK.pack_ref == "pk_53feea3e51435492"
    data = pack_bytes(PACK)
    assert hashlib.sha256(data).hexdigest() == (
        "d6cbdbf78b366f16d62831016813e1eedb58bb73c7093d1a9e6db09861946021"
    )
    assert data == data.decode("ascii").encode("ascii")


def test_the_self_review_is_not_part_of_the_pack_reference() -> None:
    reviewed = evidence_pack(*PACK.symbols, self_review=_review())
    assert reviewed.pack_ref == PACK.pack_ref
    assert pack_sha256(reviewed) == pack_sha256(PACK)
    assert pack_bytes(reviewed) != pack_bytes(PACK)
    assert "self_review" in reviewed.sections
    assert "self_review" not in PACK.sections


def test_any_market_change_changes_the_pack_reference() -> None:
    other_time = evidence_pack(as_of_ms=AS_OF_MS + 900_000)
    other_mark = evidence_pack(symbol_facts(mark="67000.1"), symbol_facts("ETHUSDT", "2500"))
    one_symbol = evidence_pack(symbol_facts())
    refs = {PACK.pack_ref, other_time.pack_ref, other_mark.pack_ref, one_symbol.pack_ref}
    assert len(refs) == 4


def test_a_pack_ref_or_section_list_that_does_not_match_is_refused() -> None:
    data = PACK.model_dump(mode="python")
    with pytest.raises(ValidationError, match="pack_ref is not the short reference"):
        EvidencePack.model_validate({**data, "pack_ref": "pk_0000000000000000"})
    with pytest.raises(ValidationError, match="sections are not the section ids"):
        EvidencePack.model_validate({**data, "sections": data["sections"][1:]})


def test_a_stored_pack_reads_back_equal() -> None:
    reviewed = evidence_pack(*PACK.symbols, self_review=_review())
    for pack in (PACK, reviewed):
        assert EvidencePack.model_validate_json(pack_bytes(pack)) == pack


# --- sections and grounding ids ----------------------------------------------------------------


def test_section_ids_of_one_symbol() -> None:
    assert symbol_facts().section_ids() == (
        "BTCUSDT.book",
        "BTCUSDT.mark",
        "BTCUSDT.funding",
        "BTCUSDT.session",
        "BTCUSDT.quality",
        "BTCUSDT.bars5m",
        "BTCUSDT.bars15m",
        "BTCUSDT.bars1h",
        "BTCUSDT.bars4h",
        "BTCUSDT.bars1d",
        "BTCUSDT.stats",
        "BTCUSDT.regime",
    )
    assert "BTCUSDT.stats" not in symbol_facts(with_stats=False).section_ids()


def test_the_longest_section_id_fits_a_cited_id_of_40_characters() -> None:
    longest = "A" * 32
    pack = evidence_pack(symbol_facts(longest))
    assert max(len(section) for section in pack.sections) == 40
    assert list(pack.sections) == sorted(pack.sections)


# --- symbols ----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "symbol",
    ["btcusdt", "BTCUSDT_260925", "B", "A" * 33, "BTC USDT", "\u0412TCUSDT", "BTC-USDT", ""],
)
def test_only_plain_upper_case_symbols_enter_a_pack(symbol: str) -> None:
    with pytest.raises(ValidationError):
        symbol_facts(symbol)


def test_symbols_are_unique_ascending_and_one_to_eight() -> None:
    btc, eth = symbol_facts(), symbol_facts("ETHUSDT", "2500")
    with pytest.raises(ValidationError, match="ascending"):
        evidence_pack(eth, btc)
    with pytest.raises(ValidationError, match="ascending"):
        evidence_pack(btc, btc)
    with pytest.raises(ValidationError, match="at least 1"):
        EvidencePack.seal(as_of_exch_ms=AS_OF_MS, symbols=())
    nine = [symbol_facts(f"S{index}USDT", bars=1) for index in range(9)]
    with pytest.raises(ValidationError, match="at most 8"):
        evidence_pack(*nine)
    assert len(evidence_pack(*nine[:8]).symbols) == 8


def test_seal_takes_symbol_facts_only() -> None:
    with pytest.raises(TypeError):
        EvidencePack.seal(as_of_exch_ms=AS_OF_MS, symbols=[{"symbol": "BTCUSDT"}])  # type: ignore[list-item]


def test_an_unknown_family_is_never_packed() -> None:
    data = symbol_facts().model_dump(mode="python")
    with pytest.raises(ValidationError, match="UNKNOWN family"):
        SymbolFacts.model_validate({**data, "family": ContractFamily.UNKNOWN})


# --- numbers: Decimal only ----------------------------------------------------------------------


def test_a_float_is_refused_in_every_number_of_the_pack() -> None:
    book = {"bid": 67000.0, "ask": Decimal(67001), "bid_qty": 1, "ask_qty": 1, "spread_bps": 0}
    with pytest.raises(ValidationError, match="float"):
        BookSection.model_validate(book)
    with pytest.raises(ValidationError, match="float"):
        FundingSection.model_validate({"rate": 0.0001, "next_funding_ms": 0})
    data = symbol_stats().model_dump(mode="python")
    with pytest.raises(ValidationError, match="float"):
        type(symbol_stats()).model_validate({**data, "z24": 1.2})


def test_statistics_have_at_most_nine_places() -> None:
    data = symbol_stats().model_dump(mode="python")
    stats = type(symbol_stats())
    assert stats.model_validate({**data, "z24": Decimal("-1.123456789")}).z24 < 0
    with pytest.raises(ValidationError, match="9 decimal places"):
        stats.model_validate({**data, "z24": Decimal("1.1234567891")})
    with pytest.raises(ValidationError, match="above zero"):
        stats.model_validate({**data, "sigma_1h": Decimal(0)})
    with pytest.raises(ValidationError, match="must not be negative"):
        stats.model_validate({**data, "vol_ratio": Decimal("-0.1")})


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (0.1, Decimal("0.100000000")),
        (1 / 3, Decimal("0.333333333")),
        (-2.0, Decimal("-2.000000000")),
        (Decimal("5E-10"), Decimal("0E-9")),
        (Decimal("1.5E-9"), Decimal("2E-9")),
        (Decimal("1.0000000005"), Decimal("1.000000000")),
        (Decimal("1.0000000015"), Decimal("1.000000002")),
        (Decimal("-0.0123456785"), Decimal("-0.012345678")),
    ],
)
def test_stat_decimal_quantises_half_to_even(value: float | Decimal, expected: Decimal) -> None:
    result = stat_decimal(value)
    assert result == expected
    assert result.as_tuple().exponent == -9


@pytest.mark.parametrize("value", [float("nan"), float("inf"), -1e12, Decimal("1E+12")])
def test_stat_decimal_refuses_what_is_not_a_finite_statistic(value: float | Decimal) -> None:
    with pytest.raises(ValueError, match="finite and in range"):
        stat_decimal(value)


@pytest.mark.parametrize("value", [True, 1, "0.1", None])
def test_stat_decimal_takes_a_float_or_a_decimal(value: object) -> None:
    with pytest.raises(TypeError, match="a float or a Decimal"):
        stat_decimal(value)  # type: ignore[arg-type]


# --- the market sections ------------------------------------------------------------------------


def test_a_crossed_book_top_is_never_packed() -> None:
    with pytest.raises(ValidationError, match="crossed"):
        BookSection(
            bid=Decimal(67001),
            ask=Decimal(67000),
            bid_qty=Decimal(1),
            ask_qty=Decimal(1),
            spread_bps=Decimal(0),
        )


def test_the_percent_price_band_holds_the_mark_and_comes_whole() -> None:
    def mark(low: str | None, high: str | None) -> MarkSection:
        return MarkSection(
            mark=Decimal(100),
            index=Decimal(100),
            band_low=None if low is None else Decimal(low),
            band_high=None if high is None else Decimal(high),
            tick_size=Decimal("0.1"),
        )

    assert mark("95", "105").band_low == Decimal(95)
    assert mark("100", "100").band_high == Decimal(100)
    assert mark(None, None).band_low is None
    for low, high in (("101", "105"), ("95", "99.9"), ("95", None), (None, "105")):
        with pytest.raises(ValidationError):
            mark(low, high)


def test_quality_is_pass_or_warn_with_sorted_unique_reasons() -> None:
    lagging = (Reason.LAG_ABOVE_WARN,)
    assert QualitySection(verdict=VerdictStatus.WARN, reasons=lagging).reasons == lagging
    for verdict in (VerdictStatus.FAIL, VerdictStatus.UNKNOWN):
        with pytest.raises(ValidationError, match="PASS or WARN"):
            QualitySection(verdict=verdict, reasons=())
    unsorted = (Reason.BAR_FILLED_LATE, Reason.LAG_ABOVE_WARN)
    with pytest.raises(ValidationError, match="unique and sorted"):
        QualitySection(verdict=VerdictStatus.WARN, reasons=unsorted)
    with pytest.raises(ValidationError, match="unique and sorted"):
        QualitySection(verdict=VerdictStatus.WARN, reasons=lagging * 2)


def test_funding_rate_bounds() -> None:
    assert FundingSection(rate=Decimal(-1), next_funding_ms=0).rate == -1
    with pytest.raises(ValidationError, match="funding"):
        FundingSection(rate=Decimal("1.0001"), next_funding_ms=0)


def test_climatology_counts_at_least_one_horizon() -> None:
    assert ClassCounts(up=0, flat=1, down=0).flat == 1
    with pytest.raises(ValidationError, match="at least one"):
        ClassCounts(up=0, flat=0, down=0)


def test_stats_and_regime_come_together() -> None:
    data = symbol_facts().model_dump(mode="python")
    with pytest.raises(ValidationError, match="both present"):
        SymbolFacts.model_validate({**data, "regime": None})
    with pytest.raises(ValidationError, match="both present"):
        SymbolFacts.model_validate({**data, "stats": None})


# --- bars: closed, aligned, consistent ----------------------------------------------------------


def test_a_bar_that_is_not_closed_at_as_of_is_refused() -> None:
    hour = Timeframe.H1.milliseconds
    boundary = AS_OF_MS - AS_OF_MS % hour
    forming = BarSeries(
        timeframe=Timeframe.H1,
        status=SeriesStatus.OK,
        first_open_ms=boundary,
        rows=bar_series(Timeframe.H1, 1).rows,
    )
    facts = symbol_facts()
    bars = tuple(forming if series.timeframe is Timeframe.H1 else series for series in facts.bars)
    with pytest.raises(ValidationError, match="1h: a bar is not closed"):
        evidence_pack(facts.model_copy(update={"bars": bars}))
    exactly_closed = evidence_pack(
        facts.model_copy(update={"bars": bars}), as_of_ms=boundary + hour
    )
    assert exactly_closed.as_of_exch_ms == boundary + hour


def test_a_series_is_aligned_consistent_and_capped() -> None:
    row = (Decimal(100), Decimal(101), Decimal(99), Decimal(100), Decimal(1))
    hour = Timeframe.H1.milliseconds

    def series(first: int | None, rows: tuple[Any, ...], status: SeriesStatus) -> BarSeries:
        return BarSeries(timeframe=Timeframe.H1, status=status, first_open_ms=first, rows=rows)

    assert series(hour, (row,) * 200, SeriesStatus.OK).end_ms == 201 * hour
    assert series(None, (), SeriesStatus.NOT_REQUESTED).end_ms is None
    with pytest.raises(ValidationError, match="at most 200"):
        series(hour, (row,) * 201, SeriesStatus.OK)
    with pytest.raises(ValidationError, match="bar boundary"):
        series(hour + 60_000, (row,), SeriesStatus.OK)
    with pytest.raises(ValidationError, match="OK series has bars"):
        series(hour, (), SeriesStatus.OK)
    with pytest.raises(ValidationError, match="OK series has bars"):
        series(hour, (row,), SeriesStatus.INSUFFICIENT_DATA)
    with pytest.raises(ValidationError, match="OK series has bars"):
        series(None, (row,), SeriesStatus.OK)
    high_below_close = (Decimal(100), Decimal(100), Decimal(99), Decimal("100.5"), Decimal(1))
    with pytest.raises(ValidationError, match="not consistent"):
        series(hour, (high_below_close,), SeriesStatus.OK)
    with pytest.raises(ValidationError):
        series(
            hour, ((Decimal(0), Decimal(1), Decimal(0), Decimal(1), Decimal(1)),), SeriesStatus.OK
        )


def test_bars_hold_the_five_pack_timeframes_in_order() -> None:
    assert PACK_TIMEFRAMES == (
        Timeframe.M5,
        Timeframe.M15,
        Timeframe.H1,
        Timeframe.H4,
        Timeframe.D1,
    )
    facts = symbol_facts()
    for bars in (facts.bars[::-1], facts.bars[:4], (*facts.bars, facts.bars[0])):
        with pytest.raises(ValidationError, match="one series per pack timeframe"):
            SymbolFacts.model_validate({**facts.model_dump(mode="python"), "bars": bars})
    with pytest.raises(ValidationError, match="not a timeframe of the pack"):
        bar_series(Timeframe.M1, 1)


def test_insufficient_data_is_written_as_such() -> None:
    pack = evidence_pack(symbol_facts(bars=0, with_stats=False))
    facts = pack.symbols[0]
    assert {series.status for series in facts.bars} == {SeriesStatus.INSUFFICIENT_DATA}
    assert b'"status":"INSUFFICIENT_DATA"' in pack_bytes(pack)
    assert facts.stats is None
    assert facts.regime is None


# --- the size cap (64 KiB) ----------------------------------------------------------------------


def _fitted(build: Callable[[int], object], size_of: Callable[[object], int], target: int) -> int:
    """The length ``n`` of a padding text that makes ``size_of(build(n)) == target``."""
    first = size_of(build(1))
    length = target - first + 1
    assert 1 <= length < 300, length
    return length


def _big_pack(bars: int, lesson: int) -> EvidencePack:
    big = symbol_facts("AAAUSDT", "67000", bars=200)
    variable = symbol_facts("BBBUSDT", "67000", bars=bars)
    review = _review(lessons=("y" * 300, "x" * lesson))
    return evidence_pack(big, variable, self_review=review)


def _pack_size(pack: object) -> int:
    assert isinstance(pack, EvidencePack)
    return len(pack_bytes(pack))


def test_the_pack_cap_is_64_kib_at_the_byte() -> None:
    # Identical bars make the size linear in their count: aim 50 to 250 bytes under the cap.
    base = _pack_size(_big_pack(1, 1))
    step = _pack_size(_big_pack(2, 1)) - base
    bars = (MAX_PACK_BYTES - 50 - base) // step + 1
    length = _fitted(lambda n: _big_pack(bars, n), _pack_size, MAX_PACK_BYTES)
    assert _pack_size(_big_pack(bars, length)) == MAX_PACK_BYTES
    with pytest.raises(ValidationError, match="65537 bytes; at most 65536"):
        _big_pack(bars, length + 1)


def test_three_symbols_with_the_default_bar_counts_fit_the_pack() -> None:
    counts = {"5m": 24, "15m": 32, "1h": 48, "4h": 30, "1d": 30}

    def facts(symbol: str) -> SymbolFacts:
        bars = tuple(bar_series(item, counts[item.value], "67012.35") for item in PACK_TIMEFRAMES)
        return symbol_facts(symbol, "67012.35").model_copy(update={"bars": bars})

    pack = evidence_pack(facts("BTCUSDT"), facts("ETHUSDT"), facts("XAUUSDT"))
    assert len(pack_bytes(pack)) < MAX_PACK_BYTES // 2


# --- the self-review (AMENDMENT 3) ---------------------------------------------------------------


def _review(
    *,
    lessons: tuple[str, ...] = ("Cite only pack ids.",),
    misses: int = 1,
    message: str = "forecasts[0].h1: up_pct + flat_pct + down_pct must be 98 to 102",
) -> SelfReview:
    return SelfReview(
        invalid_outputs=InvalidOutputs(
            count_7d=4,
            last=(
                FormatMistake(message=message, repair=RepairOutcome.REPAIRED),
                FormatMistake(message="pack_hash must be pk_0", repair=RepairOutcome.FAILED),
            ),
        ),
        late_answers=LateAnswers(answers_7d=96, late_7d=3, round_deadline_s=150),
        calibration=Calibration(
            n_eff=31,
            buckets=(
                CalibrationBucket(low_pct=50, high_pct=70, stated_pct=60, realised_pct=52, n=40),
                CalibrationBucket(low_pct=70, high_pct=90, stated_pct=78, realised_pct=61, n=12),
            ),
        ),
        confident_misses=tuple(
            ConfidentMiss(
                prediction_id=MISS,
                symbol="BTCUSDT",
                horizon_s=3600,
                stated=OutcomeClass.UP,
                stated_pct=72,
                confidence_pct=80,
                actual=OutcomeClass.DOWN,
            )
            for _ in range(misses)
        ),
        lessons=lessons,
    )


def test_every_section_of_the_self_review_may_be_insufficient_data() -> None:
    empty = SelfReview(
        invalid_outputs=INSUFFICIENT_DATA,
        late_answers=INSUFFICIENT_DATA,
        calibration=INSUFFICIENT_DATA,
        confident_misses=INSUFFICIENT_DATA,
        lessons=INSUFFICIENT_DATA,
    )
    assert canonical_bytes(empty.model_dump(mode="python")) == (
        b'{"calibration":"INSUFFICIENT_DATA","confident_misses":"INSUFFICIENT_DATA",'
        b'"invalid_outputs":"INSUFFICIENT_DATA","late_answers":"INSUFFICIENT_DATA",'
        b'"lessons":"INSUFFICIENT_DATA"}'
    )
    with pytest.raises(ValidationError):
        SelfReview.model_validate({**empty.model_dump(), "lessons": "NONE"})


def test_the_self_review_cap_is_2_kib_at_the_byte() -> None:
    def size(review: object) -> int:
        assert isinstance(review, SelfReview)
        return len(canonical_bytes(review.model_dump(mode="python")))

    def build(length: int) -> SelfReview:
        return _review(lessons=("y" * 300, "z" * 300, "x" * length), misses=5)

    length = _fitted(build, size, SELF_REVIEW_MAX_BYTES)
    assert size(build(length)) == SELF_REVIEW_MAX_BYTES
    with pytest.raises(ValidationError, match="2049 bytes; at most 2048"):
        build(length + 1)


def test_calibration_is_shown_from_n_eff_30_in_ordered_buckets() -> None:
    bucket = CalibrationBucket(low_pct=50, high_pct=60, stated_pct=55, realised_pct=40, n=30)
    assert Calibration(n_eff=30, buckets=(bucket,)).n_eff == 30
    with pytest.raises(ValidationError, match="greater than or equal to 30"):
        Calibration(n_eff=29, buckets=(bucket,))
    overlap = CalibrationBucket(low_pct=55, high_pct=70, stated_pct=60, realised_pct=60, n=30)
    with pytest.raises(ValidationError, match="do not overlap"):
        Calibration(n_eff=30, buckets=(bucket, overlap))
    # Review BR-MUT-07 (P12): an overlap of one percent beyond the shared edge is refused too.
    by_one = CalibrationBucket(low_pct=59, high_pct=69, stated_pct=64, realised_pct=60, n=30)
    with pytest.raises(ValidationError, match="do not overlap"):
        Calibration(n_eff=30, buckets=(bucket, by_one))
    with pytest.raises(ValidationError, match="holds its stated_pct"):
        CalibrationBucket(low_pct=50, high_pct=60, stated_pct=61, realised_pct=40, n=30)


def test_a_confident_miss_is_confident_and_a_miss() -> None:
    def miss(**fields: Any) -> ConfidentMiss:
        values: dict[str, Any] = {
            "prediction_id": MISS,
            "symbol": "BTCUSDT",
            "horizon_s": 3600,
            "stated": OutcomeClass.UP,
            "stated_pct": 72,
            "confidence_pct": 70,
            "actual": OutcomeClass.FLAT,
        }
        values.update(fields)
        return ConfidentMiss(**values)

    assert miss().confidence_pct == 70
    with pytest.raises(ValidationError, match="greater than or equal to 70"):
        miss(confidence_pct=69)
    with pytest.raises(ValidationError, match="actual outcome other than"):
        miss(actual=OutcomeClass.UP)
    with pytest.raises(ValidationError, match="horizon_s is one of"):
        miss(horizon_s=1800)
    with pytest.raises(ValidationError):
        miss(prediction_id="prd_short")
    with pytest.raises(ValidationError, match="at most 5"):
        _review(misses=6)


@pytest.mark.parametrize(
    "message", ["caf\u00e9", "line\nbreak", "tab\there", "\u202eRTL", "", "x" * 201]
)
def test_validator_messages_are_printable_ascii_and_capped(message: str) -> None:
    with pytest.raises(ValidationError):
        _review(message=message)
    assert _review(message="x" * 200).invalid_outputs != INSUFFICIENT_DATA


@pytest.mark.parametrize("lesson", ["caf\u00e9", "line\nbreak", "\u200bzero width", "", "x" * 301])
def test_lessons_are_printable_ascii_and_at_most_300_characters(lesson: str) -> None:
    with pytest.raises(ValidationError):
        _review(lessons=(lesson,))
    assert _review(lessons=("x" * 300,)).lessons == ("x" * 300,)


def test_counts_of_the_self_review_are_consistent() -> None:
    mistake = FormatMistake(message="m", repair=RepairOutcome.NOT_ATTEMPTED)
    with pytest.raises(ValidationError, match="more messages than invalid outputs"):
        InvalidOutputs(count_7d=0, last=(mistake,))
    with pytest.raises(ValidationError, match="at most 3"):
        InvalidOutputs(count_7d=9, last=(mistake,) * 4)
    with pytest.raises(ValidationError, match="more late answers"):
        LateAnswers(answers_7d=2, late_7d=3, round_deadline_s=150)
    with pytest.raises(ValidationError):
        LateAnswers(answers_7d=2, late_7d=1, round_deadline_s=901)


# --- the port of the pack builder ---------------------------------------------------------------


class _StubMarket:
    """A market that knows no symbol: what the hub answers before its first listing."""

    def snapshot(self, symbol: str) -> SymbolSnapshot | None:
        del symbol
        return None

    def verdict(self, symbol: str) -> SymbolVerdict:
        raise LookupError(symbol)

    def closed_candles(
        self, symbol: str, timeframe: Timeframe, count: int, until_exch_ms: int
    ) -> tuple[Candle, ...]:
        del symbol, timeframe, count, until_exch_ms
        return ()


def test_market_facts_is_a_structural_port() -> None:
    market: MarketFacts = _StubMarket()
    assert market.snapshot("BTCUSDT") is None
    assert market.closed_candles("BTCUSDT", Timeframe.H1, 48, AS_OF_MS) == ()
