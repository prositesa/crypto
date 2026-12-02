"""The pool weights and the climatology share (brain plan task B3).

The weight rule is checked against an oracle written here with ``fractions.Fraction`` (partial
pooling, LCB90, trust, normalised targets), and against the rules one by one: below the n_eff
floor the weights are equal (mutation M55); the daily step is capped (mutation M56); a brain
whose UCB90 is below 0 at the floor is excluded; the local model is capped at 0.15 until
n_eff >= 300 with lcb > 0; the recent estimate is used unless it differs in sign from the
all-time one; and a brain's inputs hold no trade PnL (mutation M57).
"""

import dataclasses
from decimal import Context, Decimal
from fractions import Fraction
from typing import Final

import pytest
from pydantic import ValidationError

from tests.unit.brain.score_builders import T0, THIRD, UP, brain, estimate
from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_scoring import SkillPrior
from trader_domain.brain_targets import DAY_MS, HOUR_MS
from trader_domain.brain_weights import (
    DEFAULT_WEIGHT_POLICY,
    BrainSkill,
    PoolRow,
    WeightPolicy,
    WeightSnapshot,
    w_clim_next,
    weight_snapshot,
)

CLAUDE: Final = ProviderId.CLAUDE_CLI
CODEX: Final = ProviderId.CODEX_CLI
AGY: Final = ProviderId.AGY_CLI
LOCAL: Final = ProviderId.OLLAMA
GRID: Final = Decimal("1E-9")
ORACLE: Final = Context(prec=50)


def snapshot(
    skills: list[BrainSkill],
    previous: WeightSnapshot | None = None,
    *,
    policy: WeightPolicy = DEFAULT_WEIGHT_POLICY,
) -> WeightSnapshot:
    return weight_snapshot(
        skills, previous=previous, w_clim=Decimal("0.25"), as_of_ms=T0, policy=policy
    )


def weights(result: WeightSnapshot) -> dict[ProviderId, Decimal]:
    return {member.provider: member.weight for member in result.members}


def oracle_targets(
    rows: list[tuple[str, str, str]], n0: int = 300, parent: Fraction = Fraction(0)
) -> list[Fraction]:
    """Brain plan B3 written out: (mean, sd, n_eff) per brain, all at or above the floor."""
    means = [Fraction(mean) for mean, _, _ in rows]
    sds = [Fraction(sd) for _, sd, _ in rows]
    ns = [Fraction(n) for _, _, n in rows]
    lcbs: list[Fraction] = []
    for mean, sd, n in zip(means, sds, ns, strict=True):
        theta = (n * mean + n0 * parent) / (n + n0)
        variance = sd * sd / (n + n0)
        se = ORACLE.sqrt(ORACLE.divide(Decimal(variance.numerator), Decimal(variance.denominator)))
        theta_d = ORACLE.divide(Decimal(theta.numerator), Decimal(theta.denominator))
        lcbs.append(Fraction((theta_d - Decimal("1.2816") * se).quantize(GRID)))
    shares = [max(Fraction(0), lcb) for lcb in lcbs]
    trusts = [n / (n + n0) for n in ns]
    raw = [
        (1 - trust) / len(rows) + trust * share / sum(shares)
        for trust, share in zip(trusts, shares, strict=True)
    ]
    return [value / sum(raw) for value in raw]


# --- the rule -------------------------------------------------------------------------------------


def test_below_the_floor_the_weights_are_equal() -> None:
    """Mutation M55: skills differ, but no brain has n_eff 150 yet."""
    result = snapshot(
        [brain(CLAUDE, "0.05", "100"), brain(CODEX, "0", "120"), brain(AGY, "-0.02", "149")]
    )
    assert weights(result) == {
        AGY: Decimal("0.333333334"),
        CLAUDE: Decimal("0.333333333"),
        CODEX: Decimal("0.333333333"),
    }
    assert all(member.trust == 0 for member in result.members)
    assert sum(weights(result).values()) == 1


def test_from_exactly_n_eff_150_the_skill_counts() -> None:
    """Review BR-MUT-11 (WG2): lambda = 0 only BELOW 150; at 150 the better brain weighs more."""
    result = snapshot([brain(CLAUDE, "0.05", "150"), brain(AGY, "0", "150")])
    assert result.members[1].trust == Decimal("0.333333333")
    assert result.weight_of(CLAUDE) > result.weight_of(AGY)


def brain_n(provider: ProviderId, mean: str, n_eff: str = "300", sd: str = "0.1") -> BrainSkill:
    return brain(provider, mean, n_eff, sd=sd)


def test_above_the_floor_the_targets_follow_the_oracle() -> None:
    rows = [("0.05", "0.1", "300"), ("0.02", "0.1", "300")]
    result = snapshot([brain_n(CLAUDE, "0.05"), brain_n(CODEX, "0.02")])
    expected = oracle_targets(rows)
    targets = [member.target for member in result.members]
    for got, want in zip(targets, expected, strict=True):
        assert abs(Fraction(got) - want) <= Fraction(1, 10**9)
    assert sum(targets) == 1
    assert targets[0] > Decimal("0.6")
    assert weights(result)[CLAUDE] == targets[0]
    claude = result.members[0]
    assert claude.trust == Decimal("0.5")
    assert claude.skill == Decimal("0.025")
    assert result.parent == 0


def test_a_parent_pulls_every_estimate_towards_it() -> None:
    rows = [("0.05", "0.1", "300"), ("0.02", "0.1", "300")]
    skills = [brain_n(CLAUDE, "0.05"), brain_n(CODEX, "0.02")]
    result = weight_snapshot(
        skills, previous=None, w_clim=Decimal("0.25"), as_of_ms=T0, parent=Decimal("0.01")
    )
    assert result.members[0].skill == Decimal("0.03")
    expected = oracle_targets(rows, parent=Fraction(1, 100))
    for member, want in zip(result.members, expected, strict=True):
        assert abs(Fraction(member.target) - want) <= Fraction(1, 10**9)
    with pytest.raises(ValueError, match="parent"):
        weight_snapshot(
            skills, previous=None, w_clim=Decimal("0.25"), as_of_ms=T0, parent=Decimal(3)
        )


def test_the_daily_step_is_capped() -> None:
    """Mutation M56: from 0.5/0.5 towards 0.75/0.25 the weights move by 0.10 a day."""
    before = snapshot([brain(CLAUDE, "0.05", "100"), brain(CODEX, "0", "100")])
    assert weights(before) == {CLAUDE: Decimal("0.5"), CODEX: Decimal("0.5")}
    after = snapshot([brain_n(CLAUDE, "0.05"), brain_n(CODEX, "0")], before)
    assert weights(after) == {CLAUDE: Decimal("0.6"), CODEX: Decimal("0.4")}
    assert after.members[0].target == Decimal("0.75")
    again = snapshot([brain_n(CLAUDE, "0.05"), brain_n(CODEX, "0")], after)
    assert weights(again) == {CLAUDE: Decimal("0.7"), CODEX: Decimal("0.3")}
    last = snapshot([brain_n(CLAUDE, "0.05"), brain_n(CODEX, "0")], again)
    assert weights(last) == {CLAUDE: Decimal("0.75"), CODEX: Decimal("0.25")}


def test_below_the_floor_the_weights_do_not_move() -> None:
    before = snapshot([brain(CLAUDE, "0.05", "100"), brain(CODEX, "0", "100")])
    after = snapshot([brain(CLAUDE, "0.2", "140"), brain(CODEX, "-0.2", "140")], before)
    assert weights(after) == weights(before)


def test_a_brain_with_ucb_below_zero_at_the_floor_is_excluded() -> None:
    skills = [brain_n(CLAUDE, "0.05"), brain_n(CODEX, "0"), brain(AGY, "-0.05", "400", sd="0.05")]
    first = snapshot(skills)
    agy = first.members[0]
    assert agy.provider is AGY
    assert agy.excluded
    assert agy.ucb90 < 0
    assert agy.target == agy.weight == 0
    equal = snapshot([brain(p, "0", "100") for p in (CLAUDE, CODEX, AGY)])
    stepped = snapshot(skills, equal)
    moves = [abs(member.weight - equal.weight_of(member.provider)) for member in stepped.members]
    assert max(moves) <= Decimal("0.1")
    assert stepped.weight_of(AGY) < equal.weight_of(AGY)
    assert sum(weights(stepped).values()) == 1


def test_an_excluded_brain_changes_no_other_target() -> None:
    """Review BR-MUT-11 (WG6): t = (1 - lambda)/K + ..., with K the brains NOT excluded."""
    strong, weak = brain_n(CLAUDE, "0.05", "600"), brain_n(AGY, "0.01", "600")
    both = snapshot([strong, weak])
    three = snapshot([strong, weak, brain_n(CODEX, "-0.05", "600")])
    assert [member.excluded for member in three.members] == [False, False, True]
    assert three.weight_of(CODEX) == 0
    assert three.weight_of(CLAUDE) == both.weight_of(CLAUDE)
    assert three.weight_of(AGY) == both.weight_of(AGY)


def test_an_excluded_brain_never_receives_the_local_excess() -> None:
    """Review BR-MUT-11 (WG7): the local model alone is capped at 0.15; the excess goes to
    climatology (the weights sum below 1), never to a brain that is excluded."""
    result = snapshot([brain(LOCAL, "0", "40"), brain_n(CODEX, "-0.05", "600")])
    assert [member.excluded for member in result.members] == [True, False]
    assert weights(result) == {CODEX: Decimal(0), LOCAL: Decimal("0.15")}


def test_an_excluded_brain_at_n_eff_below_the_floor_is_not_excluded() -> None:
    result = snapshot([brain_n(CLAUDE, "0.05"), brain(AGY, "-0.05", "149", sd="0.05")])
    assert not result.members[0].excluded


def test_the_local_model_is_capped_until_it_has_earned_more() -> None:
    capped = snapshot([brain(LOCAL, "0.1", "200", sd="0.05"), brain(CLAUDE, "0", "200")])
    assert weights(capped) == {CLAUDE: Decimal("0.85"), LOCAL: Decimal("0.15")}
    assert capped.members[1].local_capped
    free = snapshot([brain(LOCAL, "0.1", "300", sd="0.05"), brain(CLAUDE, "0", "300")])
    assert free.weight_of(LOCAL) > Decimal("0.15")
    assert not free.members[1].local_capped
    alone = snapshot([brain(LOCAL, "0.1", "100")])
    assert weights(alone) == {LOCAL: Decimal("0.15")}


def test_the_local_cap_holds_while_stepping() -> None:
    previous = snapshot(
        [brain(LOCAL, "0", "100"), brain(CLAUDE, "0", "100"), brain(CODEX, "0", "100")]
    )
    assert previous.weight_of(LOCAL) == Decimal("0.15")
    current = snapshot(
        [
            brain(LOCAL, "0.2", "200", sd="0.01"),
            brain(CLAUDE, "-0.01", "200"),
            brain(CODEX, "0", "200"),
        ],
        previous,
    )
    assert current.weight_of(LOCAL) <= Decimal("0.15")
    assert sum(weights(current).values()) == 1


def test_the_local_cap_wins_over_the_step_cap() -> None:
    """A local model that earned more than 0.15 and then opens a new cell drops to 0.15 at once."""
    free = snapshot([brain(LOCAL, "0.1", "300", sd="0.01"), brain(CLAUDE, "0", "300")])
    assert free.weight_of(LOCAL) > Decimal("0.4")
    fresh = snapshot([brain(LOCAL, "0", "0"), brain(CLAUDE, "0", "300")], free)
    assert fresh.weight_of(LOCAL) == Decimal("0.15")
    assert fresh.members[1].local_capped
    assert fresh.weight_of(CLAUDE) == Decimal("0.85")


@pytest.mark.parametrize(
    ("all_time", "recent", "chosen"),
    [("0.02", "-0.01", "-0.005"), ("-0.005", "0.02", "-0.0025"), ("0.01", "0.03", "0.015")],
)
def test_the_recent_estimate_unless_the_signs_differ(
    all_time: str, recent: str, chosen: str
) -> None:
    """One brain at n_eff 300 shrunk towards 0 with n0 300: half the chosen mean."""
    skill = brain(CLAUDE, all_time, "300", recent_mean=recent)
    assert snapshot([skill]).members[0].skill == Decimal(chosen)


def test_a_successor_cell_starts_with_thirty_percent_of_its_predecessor() -> None:
    prior = SkillPrior(n_eff=Decimal(300), mean=Decimal("0.05"), sd=Decimal("0.1"))
    fresh = BrainSkill(
        cell=brain(CLAUDE, "0", "0").cell,
        all_time=estimate("0", "0", "0"),
        recent=estimate("0", "0", "0"),
        prior=prior,
    )
    result = snapshot([fresh, brain(CODEX, "0", "300")])
    claude = result.members[0]
    assert claude.n_eff == 300
    assert claude.trust == Decimal("0.5")
    # Review BR-MUT-11 (WG12): the prior brings its mean with its n (300 x 0.05 over 300 + 300).
    assert claude.skill == Decimal("0.025")


def test_a_successor_cell_takes_its_predecessors_mean() -> None:
    """C32 and review BR-MUT-11 (WG12): 90 x 0.05 over 90 + 300 = 0.011538462, so a new model of
    a skilled brain does not start at zero skill."""
    prior = SkillPrior(n_eff=Decimal(90), mean=Decimal("0.05"), sd=Decimal("0.1"))
    result = snapshot([brain(CLAUDE, "0", "0", prior=prior), brain(AGY, "0", "0")])
    claude = next(member for member in result.members if member.provider is CLAUDE)
    assert claude.n_eff == 90
    assert claude.skill == Decimal("0.011538462")


@pytest.mark.parametrize(
    ("skills", "message"),
    [
        ([], "at least one"),
        ([brain(CLAUDE, "0", "10"), brain(CLAUDE, "0.1", "10")], "one voter"),
        ([brain(CLAUDE, "0", "10"), brain(CODEX, "0", "10", horizon_s=14_400)], "share role"),
    ],
)
def test_a_pool_is_one_role_horizon_and_one_voter_per_provider(
    skills: list[BrainSkill], message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        snapshot(skills)


def test_the_previous_snapshot_must_be_of_the_same_pool() -> None:
    other = snapshot([brain(CLAUDE, "0", "10", horizon_s=14_400)])
    with pytest.raises(ValueError, match="another pool"):
        snapshot([brain(CLAUDE, "0", "10")], other)


def test_the_snapshot_is_deterministic_and_order_free() -> None:
    skills = [brain_n(CLAUDE, "0.05"), brain_n(CODEX, "0"), brain(AGY, "0.01", "250")]
    first = snapshot(skills)
    second = snapshot(skills[::-1])
    assert first.canonical() == second.canonical()
    assert first.sha256() == second.sha256()
    assert [m.provider for m in first.members] == [AGY, CLAUDE, CODEX]


def test_a_member_leaving_rescales_yesterdays_weights() -> None:
    """Review BR-MUT-11 (WG8): yesterday's weights are rescaled to the targets' sum before the
    step cap, so when one of two equal brains leaves the other carries the whole share at once."""
    first = snapshot([brain(CLAUDE, "0", "40"), brain(AGY, "0", "40")])
    assert weights(first) == {AGY: Decimal("0.5"), CLAUDE: Decimal("0.5")}
    alone = snapshot([brain(CLAUDE, "0", "40")], first)
    assert weights(alone) == {CLAUDE: Decimal(1)}


def _two_equal() -> WeightSnapshot:
    return snapshot([brain(CLAUDE, "0", "40"), brain(AGY, "0", "40")])


def test_a_snapshot_lists_its_members_sorted_by_provider() -> None:
    """Review BR-MUT-07 (WG16): unique is not enough; the order is part of the hashed bytes."""
    raw = _two_equal().model_dump()
    raw["members"] = tuple(reversed(raw["members"]))
    with pytest.raises(ValidationError, match="sorted"):
        WeightSnapshot.model_validate(raw)


def test_a_snapshot_never_sums_above_one() -> None:
    """Review BR-MUT-07 (WG15): the brains' weights sum to at most 1 (the rest is climatology)."""
    raw = _two_equal().model_dump()
    raw["members"][1]["weight"] = Decimal("0.500000001")
    with pytest.raises(ValidationError, match="at most 1"):
        WeightSnapshot.model_validate(raw)


def test_a_brain_carries_no_trade_pnl() -> None:
    """Mutation M57: the inputs of the weights are skill estimates and nothing else."""
    assert set(BrainSkill.model_fields) == {"cell", "all_time", "recent", "prior"}
    assert [field.name for field in dataclasses.fields(PoolRow)] == [
        "cycle_ms",
        "symbol",
        "resolved_ms",
        "brains",
        "clim",
        "outcome",
    ]


@pytest.mark.parametrize(
    "fields",
    [
        {"min_n_eff": 49},
        {"shrink_n0": 5_001},
        {"half_life_days": 6},
        {"step_cap": Decimal("0.6")},
        {"local_weight_cap": Decimal("0.31")},
        {"w_clim_initial": Decimal("0.51")},
        {"step_cap": 0.1},
    ],
)
def test_the_weight_policy_refuses_values_out_of_range(fields: dict[str, object]) -> None:
    with pytest.raises(ValueError, match="must be"):
        WeightPolicy(**fields)  # type: ignore[arg-type]


# --- the climatology share ----------------------------------------------------------------------

AS_OF: Final = T0 + 70 * DAY_MS
PERFECT: Final = (Fraction(1), Fraction(0), Fraction(0))
WRONG: Final = (Fraction(0), Fraction(0), Fraction(1))


def pool_rows(brains: tuple[Fraction, Fraction, Fraction], *, days_back: int = 1) -> list[PoolRow]:
    start = AS_OF - days_back * DAY_MS
    return [
        PoolRow(
            cycle_ms=start + index * HOUR_MS,
            symbol="BTCUSDT",
            resolved_ms=start + (index + 1) * HOUR_MS,
            brains=brains,
            clim=THIRD,
            outcome=UP,
        )
        for index in range(10)
    ]


def test_w_clim_stays_initial_until_the_pool_has_n_eff_300() -> None:
    rows = pool_rows(PERFECT)
    assert w_clim_next(
        Decimal("0.4"), pool_n_eff=Decimal("299.999999999"), rows=rows, as_of_ms=AS_OF
    ) == Decimal("0.25")


def test_w_clim_moves_at_most_a_tenth_a_day_towards_the_best_share() -> None:
    perfect = pool_rows(PERFECT)
    step = w_clim_next(Decimal("0.25"), pool_n_eff=Decimal(300), rows=perfect, as_of_ms=AS_OF)
    assert step == Decimal("0.15")
    assert w_clim_next(Decimal("0.05"), pool_n_eff=Decimal(300), rows=perfect, as_of_ms=AS_OF) == 0
    wrong = pool_rows(WRONG)
    assert w_clim_next(
        Decimal("0.25"), pool_n_eff=Decimal(300), rows=wrong, as_of_ms=AS_OF
    ) == Decimal("0.35")
    assert w_clim_next(
        Decimal("0.45"), pool_n_eff=Decimal(300), rows=wrong, as_of_ms=AS_OF
    ) == Decimal("0.5")


def test_w_clim_ties_go_to_the_share_nearest_today_then_the_smaller() -> None:
    same = pool_rows(THIRD)
    assert w_clim_next(
        Decimal("0.25"), pool_n_eff=Decimal(300), rows=same, as_of_ms=AS_OF
    ) == Decimal("0.2")
    assert w_clim_next(
        Decimal("0.3"), pool_n_eff=Decimal(300), rows=same, as_of_ms=AS_OF
    ) == Decimal("0.3")


def test_w_clim_reads_only_the_last_60_days_of_resolved_rows() -> None:
    old = pool_rows(PERFECT, days_back=61)
    assert w_clim_next(
        Decimal("0.25"), pool_n_eff=Decimal(300), rows=old, as_of_ms=AS_OF
    ) == Decimal("0.25")
    unresolved = [dataclasses.replace(row, resolved_ms=AS_OF + 1) for row in pool_rows(PERFECT)]
    assert w_clim_next(
        Decimal("0.25"), pool_n_eff=Decimal(300), rows=unresolved, as_of_ms=AS_OF
    ) == Decimal("0.25")
    assert w_clim_next(
        Decimal("0.25"), pool_n_eff=Decimal(300), rows=[], as_of_ms=AS_OF
    ) == Decimal("0.25")


def test_w_clim_refuses_a_share_out_of_range() -> None:
    with pytest.raises(ValueError, match="current"):
        w_clim_next(Decimal("0.6"), pool_n_eff=Decimal(0), rows=[], as_of_ms=AS_OF)
