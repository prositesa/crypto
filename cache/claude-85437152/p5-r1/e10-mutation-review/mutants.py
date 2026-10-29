"""E10 independent mutation review driver (Claude 85437152). Scratch only; never committed."""

import hashlib
import json
import pathlib
import re
import subprocess
import sys
import time

ROOT = pathlib.Path(r"C:\Users\NSDAA\CRYPTO\.claude\worktrees\wf_727bfb2f-74e-9")
HERE = pathlib.Path(__file__).resolve().parent
EVIDENCE = pathlib.Path(r"C:\Users\NSDAA\CRYPTO\.cache\claude-85437152\p5-r1\e10-mutation-review")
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
    ("V01", "M5-70 fill on touch (resting LIMIT trades at touch)", CORE,
     "                            level.price < request.price\n"
     "                            if request.side is Side.BUY\n"
     "                            else level.price > request.price\n",
     "                            level.price <= request.price\n"
     "                            if request.side is Side.BUY\n"
     "                            else level.price >= request.price\n"),
    ("V02", "M5-74 IOC remainder kept resting", CORE,
     "or request.tif in {TimeInForce.IOC, TimeInForce.FOK}",
     "or request.tif in {TimeInForce.FOK}"),
    ("V03", "M5-75 crossing GTX accepted at touch", CORE,
     "best <= request.price if request.side is Side.BUY else best >= request.price",
     "best < request.price if request.side is Side.BUY else best > request.price"),
    ("V04", "M5-78 reduce-only may flip (no clamp to |position|)", CORE,
     "        return min(request.quantity, abs(self.quantity))\n",
     "        return request.quantity\n"),
    ("V05", "FOK all-or-nothing guard removed", CORE,
     "                request.tif is TimeInForce.FOK\n",
     "                False and request.tif is TimeInForce.FOK\n"),
    ("V06", "MARKET marketTakeBound cap ignored", CORE,
     "if request.order_type is OrderKind.MARKET and not low <= level.price <= high:",
     "if False and request.order_type is OrderKind.MARKET and not low <= level.price <= high:"),
    ("V07", "per-update level budget not consumed by fills", CORE,
     "                self._budget[(request.side, level_price)] -= amount\n",
     ""),
    ("V08", "GTD expiry off by one (> instead of >=)", CORE,
     "            if expiry is not None and now // NS_PER_MS >= expiry:\n",
     "            if expiry is not None and now // NS_PER_MS > expiry:\n"),
    ("V10", "triggered stop child is not reduce-only", CORE,
     "                reduce_only=True,\n            )\n            accepted = self.accept(child)\n",
     "                reduce_only=False,\n            )\n            accepted = self.accept(child)\n"),
    ("V11", "STOP trigger made strict (mark == trigger no longer triggers)", CORE,
     "(mark >= request.trigger_price if buy else mark <= request.trigger_price)",
     "(mark > request.trigger_price if buy else mark < request.trigger_price)"),
    ("V12", "trailing stop tracks the wrong extreme (min/max swapped)", CORE,
     "else (min(row.extreme, mark) if buy else max(row.extreme, mark))",
     "else (max(row.extreme, mark) if buy else min(row.extreme, mark))"),
    ("V13", "priceProtect ignored on trigger", CORE,
     "            if request.price_protect:\n",
     "            if False and request.price_protect:\n"),
    ("V15", "cancel overwrites a terminal (FILLED/EXPIRED) order as CANCELED", CORE,
     "        if row.status in _ACTIVE:\n            row = replace(row, status=OrderStatus.CANCELED, updated_ns=self._now())\n",
     "        if True:\n            row = replace(row, status=OrderStatus.CANCELED, updated_ns=self._now())\n"),
    ("V17", "funding id not recorded (booked twice)", CORE,
     "            self._funding_ids.add(transaction_id)\n",
     ""),
    ("V18", "funding rollback does not restore orders", CORE,
     "                self.orders.clear()\n                self.orders.update(orders)\n",
     ""),
    ("V19", "bracket max-leverage check skipped on increase", CORE,
     "                                self.leverage > tier.max_leverage\n                                or ",
     "                                "),
    ("V21", "position flip keeps old entry price", CORE,
     "            elif not old or old * new < 0:\n                new_entry = price\n",
     "            elif not old:\n                new_entry = price\n"),
    ("V22", "ADL injection allowed outside SIMULATION/BACKTEST (PAPER)", CORE,
     "        if self.profile.capabilities.scope.book not in {RiskBook.SIMULATION, RiskBook.BACKTEST}:\n",
     "        if self.profile.capabilities.scope.book not in {RiskBook.SIMULATION, RiskBook.BACKTEST, RiskBook.PAPER}:\n"),
    ("V23", "VenueCore accepts a LIVE book", CORE,
     "            RiskBook.PAPER,\n        }:\n",
     "            RiskBook.PAPER,\n            RiskBook.LIVE,\n        }:\n"),
    ("V25", "normal liquidation executes at mark, not the computed boundary", CORE,
     "                    self._liquidate(\n                        boundary,\n",
     "                    self._liquidate(\n                        frame.mark_price,\n"),
    ("X02", "after-execution (sent-unknown) fault returns the snapshot", EXCH,
     "        if fault is not None and fault.kind in AFTER_EXECUTION:\n            return VenueResult(self._fault(fault, write=True), None)\n",
     ""),
    ("X04", "latency-ready orders matched against the previous frame first", EXCH,
     "        self.clock.advance_ns(frame.utc_ns - self.clock.now_utc_ns())\n        core.observe(frame)\n",
     "        self.clock.advance_ns(frame.utc_ns - self.clock.now_utc_ns())\n        core.advance()\n        core.observe(frame)\n"),
    ("X05", "event capture re-emits unchanged orders (no dedupe)", EXCH,
     "            if old == row:\n                continue\n",
     ""),
    ("X08", "set_leverage allowed with an open position / working order", EXCH,
     "            if core.quantity or any(row.status in _WORKING for row in core.orders.values()):\n",
     "            if False:\n"),
    ("X12", "SimSettings accepts a PAPER book", SETT,
     "        if self.scope.book not in {RiskBook.SIMULATION, RiskBook.BACKTEST}:\n",
     "        if self.scope.book not in {RiskBook.SIMULATION, RiskBook.BACKTEST, RiskBook.PAPER}:\n"),
]


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def run_tests(tag: str) -> tuple[int, str, float]:
    cmd = [PY, "-I", "-B", str(HERE / "run.py"), "-q", "-p", "no:cacheprovider", "-rfE",
           f"--basetemp={HERE / 'bt' / tag}", *TESTS]
    start = time.monotonic()
    proc = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=900)
    return proc.returncode, proc.stdout + proc.stderr, time.monotonic() - start


def main() -> None:
    only = set(sys.argv[1:])
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    originals = {path: (ROOT / path).read_bytes() for path in {m[2] for m in MUTANTS}}
    hashes = {path: sha(data) for path, data in originals.items()}
    results = []
    code, out, secs = run_tests("baseline")
    (EVIDENCE / "baseline.log").write_text(out, encoding="utf-8")
    summary = out.strip().splitlines()[-1] if out.strip() else ""
    print(f"BASELINE rc={code} {summary} {secs:.1f}s", flush=True)
    if code != 0:
        raise SystemExit("baseline not green")
    for ident, label, path, old, new in MUTANTS:
        if only and ident not in only:
            continue
        text = originals[path].decode("utf-8")
        count = text.count(old)
        if count != 1:
            print(f"{ident} SKIP: pattern count {count}", flush=True)
            results.append({"id": ident, "label": label, "file": path, "status": "INVALID", "count": count})
            continue
        target = ROOT / path
        try:
            target.write_bytes(text.replace(old, new).encode("utf-8"))
            code, out, secs = run_tests(ident)
        finally:
            target.write_bytes(originals[path])
        assert sha(target.read_bytes()) == hashes[path], f"restore failed for {path}"
        failed = sorted(set(re.findall(r"^(?:FAILED|ERROR) (\S+)", out, flags=re.M)))
        summary = out.strip().splitlines()[-1] if out.strip() else ""
        status = "KILLED" if code != 0 else "SURVIVED"
        (EVIDENCE / f"{ident}.log").write_text(
            f"# {ident}: {label}\n# file: {path}\n# old:\n{old}\n# new:\n{new}\n# rc={code}\n\n{out}",
            encoding="utf-8",
        )
        results.append({"id": ident, "label": label, "file": path, "status": status, "rc": code,
                        "killing_tests": failed, "summary": summary, "seconds": round(secs, 1)})
        print(f"{ident} {status} rc={code} {summary} killers={len(failed)}", flush=True)
        for name in failed[:6]:
            print(f"    {name}", flush=True)
    for path, digest in hashes.items():
        assert sha((ROOT / path).read_bytes()) == digest
    name = "results.json" if not only else f"results-{'-'.join(sorted(only))}.json"
    (EVIDENCE / name).write_text(json.dumps(results, indent=2), encoding="utf-8")
    killed = sum(r["status"] == "KILLED" for r in results)
    survived = sum(r["status"] == "SURVIVED" for r in results)
    print(f"TOTAL {len(results)} killed={killed} survived={survived}", flush=True)


if __name__ == "__main__":
    main()
