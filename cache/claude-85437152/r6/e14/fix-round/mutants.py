"""Run the E14 fix-round mutants one at a time in Linux leg B; restore the file after each."""

import json
import pathlib
import subprocess
import sys

root = pathlib.Path(sys.argv[1])
evidence = pathlib.Path(sys.argv[2])
evidence.mkdir(parents=True, exist_ok=True)
TOOLS = "src/trader/execution/tools.py"
ENGINE = "src/trader/execution/engine.py"
MUTANTS = {
    "R11-no-stop-check-after-wait": (
        TOOLS,
        "            # A stop that arrived during the interval wait ends the schedule here.\n"
        "            stop = self._control.stop_reason()\n",
        "",
    ),
    "R-PRE-no-stop-check-before-send": (
        TOOLS,
        "        # A stop that arrived during the recheck still ends the schedule before any send.\n"
        "        stop = self._control.stop_reason()\n"
        "        if stop is not None:\n"
        "            return replace(run, end=stop)\n",
        "",
    ),
    "R19-live-slice-read-as-settled": (
        TOOLS,
        "if type(snapshot) is not VenueOrder or snapshot.status not in _TERMINAL_NATIVE:",
        "if type(snapshot) is not VenueOrder:",
    ),
    "R18-foreign-cid-accepted": (
        TOOLS,
        "        or result.snapshot.client_id != record.client_id\n",
        "",
    ),
    "R14a-query-fill-above-row-accepted": (
        TOOLS,
        "if record.quantity is None or snapshot.executed_quantity > record.quantity:",
        "if record.quantity is None:",
    ),
    "R14b-settle-fill-above-slice-accepted": (
        TOOLS,
        "if filled is None or filled < 0 or filled > quantity:",
        "if filled is None or filled < 0:",
    ),
    "M5-92-run-ignores-restore": (
        TOOLS,
        "        if [key for key, _ in restored.sent] != [slices[0].key]:",
        "        if False:",
    ),
    "SR-slice-row-above-approval": (
        TOOLS,
        "            or self.outstanding() + record.quantity > self._approved.quantity\n",
        "",
    ),
    "SR-not-sent-not-freed": (
        TOOLS,
        'if row.quantity is not None and self._journal.dispatch_state(row.key) != "NOT_SENT"',
        "if row.quantity is not None",
    ),
    "ENG-never-branches-to-twap": (
        ENGINE,
        "        if twap is None or not twap.applies(approved):\n            return planned, ()",
        "        if True:\n            return planned, ()",
    ),
    "ENG-slice-without-in-flight-flag": (
        ENGINE,
        "        self._submitted = True\n        twap = self._twap\n",
        "        twap = self._twap\n",
    ),
    "ENG-slice-skips-duplicate-check": (
        ENGINE,
        "        async with lock:\n"
        "            if self._journal.dispatch_state(key) is not None:\n"
        "                return ExecutionReport(\n"
        "                    key.intent_id, ExecStatus.DUPLICATE, code=RiskCode.DUPLICATE_INTENT\n"
        "                )\n"
        "            reservation = self._reservations.get(key.intent_id)",
        "        async with lock:\n            reservation = self._reservations.get(key.intent_id)",
    ),
}
selected = sys.argv[3:] or list(MUTANTS)
results = {}
for name in selected:
    path, old, new = MUTANTS[name]
    target = root / path
    original = target.read_bytes()
    text = original.decode("utf-8")
    if text.count(old) != 1:
        results[name] = "SITE-NOT-UNIQUE"
        continue
    target.write_bytes(text.replace(old, new, 1).encode("utf-8"))
    try:
        run = subprocess.run(
            [
                "C:/Python314/python.exe",
                "-I",
                "scripts/linux_gate.py",
                "pytest",
                "--leg",
                "B",
                "--",
                "tests/unit/execution/test_execution_tools.py",
                "-q",
            ],
            cwd=root,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
    finally:
        target.write_bytes(original)
    tail = run.stdout[-6000:]
    (evidence / f"mutant-{name}.txt").write_text(tail, encoding="utf-8")
    killed = "GREEN adhoc" not in run.stdout
    line = next(
        (item for item in run.stdout.splitlines() if item.startswith("LINUX-GATE-RESULT ")), ""
    )
    outcome = {}
    if line:
        report = json.loads(line.removeprefix("LINUX-GATE-RESULT "))
        outcome = report["steps"].get("pytest-B", {}).get("report", {}).get("outcomes", {})
    results[name] = {"killed": killed, "outcomes": outcome}
    print(name, results[name], flush=True)
(evidence / f"mutants-summary-{len(selected)}.json").write_text(json.dumps(results, indent=1), encoding="utf-8")
