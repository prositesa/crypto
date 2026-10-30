"""Independent review mutation driver for E11-b (dc469608e), never committed.

Runs inside the linux_gate container on its private /work snapshot: each mutant rewrites one
source file there, runs the named tests in a fresh interpreter (-x), restores the original bytes
and asserts the restore is byte-exact.
"""

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
X = "tests/unit/execution/"
PRE = X + "test_engine_preconditions.py"
CP = X + "test_crash_points.py"
RC = X + "test_rc_ft.py"
DP = X + "test_dispatch_properties.py"
EN = X + "test_engine.py"
IN = X + "test_intake.py"
OW = X + "test_ownership_supplier.py"
TI = "tests/unit/bus/test_timers.py"
J4 = "tests/unit/store/test_e4_journal.py"
ENGINE = "src/trader/execution/engine.py"
INTAKE = "src/trader/execution/intake.py"
TIMERS = "src/trader/bus/timers.py"
JOURNAL = "src/trader/store/journal_db.py"
ALL_ENGINE = (PRE, CP, RC, DP, EN)

MUTANTS: list[tuple[str, str, str, str, tuple[str, ...]]] = [
    (
        "R01 resume purpose filter dropped",
        ENGINE,
        "            if key.purpose is not DispatchPurpose.PRIMARY:\n                continue\n",
        "",
        ALL_ENGINE,
    ),
    (
        "R02 resume reduce-only filter dropped (Guard rows O2-published)",
        ENGINE,
        "                or record.reduce_only\n",
        "",
        ALL_ENGINE,
    ),
    (
        "R03 resume safety_exit filter dropped",
        ENGINE,
        "                or record.safety_exit\n",
        "",
        ALL_ENGINE,
    ),
    (
        "R04 resume kind filter dropped (ALGO rows)",
        ENGINE,
        "                or record.kind is not JournalOrderKind.ORDER\n",
        "",
        ALL_ENGINE,
    ),
    (
        "R05 resume journal_source filter dropped (EJ rows)",
        ENGINE,
        '                or record.journal_source != "DB"\n',
        "",
        ALL_ENGINE,
    ),
    (
        "R06 resume no longer reports SENT rows UNKNOWN_OUTCOME",
        ENGINE,
        '                elif state == "SENT":\n                    reports.append(self._unknown(record))\n',
        "",
        ALL_ENGINE,
    ),
    (
        "P07 occupancy native-type guard dropped",
        ENGINE,
        "        if type(occupancy) is not OccupiedInstruments:\n"
        '            raise ExecEngineError("EXEC_OCCUPANCY_REFUSED")\n',
        "",
        ALL_ENGINE,
    ),
    (
        "P08 a refused recheck (approval None) falls through to the admission",
        ENGINE,
        "    if answer is None or answer.approval is None:",
        "    if answer is None:",
        ALL_ENGINE,
    ),
    (
        "S09 per-instrument lock is a fresh lock per submit",
        ENGINE,
        "        lock = self._locks.setdefault(InstrumentKey(intent.venue, intent.symbol), "
        "asyncio.Lock())",
        "        lock = asyncio.Lock()",
        ALL_ENGINE,
    ),
    (
        "S10 preconditions/recheck run before the duplicate pre-check",
        ENGINE,
        "            if self._journal.dispatch_state(key) is not None:\n"
        "                return ExecutionReport(\n"
        "                    key.intent_id, ExecStatus.DUPLICATE, code=RiskCode.DUPLICATE_INTENT\n"
        "                )\n"
        "            rechecked = await self._preconditions(intent)\n"
        "            if isinstance(rechecked, RiskCode):\n"
        "                return ExecutionReport(key.intent_id, ExecStatus.REFUSED, code=rechecked)\n",
        "            rechecked = await self._preconditions(intent)\n"
        "            if isinstance(rechecked, RiskCode):\n"
        "                return ExecutionReport(key.intent_id, ExecStatus.REFUSED, code=rechecked)\n"
        "            if self._journal.dispatch_state(key) is not None:\n"
        "                return ExecutionReport(\n"
        "                    key.intent_id, ExecStatus.DUPLICATE, code=RiskCode.DUPLICATE_INTENT\n"
        "                )\n",
        ALL_ENGINE,
    ),
    (
        "I11 intake.latest returns another request's answer under the same intent id",
        INTAKE,
        "        if record.intent != intent:\n"
        "            return IntakeResult(intent, refusal=RiskCode.DUPLICATE_INTENT, replayed=True)\n"
        "        return record.result",
        "        return record.result",
        (IN, PRE, OW, CP, RC, DP),
    ),
    (
        "T12 a timer due exactly now does not fire",
        TIMERS,
        "            if not heap or heap[0][0] > now:",
        "            if not heap or heap[0][0] >= now:",
        (TI,),
    ),
    (
        "T13 equal deadlines fire in reverse arm order",
        TIMERS,
        "        self._live[name] = (deadline_ns, self._sequence)\n"
        "        heapq.heappush(self._heap, (deadline_ns, self._sequence, name))",
        "        self._live[name] = (deadline_ns, -self._sequence)\n"
        "        heapq.heappush(self._heap, (deadline_ns, -self._sequence, name))",
        (TI,),
    ),
    (
        "T14 next_deadline_ns reports a stale (cancelled or re-armed) deadline",
        TIMERS,
        "        self._drop_stale()\n        return self._heap[0][0] if self._heap else None",
        "        return self._heap[0][0] if self._heap else None",
        (TI,),
    ),
    (
        "T15 deadline 0 refused",
        TIMERS,
        "        if type(deadline_ns) is not int or deadline_ns < 0:",
        "        if type(deadline_ns) is not int or deadline_ns <= 0:",
        (TI,),
    ),
    (
        "T16 a rewound monotonic clock accepted",
        TIMERS,
        "        if value < self._last_ns:\n"
        '            raise TimersError("TIMERS_CLOCK_REWOUND")\n',
        "",
        (TI,),
    ),
    (
        "J17 DbJournal.record never finds the committed row",
        JOURNAL,
        "            return None if row is None else _record(row)\n\n        return self._io(read)\n\n"
        "    def note_pending(",
        "            return None\n\n        return self._io(read)\n\n    def note_pending(",
        (CP, RC, J4),
    ),
]


def _run(tests: tuple[str, ...], basetemp: Path) -> tuple[int, str]:
    command = [
        sys.executable,
        "-m",
        "pytest",
        "-q",
        "-x",
        "-p",
        "no:cacheprovider",
        "--tb=line",
        f"--basetemp={basetemp}",
        *tests,
    ]
    done = subprocess.run(  # noqa: S603 - fixed local interpreter and test paths
        command,
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=1200,
        check=False,
        env={**os.environ, "COLUMNS": "400"},
    )
    lines = [line for line in done.stdout.splitlines() if line.strip()]
    tail = [line for line in lines if line.startswith(("FAILED", "ERROR", "E "))][:3]
    tail += [line for line in lines if " passed" in line or " failed" in line][-1:]
    return done.returncode, " | ".join(tail)[:900]


def test_mutants(tmp_path: Path) -> None:
    results = []
    for index, (name, relative, old, new, tests) in enumerate(MUTANTS):
        path = ROOT / relative
        original = path.read_bytes()
        text = original.decode("utf-8")
        assert text.count(old) == 1, f"{name}: anchor count {text.count(old)}"
        try:
            path.write_bytes(text.replace(old, new, 1).encode("utf-8"))
            code, tail = _run(tests, tmp_path / f"m{index:02d}")
        finally:
            path.write_bytes(original)
        assert path.read_bytes() == original
        verdict = "SURVIVED" if code == 0 else "KILLED"
        results.append({"mutant": name, "rc": code, "verdict": verdict, "evidence": tail})
        print(f"MUTANT {verdict} rc={code} {name} :: {tail}", flush=True)
    killed = sum(item["verdict"] == "KILLED" for item in results)
    print("MUTATION-SUMMARY " + json.dumps({"killed": killed, "total": len(results)}), flush=True)
    print("MUTATION-RESULTS " + json.dumps(results), flush=True)
