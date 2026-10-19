"""Follow-up edits of task B3, applied after the container mutation run (scratch, not product)."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def edit(relative: str, pairs: list[tuple[str, str]]) -> None:
    path = ROOT / relative
    text = path.read_text(encoding="utf-8")
    for old, new in pairs:
        assert text.count(old) == 1, (relative, old[:80], text.count(old))
        text = text.replace(old, new)
    path.write_text(text, encoding="utf-8", newline="\n")


edit(
    "src/trader_domain/brain_targets.py",
    [('_HALF: Final = Decimal("0.5")\n', "")],
)

edit(
    "src/trader_domain/brain_scoring.py",
    [
        (
            '''    """One (cycle, symbol) of one cell with its label. No PnL field, by design (M57).

    ``resolved_ms`` is when the label became final (exchange time); ``probs`` only for a
    FORECAST; ``outcome`` only for a RESOLVED label; ``confidence_pct`` is the self-rated data
    adequacy of the row, recorded but never used as a probability (brain plan C7).
''',
            '''    """One (cycle, symbol) of one cell with its label. No PnL field, by design (M57).

    ``resolved_ms`` is when the label became final (exchange time); ``probs`` only for a
    FORECAST; ``outcome`` only for a RESOLVED label; ``confidence_pct`` (FORECAST only, may be
    None) is the row's stated confidence: never a probability (brain plan C7), used only by the
    self-review's stated-against-realised table (``confidence_review``).
''',
        ),
        (
            "    clim: Probs\n    outcome: OutcomeClass | None\n\n    def __post_init__(self) -> None:\n",
            "    clim: Probs\n    outcome: OutcomeClass | None\n    confidence_pct: int | None = None\n\n"
            "    def __post_init__(self) -> None:\n",
        ),
        (
            '''        for probs in (self.clim, self.probs):
            if probs is not None:
                probs_of(*probs)
''',
            '''        for probs in (self.clim, self.probs):
            if probs is not None:
                probs_of(*probs)
        confidence: object = self.confidence_pct
        if confidence is not None and (
            self.kind is not ScoreKind.FORECAST
            or type(confidence) is not int
            or not 0 <= confidence <= PERCENT
        ):
            raise ValueError("confidence_pct is an integer 0..100 of a FORECAST row, or None")
''',
        ),
        (
            '''        se = sd / n_eff.sqrt() if n_eff > 0 else None
    n_eff_q = quantised(n_eff)
    bounded = se is not None and n_eff_q > 0
    with localcontext(_CTX):
        return SkillEstimate(
            mean=quantised(mean),
            sd=quantised(sd),
            n=len(rows),
            n_eff=n_eff_q,
            se=quantised(se) if se is not None and bounded else None,
            lcb90=quantised(mean - Z_ONE_SIDED_90 * se) if se is not None and bounded else None,
            ucb90=quantised(mean + Z_ONE_SIDED_90 * se) if se is not None and bounded else None,
        )
''',
            '''        se = sd / n_eff.sqrt() if n_eff > 0 else None
        n_eff_q = quantised(n_eff)
        if se is None or n_eff_q == 0:
            return SkillEstimate(
                mean=quantised(mean), sd=quantised(sd), n=len(rows), n_eff=n_eff_q, se=None,
                lcb90=None, ucb90=None,
            )  # fmt: skip
        return SkillEstimate(
            mean=quantised(mean),
            sd=quantised(sd),
            n=len(rows),
            n_eff=n_eff_q,
            se=quantised(se),
            lcb90=quantised(mean - Z_ONE_SIDED_90 * se),
            ucb90=quantised(mean + Z_ONE_SIDED_90 * se),
        )
''',
        ),
    ],
)

edit(
    "src/trader_domain/brain_scoring.py",
    [
        (
            "from trader_domain.brain_pack import HORIZONS_S, STAT_QUANTUM, ClassCounts, OutcomeClass\n",
            "from trader_domain.brain_pack import (\n    HORIZONS_S,\n    INSUFFICIENT_DATA,\n"
            "    MIN_CALIBRATION_N_EFF,\n    STAT_QUANTUM,\n    Calibration,\n    CalibrationBucket,\n"
            "    ClassCounts,\n    OutcomeClass,\n)\n",
        ),
        (
            '''# --- the snapshot of one cell -------------------------------------------------------------------
''',
            '''# --- the self-review's calibration section (brain plan AMENDMENT 3 (c)) ------------------------

CONFIDENCE_BUCKET_PCT: Final = 10
"""Ten buckets of ten points of stated confidence (the last one holds 90 to 100)."""


def confidence_review(
    observations: Iterable[ScoredForecast], *, as_of_ms: int, n_eff: Decimal
) -> Calibration | Literal["INSUFFICIENT_DATA"]:
    """Section (c) of a brain's self-review: per bucket of stated confidence, the mean stated
    confidence against the realised hit rate (the outcome was the forecast's unique top class),
    with n, over the FORECAST rows that state a confidence and were resolved by ``as_of_ms``.

    INSUFFICIENT_DATA below ``n_eff`` 30 (AMENDMENT 3) or without such a row; never a guess.
    Percentages are rounded half to even.
    """
    if n_eff < MIN_CALIBRATION_N_EFF:
        return INSUFFICIENT_DATA
    buckets: dict[int, list[tuple[int, bool]]] = defaultdict(list)
    for item in observations:
        confidence = item.confidence_pct
        if (
            item.kind is not ScoreKind.FORECAST
            or not item.scored
            or item.resolved_ms > as_of_ms
            or confidence is None
            or item.probs is None
            or item.outcome is None
        ):
            continue
        index = min(confidence // CONFIDENCE_BUCKET_PCT, ECE_BINS - 1)
        buckets[index].append((confidence, is_hit(item.probs, item.outcome)))
    if not buckets:
        return INSUFFICIENT_DATA
    rows: list[CalibrationBucket] = []
    for index in sorted(buckets):
        members = buckets[index]
        low = index * CONFIDENCE_BUCKET_PCT
        high = PERCENT if index == ECE_BINS - 1 else low + CONFIDENCE_BUCKET_PCT - 1
        rows.append(
            CalibrationBucket(
                low_pct=low,
                high_pct=high,
                stated_pct=round(Fraction(sum(c for c, _ in members), len(members))),
                realised_pct=round(Fraction(PERCENT * sum(1 for _, hit in members if hit), len(members))),
                n=len(members),
            )
        )
    return Calibration(n_eff=int(n_eff), buckets=tuple(rows))


# --- the snapshot of one cell -------------------------------------------------------------------
''',
        ),
    ],
)

edit(
    "src/trader_domain/brain_calibration.py",
    [
        (
            '''            share = powered[outcome] / sum(powered)
            losses.append(-math.log(max(share, _FLOOR)))
''',
            '''            share = powered[outcome] / sum(powered)
            # The floor compares the share on the 1E-9 grid (section 6), then logs the share.
            losses.append(-math.log(share if round(share, 9) >= _FLOOR else _FLOOR))
''',
        ),
    ],
)

edit(
    "tests/unit/brain/test_scoring.py",
    [
        (
            '''        "clim",
        "outcome",
    )
    assert not any(word in name for name in fields for word in PNL_WORDS)''',
            '''        "clim",
        "outcome",
        "confidence_pct",
    )
    assert not any(word in name for name in fields for word in PNL_WORDS)''',
        ),
        (
            '''# --- cells and priors ---------------------------------------------------------------------------
''',
            '''# --- the self-review's calibration section ------------------------------------------------------


def stated(cycle_ms: int, outcome: OutcomeClass, confidence: int) -> ScoredForecast:
    """A FORECAST of 1/2, 1/4, 1/4 (a hit when the outcome is UP) at a stated confidence."""
    return dataclasses.replace(observation(cycle_ms, outcome, HALF_QUARTERS), confidence_pct=confidence)


def test_the_confidence_review_compares_stated_and_realised() -> None:
    rows = [
        stated(T0, UP, 72),
        stated(T0 + HOUR_MS, DOWN, 75),
        stated(T0 + 2 * HOUR_MS, UP, 78),
        stated(T0 + 3 * HOUR_MS, UP, 95),
        stated(T0 + 4 * HOUR_MS, UP, 100),
        observation(T0 + 5 * HOUR_MS, UP, None, kind=ScoreKind.ABSTAIN),
        dataclasses.replace(stated(T0 + 6 * HOUR_MS, DOWN, 30), resolved_ms=T0 + 99 * HOUR_MS),
    ]
    review = confidence_review(rows, as_of_ms=T0 + 9 * HOUR_MS, n_eff=Decimal("30.5"))
    assert review == Calibration(
        n_eff=30,
        buckets=(
            CalibrationBucket(low_pct=70, high_pct=79, stated_pct=75, realised_pct=67, n=3),
            CalibrationBucket(low_pct=90, high_pct=100, stated_pct=98, realised_pct=100, n=2),
        ),
    )


def test_the_confidence_review_is_insufficient_below_n_eff_30_or_without_rows() -> None:
    rows = [stated(T0, UP, 72)]
    assert confidence_review(rows, as_of_ms=T0 + 9 * HOUR_MS, n_eff=Decimal("29.999999999")) == (
        INSUFFICIENT_DATA
    )
    assert confidence_review([], as_of_ms=T0 + 9 * HOUR_MS, n_eff=Decimal(500)) == INSUFFICIENT_DATA


def test_a_confidence_belongs_to_a_forecast_row_only() -> None:
    abstain = observation(T0, UP, None, kind=ScoreKind.ABSTAIN)
    with pytest.raises(ValueError, match="confidence_pct"):
        dataclasses.replace(abstain, confidence_pct=50)
    with pytest.raises(ValueError, match="confidence_pct"):
        stated(T0, UP, 101)


# --- cells and priors ---------------------------------------------------------------------------
''',
        ),
        (
            "from trader_domain.brain_pack import ClassCounts\n",
            "from trader_domain.brain_pack import (\n    INSUFFICIENT_DATA,\n    Calibration,\n"
            "    CalibrationBucket,\n    ClassCounts,\n    OutcomeClass,\n)\n",
        ),
        (
            "    binary_brier,\n    brier3,\n    cell_score,\n",
            "    binary_brier,\n    brier3,\n    cell_score,\n    confidence_review,\n",
        ),
    ],
)
print("applied")
