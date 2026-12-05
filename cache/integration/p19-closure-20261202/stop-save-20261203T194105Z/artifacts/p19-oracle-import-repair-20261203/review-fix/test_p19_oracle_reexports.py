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
CANDIDATE_SHA256 = "5bdc7f907876c61820645ec6e66ea65072085f78ad432da9e200840b820f6253"
CONTROLS_SHA256 = "1c2fa811630df775348df90fff8f79a1228a88500a1d0c3a12a21b72732e9d06"


class ReexportCase(TypedDict):
    name: str
    modules: dict[str, str | None]
    test_source: str
    expected_candidate_red: bool
    expected_parent_red: NotRequired[bool]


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
    return findings(source, case["name"], read_module=case["modules"].get)


@pytest.mark.parametrize("case", CASES, ids=[case["name"] for case in CASES])
def test_single_binding_reexports_and_actual_mutation_boundaries(
    reexport_oracles: tuple[Mapping[str, object], Mapping[str, object]],
    case: ReexportCase,
) -> None:
    parent, candidate = reexport_oracles
    if "expected_parent_red" in case:
        assert bool(_scan(parent, case)) is case["expected_parent_red"]
    assert bool(_scan(candidate, case)) is case["expected_candidate_red"]
