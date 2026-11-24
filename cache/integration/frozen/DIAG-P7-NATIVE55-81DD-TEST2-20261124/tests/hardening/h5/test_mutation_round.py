"""P5 H5 mutation round: every row of the H5 table (rows/*.json), judged by its kind.

Owner document: .cache/p5-design/PLAN.md H5 (one line per mutation with its killing test) and
the kill rules of E2's clarification (~1179), applied by runner.py to every RUN row (and only
to RUN rows; the other kinds are checked as stated below, never credited by this module).

* RUN: the round (baseline GREEN, the exact mutant applied in a child process and proven by its
  applied marker, baseline GREEN again, target bytes unchanged) must say KILLED; any other
  verdict (SURVIVED, ZERO_CREDIT:<setup|collection|import|timeout|other>, BASELINE_RED,
  DISK_CHANGED) fails the row with that classification.
* IN_SUITE: only that the named tests/hardening mutation test exists (AST) and the project
  configuration collects it (a child ``--collect-only``). That test applies and kills the
  mutation itself through its own H1-H4 helper, which credits any AssertionError of its
  scenario and runs no after-baseline: those kills are the helper's evidence, not this round's.
* UNKNOWN: a reason in ``note`` and no payload; never run.
* EQUIVALENT: a retained payload whose anchor still occurs exactly once and changes the source,
  a reason in ``note`` and no killing node; never run and never credited.
"""

import ast
from collections.abc import Sequence
from pathlib import Path
from typing import Final

import pytest

from tests.hardening.h5.catalogue import (
    IN_SUITE_ROOT,
    PROJECT_ROOT,
    Kind,
    Row,
    load_catalogue,
    occurrences,
)
from tests.hardening.h5.runner import KILLED, collected, mutation_round, prepare

CATALOGUE: Final = load_catalogue()
_DEFINITIONS: Final = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)


def _row_id(row: Row) -> str:
    return row.row_id


def _defines(path: Path, names: Sequence[str]) -> bool:
    """Whether ``path`` defines the test ``names`` (``[Class, ...,] function``) at its level."""
    body: list[ast.stmt] = ast.parse(path.read_text(encoding="utf-8")).body
    for depth, name in enumerate(names):
        found = next(
            (node for node in body if isinstance(node, _DEFINITIONS) and node.name == name), None
        )
        if depth == len(names) - 1:
            return isinstance(found, ast.FunctionDef | ast.AsyncFunctionDef) and name.startswith(
                "test"
            )
        if not isinstance(found, ast.ClassDef):
            return False
        body = found.body
    return False


def test_the_table_holds_each_kind() -> None:
    assert {row.kind for row in CATALOGUE.rows} == set(Kind)


@pytest.mark.parametrize("row", CATALOGUE.of_kind(Kind.RUN), ids=_row_id)
def test_run_row_anchor_occurs_exactly_once_in_its_target(row: Row) -> None:
    mutant = prepare(row)
    source = Path(mutant.origin).read_bytes().decode("utf-8")
    assert row.anchor is not None
    assert occurrences(source, row.anchor) == 1
    assert mutant.mutated_sha256 != mutant.source_sha256


@pytest.mark.parametrize("row", CATALOGUE.of_kind(Kind.RUN), ids=_row_id)
def test_run_row_is_killed_in_the_call_phase(
    row: Row, tmp_path: Path, tmp_path_factory: pytest.TempPathFactory
) -> None:
    result = mutation_round(row, tmp_path, short_root=tmp_path_factory.getbasetemp())
    assert result.verdict == KILLED, result.describe()


@pytest.mark.parametrize("row", CATALOGUE.of_kind(Kind.IN_SUITE), ids=_row_id)
def test_in_suite_row_names_a_collected_hardening_mutation_test(
    row: Row, tmp_path: Path, tmp_path_factory: pytest.TempPathFactory
) -> None:
    for node in row.killing:
        path_text, _, address = node.partition("::")
        assert path_text.startswith(IN_SUITE_ROOT)
        path = PROJECT_ROOT / path_text
        assert path.is_file(), node
        assert _defines(path, address.split("[", 1)[0].split("::")), node
    status, lines = collected(
        row.killing, tmp_path / "collect", short_root=tmp_path_factory.getbasetemp()
    )
    assert status == 0, lines
    for node in row.killing:
        assert any(line == node or line.startswith(node + "[") for line in lines), (node, lines)


@pytest.mark.parametrize("row", CATALOGUE.of_kind(Kind.UNKNOWN), ids=_row_id)
def test_unknown_row_carries_its_reason_and_no_payload(row: Row) -> None:
    assert row.note is not None
    assert row.note.strip()
    assert row.anchor is None
    assert row.replacement is None
    assert row.killing == ()


@pytest.mark.parametrize("row", CATALOGUE.of_kind(Kind.EQUIVALENT), ids=_row_id)
def test_equivalent_row_keeps_an_exact_payload_and_names_no_killer(row: Row) -> None:
    assert row.note is not None
    assert row.note.strip()
    assert row.killing == ()
    mutant = prepare(row)
    source = Path(mutant.origin).read_bytes().decode("utf-8")
    assert row.anchor is not None
    assert occurrences(source, row.anchor) == 1
    assert mutant.mutated_sha256 != mutant.source_sha256
