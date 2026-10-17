

# --- Part two (task R5): CVaR, clusters, quantize_ratio, stress loss ----------------------------

COINS: Final = ("AAA", "BBB", "CCC")
ALPHAS: Final = st.sampled_from([Decimal("0.5"), Decimal("0.8"), Decimal("0.9"), Decimal("0.975")])
DAY_MS: Final = 86_400_000
METHOD: Final = make_method()
NORMAL: Final = Fraction("1.4") * Fraction("2.3378")
"""The plan's normal CVaR factor at alpha 0.975 (2.3378) times the tail multiplier (1.4)."""


@st.composite
def scenario_sets(draw: st.DrawFn, *, max_days: int = 40) -> ScenarioSet:
    """A rectangle of moves in thousandths (-0.990 to 0.990) on 1 to 3 coins."""
    width = draw(st.integers(min_value=1, max_value=len(COINS)))
    days = draw(st.integers(min_value=1, max_value=max_days))
    moves = draw(
        st.lists(
            st.lists(st.integers(-990, 990), min_size=width, max_size=width),
            min_size=days,
            max_size=days,
        )
    )
    sigmas = draw(st.lists(st.integers(1, 200), min_size=width, max_size=width))
    return ScenarioSet(
        coins=COINS[:width],
        days=tuple(day * DAY_MS for day in range(days)),
        moves=tuple(tuple(Decimal(move) / 1000 for move in row) for row in moves),
        sigmas={coin: Decimal(sigma) / 1000 for coin, sigma in zip(COINS, sigmas, strict=False)},
        short_history=(),
    )


def _book(draw: st.DrawFn, scenarios: ScenarioSet) -> dict[str, Decimal]:
    width = len(scenarios.coins)
    amounts = draw(st.lists(st.integers(-(10**6), 10**6), min_size=width, max_size=width))
    return {coin: Decimal(amount) for coin, amount in zip(scenarios.coins, amounts, strict=True)}


def _losses(scenarios: ScenarioSet, book: dict[str, Decimal]) -> list[Fraction]:
    return [
        -sum(
            (Fraction(book[c]) * Fraction(row[i]) for i, c in enumerate(scenarios.coins)),
            Fraction(0),
        )
        for row in scenarios.moves
    ]


@given(data=st.data(), scenarios=scenario_sets(), alpha=ALPHAS)
def test_cv01_the_fhs_cvar_is_the_mean_of_the_ceil_worst_losses(
    data: st.DataObject, scenarios: ScenarioSet, alpha: Decimal
) -> None:
    book = _book(data.draw, scenarios)
    result = portfolio_cvar(scenarios, book, alpha=alpha)
    expected = oracle_cvar(_losses(scenarios, book), scenarios.days, Fraction(alpha))
    assert Fraction(result.cvar) == ceil_quantum(expected, MONEY_QUANTUM)
    assert result.k == math.ceil(len(scenarios.days) * (1 - Fraction(alpha)))
    total = sum((Fraction(value) for value in result.components.values()), Fraction(0))
    assert abs(total - expected) <= len(scenarios.coins) * QUANTUM


def _matrix(coins: tuple[str, ...], rhos: list[int]) -> CorrelationMatrix:
    pairs = [(a, b) for index, a in enumerate(coins) for b in coins[index + 1 :]]
    values = {pair: Decimal(rhos[i]) / 100 for i, pair in enumerate(pairs)}
    return CorrelationMatrix(coins=coins, groups=dict.fromkeys(coins, "G"), values=values)


@given(
    data=st.data(),
    scenarios=scenario_sets(),
    rhos=st.lists(st.integers(0, 100), min_size=3, max_size=3),
    factor=st.integers(2, 50),
)
def test_cv07_cvar_used_scales_with_the_book(
    data: st.DataObject, scenarios: ScenarioSet, rhos: list[int], factor: int
) -> None:
    matrix = _matrix(scenarios.coins, rhos)
    book = _book(data.draw, scenarios)
    base = cvar_used(scenarios, matrix, book, method=METHOD)
    scaled = cvar_used(
        scenarios, matrix, {coin: n * factor for coin, n in book.items()}, method=METHOD
    )
    assert abs(Fraction(scaled.used) - factor * Fraction(base.used)) <= (factor + 2) * QUANTUM


ONE_COIN_EDGE: Final = ScenarioSet(
    coins=("AAA",),
    days=(0, DAY_MS),
    moves=((Decimal("-0.5"),), (Decimal("0.1"),)),
    sigmas={"AAA": Decimal("0.01")},
    short_history=(),
)


@given(
    scenarios=scenario_sets(),
    unit=st.integers(1, 10**5),
    step_digits=st.integers(0, 3),
    upper=st.integers(0, 10**4),
    budget=st.integers(0, 10**7),
    side=SIDES,
)
@example(scenarios=ONE_COIN_EDGE, unit=100, step_digits=0, upper=1000, budget=0, side=LONG)
@example(scenarios=ONE_COIN_EDGE, unit=100, step_digits=0, upper=1000, budget=10**7, side=SHORT)
@example(scenarios=ONE_COIN_EDGE, unit=7, step_digits=3, upper=9999, budget=1234, side=LONG)
def test_cv02_the_cvar_bisection_is_maximal_within_one_step(  # noqa: PLR0913 - the candidate's terms
    scenarios: ScenarioSet,
    unit: int,
    step_digits: int,
    upper: int,
    budget: int,
    side: PositionDirection,
) -> None:
    coin = scenarios.coins[0]
    model = CvarModel(scenarios, _matrix(scenarios.coins, [0, 0, 0]), METHOD)
    step = Decimal(1).scaleb(-step_digits)
    candidate = CvarCandidate(
        coin=coin, side=side, unit_notional=Decimal(unit), step=step, upper=Decimal(upper)
    )
    quantity = max_add_under_cvar(model, {}, candidate, budget=Decimal(budget))

    def used(amount: Fraction) -> Fraction:
        notional = SIGN[side] * amount * unit
        losses = [-notional * Fraction(row[0]) for row in scenarios.moves]
        fhs = oracle_cvar(losses, scenarios.days, Fraction(METHOD.cvar_alpha))
        normal = NORMAL * abs(notional) * Fraction(scenarios.sigmas[coin])
        return ceil_quantum(max(fhs, normal), MONEY_QUANTUM)

    assert Fraction(quantity) % Fraction(step) == 0
    assert 0 <= quantity <= upper
    assert used(Fraction(quantity)) <= budget
    if quantity + step <= upper:
        assert used(Fraction(quantity + step)) > budget


NAMES: Final = tuple(f"C{index:02d}" for index in range(8))


@given(
    size=st.integers(1, len(NAMES)),
    weights=st.lists(st.integers(0, 100), min_size=28, max_size=28),
    threshold=st.integers(0, 100),
    order=st.permutations(range(28)),
)
def test_cr01_clusters_are_the_components_whatever_the_order(
    size: int, weights: list[int], threshold: int, order: list[int]
) -> None:
    coins = NAMES[:size]
    pairs = [(a, b) for index, a in enumerate(coins) for b in coins[index + 1 :]]
    values = {pair: Decimal(weights[i]) / 100 for i, pair in enumerate(pairs)}
    limit = Decimal(threshold) / 100
    shuffled = {pairs[i]: values[pairs[i]] for i in order if i < len(pairs)}
    groups = dict.fromkeys(coins, "G")
    got = clusters(CorrelationMatrix(coins=coins, groups=groups, values=shuffled), threshold=limit)
    edges = {pair: value >= limit for pair, value in values.items()}
    assert {frozenset(group) for group in got} == oracle_components(edges, coins)
    assert all(list(group) == sorted(group) for group in got)
    assert list(got) == sorted(got)
    assert got == clusters(
        CorrelationMatrix(coins=coins, groups=groups, values=values), threshold=limit
    )


@given(value=st.floats(min_value=-1e6, max_value=1e6, allow_nan=False))
@example(value=2.5e-12)
@example(value=-0.0)
@example(value=5e-13)
def test_quantize_ratio_is_the_exact_float_rounded_half_even(value: float) -> None:
    exact = Fraction(value) / Fraction(RATIO_QUANTUM)
    assert Fraction(quantize_ratio(value)) == round(exact) * Fraction(RATIO_QUANTUM)


@given(
    positions=st.lists(
        st.tuples(
            st.integers(0, 10**8),
            st.integers(0, 1000),
            st.sampled_from([MarginType.ISOLATED, MarginType.CROSSED]),
            st.integers(1, 125),
            st.integers(0, 10**6),
        ),
        max_size=6,
    )
)
def test_the_stress_loss_is_the_sum_of_the_plan_terms_rounded_up(
    positions: list[tuple[int, int, MarginType, int, int]],
) -> None:
    built = [
        StressPosition(
            notional=Decimal(notional) / 100,
            move=Decimal(move) / 1000,
            margin_type=margin,
            leverage=leverage,
            fees=Decimal(fees) / 10**8,
        )
        for notional, move, margin, leverage, fees in positions
    ]
    expected = Fraction(0)
    for notional, move, margin, leverage, fees in positions:
        n, s, f = Fraction(notional, 100), Fraction(move, 1000), Fraction(fees, 10**8)
        loss = min(n * s, n / leverage) if margin is MarginType.ISOLATED else n * s
        expected += ceil_quantum(loss + f, MONEY_QUANTUM)
    assert Fraction(stress_loss(built)) == expected
