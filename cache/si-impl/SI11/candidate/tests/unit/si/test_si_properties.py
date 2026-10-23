"""Properties of the SI11 vocabulary (si-design task SI11, "Tests: properties").

* The selection is monotone (more changed paths, ALWAYS entries or triggers never select fewer
  test files) and agrees with an oracle written here: a forward closure from each test file.
* Every file lands in exactly one shard, the loads add up, and LPT stays within the classic
  bound (max load <= total / n + the longest file); the shard count lies in 2..6 and moves the
  right way with each input.
* Any evidence shortfall gives NOT_EXERCISED or INCONCLUSIVE (or, while the window is open,
  PENDING; for the canary UNPROVEN at 24 h; for a gain claim NO_GAIN), never PASS; and PASS is
  exactly "every condition holds" (oracles restate the plan's conditions independently).
* The claimed class never lowers the computed class.
* The priority score is monotone; measurability n grows with sigma and shrinks with the mde.

Inputs are built by construction; no ``max_examples``.
"""

from decimal import Decimal
from typing import Final

from hypothesis import given
from hypothesis import strategies as st

from tests.unit.si.si_builders import canary, lifecycle, shadow
from trader_domain.si_model import (
    ChangeClass,
    ChangeMode,
    GainClaim,
    Outcome,
    ProposalKind,
    class_rank,
    judged_class,
    measurability_n,
    priority_score,
)
from trader_domain.si_promotion import (
    CANARY_UNPROVEN_H,
    Horizon,
    ProbationFacts,
    canary_verdict,
    drill_n,
    probation_verdict,
)
from trader_domain.si_selection import (
    DEFAULT_TRIGGERS,
    ChangeKind,
    ImportGraph,
    select_tests,
)
from trader_domain.si_shards import MAX_SHARDS, MIB, MIN_SHARDS, plan_shards, shard_count
from trader_domain.si_verdict import (
    PrimaryBound,
    RunEnd,
    SuiteBase,
    SuiteRun,
    shadow_verdict,
    strict_verdict,
)

D = Decimal
SOURCES: Final = (
    *(f"src/trader/m{index}.py" for index in range(6)),
    "src/trader/data/t.toml",
    "pyproject.toml",
    "tests/unit/conftest.py",
)
TESTS: Final = (
    *(f"tests/unit/test_{index}.py" for index in range(5)),
    "tests/architecture/test_a.py",
)
NODES: Final = (*SOURCES, *TESTS)
ALWAYS_POOL: Final = ("tests/architecture/", "tests/unit/test_0.py", "tests/unit/test_4.py")

# ---------------------------------------------------------------------------------------------
# Selection
# ---------------------------------------------------------------------------------------------


@st.composite
def graphs(draw: st.DrawFn) -> ImportGraph:
    edges = {
        node: frozenset(draw(st.sets(st.sampled_from(NODES), max_size=3)) - {node})
        for node in NODES
    }
    weights = {test: draw(st.integers(0, 20)) for test in TESTS}
    return ImportGraph(edges=edges, tests=weights)


changes = st.dictionaries(st.sampled_from(NODES), st.sampled_from(ChangeKind), max_size=5)


def forward_closure(graph: ImportGraph, start: str) -> set[str]:
    seen = {start}
    stack = [start]
    while stack:
        for target in graph.edges.get(stack.pop(), frozenset()):
            if target not in seen:
                seen.add(target)
                stack.append(target)
    return seen


@given(
    graphs(),
    changes,
    changes,
    st.sets(st.sampled_from(ALWAYS_POOL)),
    st.sets(st.sampled_from(ALWAYS_POOL)),
    st.sets(st.sampled_from(DEFAULT_TRIGGERS)),
    st.sets(st.sampled_from(DEFAULT_TRIGGERS)),
)
def test_the_selection_is_monotone(
    graph: ImportGraph,
    first: dict[str, ChangeKind],
    extra: dict[str, ChangeKind],
    always: set[str],
    more_always: set[str],
    triggers: set[object],
    more_triggers: set[object],
) -> None:
    bigger = extra | first
    small = select_tests(
        graph, first, tuple(sorted(always)), tuple(t for t in DEFAULT_TRIGGERS if t in triggers)
    )
    large = select_tests(
        graph,
        bigger,
        tuple(sorted(always | more_always)),
        tuple(t for t in DEFAULT_TRIGGERS if t in triggers | more_triggers),
    )
    assert small.tests <= large.tests
    assert small.full <= large.full


@given(graphs(), changes, st.sets(st.sampled_from(ALWAYS_POOL)))
def test_the_selection_agrees_with_a_forward_closure_oracle(
    graph: ImportGraph, changed: dict[str, ChangeKind], always: set[str]
) -> None:
    selection = select_tests(graph, changed, tuple(sorted(always)), triggers=())
    expected = {
        test
        for test in graph.tests
        if any(test.startswith(entry) if entry.endswith("/") else test == entry for entry in always)
        or (forward_closure(graph, test) & set(changed) and changed.get(test) != ChangeKind.DELETED)
    }
    deleted = any(
        kind is ChangeKind.DELETED and path.endswith(".py") for path, kind in changed.items()
    )
    total = sum(graph.tests.values())
    share = Decimal(sum(graph.tests[test] for test in expected))
    above = total > 0 and share > Decimal("0.60") * total
    assert selection.full == (deleted or above)
    assert selection.tests == (frozenset(graph.tests) if selection.full else expected)


# ---------------------------------------------------------------------------------------------
# Shards
# ---------------------------------------------------------------------------------------------

durations_maps = st.dictionaries(
    st.text(alphabet="abcdefgh/._", min_size=1, max_size=6),
    st.decimals(min_value=0, max_value=1000, places=2),
    max_size=30,
)


@given(durations_maps, st.integers(1, 8))
def test_every_file_lands_in_exactly_one_shard(durations: dict[str, Decimal], n: int) -> None:
    shards = plan_shards(durations, n)
    placed = [path for shard in shards for path in shard.files]
    assert sorted(placed) == sorted(durations)
    assert len(placed) == len(set(placed))
    assert [shard.index for shard in shards] == list(range(n))
    for shard in shards:
        assert shard.load_s == sum((durations[path] for path in shard.files), D(0))
    if durations:
        total = sum(durations.values(), D(0))
        assert max(shard.load_s for shard in shards) * n <= total + n * max(durations.values())
    reordered = dict(sorted(durations.items(), reverse=True))
    assert plan_shards(reordered, n) == shards


mib = st.integers(0, 4096)


@given(mib, mib, mib, st.integers(1, 2048), st.integers(0, 512))
def test_the_shard_count_stays_in_range_and_moves_the_right_way(
    memory_high: int, bench: int, twin: int, peak: int, more: int
) -> None:
    count = shard_count(memory_high * MIB, bench * MIB, twin * MIB, peak * MIB)
    assert MIN_SHARDS <= count <= MAX_SHARDS
    assert shard_count((memory_high + more) * MIB, bench * MIB, twin * MIB, peak * MIB) >= count
    assert shard_count(memory_high * MIB, (bench + more) * MIB, twin * MIB, peak * MIB) <= count
    assert shard_count(memory_high * MIB, bench * MIB, (twin + more) * MIB, peak * MIB) <= count
    assert shard_count(memory_high * MIB, bench * MIB, twin * MIB, (peak + more) * MIB) <= count


# ---------------------------------------------------------------------------------------------
# Evidence shortfalls never pass
# ---------------------------------------------------------------------------------------------

ids = st.frozensets(st.sampled_from(["t::a", "t::b", "t::c"]))
skips = st.dictionaries(st.sampled_from(["win", "net", "slow"]), st.integers(0, 4), max_size=3)


@st.composite
def suite_runs(draw: st.DrawFn) -> SuiteRun:
    failed = draw(ids)
    errors = draw(ids)
    flaky = draw(st.frozensets(st.sampled_from(sorted(failed | errors) or ["-"])))
    return SuiteRun(
        end=draw(st.sampled_from(RunEnd)),
        passed=draw(st.integers(0, 120)),
        failed=failed,
        errors=errors,
        skipped=draw(skips),
        serial_passed=flaky & (failed | errors),
    )


@given(suite_runs(), st.integers(0, 120), skips, st.integers(0, 10))
def test_the_strict_verdict_passes_exactly_when_every_condition_holds(
    run: SuiteRun, base_passed: int, base_skipped: dict[str, int], retirements: int
) -> None:
    verdict = strict_verdict(run, SuiteBase(base_passed, base_skipped), retirements=retirements)
    end, failed, errors, skipped, passed = (
        run.end,
        run.failed,
        run.errors,
        run.skipped,
        run.passed,
    )
    every_condition = (
        end is RunEnd.COMPLETE
        and not failed
        and not errors
        and all(count <= base_skipped.get(reason, 0) for reason, count in skipped.items())
        and passed >= base_passed - retirements
    )
    assert (verdict.outcome is Outcome.PASS) == every_condition
    if end is RunEnd.PAUSED:
        assert verdict.outcome is Outcome.VOID_PAUSED
    elif end is not RunEnd.COMPLETE:
        assert verdict.outcome is Outcome.INCONCLUSIVE


@given(
    st.integers(0, 40),
    st.sampled_from([ChangeClass.CORE, ChangeClass.CORE_PROCESS, ChangeClass.SERVICE]),
    st.decimals(min_value=0, max_value=100, places=1, allow_nan=False, allow_infinity=False),
    st.integers(0, 2000),
    st.booleans(),
    st.booleans(),
)
def test_an_exercise_or_evidence_shortfall_never_passes(
    runs: int,
    change_class: ChangeClass,
    window_h: Decimal,
    decision_points: int,
    no_bound: bool,
    no_functions: bool,
) -> None:
    exercise = {} if no_functions else {"f": runs, "g": 40}
    primary = PrimaryBound(D("0.2"), None if no_bound else D(0))
    evidence = shadow(
        change_class=change_class,
        window_h=window_h,
        decision_points=decision_points,
        primary=primary,
        exercise=exercise,
    )
    floor = 20 if change_class is ChangeClass.CORE else 1
    shortfall = no_functions or no_bound or decision_points == 0 or runs < floor
    outcome = shadow_verdict(evidence).outcome
    if shortfall:
        assert outcome is not Outcome.PASS
        if window_h >= 72:
            assert outcome in {Outcome.NOT_EXERCISED, Outcome.INCONCLUSIVE}
        else:
            assert outcome is Outcome.PENDING
    else:
        assert outcome is Outcome.PASS


@given(
    st.sampled_from(ProposalKind),
    st.decimals(min_value=0, max_value=48, places=1),
    st.integers(0, 6),
    st.integers(0, 60),
    st.integers(0, 14),
    st.integers(0, 3),
)
def test_a_canary_shortfall_never_passes(
    kind: ProposalKind,
    hours: Decimal,
    count: int,
    decisions: int,
    recon: int,
    full: int,
) -> None:
    evidence = canary(
        kind=kind,
        hours=hours,
        lifecycles=tuple(lifecycle() for _ in range(count)),
        risk_decisions=decisions,
        recon_passes=recon,
        recon_full_passes=min(full, recon),
    )
    counters = (kind is not ProposalKind.RISK_LOGIC or decisions >= 50) and (
        kind is not ProposalKind.RECON or (recon >= 12 and min(full, recon) >= 1)
    )
    complete = hours >= 1 and count >= drill_n(kind) and counters
    outcome = canary_verdict(evidence).outcome
    if complete:
        assert outcome is Outcome.PASS
    else:
        assert outcome is (Outcome.UNPROVEN if hours >= CANARY_UNPROVEN_H else Outcome.PENDING)


@given(st.integers(0, 400), st.decimals(min_value=0, max_value=40, places=1), st.booleans())
def test_a_gain_claim_short_of_its_n_never_passes(
    events: int, days: Decimal, significant: bool
) -> None:
    facts = ProbationFacts(GainClaim.MEASURED, days, events, Horizon(200, 21), significant)
    outcome = probation_verdict(facts).outcome
    if events < 200:
        assert outcome is not Outcome.PASS
        assert outcome in {Outcome.PENDING, Outcome.NO_GAIN}
    else:
        assert outcome is (Outcome.PASS if significant else Outcome.NO_GAIN)


# ---------------------------------------------------------------------------------------------
# Classes, score, measurability
# ---------------------------------------------------------------------------------------------


@given(st.sampled_from(ChangeClass), st.one_of(st.none(), st.sampled_from(ChangeClass)))
def test_the_claimed_class_never_lowers_the_computed_class(
    computed: ChangeClass, claimed: ChangeClass | None
) -> None:
    judged = judged_class(computed, claimed)
    assert class_rank(judged) >= class_rank(computed)
    assert judged is computed


unit = st.decimals(min_value=0, max_value=1, places=3)
cost = st.decimals(min_value=0, max_value=20, places=2)
days = st.decimals(min_value=0, max_value=60, places=1)
bump = st.decimals(min_value=0, max_value=5, places=2)


@given(unit, unit, unit, cost, cost, days, st.data())
def test_the_priority_score_is_monotone(
    p: Decimal,
    support: Decimal,
    measurability: Decimal,
    sessions: Decimal,
    build_hours: Decimal,
    waiting: Decimal,
    data: st.DataObject,
) -> None:
    sessions += D("0.01")
    base = {
        "p_success": p,
        "council_support": support,
        "measurability": measurability,
        "sessions": sessions,
        "build_hours": build_hours,
        "days_waiting": waiting,
    }
    score = priority_score(**base)
    for name in ("p_success", "council_support", "measurability"):
        raised = min(D(1), base[name] + data.draw(bump))
        assert priority_score(**base | {name: raised}) >= score
    assert priority_score(**base | {"days_waiting": waiting + data.draw(bump)}) >= score
    for name in ("sessions", "build_hours"):
        assert priority_score(**base | {name: base[name] + data.draw(bump)}) <= score


sigmas = st.decimals(min_value=D("0.001"), max_value=100, places=3)


@given(sigmas, sigmas, sigmas, st.booleans())
def test_measurability_grows_with_sigma_and_shrinks_with_the_mde(
    sigma: Decimal, mde: Decimal, more: Decimal, paired: bool
) -> None:
    n = measurability_n(sigma, mde, paired=paired)
    assert n >= 1
    assert measurability_n(sigma + more, mde, paired=paired) >= n
    assert measurability_n(sigma, mde + more, paired=paired) <= n
    assert measurability_n(sigma, mde, paired=True) <= measurability_n(sigma, mde, paired=False)


def test_the_modes_cover_every_kind() -> None:
    assert {ChangeMode.IDENTITY, ChangeMode.BEHAVIOUR} == set(ChangeMode)
