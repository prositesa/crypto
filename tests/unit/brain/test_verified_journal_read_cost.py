"""Non-qualifying before/after observation of already verified journal reads."""

import cProfile
import json
import platform
import time
from pathlib import Path

import pytest

from tests.unit.brain import record_builders as old
from tests.unit.brain import test_budget as budgets
from tests.unit.brain import test_canary_verdict_journal as history_data
from trader.agent.brain.canary_history import CanaryHistory
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.providers_state import provider_state_digest
from trader.agent.brain.runtime import CoreInvocationProducer
from trader_domain.brain_records import AiDispatchRecord
from trader_domain.clock import ManualClock, SystemClock


def test_existing_verified_read_path_observation(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The setup really appends native records; profiling changes no producer."""
    clock = ManualClock(old.AT_NS)
    rows = 32
    with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as journal:
        for index in range(rows):
            dispatch = journal.append(budgets.debit(clock, index))
            assert type(dispatch.record) is AiDispatchRecord
            call = journal.append(history_data._call(dispatch.record, clock))
            journal.append(history_data._verdict(dispatch, call))
        before = journal.tip
        producer = CoreInvocationProducer(journal, clock)
        profile = cProfile.Profile()
        observation_clock = SystemClock()
        load_before = Path("/proc/loadavg").read_text(encoding="ascii").split()[:3]
        utc_before_ns = observation_clock.now_utc_ns()
        started = time.perf_counter_ns()
        profile.enable()
        history = CanaryHistory(journal)
        facts = history.snapshot()
        entries = producer._entries()
        profile.disable()
        elapsed = time.perf_counter_ns() - started
        utc_after_ns = observation_clock.now_utc_ns()
        load_after = Path("/proc/loadavg").read_text(encoding="ascii").split()[:3]
        counts = {"line": 0, "read_entry": 0, "verify_chain": 0}
        for observed in profile.getstats():
            code = observed.code
            name = getattr(code, "co_name", "")
            filename = getattr(code, "co_filename", "").replace("\\", "/")
            if filename.endswith("trader_domain/brain_records.py") and name in counts:
                counts[name] += observed.callcount
        assert len(facts) == rows
        assert entries == journal.replay()
        assert journal.tip == before
        observation = {
            "machine": platform.machine(),
            "python": platform.python_version(),
            "rows": rows,
            "records": len(entries),
            "elapsed_ns": elapsed,
            "utc_before_ns": utc_before_ns,
            "utc_after_ns": utc_after_ns,
            "load_before": load_before,
            "load_after": load_after,
            "codec_calls": counts,
            "clock": "perf_counter_ns; ManualClock only creates deterministic input",
            "financial_effects": False,
            "qualifying": False,
        }
        with capsys.disabled():
            print(  # noqa: T201 -- Archive this diagnostic metric even for a passing test.
                "P6-VERIFIED-JOURNAL-READ-OBSERVATION " + json.dumps(observation, sort_keys=True)
            )
