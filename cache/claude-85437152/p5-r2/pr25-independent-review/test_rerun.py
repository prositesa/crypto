# ruff: noqa: INP001, S603, T201
"""Rerun of mutants whose first verdict came only from the AF_UNIX path-length artefact."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

_SPEC = importlib.util.spec_from_file_location(
    "_mut6_driver", Path(__file__).with_name("test_mutants.py")
)
assert _SPEC is not None and _SPEC.loader is not None
driver = importlib.util.module_from_spec(_SPEC)
sys.modules["_mut6_driver"] = driver
_SPEC.loader.exec_module(driver)

RERUN = {"D1", "D9", "D13", "E4"}
SUBSET = [row for row in driver.MUTANTS if row[0].split("-")[0] in RERUN]


@pytest.mark.parametrize("mutant", SUBSET, ids=[row[0] for row in SUBSET])
def test_rerun_mutant_is_killed(mutant: tuple[str, str, str, str]) -> None:
    driver.test_mutant_is_killed(mutant)
