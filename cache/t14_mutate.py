"""Scratch: apply each mutation by hand-written text edit, run the named tests, restore the file.

Usage: python -I -X utf8 .cache/t14_mutate.py [name ...]   (no names: all)
Every file is restored in a finally block and verified byte for byte afterwards.
"""

import os
import pathlib
import shutil
import subprocess
import sys
import time

REAL = pathlib.Path("C:/Users/NSDAA/CRYPTO")
ROOT = REAL / ".cache" / "t14_mut"
PY = REAL / ".venv" / "Scripts" / "python.exe"


def refresh_sandbox() -> None:
    """A fresh copy of the tree: mutations touch the copy only, never the files other agents use."""
    if ROOT.exists():
        shutil.rmtree(ROOT)
    ignore = shutil.ignore_patterns("__pycache__", "*.pyc")
    for name in ("src", "tests", "docs", "config"):
        shutil.copytree(REAL / name, ROOT / name, ignore=ignore)
    shutil.copy2(REAL / "pyproject.toml", ROOT / "pyproject.toml")

STORE = "src/trader/marketdata/candle_store.py"
SERIES = "src/trader/marketdata/candle_series.py"
HISTORY = "src/trader/marketdata/history.py"
KEEPER = "src/trader/marketdata/candle_keeper.py"
SESSION = "src/trader/marketdata/session.py"
CANDLES = "src/trader_domain/candles.py"
T = "tests/unit/marketdata/"
STREAM = T + "test_candle_store_stream.py"
REPAIR = T + "test_candle_store_repair.py"
SERIES_T = T + "test_candle_series.py"
BOOT = T + "test_history_bootstrap.py"
KEEP = T + "test_candle_keeper.py"
HUB = T + "test_hub_candles.py"

MUTATIONS: dict[str, tuple[list[tuple[str, str, str]], list[str]]] = {
    "forming bar kept as a closed bar": (
        [(STORE, "        if not event.closed:\n            counters.forming_seen += 1", "        if False:\n            counters.forming_seen += 1")],
        [STREAM],
    ),
    "contiguity check removed": (
        [(STORE, "        frame.gaps, created = sync_gap_states(frame.gaps, frame.series.gaps(), mono_ns)", "        frame.gaps, created = [], 0")],
        [STREAM, REPAIR],
    ),
    "pacing removed": (
        [(HISTORY, "            if self._used == 0 or self._used + weight <= self._limit:", "            if True:")],
        [BOOT],
    ),
    "non-idempotent merge (a held bar is always replaced)": (
        [(STORE, "        if merged.replaced:\n            series.replace_at(index, candle)", "        if True:\n            series.replace_at(index, candle)")],
        [BOOT, STREAM],
    ),
    "page limit 500": (
        [(CANDLES, "PAGE_LIMIT: Final = 499", "PAGE_LIMIT: Final = 500")],
        [BOOT, REPAIR],
    ),
    "bootstrap ignoring a refusal": (
        [(HISTORY, "        if fault is MarketRestFault.BUDGET_REFUSED:\n            run.pacer.refund(charge)  # nothing was sent", "        if False:\n            run.pacer.refund(charge)  # nothing was sent")],
        [BOOT],
    ),
    "look-ahead: a partial bucket closed (both guards removed)": (
        [
            (SERIES, "        return start if self._opens[start + count - 1] == wanted_last else None", "        return start"),
            (CANDLES, "        if len(members) == expected:", "        if len(members) >= expected - 1:"),
        ],
        [STREAM],
    ),
    "look-ahead: only the store guard removed": (
        [(SERIES, "        return start if self._opens[start + count - 1] == wanted_last else None", "        return start")],
        [STREAM],
    ),
    "overdue grace one millisecond short": (
        [(STORE, "                expected = last_closed_open_ms(exchange.now_ms, timeframe, self._grace_ms)\n                if expected is None or last >= expected or frame.asked_open_ms == expected:", "                expected = last_closed_open_ms(exchange.now_ms, timeframe, self._grace_ms - 1)\n                if expected is None or last >= expected or frame.asked_open_ms == expected:")],
        [REPAIR],
    ),
    "gap read without the known overlap bar": (
        [(STORE, "gap.missing(timeframe.milliseconds) + 1))", "gap.missing(timeframe.milliseconds) + 0))")],
        [REPAIR],
    ),
    "oldest hole read first": (
        [(STORE, "gap = next((g for g in reversed(frame.gaps) if not g.absent), None)", "gap = next((g for g in frame.gaps if not g.absent), None)")],
        [REPAIR],
    ),
    "comparison never counts a replacement": (
        [(STORE, "        elif outcome is PutKind.REPLACED:\n            counters.verify_replaced += 1", "        elif False:\n            counters.verify_replaced += 1")],
        [REPAIR],
    ),
    "a rest bar never replaces a held bar": (
        [(STORE, "        if merged.replaced:\n            series.replace_at(index, candle)\n            self._counters.replaced += 1", "        if False:\n            series.replace_at(index, candle)\n            self._counters.replaced += 1")],
        [REPAIR, STREAM],
    ),
    "volume tolerance zero": (
        [(STORE, "            [held], [candle], tick_size=sym.tick_size, volume_tolerance=self._tolerance", "            [held], [candle], tick_size=sym.tick_size, volume_tolerance=Decimal(0)")],
        [REPAIR],
    ),
    "a hole the exchange lacks is never marked absent": (
        [(STORE, "                gap.absent = True", "                gap.absent = False")],
        [REPAIR],
    ),
    "no recheck when a lost link is live again": (
        [(SESSION, "            self._store.request_recheck(s for s, carrier in self.links.items() if carrier == link)", "            del link")],
        [HUB],
    ),
    "no recheck after an invalidation": (
        [(SESSION, "            self._candle_store.request_recheck(self._candle_store.tracked)", "            pass")],
        [HUB],
    ),
    "failed read backoff does not grow": (
        [(STORE, "    wait = min(RETRY_MAX_NS, RETRY_INITIAL_NS << exponent)", "    wait = RETRY_INITIAL_NS")],
        [REPAIR],
    ),
    "lost read written off one tick early": (
        [(STORE, "                if now_mono_ns - task.issued_mono_ns > IN_FLIGHT_MAX_NS:", "                if now_mono_ns - task.issued_mono_ns >= IN_FLIGHT_MAX_NS:")],
        [REPAIR],
    ),
    "pages overlap (next end = first open)": (
        [(HISTORY, "            end_ms = earlier_page_end_ms(trace.first_open)", "            end_ms = trace.first_open")],
        [BOOT],
    ),
    "a 429 does not stop the run": (
        [(HISTORY, "        if self.stop is None:\n            self.stop = reason", "        if False:\n            self.stop = reason")],
        [BOOT],
    ),
    "concurrency unbounded": (
        [(HISTORY, "                for _ in range(min(self._settings.concurrency, len(jobs))):", "                for _ in range(len(jobs)):")],
        [BOOT],
    ),
    "short history not detected": (
        [(HISTORY, "        if not page.bars or page_ends_history(page):", "        if False:")],
        [BOOT],
    ),
    "refund of a refused request removed": (
        [(HISTORY, "            run.pacer.refund(charge)  # nothing was sent", "            pass  # nothing was sent")],
        [BOOT],
    ),
    "capacity never trimmed": (
        [(STORE, "        self._counters.trimmed += series.trim()\n        return PutKind.ADDED", "        self._counters.trimmed += 0\n        return PutKind.ADDED")],
        [STREAM],
    ),
    "a replaced minute does not rebuild its aggregates": (
        [(STORE, "                sym, candle.open_time_ms, mono_ns, refresh=kind is PutKind.REPLACED", "                sym, candle.open_time_ms, mono_ns, refresh=False")],
        [STREAM],
    ),
    "late arrival not noticed": (
        [(STORE, "        if exchange is not None and exchange.now_ms > candle.close_time_ms + self._grace_ms:", "        if False:")],
        [REPAIR],
    ),
    "end of page not checked in the store": (
        [(STORE, "            beyond = bar.close_time_ms > task.end_ms or (", "            beyond = False or (")],
        [REPAIR],
    ),
    "end of page not checked in the bootstrap": (
        [(HISTORY, "            if end_ms is not None and bar.close_time_ms > end_ms:", "            if False:")],
        [BOOT],
    ),
    "coarse frames read while the minutes are behind (overdue)": (
        [(STORE, "                if timeframe is not Timeframe.M1 and not current:", "                if False:")],
        [REPAIR],
    ),
    "coarse holes read while the minutes are repaired": (
        [(STORE, "                if timeframe is not Timeframe.M1 and not settled:", "                if False:")],
        [REPAIR],
    ),
    "minute look-up competes with the recheck": (
        [(STORE, "                if timeframe is Timeframe.M1 and sym.recheck_since_ns is not None:", "                if False:")],
        [REPAIR, HUB],
    ),
    "packed row loses the exponent": (
        [(SERIES, "            str(candle.open),\n            str(candle.high),", "            format(candle.open.normalize(), 'f'),\n            str(candle.high),")],
        [SERIES_T],
    ),
    "series accepts a bar that is not newer": (
        [(SERIES, "        if last is not None and candle.open_time_ms <= last:\n            raise ValueError(\"append needs a bar newer than the newest bar\")", "        if False:\n            raise ValueError(\"append needs a bar newer than the newest bar\")")],
        [SERIES_T],
    ),
    "recheck counted at every request": (
        [(STORE, "            if sym.recheck_since_ns is None:\n                sym.recheck_since_ns = now", "            if True:\n                sym.recheck_since_ns = now")],
        [REPAIR],
    ),
    "keeper starts three reads": (
        [(KEEPER, "MAX_READS: Final = 2", "MAX_READS: Final = 3")],
        [KEEP],
    ),
    "keeper ignores a refusal of the pool": (
        [(KEEPER, "        if error.fault not in _POOL_FAULTS:\n            return", "        if True:\n            return")],
        [KEEP],
    ),
    "bootstrap retry wait does not grow": (
        [(KEEPER, "        exponent = min(self._boot_failures - 1, BOOTSTRAP_RETRY_MAX_EXPONENT)", "        exponent = 0")],
        [KEEP],
    ),
    "a symbol that left the watch set keeps its bars": (
        [(SESSION, "                store.untrack(symbol)", "                pass")],
        [HUB],
    ),
    "hub never tracks candles for new symbols": (
        [(SESSION, "            store.track(symbol, record.venue, record.tick_size)", "            pass")],
        [HUB],
    ),
}


def run(name: str) -> str:
    edits, tests = MUTATIONS[name]
    originals: dict[str, bytes] = {}
    try:
        for rel, old, new in edits:
            path = ROOT / rel
            if rel not in originals:
                originals[rel] = path.read_bytes()
            text = path.read_text(encoding="utf-8")
            if text.count(old) != 1:
                return f"NOT APPLIED ({rel}: {text.count(old)} matches)"
            path.write_text(text.replace(old, new), encoding="utf-8", newline="\n")
        started = time.time()
        result = subprocess.run(  # noqa: S603
            [str(PY), "-m", "pytest", *tests, "-x", "-q", "-p", "no:cacheprovider", "--no-header"],
            cwd=ROOT,
            env={**os.environ, "PYTHONPATH": str(ROOT / "src")},
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=900,
            check=False,
        )
        failed = [line for line in result.stdout.splitlines() if line.startswith("FAILED")]
        took = time.time() - started
        if failed:
            return f"KILLED by {failed[0][7:].split(' - ')[0]} ({took:.0f}s)"
        return f"SURVIVED (exit {result.returncode}, {took:.0f}s)"
    finally:
        for rel, data in originals.items():
            (ROOT / rel).write_bytes(data)
            assert (ROOT / rel).read_bytes() == data


if __name__ == "__main__":
    refresh_sandbox()
    names = sys.argv[1:] or list(MUTATIONS)
    for index, mutation in enumerate(names, start=1):
        print(f"{index:2d}. {mutation}: {run(mutation)}", flush=True)
