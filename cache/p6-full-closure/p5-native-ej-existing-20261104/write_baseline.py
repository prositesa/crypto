from pathlib import Path
import hashlib
import json

out = Path('C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/p5-native-ej-existing-20261104')
work = Path('C:/Users/NSDAA/.codex/worktrees/p5-audit-close/CRYPTO')
baseline = out / 'baseline-v1'
baseline.mkdir()
source = '''"""Actual Safety/EJ deletion race; isolated test files and consent remain DATA.

Kernel reader is unchanged; Linux native execution is Root-owned.
"""

from pathlib import Path
from typing import Any

import pytest

from tests.unit.service.test_safety_runtime import Inputs
from tests.unit.service.test_safety_runtime import inputs as inputs  # noqa: PLC0414
from trader.execution.ejournal import EmergencyJournal
from trader.sys.service import safety_runtime as safety
from trader_domain.exec_journal import SinkFailureError


def test_existing_safety_never_recreates_current_journal_lost_after_preflight(
    inputs: Inputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings, store, directory = inputs
    first = safety.SafetyRuntime.provision_fresh(settings, store, directory)
    path = directory / (first.boot_id + ".ejl")
    first.close()
    original = safety.EmergencyJournal
    made: list[EmergencyJournal] = []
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
            safety.SafetyRuntime.open_existing(settings, store, directory)
        assert boundary == [path]
        assert not path.exists()
        assert store.core_writer.clock is store.clock
    finally:
        for actual in made:
            actual.close()
'''
path = baseline / 'test_safety_existing_race.py'
path.write_text(source, encoding='utf-8')
pins = {name: hashlib.sha256((work / name).read_bytes()).hexdigest() for name in (
    'src/trader/execution/ejournal.py', 'src/trader/sys/service/safety_runtime.py',
    'src/trader/sys/service/control_fallback_files.py', 'tests/unit/service/test_safety_runtime.py',
    'pyproject.toml', 'requirements.lock', 'requirements-dev.lock',
)}
ready = {'state': 'BASELINE_SOURCE_READY_UNRUN', 'test_file': str(path), 'sha256': hashlib.sha256(path.read_bytes()).hexdigest(), 'selector': 'test_safety_existing_race.py::test_existing_safety_never_recreates_current_journal_lost_after_preflight', 'pins': pins, 'expected_old_failure': 'DID NOT RAISE after real current-boot EJ disappears after Safety preflight; real normal constructor silently recreates', 'kernel_guard_unchanged': True, 'native_run': False, 'source_edits': False}
(baseline / 'SOURCE_READY.json').write_text(json.dumps(ready, indent=2) + '\n', encoding='utf-8')
print(json.dumps(ready))
