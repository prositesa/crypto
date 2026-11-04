"""Actual Safety/EJ deletion race; isolated test files and consent remain DATA.

Kernel reader is unchanged; Linux native execution is Root-owned.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import pytest

from tests.unit.service.test_safety_runtime import inputs as inputs  # noqa: PLC0414
from trader.sys.service import safety_runtime as safety
from trader_domain.exec_journal import SinkFailureError

if TYPE_CHECKING:
    from pathlib import Path

    from tests.unit.service.test_safety_runtime import Inputs
    from trader.execution.ejournal import EmergencyJournal


def test_existing_safety_never_recreates_current_journal_lost_after_preflight(
    inputs: Inputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings, store, directory = inputs
    first = safety.SafetyRuntime.provision_fresh(settings, store, directory)
    path = directory / (first.boot_id + ".ejl")
    first.close()
    original = safety.EmergencyJournal
    made: list[EmergencyJournal] = []
    opened: list[safety.SafetyRuntime] = []
    boundary: list[Path] = []

    def lose_after_preflight(*args: Any, **kwargs: Any) -> EmergencyJournal:
        path.unlink()
        boundary.append(path)
        actual = original(*args, **kwargs)
        made.append(actual)
        return actual

    monkeypatch.setattr(safety, "EmergencyJournal", lose_after_preflight)
    try:
        with pytest.raises((SinkFailureError, FileNotFoundError)):
            opened.append(safety.SafetyRuntime.open_existing(settings, store, directory))
        assert boundary == [path]
        assert not path.exists()
        assert store.core_writer.clock is store.clock
    finally:
        for owner in opened:
            owner.close()
        for actual in made:
            actual.close()
