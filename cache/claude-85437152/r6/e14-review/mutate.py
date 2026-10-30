"""E14 independent review: mutants of tools.py on the container's scratch copy; apply, test, restore.

Runs inside `linux_gate.py run` (leg B environment: PYTHONUTF8=1 LANG=C.UTF-8 TZ=UTC). The
worktree itself is never written: the container works on its own snapshot of the tree, and each
mutant is restored byte-exact (verified by sha256) before the next.
"""

import hashlib
import json
import subprocess
import sys
from pathlib import Path

TESTS = ["tests/unit/execution/test_execution_tools.py"]
TOOLS = "src/trader/execution/tools.py"

MUTANTS = [
    (
        "R01 cap_applies ignores reduce_only",
        "        type(request) is OrderRequest\n        and not request.reduce_only\n"
        "        and request.dispatch_key.purpose is DispatchPurpose.PRIMARY\n",
        "        type(request) is OrderRequest\n"
        "        and request.dispatch_key.purpose is DispatchPurpose.PRIMARY\n",
    ),
    (
        "R02 cap_applies ignores the PRIMARY purpose",
        "        and not request.reduce_only\n"
        "        and request.dispatch_key.purpose is DispatchPurpose.PRIMARY\n"
        "        and request.envelope is not None\n",
        "        and not request.reduce_only\n        and request.envelope is not None\n",
    ),
    (
        "R03 check_entry_cap leaves FOK uncapped",
        "    if request.tif not in {Tif.IOC, Tif.FOK}:\n        return None\n    cap = cap_price(",
        "    if request.tif not in {Tif.IOC}:\n        return None\n    cap = cap_price(",
    ),
    (
        "R04 check_entry_cap SELL side skips the cap and best-opposite terms",
        "        beyond = price < cap or price < lower or best < cap\n",
        "        beyond = price < lower\n",
    ),
    (
        "R05 check_entry_cap BUY best opposite at the cap refused (>=)",
        "        beyond = price > cap or price > upper or best > cap\n",
        "        beyond = price > cap or price > upper or best >= cap\n",
    ),
    (
        "R06 check_entry_cap BUY drops the PERCENT_PRICE/marketTakeBound upper band",
        "        beyond = price > cap or price > upper or best > cap\n",
        "        beyond = price > cap or best > cap\n",
    ),
    (
        "R07 entry_result reads a REJECTED order with a fill as NO_FILL",
        "    if state is OrderState.REJECTED:\n        if filled != 0:\n"
        "            return EntryResult(EntryResultKind.UNRESOLVED, filled, Decimal(0))\n",
        "    if state is OrderState.REJECTED:\n",
    ),
    (
        "R08 entry_result gives every resting TIF the GTX TTL",
        "    due = cancel_due_mono_ns if tif is Tif.GTX else None\n",
        "    due = cancel_due_mono_ns\n",
    ),
    (
        "R09 ttl_due strict > (one tick late)",
        "and due is not None and now_mono_ns >= due\n",
        "and due is not None and now_mono_ns > due\n",
    ),
    (
        "R10 plan_twap trigger boundary < instead of <=",
        "        if approved.quantity <= share:\n            return None\n",
        "        if approved.quantity < share:\n            return None\n",
    ),
    (
        "R11 TwapRunner skips the stop re-check after the interval wait",
        "                await self._waiter.until(planned.due_mono_ns)\n"
        "                stop = self._control.stop_reason()\n",
        "                await self._waiter.until(planned.due_mono_ns)\n",
    ),
    (
        "R12 _one loses the NOT_SENT branch (an unsent slice counted as sent)",
        "        if report.status is ExecStatus.NOT_SENT:\n"
        "            # Provably unsent (a PRICE_BAND race included): the next slice reprices.\n"
        "            return run\n",
        "",
    ),
    (
        "R13 protection covers the slice fill, not the cumulative fill",
        "        if run.filled > 0 and not await self._protection.cover(approved, run.filled):\n",
        "        if run.filled > 0 and not await self._protection.cover(approved, filled):\n",
    ),
    (
        "R14 _one accepts a slice fill above the slice quantity",
        "        if filled is None or filled < 0 or filled > quantity:\n",
        "        if filled is None or filled < 0:\n",
    ),
    (
        "R15 restore_twap counts rows of every purpose",
        "        if key.intent_id != approved.intent_id or key.purpose is not DispatchPurpose.PRIMARY:\n",
        "        if key.intent_id != approved.intent_id:\n",
    ),
    (
        "R16 EngineSlices drops its stored-row duplicate check",
        "        async with lock:\n            if self._journal.dispatch_state(key) is not None:\n"
        "                return ExecutionReport(\n"
        "                    key.intent_id, ExecStatus.DUPLICATE, code=RiskCode.DUPLICATE_INTENT\n"
        "                )\n            stored = await self._stored(",
        "        async with lock:\n            stored = await self._stored(",
    ),
    (
        "R17 EngineSlices._stored skips check_entry_cap",
        "        refusal = check_entry_cap(request, spec, facts)\n"
        "        if refusal is not None:\n            return refusal.code\n",
        "",
    ),
    (
        "R18 query_order accepts a snapshot of another client id",
        "        or result.snapshot.client_id != record.client_id\n",
        "",
    ),
    (
        "R19 QueryFills reads a live (non-terminal) order as settled",
        "        if type(snapshot) is not VenueOrder or snapshot.status not in _TERMINAL_NATIVE:\n",
        "        if type(snapshot) is not VenueOrder:\n",
    ),
    (
        "R20 slice_quantity does not clip the recheck to the original approval",
        "    remainder = min(rechecked, run.approved_quantity) - run.sent_quantity\n",
        "    remainder = rechecked - run.sent_quantity\n",
    ),
]


def run_tests() -> tuple[int, list[str], str]:
    done = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-rf", *TESTS],
        capture_output=True,
        text=True,
        check=False,
    )
    failed = [line for line in done.stdout.splitlines() if line.startswith("FAILED ")]
    tail = "\n".join(done.stdout.splitlines()[-3:])
    return done.returncode, failed, tail


def main() -> int:
    file = Path(TOOLS)
    original = file.read_bytes()
    digest = hashlib.sha256(original).hexdigest()
    results: list[dict[str, object]] = []
    code, failed, tail = run_tests()
    results.append({"mutant": "baseline", "exit": code, "failed": failed, "tail": tail})
    text = original.decode("utf-8")
    for name, old, new in MUTANTS:
        if text.count(old) != 1:
            results.append({"mutant": name, "error": "site not found exactly once"})
            continue
        file.write_bytes(text.replace(old, new).encode("utf-8"))
        try:
            code, failed, tail = run_tests()
        finally:
            file.write_bytes(original)
        restored = hashlib.sha256(file.read_bytes()).hexdigest() == digest
        results.append(
            {
                "mutant": name,
                "exit": code,
                "killed": code != 0,
                "killing_tests": failed,
                "tail": tail,
                "restored_byte_exact": restored,
            }
        )
    print("E14-REVIEW-MUTATION-RESULT " + json.dumps(results, indent=1))
    print("SHA256 " + digest)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
