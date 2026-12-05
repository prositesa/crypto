"""MV23 restart read at production size, on a real clock (AGENTS.md section 4, test authoring
rule (3); independent review of 519f37da, finding "journal reads grow with the whole audit_log").

``SqliteJournal`` is trader.store.audit_db.AuditLog's read path on SQLite: the same audit_log
columns that matter (seq, action, payload_json), the same unindexed
``substr(action,1,?)=? ORDER BY seq`` scan of ``rows_with_prefix`` and the same strict JSON load
(canonical_json.loads_strict, risk_records.plain_object). The table holds 200 000 unrelated audit
rows, 2 000 DONE pairs and one OPEN pair. The coordinator runs on SystemClock and the elapsed time
is read from SystemClock's monotonic clock.

What it pins: ``restore`` reads the journal ONCE and folds only the OPEN pair; a new ``open`` reads
nothing (duplicates are judged in memory); a duplicate of a DONE pair costs one targeted read and
sends nothing. The earlier code scanned the whole table once per pair (N + 1 scans at restore and
one more per ``open``).
"""

import asyncio
import json
import sqlite3
from collections.abc import Iterable, Mapping
from typing import Final

from tests.unit.execution.two_leg_support import (
    NS_PER_S,
    OKX_BTC,
    ClockWaiter,
    Rig,
    carry_plan,
    rig,
)
from trader.execution.two_leg import ExecKeys, PairPhase, PairPlan, TwoLegCoordinator
from trader_domain.canonical_json import loads_strict
from trader_domain.clock import SystemClock
from trader_domain.risk_records import plain_object
from trader_domain.venues import VenueId

UNRELATED_ROWS: Final = 200_000
DONE_PAIRS: Final = 2_000
BUDGET_NS: Final = 5 * NS_PER_S
"""The bound of this restart read (restore plus two opens) on the gate legs, about five times
what it takes on the laptop (0.9 s: one scan of the table and the strict load of the pairs' rows);
the replaced N + 1 scans (one per pair, 2 001 here) took many minutes."""


class SqliteJournal:
    """AuditLog's read path on SQLite (see the module docstring); ``scans`` counts reads."""

    def __init__(self) -> None:
        self.db = sqlite3.connect(":memory:")
        self.db.execute(
            "CREATE TABLE audit_log (seq INTEGER PRIMARY KEY, action TEXT NOT NULL, "
            "payload_json TEXT NOT NULL)"
        )
        self.scans = 0

    def extend(self, rows: Iterable[tuple[str, str]]) -> None:
        self.db.executemany("INSERT INTO audit_log(action, payload_json) VALUES (?, ?)", rows)

    def append(self, action: str, payload: Mapping[str, object]) -> None:
        self.extend([(action, json.dumps(payload, sort_keys=True, separators=(",", ":")))])

    def rows_with_prefix(self, prefix: str) -> tuple[tuple[str, Mapping[str, object]], ...]:
        assert prefix.endswith(".")
        self.scans += 1
        rows = self.db.execute(
            "SELECT action,payload_json FROM audit_log WHERE substr(action,1,?)=? ORDER BY seq",
            (len(prefix), prefix),
        ).fetchall()
        return tuple(
            (action, plain_object(loads_strict(payload.encode("ascii"))))
            for action, payload in rows
        )


def _rows_of(r: Rig, plan: PairPlan, *, done: bool) -> list[tuple[str, str]]:
    """The journal rows of one real pair: OPEN, or DONE after a coupled exit."""
    coordinator = r.coordinator()

    async def run() -> None:
        await coordinator.restore()
        await coordinator.open(plan)
        if done:
            r.venues[VenueId.OKX].adl(OKX_BTC, "1")
            report = await coordinator.poll(plan.trade_ref)
            assert report.phase is PairPhase.DONE

    asyncio.run(run())
    return list(r.journal.rows)


def _unrelated() -> Iterable[tuple[str, str]]:
    for number in range(UNRELATED_ROWS):
        payload = {"v": 1, "number": number, "note": "control state written by another task"}
        yield f"control.state.{number % 97}", json.dumps(payload, sort_keys=True)


def test_restore_reads_a_production_sized_audit_table_once() -> None:
    template = _rows_of(rig(), carry_plan(trade_ref="done-0"), done=True)
    live_rig = rig()
    live = _rows_of(live_rig, carry_plan(trade_ref="live-1"), done=False)
    journal = SqliteJournal()
    try:
        journal.extend(_unrelated())
        for number in range(DONE_PAIRS):
            name = f"done-{number}"
            journal.extend(
                (action.replace("done-0", name), text.replace("done-0", name))
                for action, text in template
            )
        journal.extend(live)
        calls = len(live_rig.all_calls())
        clock = SystemClock()
        coordinator = TwoLegCoordinator(
            venues=dict(live_rig.venues),
            journal=journal,
            clock=clock,
            waiter=ClockWaiter(live_rig.clock),
            authority=live_rig.authority,
            review=live_rig.review,
            alerts=live_rig.alerts,
            exec_keys=ExecKeys(),
        )
        started = clock.monotonic_ns()
        reports = asyncio.run(coordinator.restore())
        assert [report.trade_ref for report in reports] == ["live-1"]
        assert reports[0].phase is PairPhase.OPEN
        assert journal.scans == 1
        assert len(live_rig.all_calls()) == calls  # the OPEN pair's restart sends nothing
        fresh = asyncio.run(coordinator.open(carry_plan(trade_ref="fresh-1")))
        assert fresh.phase is PairPhase.OPEN
        assert journal.scans == 1  # a new pair is judged against memory, not the table
        calls = len(live_rig.all_calls())
        duplicate = asyncio.run(coordinator.open(carry_plan(trade_ref=f"done-{DONE_PAIRS - 1}")))
        assert duplicate.phase is PairPhase.DONE
        assert journal.scans == 2  # one targeted read for a DONE pair asked for again
        assert len(live_rig.all_calls()) == calls
        assert clock.monotonic_ns() - started < BUDGET_NS
    finally:
        journal.db.close()
