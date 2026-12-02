"""Candidate workflow classifications; product test source is parsed, never imported."""

import ast
import runpy
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import cast

import pytest

ROOT = Path(__file__).resolve().parents[3]
FIXTURES = ROOT / "tests" / "fixtures" / "p12_workflow_guards"
GRID = "trader_domain.cost_table.BAND_EDGES_BPS"
CAPACITY = "trader_domain.replay_facts.MAX_BAR_CAPACITY"
RECORD_ALLOCATION = "trader_domain.lab_ledger.MAX_GRID_POINTS"
COST_IMPORTS = (
    "from decimal import Decimal\n"
    "from trader_domain.cost_table import BAND_EDGES_BPS\n"
    "D = Decimal\n"
)
GRID_PIN = (
    "def test_pin():\n"
    '    assert (D("5"),D("10"),D("25"),D("50"),D("100"),D("200")) == BAND_EDGES_BPS\n'
)
GRID_ORACLE = "def test_curve():\n    assert actual == BAND_EDGES_BPS\n"


@pytest.fixture(scope="module")
def oracle() -> Mapping[str, object]:
    path = FIXTURES / "self_oracle_guard.py.txt"
    source = path.read_text(encoding="utf-8")
    compile(source, str(path), "exec", dont_inherit=True)
    return runpy.run_path(str(path), run_name="p12_qualified_oracle_candidate")


def read_module(module: str) -> str | None:
    if not module or any(not part.isidentifier() for part in module.split(".")):
        return None
    parts = module.split(".")
    base = ROOT / "src" if parts[0].startswith("trader") else ROOT
    path = base.joinpath(*parts).with_suffix(".py")
    return path.read_text(encoding="utf-8") if path.is_file() else None


def scan(oracle: Mapping[str, object], source: str, *, added: set[int] | None = None) -> list[str]:
    compile(source, "controller-subject.py", "exec", dont_inherit=True)
    findings = cast("Callable[..., list[str]]", oracle["findings"])
    return findings(source, "controller-subject.py", added, read_module)


def replay_source(consumer: str, *, prefix: str = "", emitted: str = "BarClosed") -> str:
    return (
        "from trader_domain.replay_facts import MAX_BAR_CAPACITY\n"
        "from trader_domain.replay_events import BarClosed\n"
        "def test_input():\n"
        + "".join("    " + line + "\n" for line in prefix.splitlines())
        + "    def bars():\n"
        "        for index in range(MAX_BAR_CAPACITY):\n"
        f"            yield {emitted}(exchange_ns=0,available_ns=0,key=key,family=family,"
        'epoch_id="e",source_ref="fixture",seq=index,candle=candle)\n'
        + "".join("    " + line + "\n" for line in consumer.splitlines())
    )


def test_primary_existing_selfcheck(oracle: Mapping[str, object]) -> None:
    selfcheck = cast("Callable[[], int]", oracle["selfcheck"])
    assert selfcheck() > 0


@pytest.mark.parametrize(
    ("fixture", "reference"),
    [
        ("self_oracle_cost_a17.py.txt", GRID),
        ("self_oracle_replay_a17.py.txt", CAPACITY),
        ("self_oracle_origin_122e.py.txt", RECORD_ALLOCATION),
    ],
)
def test_actual_a17_inputs_and_independent_collected_pin_are_accepted(
    oracle: Mapping[str, object], fixture: str, reference: str
) -> None:
    source = (FIXTURES / fixture).read_text(encoding="utf-8")
    assert not [finding for finding in scan(oracle, source) if reference in finding]


def test_collected_decimal_grid_pin_applies_to_added_consumer_only(
    oracle: Mapping[str, object],
) -> None:
    source = COST_IMPORTS + GRID_PIN + GRID_ORACLE
    tree = ast.parse(source)
    consumer = next(
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "test_curve"
    )
    added = set(range(consumer.lineno, (consumer.end_lineno or consumer.lineno) + 1))
    assert scan(oracle, source, added=added) == []


@pytest.mark.parametrize(
    "source",
    [
        COST_IMPORTS + GRID_PIN + GRID_ORACLE,
        COST_IMPORTS.replace("D = Decimal", "D = Decimal\nAlias = D")
        + GRID_PIN.replace("D(", "Alias(")
        + GRID_ORACLE,
        "import decimal as numbers\n"
        "from trader_domain.cost_table import BAND_EDGES_BPS\n"
        + GRID_PIN.replace("D(", "numbers.Decimal(")
        + GRID_ORACLE,
    ],
)
def test_only_standard_unshadowed_finite_decimal_literals_credit_pins(
    oracle: Mapping[str, object], source: str
) -> None:
    assert scan(oracle, source) == []


@pytest.mark.parametrize(
    "source",
    [
        COST_IMPORTS + GRID_ORACLE,
        COST_IMPORTS + GRID_PIN.replace("test_pin", "helper_pin") + GRID_ORACLE,
        COST_IMPORTS + GRID_PIN.replace("test_pin()", "test_pin(D)") + GRID_ORACLE,
        COST_IMPORTS + "D = factory\n" + GRID_PIN + GRID_ORACLE,
        COST_IMPORTS + GRID_PIN.replace('D("5")', "D(BAND_EDGES_BPS[0])") + GRID_ORACLE,
        COST_IMPORTS + GRID_PIN.replace('D("5")', 'D("NaN")') + GRID_ORACLE,
        COST_IMPORTS + GRID_PIN.replace('D("5")', 'D("Infinity")') + GRID_ORACLE,
        COST_IMPORTS
        + GRID_PIN.replace("    assert ", "    if False:\n        assert ")
        + GRID_ORACLE,
        "import decimal as numbers\n"
        "from trader_domain.cost_table import BAND_EDGES_BPS\n"
        "numbers.Decimal = factory\n" + GRID_PIN.replace("D(", "numbers.Decimal(") + GRID_ORACLE,
    ],
)
def test_unpinned_dynamic_uncollected_or_shadowed_decimal_expectations_stay_red(
    oracle: Mapping[str, object], source: str
) -> None:
    assert any(GRID in finding for finding in scan(oracle, source))


def test_arithmetic_window_aliases_must_have_only_actual_input_uses(
    oracle: Mapping[str, object],
) -> None:
    prefix = (
        "from trader_domain.replay_facts import MAX_BAR_CAPACITY\n"
        "from scripts.deploy import example as subject\n"
        "def test_input():\n"
        "    start = now - MAX_BAR_CAPACITY * 60\n"
        "    opened = start + index * 60\n"
        "    actual = subject.read(start=start, open_time=opened, close_time=opened+60)\n"
    )
    assert scan(oracle, prefix) == []
    assert any(
        CAPACITY in finding for finding in scan(oracle, prefix + "    assert actual == opened\n")
    )


@pytest.mark.parametrize(
    "body",
    [
        "rows = [subject.MAX_FEE]",
        "expected = subject.MAX_FEE * 2\nassert actual == expected",
        "value = subject.MAX_FEE * 2",
        "value = subject.MAX_FEE * 2\ncopy = value\nassert actual == copy",
    ],
)
def test_bare_unpinned_limits_and_derived_expected_money_remain_rejected(
    oracle: Mapping[str, object], body: str
) -> None:
    source = "from scripts.deploy import example as subject\n" + body + "\n"
    assert scan(oracle, source)


@pytest.mark.parametrize(
    "values",
    ["[subject.MAX_FEE]", "[subject.MAX_FEE * 2]"],
)
def test_parametrized_expected_values_are_not_operation_inputs(
    oracle: Mapping[str, object], values: str
) -> None:
    source = (
        "import pytest\nfrom scripts.deploy import example as subject\n"
        f"@pytest.mark.parametrize('expected', {values})\n"
        "def test_value(expected):\n    assert actual == expected\n"
    )
    assert scan(oracle, source)


def test_only_direct_raw_generator_input_role_is_accepted(oracle: Mapping[str, object]) -> None:
    source = replay_source("actual = runner.replay((bars(),), ())")
    assert scan(oracle, source) == []


@pytest.mark.parametrize(
    "body",
    [
        "range = factory\nrows = range(MAX_BAR_CAPACITY)\n",
        "def test_input():\n    range = factory\n    rows = range(MAX_BAR_CAPACITY)\n",
        "def test_input(range):\n    rows = range(MAX_BAR_CAPACITY)\n",
    ],
)
def test_shadowed_range_spelling_still_reaches_the_sizing_context(
    oracle: Mapping[str, object], body: str
) -> None:
    source = "from trader_domain.replay_facts import MAX_BAR_CAPACITY\n" + body
    assert any(CAPACITY in finding for finding in scan(oracle, source))


@pytest.mark.parametrize(
    "source",
    [
        replay_source("assert actual == tuple(bars())"),
        replay_source("expected = tuple(bars())\nassert actual == expected"),
        replay_source("expected = len(bars())\nassert actual == expected"),
        replay_source("escaped = bars\nactual = runner.replay((escaped(),), ())"),
        replay_source("actual = runner.replay((bars(),), ())", prefix="range = factory"),
        "range = factory\n" + replay_source("actual = runner.replay((bars(),), ())"),
        replay_source("actual = runner.replay((bars(),), ())").replace(
            "    def bars():\n", "    def bars():\n        range = factory\n"
        ),
        replay_source("actual = runner.replay((bars(),), ())", prefix="BarClosed = factory"),
        replay_source("actual = runner.replay((bars(),), ())", emitted="make_bar"),
        replay_source("actual = runner.replay((bars(),), ())\nassert count == MAX_BAR_CAPACITY"),
        replay_source("bars = factory\nactual = runner.replay((bars(),), ())"),
    ],
)
def test_escaped_shadowed_or_expected_value_generator_use_stays_red(
    oracle: Mapping[str, object], source: str
) -> None:
    assert any(CAPACITY in finding for finding in scan(oracle, source))


@pytest.mark.parametrize(
    "shadow",
    ["range", "tuple", "ExperimentRecord", "TrialDelivery", "RunSeal", "LabRepository"],
)
def test_original_record_input_requires_unshadowed_real_constructors(
    oracle: Mapping[str, object], shadow: str
) -> None:
    source = (FIXTURES / "self_oracle_origin_122e.py.txt").read_text(encoding="utf-8")
    source = source.replace(
        "    original = delivery(registered.jobs[0])\n",
        f"    {shadow} = factory\n    original = delivery(registered.jobs[0])\n",
    )
    assert any(RECORD_ALLOCATION in finding for finding in scan(oracle, source))


@pytest.mark.parametrize(
    ("before", "after"),
    [
        (
            "    records = (*original.records, *extra)\n",
            "    escaped = extra\n    records = (*original.records, *extra)\n",
        ),
        (
            "    records = (*original.records, *extra)\n",
            "    assert fee == len(extra)\n    records = (*original.records, *extra)\n",
        ),
        (
            "    repository.register(registered)\n",
            "    expected = [*records]\n    repository.register(registered)\n",
        ),
        (
            "    repository.register(registered)\n",
            (
                "    pytest.mark.parametrize('expected', [len(records)])\n"
                "    repository.register(registered)\n"
            ),
        ),
        (
            "    repository.register(registered)\n",
            "    escaped = expanded\n    repository.register(registered)\n",
        ),
        (
            "    repository.register(registered)\n",
            "    repository.ingest = factory\n    repository.register(registered)\n",
        ),
        (
            "    repository.ingest(registered.batch_id, (expanded, outcomes()[1]))\n",
            (
                "    if False:\n"
                "        repository.ingest(registered.batch_id, (expanded, outcomes()[1]))\n"
            ),
        ),
        ("    assert restored.outcome == expanded\n", ""),
        ("def test_original_complete_envelope", "def helper_original_complete_envelope"),
        (
            "    original = delivery(registered.jobs[0])\n",
            "    original = delivery(registered.jobs[0])\n    original = factory()\n",
        ),
        (
            "sequence=len(original.records) + index,",
            "sequence=len(original.records) + index * 2,",
        ),
        (
            "    assert restored.outcome == expanded\n",
            "    assert restored.outcome == expanded\n    assert fee == MAX_GRID_POINTS\n",
        ),
    ],
)
def test_raw_record_allocation_cannot_escape_into_expected_values_or_a_fake_roundtrip(
    oracle: Mapping[str, object], before: str, after: str
) -> None:
    source = (FIXTURES / "self_oracle_origin_122e.py.txt").read_text(encoding="utf-8")
    assert before in source
    source = source.replace(before, after)
    assert any(RECORD_ALLOCATION in finding for finding in scan(oracle, source))
