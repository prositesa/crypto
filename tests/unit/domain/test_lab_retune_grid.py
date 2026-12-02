"""LE12 re-tune grid: candidates, radius-1 neighbours and exact plateau scores."""

from collections.abc import Iterable, Iterator, Mapping
from dataclasses import FrozenInstanceError
from decimal import Decimal, localcontext
from fractions import Fraction
from itertools import permutations

import pytest

from trader_domain import lab_retune_grid
from trader_domain.canonical_json import content_id
from trader_domain.lab_retune_grid import (
    CANDIDATE_ID_PREFIX,
    GRID_OFFSETS,
    PLATEAU_SCORE_QUANTUM,
    RETUNE_GRID_POLICY,
    RetuneAxis,
    RetuneCandidate,
    RetuneGrid,
    RetuneGridError,
    RetuneGridPolicy,
    grid_neighbours,
    plateau_ranking,
    plateau_scores,
    quantize_plateau_score,
    retune_grid,
)


def axis(
    name: str,
    current: str = "10",
    step: str = "1",
    lower: str = "0",
    upper: str = "100",
) -> RetuneAxis:
    return RetuneAxis(name, Decimal(current), Decimal(step), Decimal(lower), Decimal(upper))


def grid_3x3() -> RetuneGrid:
    return retune_grid([axis("a"), axis("b", current="50", step="10", upper="1000")])


def by_offsets(grid: RetuneGrid) -> dict[tuple[int, ...], RetuneCandidate]:
    return {candidate.offsets: candidate for candidate in grid.candidates}


def j_table(grid: RetuneGrid, values: Mapping[tuple[int, ...], str]) -> dict[str, Decimal | None]:
    where = by_offsets(grid)
    return {where[offsets].candidate_id: Decimal(text) for offsets, text in values.items()}


# --- policy -------------------------------------------------------------------------------------


def test_the_policy_is_the_plan_numbers() -> None:
    # The plan of LE12 says one grid step either way on at most 4 parameters, hence at most 81
    # candidates; the settings rows give 81 candidates and a stability radius of one grid step.
    assert RetuneGridPolicy() == RetuneGridPolicy(max_params=4, max_candidates=81, radius=1)
    assert RetuneGridPolicy() == RETUNE_GRID_POLICY
    assert (RETUNE_GRID_POLICY.max_params, RETUNE_GRID_POLICY.max_candidates) == (4, 81)
    assert RETUNE_GRID_POLICY.radius == 1
    assert len(GRID_OFFSETS) ** RETUNE_GRID_POLICY.max_params == RETUNE_GRID_POLICY.max_candidates
    assert GRID_OFFSETS == (-1, 0, 1)
    with pytest.raises(FrozenInstanceError):
        RETUNE_GRID_POLICY.max_candidates = 82  # type: ignore[misc]


@pytest.mark.parametrize(
    "values",
    [
        {"max_params": 5, "max_candidates": 243},
        {"max_params": 0},
        {"max_params": -1},
        {"max_params": True},
        {"max_params": 4.0},
        {"max_params": "4"},
        {"max_candidates": 0},
        {"max_candidates": -1},
        {"max_candidates": 82},
        {"max_candidates": 243},
        {"max_candidates": True},
        {"max_candidates": 81.0},
        {"max_candidates": "81"},
        {"radius": True},
        {"radius": 1.0},
    ],
)
def test_invalid_policy_is_refused_before_reading_axes(values: dict[str, object]) -> None:
    policy = RetuneGridPolicy(**values)  # type: ignore[arg-type]
    axes = iter((axis("a"),))
    with pytest.raises(RetuneGridError):
        retune_grid(axes, policy)
    assert next(axes).name == "a"


def test_candidate_cap_is_checked_before_cartesian_expansion(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    expanded = 0
    real_product = lab_retune_grid.product

    def observed_product(
        *choices: Iterable[tuple[int, Decimal]],
    ) -> Iterator[tuple[tuple[int, Decimal], ...]]:
        nonlocal expanded
        expanded += 1
        return real_product(*choices)

    monkeypatch.setattr(lab_retune_grid, "product", observed_product)
    axes = [axis(name) for name in "abcd"]
    with pytest.raises(RetuneGridError, match="81 candidates exceed the bound of 80"):
        retune_grid(axes, RetuneGridPolicy(max_candidates=80))
    assert expanded == 0
    assert len(retune_grid(axes).candidates) == 81
    assert expanded == 1


# --- axis validation ----------------------------------------------------------------------------


def test_a_valid_axis_keeps_its_values_and_may_sit_on_a_bound() -> None:
    made = RetuneAxis("k", Decimal("1.5"), Decimal("0.5"), Decimal("1.5"), Decimal("1.5"))
    assert (made.name, made.current, made.step) == ("k", Decimal("1.5"), Decimal("0.5"))
    assert (made.lower, made.upper) == (Decimal("1.5"), Decimal("1.5"))


@pytest.mark.parametrize(
    ("fields", "message"),
    [
        (("k", Decimal(10), Decimal(0), Decimal(0), Decimal(100)), r"step must be greater"),
        (("k", Decimal(10), Decimal(-1), Decimal(0), Decimal(100)), r"step must be greater"),
        (("k", Decimal(10), Decimal(1), Decimal(11), Decimal(100)), r"lower <= current <= upper"),
        (("k", Decimal(10), Decimal(1), Decimal(0), Decimal(9)), r"lower <= current <= upper"),
        (("", Decimal(10), Decimal(1), Decimal(0), Decimal(100)), r"non-empty text"),
        ((7, Decimal(10), Decimal(1), Decimal(0), Decimal(100)), r"non-empty text"),
        (("k", 10, Decimal(1), Decimal(0), Decimal(100)), r"k\.current must be a Decimal, not int"),
        (
            ("k", Decimal(10), 1.0, Decimal(0), Decimal(100)),
            r"k\.step must be a Decimal, not float",
        ),
        (("k", Decimal(10), Decimal(1), Decimal("NaN"), Decimal(100)), r"k\.lower must be finite"),
        (
            ("k", Decimal(10), Decimal(1), Decimal(0), Decimal("Infinity")),
            r"k\.upper must be finite",
        ),
    ],
)
def test_an_invalid_axis_is_refused(fields: tuple[object, ...], message: str) -> None:
    with pytest.raises(RetuneGridError, match=message):
        RetuneAxis(*fields)  # type: ignore[arg-type]


# --- grid ---------------------------------------------------------------------------------------


@pytest.mark.parametrize(("count", "expected"), [(1, 3), (2, 9), (3, 27), (4, 81)])
def test_k_axes_give_three_to_the_k_candidates(count: int, expected: int) -> None:
    grid = retune_grid([axis(name) for name in "abcd"[:count]])
    assert len(grid.candidates) == expected
    assert len({candidate.candidate_id for candidate in grid.candidates}) == expected
    assert len({candidate.params for candidate in grid.candidates}) == expected
    assert all(len(candidate.params) == count for candidate in grid.candidates)


def test_the_values_are_current_minus_step_current_and_current_plus_step() -> None:
    grid = retune_grid([axis("a", current="0.30", step="0.05", lower="0", upper="1")])
    assert [candidate.params for candidate in grid.candidates] == [
        (("a", Decimal("0.25")),),
        (("a", Decimal("0.30")),),
        (("a", Decimal("0.35")),),
    ]
    assert [candidate.offsets for candidate in grid.candidates] == [(-1,), (0,), (1,)]


def test_no_axis_five_axes_and_a_repeated_name_are_refused() -> None:
    with pytest.raises(RetuneGridError, match=r"1 to 4 axes, not 0"):
        retune_grid([])
    with pytest.raises(RetuneGridError, match=r"1 to 4 axes, not 5"):
        retune_grid([axis(name) for name in "abcde"])
    with pytest.raises(RetuneGridError, match=r"same name"):
        retune_grid([axis("a"), axis("a", current="20")])
    with pytest.raises(RetuneGridError, match=r"must be a RetuneAxis"):
        retune_grid(["a"])  # type: ignore[list-item]


def test_the_policy_bounds_are_enforced_and_only_radius_one_exists() -> None:
    four = [axis(name) for name in "abcd"]
    with pytest.raises(RetuneGridError, match=r"81 candidates exceed the bound of 80"):
        retune_grid(four, RetuneGridPolicy(max_candidates=80))
    with pytest.raises(RetuneGridError, match=r"1 to 2 axes, not 3"):
        retune_grid(four[:3], RetuneGridPolicy(max_params=2))
    with pytest.raises(RetuneGridError, match=r"radius 1"):
        retune_grid(four[:1], RetuneGridPolicy(radius=2))
    assert (
        len(retune_grid(four[:2], RetuneGridPolicy(max_params=2, max_candidates=9)).candidates) == 9
    )


def test_out_of_bounds_points_are_dropped_and_never_clamped() -> None:
    # a: 10 with upper 10 loses its +step column; b: lower 45 loses its -step row (50 - 10 = 40).
    grid = retune_grid(
        [axis("a", upper="10"), axis("b", current="50", step="10", lower="45", upper="1000")]
    )
    assert [candidate.offsets for candidate in grid.candidates] == [
        (-1, 0),
        (-1, 1),
        (0, 0),
        (0, 1),
    ]
    assert [candidate.params for candidate in grid.candidates] == [
        (("a", Decimal(9)), ("b", Decimal(50))),
        (("a", Decimal(9)), ("b", Decimal(60))),
        (("a", Decimal(10)), ("b", Decimal(50))),
        (("a", Decimal(10)), ("b", Decimal(60))),
    ]
    # a value exactly on a bound stays (closed bounds)
    on_bound = retune_grid([axis("a", lower="9", upper="11")])
    assert [candidate.offsets for candidate in on_bound.candidates] == [(-1,), (0,), (1,)]
    # both steps out: only the status quo is left
    alone = retune_grid([axis("a", lower="9.5", upper="10.5")])
    assert [candidate.offsets for candidate in alone.candidates] == [(0,)]
    assert alone.candidates[0].is_status_quo


@pytest.mark.parametrize("count", [1, 2, 3, 4])
def test_the_status_quo_is_present_exactly_once_and_flagged(count: int) -> None:
    axes = [axis(name, current=str(10 + index)) for index, name in enumerate("abcd"[:count])]
    grid = retune_grid(axes)
    flagged = [candidate for candidate in grid.candidates if candidate.is_status_quo]
    assert len(flagged) == 1
    assert flagged[0] is grid.status_quo
    assert flagged[0].params == tuple((made.name, made.current) for made in axes)
    assert flagged[0].offsets == (0,) * count
    current = tuple((made.name, made.current) for made in axes)
    assert [candidate.params == current for candidate in grid.candidates].count(True) == 1


def test_the_status_quo_survives_clipping() -> None:
    grid = retune_grid([axis("a", lower="10", upper="10"), axis("b", lower="10", upper="10")])
    assert len(grid.candidates) == 1
    assert grid.status_quo.params == (("a", Decimal(10)), ("b", Decimal(10)))


def test_a_candidate_id_is_the_content_id_of_the_sorted_pairs() -> None:
    grid = retune_grid([axis("b", current="2.5", step="0.5"), axis("a")])
    for candidate in grid.candidates:
        assert [name for name, _ in candidate.params] == ["a", "b"]
        pairs = [[name, value] for name, value in candidate.params]
        assert candidate.candidate_id == content_id("rtc_", pairs)
        assert candidate.candidate_id.startswith(CANDIDATE_ID_PREFIX)
        assert len(candidate.candidate_id) == len("rtc_") + 26
    # the canonical decimal text decides: 2.50 and 2.5 are one value
    same = retune_grid([axis("a"), axis("b", current="2.50", step="0.50")])
    assert [c.candidate_id for c in same.candidates] == [c.candidate_id for c in grid.candidates]
    # a different value or a different name is a different id
    moved = retune_grid([axis("a"), axis("b", current="2.6", step="0.5")])
    assert {c.candidate_id for c in moved.candidates}.isdisjoint(
        {c.candidate_id for c in grid.candidates}
    )
    renamed = retune_grid([axis("a"), axis("c", current="2.5", step="0.5")])
    assert {c.candidate_id for c in renamed.candidates}.isdisjoint(
        {c.candidate_id for c in grid.candidates}
    )


def test_ids_and_order_do_not_depend_on_the_axis_order() -> None:
    axes = [
        axis("gamma", current="3", step="0.25"),
        axis("alpha", current="7"),
        axis("beta", current="50", step="10", lower="45", upper="1000"),
        axis("delta", current="0.5", step="0.1", upper="0.5"),
    ]
    reference = retune_grid(axes)
    assert [made.name for made in reference.axes] == ["alpha", "beta", "delta", "gamma"]
    assert len(reference.candidates) == 3 * 2 * 2 * 3
    orders = list(permutations(axes))
    assert len(orders) == 24
    for order in orders:
        grid = retune_grid(order)
        assert grid == reference
        assert [c.candidate_id for c in grid.candidates] == [
            c.candidate_id for c in reference.candidates
        ]
    # the order itself: the first sorted axis is the slowest, each axis from -step to +step
    small = retune_grid([axis("b"), axis("a")])
    assert [candidate.offsets for candidate in small.candidates] == [
        (-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 0), (0, 1), (1, -1), (1, 0), (1, 1),
    ]  # fmt: skip


def test_a_value_with_no_exact_or_canonical_form_is_refused() -> None:
    huge = RetuneAxis("a", Decimal("1E+200"), Decimal("1E-200"), Decimal(0), Decimal("1E+201"))
    with pytest.raises(RetuneGridError, match=r"cannot be formed exactly"):
        retune_grid([huge])
    wide = RetuneAxis("a", Decimal("1E+60"), Decimal(1), Decimal(0), Decimal("1E+61"))
    with pytest.raises(RetuneGridError, match=r"no canonical id"):
        retune_grid([wide])


# --- neighbours ---------------------------------------------------------------------------------


def test_three_by_three_neighbour_counts_are_centre_4_edge_3_corner_2() -> None:
    grid = grid_3x3()
    neighbours = grid_neighbours(grid)
    where = by_offsets(grid)
    counts = {
        offsets: len(neighbours[candidate.candidate_id]) for offsets, candidate in where.items()
    }
    assert counts == {
        (-1, -1): 2, (-1, 0): 3, (-1, 1): 2,
        (0, -1): 3, (0, 0): 4, (0, 1): 3,
        (1, -1): 2, (1, 0): 3, (1, 1): 2,
    }  # fmt: skip
    centre = where[(0, 0)].candidate_id
    assert neighbours[centre] == tuple(
        where[offsets].candidate_id for offsets in [(-1, 0), (0, -1), (0, 1), (1, 0)]
    )
    corner = where[(-1, -1)].candidate_id
    assert neighbours[corner] == (where[(-1, 0)].candidate_id, where[(0, -1)].candidate_id)
    # a diagonal point and a point two steps away are not neighbours
    assert where[(1, 1)].candidate_id not in neighbours[centre]
    assert where[(1, -1)].candidate_id not in neighbours[corner]
    assert set(neighbours) == {candidate.candidate_id for candidate in grid.candidates}


@pytest.mark.parametrize("count", [1, 2, 3, 4])
def test_the_neighbour_relation_is_symmetric_and_irreflexive(count: int) -> None:
    grid = retune_grid([axis(name) for name in "abcd"[:count]])
    neighbours = grid_neighbours(grid)
    for candidate_id, near in neighbours.items():
        assert candidate_id not in near
        assert len(set(near)) == len(near)
        for other in near:
            assert candidate_id in neighbours[other]
    # the status quo of a full grid has two neighbours per axis; a full corner has one per axis
    where = by_offsets(grid)
    assert len(neighbours[where[(0,) * count].candidate_id]) == 2 * count
    assert len(neighbours[where[(1,) * count].candidate_id]) == count
    assert sum(len(near) for near in neighbours.values()) == 2 * (2 * count * 3 ** (count - 1))


def test_a_clipped_grid_omits_the_missing_neighbours() -> None:
    grid = retune_grid(
        [axis("a", upper="10"), axis("b", current="50", step="10", lower="45", upper="1000")]
    )
    neighbours = grid_neighbours(grid)
    where = by_offsets(grid)
    assert set(where) == {(-1, 0), (-1, 1), (0, 0), (0, 1)}
    quo = where[(0, 0)].candidate_id
    assert neighbours[quo] == (where[(-1, 0)].candidate_id, where[(0, 1)].candidate_id)
    assert {len(near) for near in neighbours.values()} == {2}
    for candidate_id, near in neighbours.items():
        assert all(candidate_id in neighbours[other] for other in near)
    alone = retune_grid([axis("a", lower="10", upper="10")])
    assert dict(grid_neighbours(alone)) == {alone.status_quo.candidate_id: ()}


def test_the_neighbour_map_is_read_only() -> None:
    neighbours = grid_neighbours(grid_3x3())
    with pytest.raises(TypeError):
        neighbours["x"] = ()  # type: ignore[index]


# --- plateau scores -----------------------------------------------------------------------------

_ONE_TO_NINE: dict[tuple[int, ...], str] = {
    (-1, -1): "1", (-1, 0): "2", (-1, 1): "3",
    (0, -1): "4", (0, 0): "5", (0, 1): "6",
    (1, -1): "7", (1, 0): "8", (1, 1): "9",
}  # fmt: skip


def test_the_three_by_three_plateau_oracle_computed_by_hand() -> None:
    grid = grid_3x3()
    where = by_offsets(grid)
    scores = plateau_scores(grid, j_table(grid, _ONE_TO_NINE))
    # closed neighbourhood: the candidate's own J and its radius-1 neighbours
    expected = {
        (-1, -1): Fraction(1 + 2 + 4, 3),
        (-1, 0): Fraction(2 + 1 + 3 + 5, 4),
        (-1, 1): Fraction(3 + 2 + 6, 3),
        (0, -1): Fraction(4 + 1 + 7 + 5, 4),
        (0, 0): Fraction(5 + 2 + 4 + 6 + 8, 5),
        (0, 1): Fraction(6 + 3 + 9 + 5, 4),
        (1, -1): Fraction(7 + 4 + 8, 3),
        (1, 0): Fraction(8 + 7 + 9 + 5, 4),
        (1, 1): Fraction(9 + 8 + 6, 3),
    }
    assert {offsets: scores[where[offsets].candidate_id] for offsets in where} == expected
    assert scores[where[(-1, -1)].candidate_id] == Fraction(7, 3)
    assert scores[where[(0, 0)].candidate_id] == Fraction(5)
    assert all(type(score) is Fraction for score in scores.values())
    assert list(scores) == [candidate.candidate_id for candidate in grid.candidates]


def test_the_scores_are_exact_for_decimal_objectives() -> None:
    grid = retune_grid([axis("a")])
    where = by_offsets(grid)
    scores = plateau_scores(grid, j_table(grid, {(-1,): "0.1", (0,): "0.2", (1,): "0.4"}))
    assert scores[where[(-1,)].candidate_id] == Fraction(3, 20)
    assert scores[where[(0,)].candidate_id] == Fraction(7, 30)
    assert scores[where[(1,)].candidate_id] == Fraction(3, 10)
    assert quantize_plateau_score(Fraction(7, 30)) == Decimal("0.233333333333")
    assert quantize_plateau_score(Fraction(2, 3)) == Decimal("0.666666666667")
    assert quantize_plateau_score(Fraction(-7, 3)) == Decimal("-2.333333333333")
    assert quantize_plateau_score(Fraction(1, 2 * 10**12)) == Decimal("0E-12")  # half to even
    assert quantize_plateau_score(Fraction(3, 2 * 10**12)) == Decimal("2E-12")
    assert quantize_plateau_score(Fraction(5)).as_tuple().exponent == -12
    assert Decimal("1E-12") == PLATEAU_SCORE_QUANTUM
    with pytest.raises(RetuneGridError, match=r"is a Fraction"):
        quantize_plateau_score(Decimal(1))  # type: ignore[arg-type]


def test_quantize_plateau_score_ignores_the_ambient_decimal_context() -> None:
    large = Fraction(10**20) + Fraction(1, 3)
    expected_large = Decimal("100000000000000000000.333333333333")
    with localcontext(prec=5):
        small = quantize_plateau_score(Fraction(7, 30))
        big = quantize_plateau_score(large)
    assert small.as_tuple() == Decimal("0.233333333333").as_tuple()
    assert big.as_tuple() == expected_large.as_tuple()
    default_big = quantize_plateau_score(large)
    assert default_big.as_tuple() == expected_large.as_tuple()
    assert default_big.as_tuple().exponent == -12


def test_quantize_plateau_score_refuses_a_value_beyond_the_exact_context() -> None:
    assert quantize_plateau_score(Fraction(10**107)).as_tuple().exponent == -12
    with pytest.raises(RetuneGridError, match=r"no exact 1E-12 form"):
        quantize_plateau_score(Fraction(10**120 + 1))  # digits would be dropped (Inexact)
    with pytest.raises(RetuneGridError, match=r"no exact 1E-12 form"):
        quantize_plateau_score(Fraction(10**120))  # only zeros dropped: the exponent would move


def test_an_isolated_peak_ranks_below_a_flat_plateau() -> None:
    peak_grid = grid_3x3()
    peak_centre = peak_grid.status_quo.candidate_id
    peak_j: dict[str, Decimal | None] = {
        candidate.candidate_id: Decimal("1.0") if candidate.is_status_quo else Decimal(-1)
        for candidate in peak_grid.candidates
    }
    peak_score = plateau_scores(peak_grid, peak_j)[peak_centre]
    assert peak_score == Fraction(1 - 4, 5)

    flat_grid = retune_grid([axis("p"), axis("q")])
    flat_centre = flat_grid.status_quo.candidate_id
    flat_j: dict[str, Decimal | None] = {
        candidate.candidate_id: Decimal("0.5") for candidate in flat_grid.candidates
    }
    flat_scores = plateau_scores(flat_grid, flat_j)
    assert set(flat_scores.values()) == {Fraction(1, 2)}

    # the peak has the higher raw J (1.0 > 0.5) and still ranks below the plateau
    assert peak_j[peak_centre] == Decimal("1.0")
    assert flat_j[flat_centre] == Decimal("0.5")
    ranking = plateau_ranking({peak_centre: peak_score, flat_centre: flat_scores[flat_centre]})
    assert ranking == (flat_centre, peak_centre)


def test_the_ranking_is_score_descending_then_id() -> None:
    grid = grid_3x3()
    where = by_offsets(grid)
    scores = plateau_scores(grid, j_table(grid, _ONE_TO_NINE))
    ranking = plateau_ranking(scores)
    assert [next(o for o, c in where.items() if c.candidate_id == cid) for cid in ranking] == [
        (1, 1), (1, 0), (1, -1), (0, 1), (0, 0), (0, -1), (-1, 1), (-1, 0), (-1, -1),
    ]  # fmt: skip
    # equal scores fall back to the id, whatever the order of the mapping
    assert plateau_ranking({"rtc_B": Fraction(1), "rtc_A": Fraction(1), "rtc_C": Fraction(2)}) == (
        "rtc_C",
        "rtc_A",
        "rtc_B",
    )
    assert plateau_ranking({"rtc_A": Fraction(1), "rtc_B": Fraction(1), "rtc_C": Fraction(2)}) == (
        "rtc_C",
        "rtc_A",
        "rtc_B",
    )
    # an unscored candidate is not ranked
    assert plateau_ranking({"rtc_A": None, "rtc_B": Fraction(-3)}) == ("rtc_B",)
    assert plateau_ranking({"rtc_A": None}) == ()
    with pytest.raises(RetuneGridError, match=r"Fraction keyed by"):
        plateau_ranking({"rtc_A": Decimal(1)})  # type: ignore[dict-item]


@pytest.mark.parametrize("as_none", [False, True])
def test_a_missing_j_gives_none_for_every_score_that_needs_it(as_none: bool) -> None:
    grid = grid_3x3()
    where = by_offsets(grid)
    table = j_table(grid, _ONE_TO_NINE)
    corner = where[(1, 1)].candidate_id
    if as_none:
        table[corner] = None
    else:
        del table[corner]
    scores = plateau_scores(grid, table)
    affected = {(1, 1), (1, 0), (0, 1)}  # the corner itself and its two neighbours
    assert {offsets for offsets, c in where.items() if scores[c.candidate_id] is None} == affected
    # the others keep exactly their full-table value: nothing is averaged over what is left
    full = plateau_scores(grid, j_table(grid, _ONE_TO_NINE))
    for offsets, candidate in where.items():
        if offsets not in affected:
            assert scores[candidate.candidate_id] == full[candidate.candidate_id]
            assert scores[candidate.candidate_id] is not None
    assert corner not in plateau_ranking(scores)
    assert len(plateau_ranking(scores)) == 6


def test_no_j_at_all_scores_nothing_and_a_lone_candidate_scores_its_own_j() -> None:
    grid = grid_3x3()
    assert set(plateau_scores(grid, {}).values()) == {None}
    alone = retune_grid([axis("a", lower="10", upper="10")])
    quo = alone.status_quo.candidate_id
    assert dict(plateau_scores(alone, {quo: Decimal("0.75")})) == {quo: Fraction(3, 4)}
    assert dict(plateau_scores(alone, {})) == {quo: None}


def test_a_float_a_nan_and_a_foreign_id_are_refused() -> None:
    grid = grid_3x3()
    quo = grid.status_quo.candidate_id
    with pytest.raises(RetuneGridError, match=r"must be a Decimal, not float"):
        plateau_scores(grid, {quo: 0.5})  # type: ignore[dict-item]
    with pytest.raises(RetuneGridError, match=r"must be a Decimal, not int"):
        plateau_scores(grid, {quo: 1})  # type: ignore[dict-item]
    with pytest.raises(RetuneGridError, match=r"must be finite"):
        plateau_scores(grid, {quo: Decimal("NaN")})
    with pytest.raises(RetuneGridError, match=r"outside the grid"):
        plateau_scores(grid, {"rtc_NOT_IN_THIS_GRID": Decimal(1)})
    other = retune_grid([axis("z")])
    with pytest.raises(RetuneGridError, match=r"outside the grid"):
        plateau_scores(grid, {other.status_quo.candidate_id: Decimal(1)})
