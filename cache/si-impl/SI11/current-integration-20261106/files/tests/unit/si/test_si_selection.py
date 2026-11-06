"""J2 test selection on a fixture graph (si-design 4.11 J2; task SI11, mutation "the ALWAYS set
dropped")."""

from decimal import Context, Decimal, localcontext
from typing import Final

import pytest

from trader_domain.si_selection import (
    DEFAULT_ALWAYS,
    DEFAULT_TRIGGERS,
    FULL_SHARE_LIMIT,
    ChangeKind,
    FullReason,
    ImportGraph,
    Trigger,
    TriggerMatch,
    select_tests,
)

A: Final = "src/trader_domain/a.py"
B: Final = "src/trader_domain/b.py"
C: Final = "src/trader_domain/c.py"
X: Final = "src/trader/x.py"
BIG: Final = "src/trader/big.py"
TABLE: Final = "src/trader/data/table.toml"
HELPERS: Final = "tests/unit/t_helpers.py"
TEST_X: Final = "tests/unit/test_x.py"
TEST_B: Final = "tests/unit/test_b.py"
TEST_C: Final = "tests/unit/test_c.py"
TEST_BIG: Final = "tests/unit/test_big.py"
TEST_ARCH: Final = "tests/architecture/test_arch.py"
TEST_SCAFFOLD: Final = "tests/unit/scaffold/test_scaffold.py"
ALWAYS_FILES: Final = frozenset({TEST_ARCH, TEST_SCAFFOLD})

GRAPH: Final = ImportGraph(
    edges={
        B: frozenset({A}),
        X: frozenset({B, TABLE}),
        HELPERS: frozenset({X}),
        TEST_X: frozenset({HELPERS}),
        TEST_B: frozenset({B}),
        TEST_C: frozenset({C}),
        TEST_BIG: frozenset({BIG}),
    },
    tests={TEST_X: 4, TEST_B: 3, TEST_C: 2, TEST_ARCH: 1, TEST_SCAFFOLD: 1, TEST_BIG: 30},
)
EVERY_TEST: Final = frozenset(GRAPH.tests)


def share_of(numerator: int, denominator: int) -> Decimal:
    """The share as select_tests computes it (34 significant digits)."""
    with localcontext(Context(prec=34)):
        return Decimal(numerator) / denominator


def chosen(changes: dict[str, ChangeKind]) -> frozenset[str]:
    selection = select_tests(GRAPH, changes)
    assert not selection.full
    return selection.tests


def test_the_defaults_are_the_plans_lists() -> None:
    assert DEFAULT_ALWAYS == (
        "tests/architecture/",
        "tests/security/",
        "tests/safebox/",
        "tests/invariants/",
        "tests/unit/scaffold/",
    )
    assert Decimal("0.60") == FULL_SHARE_LIMIT
    assert len(DEFAULT_TRIGGERS) == 8


def test_no_change_still_selects_the_always_set() -> None:
    selection = select_tests(GRAPH, {})
    assert selection.tests == ALWAYS_FILES
    assert not selection.full
    assert selection.reasons == ()
    assert selection.share == share_of(2, 41)


def test_a_change_selects_every_test_whose_closure_reaches_it() -> None:
    assert chosen({A: ChangeKind.MODIFIED}) == ALWAYS_FILES | {TEST_X, TEST_B}
    assert chosen({X: ChangeKind.MODIFIED}) == ALWAYS_FILES | {TEST_X}
    assert chosen({C: ChangeKind.MODIFIED}) == ALWAYS_FILES | {TEST_C}


def test_a_data_path_and_a_test_helper_are_followed() -> None:
    assert chosen({TABLE: ChangeKind.MODIFIED}) == ALWAYS_FILES | {TEST_X}
    assert chosen({HELPERS: ChangeKind.MODIFIED}) == ALWAYS_FILES | {TEST_X}


def test_a_changed_test_file_is_selected() -> None:
    assert chosen({TEST_C: ChangeKind.MODIFIED}) == ALWAYS_FILES | {TEST_C}
    assert chosen({TEST_C: ChangeKind.ADDED}) == ALWAYS_FILES | {TEST_C}


def test_an_unknown_path_selects_only_the_always_set() -> None:
    assert chosen({"docs/notes.md": ChangeKind.MODIFIED}) == ALWAYS_FILES
    assert chosen({"src/trader/new_module.py": ChangeKind.ADDED}) == ALWAYS_FILES


def test_an_exact_always_entry_is_one_file() -> None:
    selection = select_tests(GRAPH, {}, always=(TEST_C,))
    assert selection.tests == frozenset({TEST_C})
    assert select_tests(GRAPH, {}, always=()).tests == frozenset()


@pytest.mark.parametrize(
    "path",
    [
        "pyproject.toml",
        "requirements.lock",
        "deps/locks/safebox.lock",
        "deps/README.md",
        "conftest.py",
        "tests/unit/conftest.py",
        "scripts/linux_gate.py",
        "tests/architecture/rules/scope.py",
        "src/trader_domain/clock.py",
        "src/trader_domain/canonical_json.py",
    ],
)
def test_each_trigger_runs_the_full_suite(path: str) -> None:
    selection = select_tests(GRAPH, {path: ChangeKind.MODIFIED})
    assert selection.full
    assert selection.reasons == (FullReason.TRIGGER,)
    assert selection.tests == EVERY_TEST


@pytest.mark.parametrize(
    "path",
    [
        "pyproject.toml.bak",
        "src/trader_domain/clock_plan.py",
        "tests/architecture/test_tripwires.py",
        "scripts/linux_gate.py.orig",
        "src/deps/x.py",
        "tests/unit/my_conftest.py",
    ],
)
def test_a_near_miss_is_no_trigger(path: str) -> None:
    assert not select_tests(GRAPH, {path: ChangeKind.MODIFIED}).full


def test_without_triggers_pyproject_is_an_ordinary_path() -> None:
    selection = select_tests(GRAPH, {"pyproject.toml": ChangeKind.MODIFIED}, triggers=())
    assert not selection.full


def test_deleting_a_module_runs_the_full_suite_and_deleting_data_does_not() -> None:
    selection = select_tests(GRAPH, {C: ChangeKind.DELETED})
    assert selection.full
    assert selection.reasons == (FullReason.DELETED_MODULE,)
    assert selection.tests == EVERY_TEST
    data = select_tests(GRAPH, {TABLE: ChangeKind.DELETED})
    assert not data.full
    assert data.tests == ALWAYS_FILES | {TEST_X}


def test_a_selection_above_60_percent_runs_the_full_suite() -> None:
    selection = select_tests(GRAPH, {BIG: ChangeKind.MODIFIED})
    assert selection.full
    assert selection.reasons == (FullReason.SHARE_ABOVE_LIMIT,)
    assert selection.share == share_of(32, 41)
    assert selection.tests == EVERY_TEST


def test_exactly_60_percent_is_not_above_the_limit() -> None:
    graph = ImportGraph(
        edges={"tests/test_p.py": frozenset({"src/p.py"})},
        tests={"tests/test_p.py": 3, "tests/test_q.py": 2},
    )
    selection = select_tests(graph, {"src/p.py": ChangeKind.MODIFIED}, always=())
    assert selection.share == Decimal("0.6")
    assert not selection.full
    heavier = ImportGraph(edges=graph.edges, tests={"tests/test_p.py": 61, "tests/test_q.py": 39})
    assert select_tests(heavier, {"src/p.py": ChangeKind.MODIFIED}, always=()).full


def test_every_reason_is_listed_in_order() -> None:
    selection = select_tests(GRAPH, {C: ChangeKind.DELETED, "pyproject.toml": ChangeKind.MODIFIED})
    assert selection.reasons == (FullReason.TRIGGER, FullReason.DELETED_MODULE)


def test_an_empty_graph_selects_nothing() -> None:
    selection = select_tests(ImportGraph(edges={}, tests={}), {A: ChangeKind.MODIFIED})
    assert selection.tests == frozenset()
    assert selection.share == 0
    assert not selection.full


def test_the_graph_is_copied_at_construction() -> None:
    tests = {TEST_X: 1}
    graph = ImportGraph(edges={}, tests=tests)
    tests[TEST_B] = 1
    assert set(graph.tests) == {TEST_X}


@pytest.mark.parametrize(
    "path",
    ["", "/abs/x.py", "a\\b.py", "a/../b.py", "./a.py", "C:/x.py", "a//b.py", "a/b/", ".."],
)
def test_a_malformed_changed_path_is_refused(path: str) -> None:
    with pytest.raises(ValueError, match=r"path|names a file"):
        select_tests(GRAPH, {path: ChangeKind.MODIFIED})


def test_inputs_are_typed() -> None:
    with pytest.raises(TypeError):
        select_tests(GRAPH, {A: "MODIFIED"})  # type: ignore[dict-item]
    with pytest.raises(TypeError):
        select_tests(GRAPH, {A: ChangeKind.MODIFIED}, always=["tests/"])  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        select_tests(GRAPH, {A: ChangeKind.MODIFIED}, triggers=("pyproject.toml",))  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        select_tests({}, {})  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        ImportGraph(edges={A: {B}}, tests={})  # type: ignore[dict-item]
    with pytest.raises(ValueError, match="whole number"):
        ImportGraph(edges={}, tests={TEST_X: -1})
    with pytest.raises(ValueError, match="path"):
        select_tests(GRAPH, {}, always=("/tests/",))


@pytest.mark.parametrize(
    ("match", "pattern"),
    [
        (TriggerMatch.PREFIX, "deps"),
        (TriggerMatch.BASENAME, "tests/conftest.py"),
        (TriggerMatch.SUFFIX, "a/.lock"),
        (TriggerMatch.EXACT, "deps/"),
        (TriggerMatch.EXACT, ""),
    ],
)
def test_a_malformed_trigger_is_refused(match: TriggerMatch, pattern: str) -> None:
    with pytest.raises(ValueError):  # noqa: PT011 - each case breaks a different rule
        Trigger(match, pattern)
