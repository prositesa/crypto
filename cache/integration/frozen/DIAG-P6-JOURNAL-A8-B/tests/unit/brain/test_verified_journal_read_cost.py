"""Non-qualifying before/after observation of already verified journal reads."""

import cProfile
import json
import platform
import time
from pathlib import Path

from tests.unit.brain import record_builders as old
from tests.unit.brain import test_budget as budgets
from tests.unit.brain import test_canary_verdict_journal as history_data
from trader.agent.brain.canary_history import CanaryHistory
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.providers_state import provider_state_digest
from trader.agent.brain.runtime import CoreInvocationProducer
from trader_domain.brain_records import AiDispatchRecord
from trader_domain.clock import ManualClock


def test_existing_verified_read_path_observation(tmp_path: Path) -> None:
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
        started = time.perf_counter_ns()
        profile.enable()
        history = CanaryHistory(journal)
        facts = history.snapshot()
        entries = producer._entries()
        profile.disable()
        elapsed = time.perf_counter_ns() - started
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
        print(  # noqa: T201 -- The non-qualifying metric is archived from native stdout.
            "P6-VERIFIED-JOURNAL-READ-OBSERVATION "
            + json.dumps(
                {
                    "machine": platform.machine(),
                    "python": platform.python_version(),
                    "rows": rows,
                    "records": len(entries),
                    "elapsed_ns": elapsed,
                    "codec_calls": counts,
                    "clock": "perf_counter_ns; ManualClock only creates deterministic input",
                    "financial_effects": False,
                    "qualifying": False,
                },
                sort_keys=True,
            )
        )
