"""E14 mutation run (container side, inside the gate's scratch copy): apply, test, restore."""

import json
import subprocess
import sys
from pathlib import Path

TESTS = ["tests/unit/execution/test_execution_tools.py", "tests/unit/execution/test_plan.py"]
PLAN = "src/trader_domain/exec_plan.py"
TOOLS = "src/trader/execution/tools.py"
MUTANTS = [
    (
        "M5-91a cap not applied (exec_plan BUY price drops the cap)",
        PLAN,
        "        price = min(cap, upper, worst)\n",
        "        price = min(upper, worst)\n",
    ),
    (
        "M5-91b cap not applied (tools.check_entry_cap skips the cap)",
        TOOLS,
        "        beyond = price > cap or price > upper or best > cap\n",
        "        beyond = price > upper\n",
    ),
    (
        "M5-92 TWAP crash re-sends a slice (run ignores restore_twap)",
        TOOLS,
        "        restored = restore_twap(self._journal, approved)\n",
        "        restored = None\n",
    ),
    (
        "M5-93 failover resends on the backup connection (SENT read as NEVER_SENT)",
        TOOLS,
        '    if state == "SENT":\n        return FailoverAction.QUERY\n',
        '    if state == "SENT":\n        return FailoverAction.NEVER_SENT\n',
    ),
    (
        "M5-94 GTX coerced (planned as a taker IOC)",
        PLAN,
        "            return Tif.GTX, None, facts.now_mono_ns + facts.gtx_ttl_s * _NS\n",
        "            return Tif.IOC, None, None\n",
    ),
    (
        "M5-E14-CLOSE the cap applied to an emergency close (cap_applies for every order)",
        TOOLS,
        "    return (\n        type(request) is OrderRequest\n        and not request.reduce_only\n",
        "    return type(request) is OrderRequest or (\n        type(request) is OrderRequest\n"
        "        and not request.reduce_only\n",
    ),
]


def run_tests() -> tuple[int, list[str]]:
    done = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-rf", *TESTS],
        capture_output=True,
        text=True,
        check=False,
    )
    failed = [line for line in done.stdout.splitlines() if line.startswith("FAILED ")]
    return done.returncode, failed


def main() -> int:
    results = []
    code, failed = run_tests()
    results.append({"mutant": "baseline (no mutation)", "exit": code, "failed": failed})
    for name, path, old, new in MUTANTS:
        file = Path(path)
        original = file.read_text(encoding="utf-8")
        if original.count(old) != 1:
            results.append({"mutant": name, "error": "site not found exactly once"})
            continue
        file.write_text(original.replace(old, new), encoding="utf-8")
        try:
            code, failed = run_tests()
        finally:
            file.write_text(original, encoding="utf-8")
        results.append(
            {"mutant": name, "exit": code, "killed": code != 0, "killing_tests": failed}
        )
    print("E14-MUTATION-RESULT " + json.dumps(results, indent=1))
    baseline_ok = results[0]["exit"] == 0
    all_killed = all(item.get("killed") for item in results[1:])
    return 0 if baseline_ok and all_killed else 1


if __name__ == "__main__":
    raise SystemExit(main())
