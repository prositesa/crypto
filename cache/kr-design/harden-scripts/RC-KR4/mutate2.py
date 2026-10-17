"""RC-KR4 mutation round 2 (2026-10-17) on the REVISED xv_tops.py and start-recorder.sh in rev/ (the copy of
.cache/recorder after the revision to the hardened plan). It keeps every mutant of mutate.py that still applies,
re-words those whose code moved, retires those whose behaviour the revised plan removes (with the reason), and adds
N01.. for each new requirement: one process per venue (lock, folder, log, --venue, the start script loop),
compression=None, the Binance /public route, the heap book, the lag rows, the silent rows, the interim reserve
guard, no deletion by age, the 1 s summaries and --selftest.

Each mutant: rev/ is copied to work2/<tag>/, one mutant applied, and tests/test_xv_tops*.py plus
tests/test_start_recorder.py run (its /data behaviour tests are skipped outside the start-script container; its
text test runs). A mutant the suite does not fail is a SURVIVOR.
Run: C:/Python314/python.exe -I mutate2.py [--only N01,M02] [--workers 4]   (offline; writes only under this folder)
Results: results-rev.json.
"""

import argparse
import json
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import mutate  # noqa: E402  (the round-1 list)

BASE = HERE / "rev"
WORK = HERE / "work2"
X, S = mutate.X, mutate.S
PATTERN = "test_[xs]*.py"  # test_xv_tops*.py and test_start_recorder.py

RETIRED = {
    "M09 the prune keeps one day less": "the revised plan removes the 90-day prune (readme :169); N47 re-adds a prune",
}
REWORDED = {
    "M12 the start script checks the recorder's lock for xv": (
        S, '    if held "/data/tape/.xv-$v.lock"; then\n      echo "xv tops recorder already running ($v)"',
        '    if held /data/tape/.lock; then\n      echo "xv tops recorder already running ($v)"'),
    "M25 the gzip read-back is not compared": (
        X, '    if packed.digest() != plain.digest():\n        log.error("gzip of', '    if False:\n        log.error("gzip of'),
    "M33 the start script starts xv_tops without the lock check": (
        S, '    if held "/data/tape/.xv-$v.lock"; then\n      echo', "    if false; then\n      echo"),
    "M38 the Kraken top is the worst, not the best, bid": (
        X, "        self.best_bid = -self.bid_heap[0] if self.bid_heap else None",
        "        self.best_bid = -max(self.bid_heap) if self.bid_heap else None"),
}

NEW = [
    # one process per venue
    ("N01 one lock name for every venue", X, '    return f".xv-{venue}.lock"', '    return ".xv.lock"'),
    ("N02 one folder for every venue", X, "def venue_folder(venue: str) -> Path:\n    return ROOT / FOLDER / venue",
     "def venue_folder(venue: str) -> Path:\n    return ROOT / FOLDER"),
    ("N03 main records binance whatever --venue says", X,
     "run_venue(venue, check, sink, stop, start_from), name=venue)", 'run_venue("binance", check, sink, stop, start_from), name=venue)'),
    ("N04 main takes the old single lock", X, "    lock = take_lock(ROOT / lock_name(venue))", '    lock = take_lock(ROOT / ".xv.lock")'),
    ("N05 cli accepts any venue name", X, 'args[0] == "--venue" and args[1] in VENUES:', 'args[0] == "--venue":'),
    ("N06 one log for every venue", X, '    return ROOT / FOLDER / f"{venue}.log"', '    return ROOT / "xv.log"'),
    ("N07 the start script passes no --venue", S, 'xv_tops.py --venue "$v" >/dev/null', "xv_tops.py >/dev/null"),
    ("N08 the start script checks one lock for all venues", S,
     '    if held "/data/tape/.xv-$v.lock"; then\n      echo', '    if held "/data/tape/.xv.lock"; then\n      echo'),
    ("N09 the start script leaves out kraken", S, "for v in binance bybit okx kraken; do", "for v in binance bybit okx; do"),
    ("N10 main starts from the last record of another folder", X,
     "    files = DayFile(venue_folder(venue), guard)", "    files = DayFile(ROOT / FOLDER, guard)"),
    # compression=None and the Binance route
    ("N11 no compression option (the library default deflate)", X, '"ping_timeout": 20,\n              "compression": None}',
     '"ping_timeout": 20}'),
    ("N12 compression deflate", X, '"compression": None}', '"compression": "deflate"}'),
    ("N13 Binance bookTicker on the market route", X, 'BINANCE_WS = "wss://fstream.binance.com/public/stream?streams="',
     'BINANCE_WS = "wss://fstream.binance.com/market/stream?streams="'),
    ("N14 the Binance URL built apart from BINANCE_WS", X, '        self.url = BINANCE_WS + "/".join(',
     '        self.url = "wss://fstream.binance.com/public/stream?streams=" + "/".join('),
    # the heap book
    ("N15 a stale best bid is never popped", X, "                while heap and -heap[0] not in self.bids:\n                    heapq.heappop(heap)",
     "                while False:\n                    heapq.heappop(heap)"),
    ("N16 a new bid price is not pushed", X, "                if price not in self.bids:\n                    heapq.heappush(self.bid_heap, -price)",
     "                if False:\n                    heapq.heappush(self.bid_heap, -price)"),
    ("N17 a bid heap rebuild loses the new price", X, "                        self.bid_heap = [-p for p in self.bids] + [-price]",
     "                        self.bid_heap = [-p for p in self.bids]"),
    ("N18 the bid heap is never rebuilt (it grows)", X, "                    if len(self.bid_heap) > 2 * len(self.bids) + 64:",
     "                    if False:"),
    ("N19 a stale best ask is never popped", X, "                while heap and heap[0] not in self.asks:\n                    heapq.heappop(heap)",
     "                while False:\n                    heapq.heappop(heap)"),
    ("N20 a new ask price is not pushed", X, "                if price not in self.asks:\n                    heapq.heappush(self.ask_heap, price)",
     "                if False:\n                    heapq.heappush(self.ask_heap, price)"),
    ("N21 the best bid found by a rescan after it leaves (O(depth))", X,
     "                self.best_bid = -heap[0] if heap else None", "                self.best_bid = max(self.bids) if self.bids else None"),
    # the lag rows
    ("N22 a lag row every 60 s", X, "LAG_EVERY_S = 10.0", "LAG_EVERY_S = 60.0"),
    ("N23 the loop delay includes the 10 ms sleep", X, "delays.append(max(0.0, after - before - tick_s) * 1000)",
     "delays.append(max(0.0, after - before) * 1000)"),
    ("N24 loop_p99 is the median", X, '"loop_p99_ms": _ms(percentile(delays, 99))', '"loop_p99_ms": _ms(percentile(delays, 50))'),
    ("N25 the frame count is not reset per row", X, "            delays, start, cpu, LAG_FRAMES[venue] = [], after, used, 0",
     "            delays, start, cpu = [], after, used"),
    ("N26 cpu_s is the process total, not the window", X, '"cpu_s": round(used - cpu, 3)', '"cpu_s": round(used, 3)'),
    ("N27 latency with the wrong sign", X, "self.latency.setdefault(symbol, []).append(rt_ns / 1e6 - exchange_ts)",
     "self.latency.setdefault(symbol, []).append(exchange_ts - rt_ns / 1e6)"),
    ("N28 the percentile one rank high", X, "ordered[max(0, min(len(ordered), math.ceil(q / 100 * len(ordered))) - 1)]",
     "ordered[max(0, min(len(ordered) - 1, math.ceil(q / 100 * len(ordered))))]"),
    ("N29 lag rows are never written", X, "                sink.lag(row)\n", "                pass\n"),
    ("N30 cpu from the wrong /proc fields", X, "return (int(fields[11]) + int(fields[12])) / os.sysconf",
     "return (int(fields[13]) + int(fields[14])) / os.sysconf"),
    ("N31 latency samples are not taken per window", X, "for s, v in sorted(sink.take_latency().items()) if v}",
     "for s, v in sorted(sink.latency.items()) if v}"),
    ("N32 the lag row loses the loop max", X, '"loop_max_ms": _ms(max(delays))', '"loop_max_ms": _ms(percentile(delays, 99))'),
    # the silent rows
    ("N33 no silent check", X, "    if tops == 0 and not paused:", "    if False:"),
    ("N34 silent rows while the reserve guard pauses", X, "    if tops == 0 and not paused:", "    if tops == 0:"),
    ("N35 the top-row count is not reset per window", X, "    sink.top_rows[venue] = 0\n", "    pass\n"),
    ("N36 a silent gap does not force the next top", X,
     "        for key in [k for k in self.written if k[0] == venue]:\n            del self.written[key]",
     "        for key in [k for k in self.written if k[0] == venue]:\n            pass"),
    ("N37 index rows count as top rows", X, '        if kind == "top":\n            self.top_rows[venue]', "        if True:\n            self.top_rows[venue]"),
    # the interim reserve guard
    ("N38 the sink ignores the guard", X, "        if self.guard is not None and not self.guard.allow():\n            self._reserve_pause(key[0])",
     "        if False:\n            self._reserve_pause(key[0])"),
    ("N39 the pause gap is called a reconnect", X, '(self.guard.paused_from, "disk_reserve"))', '(self.guard.paused_from, "reconnect"))'),
    ("N40 merged rows are written while paused", X, "        if self.guard is not None and self.pending and not self.guard.allow():",
     "        if False:"),
    ("N41 lag rows ignore the guard", X, "        if self.guard is None or self.guard.allow():", "        if True:"),
    ("N42 no statvfs before a new day file", X, "            self.guard.allow(force=True)  # statvfs", "            pass  # statvfs"),
    ("N43 pause below the reserve + 10 GB", X, "RESERVE_PAUSE_BYTES = 20 * 10**9", "RESERVE_PAUSE_BYTES = 10 * 10**9"),
    ("N44 no hysteresis", X, "RESERVE_RESUME_BYTES = 30 * 10**9", "RESERVE_RESUME_BYTES = 20 * 10**9"),
    ("N45 a 5 % reserve", X, "RESERVE_FRACTION = 0.10", "RESERVE_FRACTION = 0.05"),
    ("N46 the pause time is not kept (the gap starts at 0)", X,
     "            self.paused, self.paused_from, self.complained = True, self.wall(), now",
     "            self.paused, self.complained = True, now"),
    ("N47 a 90-day prune comes back", X,
     '    Nothing is deleted by age (readme :169): deletion is the storage governor\'s job."""\n',
     '    Nothing is deleted by age (readme :169): deletion is the storage governor\'s job."""\n'
     "    oldest = (dt.date.fromisoformat(current_day) - dt.timedelta(days=90)).isoformat()\n"
     '    for old in list(folder.glob("*.jsonl*")):\n'
     "        if old.name[:10] < oldest:\n"
     "            old.unlink()\n"),
    ("N48 the governor warning never logged", X, "        elif not self.paused and free < reserve + RESERVE_WARN_BYTES and (",
     "        elif False and ("),
    ("N49 a paused guard is never left", X, "        elif self.paused and free > reserve + RESERVE_RESUME_BYTES:", "        elif False:"),
    ("N50 statvfs on every row", X, "RESERVE_CHECK_EVERY_S = 60.0", "RESERVE_CHECK_EVERY_S = 0.0"),
    # the 1 s summaries
    ("N51 the current day is summarised", X, "and not path.name.endswith(\".tmp\") and match.group(1) < current_day:",
     "and not path.name.endswith(\".tmp\") and match.group(1) <= current_day:"),
    ("N52 max_bid keeps the lowest bid", X, "if bid is not None and (best_bid is None or bid > best_bid):",
     "if bid is not None and (best_bid is None or bid < best_bid):"),
    ("N53 min_ask keeps the highest ask", X, "if ask is not None and (best_ask is None or ask < best_ask):",
     "if ask is not None and (best_ask is None or ask > best_ask):"),
    ("N54 the age always from the receive time", X,
     "    seen_ms = stamp if isinstance(stamp, int) and not isinstance(stamp, bool) else int(last[\"rt_ns\"]) // 1_000_000",
     "    seen_ms = int(last[\"rt_ns\"]) // 1_000_000"),
    ("N55 gap rows left out of the summary", X, '                    yield json.dumps(row, separators=(",", ":"))\n                    continue',
     "                    continue"),
    ("N56 the summary read-back is not compared", X, "        if packed.digest() != plain.digest():\n            log.error(\"1 s summary",
     "        if False:\n            log.error(\"1 s summary"),
    ("N57 a summary is written again over an existing one", X, "        if target.exists() or STOPPING.is_set():",
     "        if STOPPING.is_set():"),
    ("N58 the summary keeps the first row of a second, not the last", X, '                if row["rt_ns"] >= entry["last"]["rt_ns"]:',
     "                if False:"),
    ("N59 maintain never summarises", X, "        run_niced(summarise, folder, summaries, current_day, guard)", "        pass"),
    ("N60 maintenance passes no summary folder", X, "maintain, files.folder, current, summary_folder(venue), sink.guard)",
     "maintain, files.folder, current)"),
    ("N61 a paused guard still writes summaries", X, "        if guard is not None and not guard.allow(force=True):\n            return written",
     "        if False:\n            return written"),
    # --selftest
    ("N62 the selftest accepts any websockets version", X,
     '              lambda: (getattr(websockets, "__version__", None) == WEBSOCKETS_VERSION,', "              lambda: (True,"),
    ("N63 the selftest does not restore the tape root", X,
     "        ROOT, urllib.request.urlopen, websockets.connect, log.disabled, now_ns = saved",
     "        _, urllib.request.urlopen, websockets.connect, log.disabled, now_ns = saved"),
    ("N64 the selftest leaves the network open", X, "        urllib.request.urlopen = refused_urlopen\n", ""),
    ("N65 the selftest says PASS on a failure", X, "    return 0 if not failed else 1\n\n\nif __name__", "    return 0\n\n\nif __name__"),
]


def mutants() -> list[tuple[str, str, str, str, str]]:
    """(name, target, old, new, note)."""
    out = []
    for name, (target, old, new) in mutate.MUTANTS.items():
        tag = name.split()[0]
        if name in RETIRED:
            out.append((name, target, "", "", "RETIRED: " + RETIRED[name]))
            continue
        if name in REWORDED:
            target, old, new = REWORDED[name]
        elif old.startswith("PLACEHOLDER"):
            old, new = mutate.FIXED_ONLY[tag]
        out.append((name, target, old, new, ""))
    out += [(name, target, old, new, "") for name, target, old, new in NEW]
    return out


def run_one(name: str, target: str, old: str, new: str) -> dict:
    tag = name.split()[0]
    text = (BASE / target).read_text(encoding="utf-8")
    if text.count(old) != 1:
        return {"mutant": name, "status": f"NOT APPLIED (pattern found {text.count(old)} times)", "pattern": old[:120]}
    work = WORK / tag
    if work.exists():
        shutil.rmtree(work)
    shutil.copytree(BASE, work, ignore=shutil.ignore_patterns("__pycache__"))
    (work / target).write_text(text.replace(old, new), encoding="utf-8", newline="\n")
    began = time.monotonic()
    try:
        done = subprocess.run([sys.executable, "-I", "-B", "-m", "unittest", "discover", "-s", "tests", "-t", ".",
                               "-p", PATTERN], cwd=work, capture_output=True, text=True, timeout=300)
        tail = (done.stderr.strip().splitlines() or [""])[-1]
        status = "SURVIVED" if done.returncode == 0 else "KILLED"
        failing = sorted({line.split("(")[0].replace("FAIL: ", "").replace("ERROR: ", "").strip()
                          for line in done.stderr.splitlines() if line.startswith(("FAIL:", "ERROR:"))})
    except subprocess.TimeoutExpired:
        status, tail, failing = "KILLED (suite hung: timeout)", "TIMEOUT", []
    shutil.rmtree(work, ignore_errors=True)
    return {"mutant": name, "status": status, "summary": tail, "failing": failing[:6],
            "seconds": round(time.monotonic() - began, 1)}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--only", default="")
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--out", default="results-rev.json")
    args = parser.parse_args()
    only = {t for t in args.only.split(",") if t}
    base = subprocess.run([sys.executable, "-I", "-B", "-m", "unittest", "discover", "-s", "tests", "-t", ".", "-p",
                           PATTERN], cwd=BASE, capture_output=True, text=True, timeout=300)
    print(f"baseline on rev/: {'green' if base.returncode == 0 else 'RED'} ({base.stderr.strip().splitlines()[-1]})", flush=True)
    if base.returncode != 0:
        sys.exit(1)
    jobs = [m for m in mutants() if not only or m[0].split()[0] in only]
    results = [{"mutant": m[0], "status": m[4]} for m in jobs if m[4]]
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        for result in pool.map(lambda m: run_one(*m[:4]), [m for m in jobs if not m[4]]):
            results.append(result)
            print(f"{result['status'][:30]:30} {result['mutant']}  {result.get('failing', [])[:2]}", flush=True)
    order = {m[0]: i for i, m in enumerate(mutants())}
    results.sort(key=lambda r: order.get(r["mutant"], 10**6))
    (HERE / args.out).write_text(json.dumps(results, indent=1), encoding="utf-8")
    shutil.rmtree(WORK, ignore_errors=True)
    tested = [r for r in results if r["status"].startswith(("KILLED", "SURVIVED"))]
    survivors = [r["mutant"] for r in results if r["status"] == "SURVIVED"]
    other = [r["mutant"] + ": " + r["status"] for r in results if not r["status"].startswith(("KILLED", "SURVIVED"))]
    print(f"\n{len(tested)} mutants run, {len(tested) - len(survivors)} killed, {len(survivors)} survived")
    for name in survivors:
        print("  survivor:", name)
    for line in other:
        print("  not run:", line)


if __name__ == "__main__":
    main()
