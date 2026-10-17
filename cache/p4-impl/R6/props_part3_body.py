

# --- Part three (task R6): brakes, the effective fraction, the leverage choice, the Kelly cap ----

LIMITS: Final = make_limits()
RATIO: Final = Fraction(RATIO_QUANTUM)
MILLI: Final = st.integers(min_value=0, max_value=1000)
"""A factor or a share in thousandths: 0 to 1."""


def _floor_ratio(value: Fraction) -> Fraction:
    return Fraction(math.floor(value / RATIO)) * RATIO


@given(
    shares=st.tuples(MILLI, MILLI, MILLI),
    factors=st.lists(MILLI, max_size=6),
    reentry=st.none() | MILLI,
)
@example(shares=(1000, 1000, 1000), factors=[1000, 1000], reentry=None)
@example(shares=(7, 1000, 3), factors=[333], reentry=0)
def test_ks07_the_brakes_only_reduce_and_the_fraction_is_the_braked_minimum(
    shares: tuple[int, int, int], factors: list[int], reentry: int | None
) -> None:
    requested, kelly, ceiling = (Fraction(share, 1000) for share in shares)
    result = effective_risk_fraction(
        requested=Decimal(shares[0]) / 1000,
        kelly_cap=Decimal(shares[1]) / 1000,
        per_trade_cap=Decimal(shares[2]) / 1000,
        multipliers=[Decimal(factor) / 1000 for factor in factors],
        reentry_cap=None if reentry is None else Decimal(reentry) / 1000,
    )
    brake = math.prod((Fraction(factor, 1000) for factor in factors), start=Fraction(1))
    expected = _floor_ratio(min(requested, kelly, ceiling) * brake)
    if reentry is not None:
        expected = min(expected, Fraction(reentry, 1000))
    assert Fraction(result.fraction) == expected
    assert Fraction(result.fraction) <= min(requested, kelly, ceiling)
    assert 0 <= Fraction(result.brake) <= 1


@given(
    reference=st.integers(min_value=1, max_value=10**6),
    now=st.integers(min_value=1, max_value=10**6),
    bump=st.integers(min_value=0, max_value=10**6),
    floor=st.integers(min_value=1, max_value=1000),
)
@example(reference=10**6, now=1, bump=0, floor=1000)
@example(reference=1, now=10**6, bump=0, floor=1)
def test_vt02_vt03_the_vol_brake_is_the_clamped_ratio_and_falls_as_sigma_now_rises(
    reference: int, now: int, bump: int, floor: int
) -> None:
    lowest = Fraction(floor, 1000)

    def brake(current: int) -> Decimal:
        return vol_multiplier(
            sigma_ref=Decimal(reference) / 10**6,
            sigma_now=Decimal(current) / 10**6,
            floor=Decimal(floor) / 1000,
        )

    expected = max(_floor_ratio(min(Fraction(reference, now), Fraction(1))), lowest)
    assert Fraction(brake(now)) == expected
    assert lowest <= Fraction(brake(now)) <= 1
    assert brake(now + bump) <= brake(now)


@given(
    depth=st.integers(min_value=0, max_value=1000),
    deeper=st.integers(min_value=0, max_value=1000),
    limit=st.integers(min_value=1, max_value=1000),
)
@example(depth=30, deeper=0, limit=100)
@example(depth=65, deeper=0, limit=100)
@example(depth=40, deeper=0, limit=20)
def test_vt03_the_drawdown_brake_is_the_plan_line_and_never_rises_with_the_drawdown(
    depth: int, deeper: int, limit: int
) -> None:
    start, floor = Fraction(METHOD.brake_drawdown_start), Fraction(METHOD.brake_drawdown_floor)
    end = Fraction(limit, 1000)

    def brake(level: int) -> Decimal:
        return drawdown_multiplier(
            drawdown=Decimal(level) / 1000, limit=Decimal(limit) / 1000, method=METHOD
        )

    drawdown = Fraction(depth, 1000)
    if drawdown <= start:
        expected = Fraction(1)
    elif end <= start or drawdown >= end:
        expected = floor
    else:
        expected = _floor_ratio(1 - (1 - floor) * (drawdown - start) / (end - start))
    assert Fraction(brake(depth)) == expected
    assert floor <= Fraction(brake(depth)) <= 1
    assert brake(depth + deeper) <= brake(depth)


WIDE_TABLE: Final = BracketTable(
    symbol="AAAUSDT",
    venue=ContractVenue.USD_M,
    source=BracketSource.SYNTHETIC_PAPER,
    basis=BracketBasis.NOTIONAL,
    tiers=(
        BracketTier(
            floor=Decimal(0),
            cap=Decimal(10**12),
            maint_margin_ratio=Decimal("0.005"),
            cum=Decimal(0),
            max_leverage=20,
        ),
    ),
    as_of_utc_ns=None,
)
"""One tier to 1E12 at 0.5% and 20x: every leverage up to 20 lies more than 1% from the entry."""


@given(
    side=SIDES,
    steps=st.integers(min_value=1, max_value=10**5),
    price=st.integers(min_value=1, max_value=10**5),
    equity=st.integers(min_value=1, max_value=10**6),
    used=MILLI,
    move=MILLI,
    caps=st.tuples(st.integers(1, 20), st.integers(1, 20)),
    shares=st.tuples(MILLI, MILLI),
)
@example(side=LONG, steps=30, price=82_760, equity=10_000, used=500, move=300, caps=(5, 5),
         shares=(600, 30))  # fmt: skip
@example(side=SHORT, steps=10**5, price=1, equity=1, used=0, move=0, caps=(1, 20),
         shares=(1000, 1000))  # fmt: skip
def test_lq03_lq05_the_leverage_is_the_smallest_feasible_and_never_enlarges_the_notional(  # noqa: PLR0913
    side: PositionDirection,
    steps: int,
    price: int,
    equity: int,
    used: int,
    move: int,
    caps: tuple[int, int],
    shares: tuple[int, int],
) -> None:
    step = Decimal("0.001")
    case = LeverageCase(
        side=side,
        model=USDM,
        table=WIDE_TABLE,
        quantity=step * steps,
        entry_price=Decimal(price),
        step=step,
        tick=Decimal("0.01"),
        contract_size=None,
        contract_value=None,
        venue_terms=None,
        leverage_caps=caps,
        requirement=Decimal("0.01"),
        stress_move=Decimal(move) / 1000,
        margin_type=MarginType.ISOLATED,
        equity=Decimal(equity),
        margin_cap_fraction=Decimal(shares[0]) / 1000,
        margin_used=Decimal(equity) * used / 1000,
        stress_cap_fraction=Decimal(shares[1]) / 1000,
        existing_leverage=None,
    )
    notional = Fraction(steps, 1000) * price
    budget = Fraction(shares[0], 1000) * equity - Fraction(equity * used, 1000)
    room = Fraction(shares[1], 1000) * equity
    s = Fraction(move, 1000)
    top = min(caps)
    feasible = [
        lever
        for lever in range(1, top + 1)
        if budget > 0
        and notional / lever <= budget
        and notional * min(s, Fraction(1, lever)) <= room
    ]
    choice = choose_leverage(case)
    assert Fraction(choice.notional) <= notional
    assert choice.quantity <= case.quantity
    if feasible:
        assert (choice.leverage, choice.quantity, choice.binding) == (
            feasible[0],
            case.quantity,
            None,
        )
    else:
        assert choice.leverage in {None, top}
        assert choice.binding is not None


def _closed(results: list[Fraction]) -> list[TradeOutcome]:
    return [
        make_outcome(
            r_net=Decimal(result.numerator) / Decimal(result.denominator),
            opened_utc_ns=CREATED_UTC_NS + index * NS_PER_S,
            closed_utc_ns=CREATED_UTC_NS + index * NS_PER_S,
        )
        for index, result in enumerate(results)
    ]


@given(
    results=st.lists(st.integers(min_value=-3000, max_value=5000), max_size=90),
    loss=st.integers(min_value=1, max_value=3000),
    highs=st.tuples(st.booleans(), st.booleans()),
)
@example(results=[0] * 50 + [5000] * 5 + [-1000] * 10, loss=1, highs=(True, True))
@example(results=[3000, 3000, 3000, -1000] * 12 + [3000], loss=1000, highs=(True, True))
def test_kl_one_more_loss_never_raises_the_kelly_cap(
    results: list[int], loss: int, highs: tuple[bool, bool]
) -> None:
    terms = kelly_terms(LIMITS, METHOD)
    week = METHOD.kelly_step_up_period_s * NS_PER_S
    record = [Fraction(result, 1000) for result in results]
    start = kelly_start(terms, at_utc_ns=CREATED_UTC_NS, pooled_cap=None)
    before = kelly_cap(
        start, _closed(record), terms=terms, now_utc_ns=CREATED_UTC_NS + week,
        at_closed_equity_high=highs[0], pooled_cap=None,
    )  # fmt: skip
    after = kelly_cap(
        before, _closed([*record, Fraction(-loss, 1000)]), terms=terms,
        now_utc_ns=CREATED_UTC_NS + 3 * week, at_closed_equity_high=highs[1], pooled_cap=None,
    )  # fmt: skip
    assert after.cap <= before.cap <= LIMITS.max_risk_per_trade_fraction
