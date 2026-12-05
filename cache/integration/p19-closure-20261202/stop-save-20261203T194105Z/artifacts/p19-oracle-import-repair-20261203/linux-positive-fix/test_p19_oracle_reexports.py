"""Finite absolute re-export controls for the one shared Oracle successor.

Source fixtures are never imported as product code. These controls are Linux-only
and remain UNRUN in the Windows development packet. The existing 359 controls
and original extracted-power case must run against this same candidate helper.
"""

from __future__ import annotations

import hashlib
import json
import runpy
from pathlib import Path
from typing import TYPE_CHECKING, NotRequired, TypedDict, cast

import pytest

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping


ROOT = Path(__file__).resolve().parents[3]
FIXTURES = ROOT / "tests" / "fixtures" / "p19_workflow_guards"
PARENT_SHA256 = "69232669e399a60df26188faa4f3efd6b22ca3c0aa69d21a4f59a93572f3b8bc"
CANDIDATE_SHA256 = "6dfb15de17d0234cca17895a53c3aa2cc608894fca56719666b501426a3cc9bb"
CONTROLS_SHA256 = "cc9d558a7c112996f7e2b7762ebad47553dba08a7a3fef4dcdc78438c6d9fd01"


class ReexportCase(TypedDict):
    name: str
    modules: dict[str, str | None]
    test_source: str
    expected_candidate_red: bool
    expected_parent_red: NotRequired[bool]
    strict_modules: NotRequired[bool]


def _load_guard(path: Path, expected: str) -> Mapping[str, object]:
    raw = path.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == expected
    compile(raw, str(path), "exec", dont_inherit=True)
    return runpy.run_path(str(path), run_name="p19_symbolic_reexport_oracle")


def _read_cases() -> list[ReexportCase]:
    raw = (FIXTURES / "reexport_controls.json").read_bytes()
    assert hashlib.sha256(raw).hexdigest() == CONTROLS_SHA256
    return cast("list[ReexportCase]", json.loads(raw))


CASES = _read_cases()


@pytest.fixture(scope="module")
def reexport_oracles() -> tuple[Mapping[str, object], Mapping[str, object]]:
    return (
        _load_guard(FIXTURES / "reexport_parent_guard.py.txt", PARENT_SHA256),
        _load_guard(FIXTURES / "candidate_guard.py.txt", CANDIDATE_SHA256),
    )


def _scan(oracle: Mapping[str, object], case: ReexportCase) -> list[str]:
    source = case["test_source"]
    compile(source, case["name"], "exec", dont_inherit=True)
    findings = cast("Callable[..., list[str]]", oracle["findings"])

    def read_module(name: str) -> str | None:
        if case.get("strict_modules", False):
            assert name in case["modules"], f"unresolved frozen module key: {name}"
        return case["modules"].get(name)

    return findings(source, case["name"], read_module=read_module)


@pytest.mark.parametrize("case", CASES, ids=[case["name"] for case in CASES])
def test_single_binding_reexports_and_actual_mutation_boundaries(
    reexport_oracles: tuple[Mapping[str, object], Mapping[str, object]],
    case: ReexportCase,
) -> None:
    parent, candidate = reexport_oracles
    if "expected_parent_red" in case:
        assert bool(_scan(parent, case)) is case["expected_parent_red"]
    assert bool(_scan(candidate, case)) is case["expected_candidate_red"]
