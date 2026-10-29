"""E10 fix verification: the review's mutants plus one per new rule. Scratch only."""

import hashlib
import json
import pathlib
import re
import subprocess
import sys
import time

ROOT = pathlib.Path(r"C:\Users\NSDAA\CRYPTO\.claude\worktrees\wf_727bfb2f-74e-12")
HERE = pathlib.Path(__file__).resolve().parent
EVIDENCE = pathlib.Path(r"C:\Users\NSDAA\CRYPTO\.cache\claude-85437152\p5-r1\e10-fix-mutants")
PY = r"C:\Users\NSDAA\CRYPTO\.venv\Scripts\python.exe"
TESTS = [
    "tests/unit/sim",
    "tests/contract/venue/test_sim_exchange.py",
    "tests/unit/execution/test_oms_properties.py::test_op3_fills_conserve_quantity_prices_reduce_only_and_linear_fees",
]
CORE = "src/trader_domain/venue_core.py"
EXCH = "src/trader/adapters/sim/exchange.py"
SETT = "src/trader/adapters/sim/settings.py"

MUTANTS = [
    ("V01", "M5-70 fill on touch", CORE,
     "                            level.price < request.price\n"
     "                            if request.side is Side.BUY\n"
     "                            else level.price > request.price\n",
     "                            level.price <= request.price\n"
     "                            if request.side is Side.BUY\n"
     "                            else level.price >= request.price\n"),
    ("V02", "M5-74 IOC remainder kept", CORE,
     "or request.tif in {TimeInForce.IOC, TimeInForce.FOK}",
     "or request.tif in {TimeInForce.FOK}"),
    ("V03", "M5-75 crossing GTX accepted at touch", CORE,
     "best <= request.price if request.side is Side.BUY else best >= request.price\n"
     "                    )\n                ):\n                    return replace(\n"
     "                        row, status=OrderStatus.REJECTED, rejection_code=-5022",
     "best < request.price if request.side is Side.BUY else best > request.price\n"
     "                    )\n                ):\n                    return replace(\n"
     "                        row, status=OrderStatus.REJECTED, rejection_code=-5022"),
    ("V04", "M5-78 reduce-only flip", CORE,
     "        return min(request.quantity, abs(self.quantity))\n",
     "        return request.quantity\n"),
    ("V05", "FOK guard removed", CORE,
     "                request.tif is TimeInForce.FOK\n",
     "                False and request.tif is TimeInForce.FOK\n"),
    ("V06", "marketTakeBound ignored", CORE,
     "if request.order_type is OrderKind.MARKET and not low <= level.price <= high:",
     "if False and request.order_type is OrderKind.MARKET and not low <= level.price <= high:"),
    ("V07", "level budget not consumed", CORE,
     "                self._budget[(request.side, level_price)] -= amount\n", ""),
    ("V08", "GTD off by one", CORE,
     "            if expiry is not None and now // NS_PER_MS >= expiry:\n",
     "            if expiry is not None and now // NS_PER_MS > expiry:\n"),
    ("V10", "stop child not reduce-only", CORE,
     "                    reduce_only=True,\n                )\n                accepted = self.accept(child)\n",
     "                    reduce_only=False,\n                )\n                accepted = self.accept(child)\n"),
    ("V11", "STOP trigger strict", CORE,
     "(mark >= request.trigger_price if buy else mark <= request.trigger_price)",
     "(mark > request.trigger_price if buy else mark < request.trigger_price)"),
    ("V12", "trailing min/max swapped", CORE,
     "else (min(row.extreme, mark) if buy else max(row.extreme, mark))",
     "else (max(row.extreme, mark) if buy else min(row.extreme, mark))"),
    ("V13", "priceProtect ignored", CORE,
     "            if request.price_protect:\n", "            if False and request.price_protect:\n"),
    ("V15", "cancel rewrites a terminal order", CORE,
     "        if row.status in _ACTIVE:\n            row = replace(row, status=OrderStatus.CANCELED, updated_ns=self._now())\n",
     "        if True:\n            row = replace(row, status=OrderStatus.CANCELED, updated_ns=self._now())\n"),
    ("V17", "funding id not recorded", CORE, "            self._funding_ids.add(transaction_id)\n", ""),
    ("V18", "funding rollback keeps orders", CORE,
     "                self.orders.clear()\n                self.orders.update(orders)\n                self.algos.clear()\n                self.algos.update(algos)\n                self.fills[:] = fills\n                self.income[:] = income\n                self._funding_ids.clear()\n                self._funding_ids.update(funding_ids)\n                self._budget.clear()\n",
     "                self.algos.clear()\n                self.algos.update(algos)\n                self.fills[:] = fills\n                self.income[:] = income\n                self._funding_ids.clear()\n                self._funding_ids.update(funding_ids)\n                self._budget.clear()\n"),
    ("V19", "bracket max-leverage skipped", CORE,
     "                                self.leverage > tier.max_leverage\n                                or ",
     "                                "),
    ("V21", "flip keeps old entry", CORE,
     "            elif not old or old * new < 0:\n                new_entry = price\n",
     "            elif not old:\n                new_entry = price\n"),
    ("V22", "ADL allowed on PAPER", CORE,
     "        if self.profile.capabilities.scope.book not in {RiskBook.SIMULATION, RiskBook.BACKTEST}:\n",
     "        if self.profile.capabilities.scope.book not in {RiskBook.SIMULATION, RiskBook.BACKTEST, RiskBook.PAPER}:\n"),
    ("V23", "VenueCore accepts LIVE", CORE,
     "            RiskBook.PAPER,\n        }:\n", "            RiskBook.PAPER,\n            RiskBook.LIVE,\n        }:\n"),
    ("V25", "liquidation at mark not boundary", CORE,
     "                    self._liquidate(\n                        boundary,\n",
     "                    self._liquidate(\n                        frame.mark_price,\n"),
    ("X02", "after-execution fault returns snapshot", EXCH,
     "        if fault is not None and fault.kind in AFTER_EXECUTION:\n            return VenueResult(self._write_fault(fault), None)\n",
     ""),
    ("X04", "ready-at-frame order matched on previous frame", EXCH,
     "        self.clock.advance_ns(frame.utc_ns - self.clock.now_utc_ns())\n        core.observe(frame)\n",
     "        self.clock.advance_ns(frame.utc_ns - self.clock.now_utc_ns())\n        core.advance()\n        core.observe(frame)\n"),
    ("X05", "capture re-emits unchanged orders", EXCH, "            if old == row:\n                continue\n", ""),
    ("X08", "set_leverage with position", EXCH,
     "            if core.quantity or any(row.status in _WORKING for row in core.orders.values()):\n",
     "            if False:\n"),
    ("X12", "SimSettings accepts PAPER", SETT,
     "        if self.scope.book not in {RiskBook.SIMULATION, RiskBook.BACKTEST}:\n",
     "        if self.scope.book not in {RiskBook.SIMULATION, RiskBook.BACKTEST, RiskBook.PAPER}:\n"),
    # New rules of this fix.
    ("N01", "not-found read back to REJECTED", EXCH,
     "                classify_read_outcome(http_status=400, exchange_code=_NOT_FOUND), None\n",
     "                ClassifiedOutcome(OutcomeClass.REJECTED, 'x', exchange_code=_NOT_FOUND), None\n"),
    ("N02", "client id reuse switch ignored", CORE,
     "            and (row.status in _ACTIVE or not self.closed_client_id_reusable)\n", ""),
    ("N03", "exchange rows answer an own client id", EXCH,
     "        if isinstance(row, CoreOrder) and row.ownership is not Ownership.OWN:\n",
     "        if False:\n"),
    ("N04", "no last tier above the cap", CORE,
     "                tier = table.tiers[-1]\n", "                pass\n"),
    ("N05", "trigger child refusal raises", CORE,
     "            except ValueError:\n                # FakeBinance _activate",
     "            except ArithmeticError:\n                # FakeBinance _activate"),
    ("N06", "observe not atomic", CORE,
     "        refusals = self._trigger_refusals.copy()\n        committed = False\n",
     "        refusals = self._trigger_refusals.copy()\n        committed = True\n"),
    ("N07", "race refusal drops retry_after_ms", EXCH,
     "retry_after_ms=fault.value if refusal_kind is RefusalKind.RACE else None,",
     "retry_after_ms=None,"),
    ("N08", "write 429/418 drops retry_after_s", EXCH,
     "            # The layer that reads the headers carries Retry-After as seconds (BX-RL-03).\n            outcome = replace(outcome, retry_after_s=fault.value)\n",
     ""),
    ("N09", "CONNECT write fault unknown", EXCH,
     "            FaultKind.CONNECT_FAIL: FaultPhase.CONNECT,\n", "            FaultKind.CONNECT_FAIL: FaultPhase.WRITE,\n"),
    ("N10", "unsent faults reported SENT", EXCH,
     "            self._record_sent(placed, sent=fault.kind not in _UNSENT)\n",
     "            self._record_sent(placed, sent=True)\n"),
    ("N11", "ALGO_REJECT not at trigger", EXCH,
     "                core.refuse_when_triggered(snapshot.algo_id)\n", "                pass\n"),
    ("N12", "cancel of terminal accepted", EXCH,
     "            if core.orders[identity].status not in _WORKING:\n", "            if False:\n"),
    ("N13", "crossing GTX amend not cancelled", CORE,
     "        if request.quantity <= row.executed_quantity or self._post_only_crosses(request):\n",
     "        if request.quantity <= row.executed_quantity:\n"),
    ("N14", "reused id targets its earliest row", EXCH,
     "        return matches[-1]\n", "        return matches[0]\n"),
    ("N15", "reused id query answers earliest row", EXCH,
     "                    for row in reversed(tuple(core.orders.values()))\n",
     "                    for row in tuple(core.orders.values())\n"),
    ("N16", "no stepping before a frame", EXCH,
     "        self._step_before(frame.utc_ns)\n", ""),
    ("N17", "no stepping in advance_to", EXCH,
     "        self._step_before(utc_ns)\n", ""),
]


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def run_tests(tag: str) -> tuple[int, str, float]:
    env_cmd = [PY, "-I", "-B", str(HERE / "e10fix_run.py"), "-q", "-p", "no:cacheprovider", "-rfE", *TESTS]
    start = time.monotonic()
    proc = subprocess.run(env_cmd, cwd=ROOT, capture_output=True, text=True, timeout=900)
    return proc.returncode, proc.stdout + proc.stderr, time.monotonic() - start


def main() -> None:
    only = set(sys.argv[1:])
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    originals = {path: (ROOT / path).read_bytes() for path in {m[2] for m in MUTANTS}}
    hashes = {path: sha(data) for path, data in originals.items()}
    results = []
    code, out, secs = run_tests("baseline")
    (EVIDENCE / "baseline.log").write_text(out, encoding="utf-8")
    print(f"BASELINE rc={code} {out.strip().splitlines()[-1]} {secs:.1f}s", flush=True)
    if code != 0:
        raise SystemExit("baseline not green")
    for ident, label, path, old, new in MUTANTS:
        if only and ident not in only:
            continue
        text = originals[path].decode("utf-8")
        count = text.count(old)
        if count != 1:
            print(f"{ident} INVALID pattern count {count}", flush=True)
            results.append({"id": ident, "label": label, "status": "INVALID", "count": count})
            continue
        target = ROOT / path
        try:
            target.write_bytes(text.replace(old, new).encode("utf-8"))
            code, out, secs = run_tests(ident)
        finally:
            target.write_bytes(originals[path])
        assert sha(target.read_bytes()) == hashes[path], f"restore failed for {path}"
        failed = sorted(set(re.findall(r"^(?:FAILED|ERROR) (\S+)", out, flags=re.M)))
        status = "KILLED" if code != 0 else "SURVIVED"
        (EVIDENCE / f"{ident}.log").write_text(out, encoding="utf-8")
        results.append({"id": ident, "label": label, "file": path, "status": status, "rc": code,
                        "killers": failed, "seconds": round(secs, 1)})
        print(f"{ident} {status} ({len(failed)} failing) {label}", flush=True)
    (EVIDENCE / "results.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    print("TOTAL", len(results), "KILLED", sum(r["status"] == "KILLED" for r in results),
          "SURVIVED", sum(r["status"] == "SURVIVED" for r in results),
          "INVALID", sum(r["status"] == "INVALID" for r in results))
    for path, digest in hashes.items():
        assert sha((ROOT / path).read_bytes()) == digest


if __name__ == "__main__":
    main()
