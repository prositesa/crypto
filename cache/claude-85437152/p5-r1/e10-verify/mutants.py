"""PR20 E10 verification mutants (Claude 85437152, scratch, never committed).

Each mutant is applied in place to the detached worktree, run against the COMMITTED tests,
then against the scratch probes, and the file is restored and its SHA-256 re-checked.
"""

import hashlib
import json
import pathlib
import re
import subprocess
import sys
import time

ROOT = pathlib.Path(r"C:\Users\NSDAA\CRYPTO\.claude\worktrees\wf_727bfb2f-74e-17")
HERE = pathlib.Path(__file__).resolve().parent
EVIDENCE = pathlib.Path(r"C:\Users\NSDAA\CRYPTO\.cache\claude-85437152\p5-r1\e10-verify")
PY = r"C:\Users\NSDAA\CRYPTO\.venv\Scripts\python.exe"
TESTS = [
    "tests/unit/sim",
    "tests/contract/venue/test_sim_exchange.py",
    "tests/contract/venue/test_fake_contract.py",
    "tests/unit/execution/test_oms_properties.py::test_op3_fills_conserve_quantity_prices_reduce_only_and_linear_fees",
]
PROBES = str(HERE / "probe_findings.py")
CORE = "src/trader_domain/venue_core.py"
EXCH = "src/trader/adapters/sim/exchange.py"

MUTANTS = [
    # ---- original review survivors, re-targeted at the new source
    ("V10", "F8", "triggered stop child is not reduce-only", CORE,
     "                    reduce_only=True,\n                )\n                accepted = self.accept(child)\n",
     "                    reduce_only=False,\n                )\n                accepted = self.accept(child)\n"),
    ("V12", "F9", "trailing stop min/max swapped (both sides)", CORE,
     "else (min(row.extreme, mark) if buy else max(row.extreme, mark))",
     "else (max(row.extreme, mark) if buy else min(row.extreme, mark))"),
    ("V12b", "F9", "trailing stop BUY side tracks max", CORE,
     "else (min(row.extreme, mark) if buy else max(row.extreme, mark))",
     "else (max(row.extreme, mark) if buy else max(row.extreme, mark))"),
    ("V12s", "F9", "trailing stop SELL side tracks min", CORE,
     "else (min(row.extreme, mark) if buy else max(row.extreme, mark))",
     "else (min(row.extreme, mark) if buy else min(row.extreme, mark))"),
    ("V12a", "F9", "trailing activation ignored", CORE,
     "                    row.activated\n                    or activation is None\n",
     "                    True\n                    or activation is None\n"),
    ("V13", "F10", "priceProtect ignored", CORE,
     "            if request.price_protect:\n",
     "            if False and request.price_protect:\n"),
    ("V13b", "F10", "priceProtect boundary > made >=", CORE,
     "                        > self.profile.trigger_protect\n",
     "                        >= self.profile.trigger_protect\n"),
    ("V15", "F11", "cancel rewrites a terminal order", CORE,
     "        if row.status in _ACTIVE:\n            row = replace(row, status=OrderStatus.CANCELED, updated_ns=self._now())\n",
     "        if True:\n            row = replace(row, status=OrderStatus.CANCELED, updated_ns=self._now())\n"),
    ("V19", "F12", "bracket max-leverage refusal removed", CORE,
     "                                self.leverage > tier.max_leverage\n                                or ",
     "                                "),
    ("V21", "F13", "flip keeps old entry price", CORE,
     "            elif not old or old * new < 0:\n                new_entry = price\n",
     "            elif not old:\n                new_entry = price\n"),
    ("V22", "F14", "ADL allowed on PAPER", CORE,
     "        if self.profile.capabilities.scope.book not in {RiskBook.SIMULATION, RiskBook.BACKTEST}:\n            raise ValueError(\"ADL injection",
     "        if self.profile.capabilities.scope.book not in {RiskBook.SIMULATION, RiskBook.BACKTEST, RiskBook.PAPER}:\n            raise ValueError(\"ADL injection"),
    ("V23", "F15", "VenueCore accepts LIVE", CORE,
     "            RiskBook.PAPER,\n        }:\n            raise ValueError(\"an uncalibrated",
     "            RiskBook.PAPER,\n            RiskBook.LIVE,\n        }:\n            raise ValueError(\"an uncalibrated"),
    ("X05", "F16", "capture re-emits unchanged orders", EXCH,
     "            if old == row:\n                continue\n",
     ""),
    # ---- fix reversions for the behaviour findings
    ("R1a", "F1", "not-found read back to REJECTED -2013", EXCH,
     "                classify_read_outcome(http_status=400, exchange_code=_NOT_FOUND), None\n",
     "                ClassifiedOutcome(OutcomeClass.REJECTED, \"sim:not_found\", exchange_code=-2013), None\n"),
    ("R1b", "F1", "QUERY_LAG read back to REJECTED -2013", EXCH,
     "        outcome = classify_read_outcome(http_status=status, exchange_code=code, message=message)\n",
     "        outcome = ClassifiedOutcome(OutcomeClass.REJECTED, \"sim:q\", exchange_code=code) if code == -2013 else classify_read_outcome(http_status=status, exchange_code=code, message=message)\n"),
    ("R2a", "F2", "reuse switch ignored (terminal id always refused)", CORE,
     "            and (row.status in _ACTIVE or not self.closed_client_id_reusable)\n",
     "            and True\n"),
    ("R2b", "F2", "duplicate id refused as -2010 (plain ValueError)", CORE,
     "            raise VenueRefusal(-4116, \"duplicate client id never re-executes\")\n",
     "            raise ValueError(\"duplicate client id never re-executes\")\n"),
    ("R2c", "F2", "working id re-executes when switch is on", CORE,
     "            and (row.status in _ACTIVE or not self.closed_client_id_reusable)\n",
     "            and (not self.closed_client_id_reusable)\n"),
    ("R3a", "F3", "race refusal drops retry_after_ms", EXCH,
     "retry_after_ms=fault.value if refusal_kind is RefusalKind.RACE else None,",
     "retry_after_ms=None,"),
    ("R3b", "F3", "write 429/418 drops retry_after_s", EXCH,
     "            outcome = replace(outcome, retry_after_s=fault.value)\n        return outcome\n\n    def _read_fault",
     "            pass\n        return outcome\n\n    def _read_fault"),
    ("R3c", "F3", "CONNECT write fault treated as WRITE (unknown)", EXCH,
     "            FaultKind.CONNECT_FAIL: FaultPhase.CONNECT,\n",
     "            FaultKind.CONNECT_FAIL: FaultPhase.WRITE,\n"),
    ("R3d", "F3", "unsent faults recorded SENT", EXCH,
     "            self._record_sent(placed, sent=fault.kind not in _UNSENT)\n",
     "            self._record_sent(placed, sent=True)\n"),
    ("R3e", "F3", "write_status never answers UNKNOWN", EXCH,
     "        if self.faults.take(\"write_status\") is not None:\n            return SimWriteStatus.UNKNOWN\n",
     "        if False:\n            return SimWriteStatus.UNKNOWN\n"),
    ("R4a", "F4", "observe does not step to ready times", EXCH,
     "        self._step_before(frame.utc_ns)\n        self.clock.advance_ns(frame.utc_ns - self.clock.now_utc_ns())\n        core.observe(frame)\n",
     "        self.clock.advance_ns(frame.utc_ns - self.clock.now_utc_ns())\n        core.observe(frame)\n"),
    ("R4b", "F4", "advance_to does not step to ready times", EXCH,
     "        self._step_before(utc_ns)\n",
     ""),
    ("R4c", "F4", "order ready exactly at the frame meets the old book", EXCH,
     "if row.status in _WORKING and now < row.ready_ns < utc_ns\n",
     "if row.status in _WORKING and now < row.ready_ns <= utc_ns\n"),
    ("R5a", "F5", "no last tier above the cap", CORE,
     "            if tier is None and size >= table.tiers[-1].cap:\n",
     "            if False and tier is None and size >= table.tiers[-1].cap:\n"),
    ("R5b", "F5", "trigger child refusal raises", CORE,
     "            except ValueError:\n                # FakeBinance _activate",
     "            except TypeError:\n                # FakeBinance _activate"),
    ("R5c", "F5", "observe not atomic", CORE,
     "        with self._atomic():\n            self.frame = frame\n",
     "        if True:\n            self.frame = frame\n"),
    ("R7a", "F7", "exchange rows answer the copied own client id", EXCH,
     "        if isinstance(row, CoreOrder) and row.ownership is not Ownership.OWN:\n            return row.order_id\n",
     "        if False:\n            return row.order_id\n"),
    ("R7b", "F7", "exchange snapshots report the copied client id", EXCH,
     "            client_id=row.order_id if external else req.client_id,\n",
     "            client_id=req.client_id,\n"),
]


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def run(tag: str, targets: list[str]) -> tuple[int, str]:
    cmd = [PY, "-I", "-B", str(HERE / "run.py"), "-q", "-p", "no:cacheprovider", "-rfE",
           f"--rootdir={ROOT}", "-c", str(ROOT / "pyproject.toml"),
           f"--basetemp={HERE / 'bt' / tag}", *targets]
    proc = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=900)
    return proc.returncode, proc.stdout + proc.stderr


def failed(out: str) -> list[str]:
    return sorted(set(re.findall(r"^(?:FAILED|ERROR) (\S+)", out, flags=re.M)))


def main() -> None:
    only = set(sys.argv[1:])
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    files = {m[3] for m in MUTANTS}
    originals = {path: (ROOT / path).read_bytes() for path in files}
    hashes = {path: sha(data) for path, data in originals.items()}
    code, out = run("baseline", TESTS)
    (EVIDENCE / "mut-baseline.log").write_text(out, encoding="utf-8")
    print("BASELINE", code, out.strip().splitlines()[-1], flush=True)
    assert code == 0
    pcode, pout = run("baseline-probe", [PROBES])
    print("PROBE BASELINE", pcode, pout.strip().splitlines()[-1], flush=True)
    assert pcode == 0
    results = []
    for ident, finding, label, path, old, new in MUTANTS:
        if only and ident not in only:
            continue
        text = originals[path].decode("utf-8")
        count = text.count(old)
        if count != 1:
            print(f"{ident} INVALID pattern count {count}", flush=True)
            results.append({"id": ident, "finding": finding, "status": "INVALID", "count": count})
            continue
        target = ROOT / path
        start = time.monotonic()
        try:
            target.write_bytes(text.replace(old, new).encode("utf-8"))
            code, out = run(ident, TESTS)
            pcode, pout = run(ident + "-probe", [PROBES])
        finally:
            target.write_bytes(originals[path])
        assert sha(target.read_bytes()) == hashes[path], f"restore failed for {path}"
        killers, pkillers = failed(out), failed(pout)
        status = "KILLED" if code != 0 else "SURVIVED"
        summary = out.strip().splitlines()[-1] if out.strip() else ""
        (EVIDENCE / f"mut-{ident}.log").write_text(
            f"# {ident} ({finding}): {label}\n# file: {path}\n# old:\n{old}\n# new:\n{new}\n"
            f"# committed tests rc={code}\n{out}\n# ---- scratch probes rc={pcode}\n{pout}",
            encoding="utf-8",
        )
        results.append({"id": ident, "finding": finding, "label": label, "file": path,
                        "status": status, "rc": code, "summary": summary,
                        "killers": killers, "probe_rc": pcode, "probe_killers": pkillers,
                        "seconds": round(time.monotonic() - start, 1)})
        print(f"{ident} {finding} {status} rc={code} {summary} killers={len(killers)} "
              f"probe_rc={pcode} probe_killers={len(pkillers)}", flush=True)
        for name in killers[:5]:
            print(f"    {name}", flush=True)
    for path, digest in hashes.items():
        assert sha((ROOT / path).read_bytes()) == digest
    name = "mut-results.json" if not only else f"mut-results-{'-'.join(sorted(only))}.json"
    (EVIDENCE / name).write_text(json.dumps(results, indent=2), encoding="utf-8")
    killed = sum(r["status"] == "KILLED" for r in results)
    survived = sum(r["status"] == "SURVIVED" for r in results)
    invalid = sum(r["status"] == "INVALID" for r in results)
    print(f"TOTAL {len(results)} killed={killed} survived={survived} invalid={invalid}", flush=True)


if __name__ == "__main__":
    main()
