"""Mutation runner for RC-KR4 (xv_tops.py and start-recorder.sh). Copies the folder given by --base (default orig/)
to one scratch folder per mutant under work/, applies one exact text replacement, runs the offline unittest suite
(tests/test_xv_tops.py and tests/test_start_recorder.py with the websockets stub) and records whether it caught it.
No network; writes only under this folder.

    C:/Python314/python.exe -I -B mutate.py [--base orig] [--only M01,M02] [--out results-orig.json]
"""

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PY = sys.executable
X = "xv_tops.py"
S = "start-recorder.sh"

MUTANTS = {
    "M01 a Kraken seq jump is never detected": (
        X, "if type(seq) is not int or seq != book.seq + 1:", "if type(seq) is not int or seq < book.seq + 1:"),
    "M02 the resync sends no unsubscribe": (
        X, '        return [compact({"event": "unsubscribe", "feed": "book", "product_ids": [product]}),\n'
           '                compact({"event": "subscribe"',
        '        return [compact({"event": "subscribe"'),
    "M03 the resync resubscribes every product, not just the broken one": (
        X, 'compact({"event": "subscribe", "feed": "book", "product_ids": [product]})]',
        'compact({"event": "subscribe", "feed": "book", "product_ids": sorted(self.symbols)})]'),
    "M04 a merged row becomes due only after more than 100 ms": (
        X, "            if last is None or not 0 <= clock_ns - last[1] < self.every[key[2]]:",
        "            if last is None or not 0 <= clock_ns - last[1] <= self.every[key[2]]:"),
    "M05 the change filter is gone (every frame is a row)": (
        X, "        if last is not None and last[0] == state:", "        if False:"),
    "M06 OKX on port 8443": (X, 'OKX_WS = "wss://ws.okx.com:443/ws/v5/public"', 'OKX_WS = "wss://ws.okx.com:8443/ws/v5/public"'),
    "M07 the price check tolerance is 20 %": (X, "PRICE_TOLERANCE = 0.02", "PRICE_TOLERANCE = 0.2"),
    "M08 the 1000x units are ignored": (
        X, "    return None if price is None else price / MULTIPLIERS.get((venue, symbol), 1)",
        "    return price"),
    "M09 the prune keeps one day less": (
        X, "        if match and match.group(1) < oldest_kept and path.is_file():",
        "        if match and match.group(1) <= oldest_kept and path.is_file():"),
    "M10 the current day is gzipped too": (
        X, "        if DAY_FILE_RE.fullmatch(path.name) and path.stem < current_day:",
        "        if DAY_FILE_RE.fullmatch(path.name) and path.stem <= current_day:"),
    "M11 a repeated Kraken seq resyncs instead of being ignored": (
        X, "        if type(seq) is int and seq <= book.seq:", "        if type(seq) is int and seq < book.seq:"),
    "M12 the start script checks the recorder's lock for xv": (
        S, "  if held /data/tape/.xv.lock; then\n    echo \"xv tops recorder already running\"",
        "  if held /data/tape/.lock; then\n    echo \"xv tops recorder already running\""),
    "M13 a closed gap does not force the next top": (
        X, "                del self.written[key]  # the next row", "                pass  # the next row"),
    "M14 the PF_USDTUSD index row every 100 ms": (X, "INDEX_EVERY_NS = 1_000_000_000", "INDEX_EVERY_NS = 100_000_000"),
    "M15 the day file may move backwards": (
        X, "            self._open(max(utc_day(at_ms), self.day))", "            self._open(utc_day(at_ms))"),
    "M16 a torn tail is not cut when a day file opens": (
        X, "        path = self.folder / f\"{day}.jsonl\"\n        trim_torn_tail(path)\n",
        "        path = self.folder / f\"{day}.jsonl\"\n"),
    "M17 fsync on every sync": (
        X, "        if self.unsynced and (force or now - self.synced >= FSYNC_EVERY_S):",
        "        if self.unsynced and (force or now - self.synced >= 0):"),
    "M18 the best bid is not recomputed when it leaves": (
        X, "            elif self.bids.pop(price, None) is not None and price == self.best_bid:",
        "            elif self.bids.pop(price, None) is not None and False:"),
    "M19 the flock blocks (no LOCK_NB)": (
        X, "        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)", "        fcntl.flock(handle, fcntl.LOCK_EX)"),
    "M20 the reconnect pause never grows": (
        X, "        backoff = min(backoff * 2, RECONNECT_MAX_S)", "        backoff = min(backoff * 1, RECONNECT_MAX_S)"),
    "M21 a silent connection is never replaced": (
        X, "                        raw = await asyncio.wait_for(ws.recv(), timeout=SILENCE_S)",
        "                        raw = await ws.recv()"),
    "M22 a resubscribe that gets no snapshot never reconnects": (
        X, "            late = sorted(p for p, sent in self.resyncing.items() if now - sent > RESYNC_TIMEOUT_S)",
        "            late = []"),
    "M23 Bybit subscribe chunks of 20": (
        X, '"args": topics[i:i + 10]})\n                for i in range(0, len(topics), 10)]',
        '"args": topics[i:i + 20]})\n                for i in range(0, len(topics), 20)]'),
    "M24 Binance frames of other symbols are recorded": (
        X, ' or data.get("s") not in self.symbols:\n            return []\n        state = (data.get("b")',
        ':\n            return []\n        state = (data.get("b")'),
    "M25 the gzip read-back is not compared": (
        X, "    if packed.digest() != plain.digest():", "    if False:"),
    "M26 the start gap begins now, not at the previous run's last record": (
        X, '    sink.open_gap(venue, None, start_from_ms, "start")', '    sink.open_gap(venue, None, now_ms(), "start")'),
    "M27 the price check compares with the mean, not the median": (
        X, "            ratio = price / statistics.median(refs)", "            ratio = price / statistics.mean(refs)"),
    "M28 the reconnect pause is never reset after a stable connection": (
        X, "            backoff = RECONNECT_FIRST_S\n        await wait_stop(stop, backoff)",
        "            pass\n        await wait_stop(stop, backoff)"),
    "M29 a write error while opening the reconnect gap ends the venue": (
        X, "PLACEHOLDER-FIXED-ONLY-1", ""),
    "M30 the lock is let go before the worker threads end": (
        X, "PLACEHOLDER-FIXED-ONLY-2", ""),
    "M31 a Kraken 'error' event is not logged": (
        X, "PLACEHOLDER-FIXED-ONLY-3", ""),
    "M32 the open gap is registered only after the merged rows are written": (
        X, "PLACEHOLDER-FIXED-ONLY-4", ""),
    "M33 the start script starts xv_tops without the lock check": (
        S, "  if held /data/tape/.xv.lock; then\n    echo \"xv tops recorder already running\"\n  else\n",
        "  if false; then\n    echo \"xv tops recorder already running\"\n  else\n"),
    "M34 a Kraken snapshot does not clear the resync mark": (
        X, "                self.resyncing.pop(product, None)\n", ""),
    "M35 a shutdown is not seen during the gzip read-back": (
        X, "PLACEHOLDER-FIXED-ONLY-5", ""),
    "M36 a ticker of another product is taken as the USDT index": (
        X, "            if self.index_symbol and message.get(\"product_id\") == self.index_symbol and value is not None:",
        "            if self.index_symbol and value is not None:"),
    "M37 Bybit rows take ts, not cts": (
        X, 'as_int(message.get("cts") or message.get("ts"))', 'as_int(message.get("ts"))'),
    "M38 the Kraken top is the worst, not the best, bid": (
        X, "        self.best_bid = max(self.bids) if self.bids else None\n        self.best_ask",
        "        self.best_bid = min(self.bids) if self.bids else None\n        self.best_ask"),
    "M39 a gap is dropped before its row is written": (X, "PLACEHOLDER-FIXED-ONLY-6", ""),
    "M40 a day written again after its gzip replaces the archive": (X, "PLACEHOLDER-FIXED-ONLY-7", ""),
}

FIXED_ONLY = {
    "M29": ("        try:\n            sink.open_gap(venue, None, last_ms if last_ms is not None else now_ms(), \"reconnect\")\n"
            "        except OSError as exc:  # the day file",
            "        if True:\n            sink.open_gap(venue, None, last_ms if last_ms is not None else now_ms(), \"reconnect\")\n"
            "        if False:  # the day file"),
    "M30": ("        await asyncio.get_running_loop().shutdown_default_executor()\n", ""),
    "M31": ('        if message.get("event") in ("alert", "error"):', '        if message.get("event") == "alert":'),
    "M35": ("                if cancel.is_set():  # the read-back", "                if False:  # the read-back"),
    "M40": ("    if target.exists():\n        if path not in KEPT_BESIDE_ARCHIVE:",
            "    if False:\n        if path not in KEPT_BESIDE_ARCHIVE:"),
    "M39": ("            gap = self.gaps.get(scope)\n            if gap is None:\n                continue\n"
            "            self._gap_row(scope, gap, rt_ns // 1_000_000, rt_ns)\n            del self.gaps[scope]",
            "            gap = self.gaps.pop(scope, None)\n            if gap is None:\n                continue\n"
            "            self._gap_row(scope, gap, rt_ns // 1_000_000, rt_ns)\n            pass"),
    "M32": ("        self.gaps.setdefault((venue, symbol), (from_ms, why))\n"
            "        for key in [k for k in self.pending if k[0] == venue and (symbol is None or k[1] == symbol)]:\n"
            "            state, exchange_ts, rt_ns = self.pending.pop(key)\n"
            "            self._emit(key, state, exchange_ts, rt_ns, rt_ns)\n",
            "        for key in [k for k in self.pending if k[0] == venue and (symbol is None or k[1] == symbol)]:\n"
            "            state, exchange_ts, rt_ns = self.pending.pop(key)\n"
            "            self._emit(key, state, exchange_ts, rt_ns, rt_ns)\n"
            "        self.gaps.setdefault((venue, symbol), (from_ms, why))\n"),
}


def run(base: Path, only: set[str]) -> list[dict]:
    results = []
    for name, (target, old, new) in MUTANTS.items():
        tag = name.split()[0]
        if only and tag not in only:
            continue
        if tag in FIXED_ONLY and old.startswith("PLACEHOLDER"):
            old, new = FIXED_ONLY[tag]
        source = (base / target).read_text(encoding="utf-8")
        count = source.count(old)
        if count != 1:
            results.append({"mutant": name, "status": f"NOT APPLIED (pattern found {count} times)"})
            print(f"{name}: NOT APPLIED ({count})", flush=True)
            continue
        work = HERE / "work" / tag
        if work.exists():
            shutil.rmtree(work)
        shutil.copytree(base, work, ignore=shutil.ignore_patterns("__pycache__"))
        (work / target).write_text(source.replace(old, new), encoding="utf-8", newline="\n")
        try:
            proc = subprocess.run([PY, "-I", "-B", "-m", "unittest", "discover", "-s", "tests", "-t", "."], cwd=work,
                                  capture_output=True, text=True, timeout=180)
            tail = (proc.stderr or proc.stdout).strip().splitlines()[-1:]
            status = "KILLED" if proc.returncode != 0 else "SURVIVED"
            failing = sorted({line.split("(")[0].replace("FAIL: ", "").replace("ERROR: ", "").strip()
                              for line in proc.stderr.splitlines() if line.startswith(("FAIL:", "ERROR:"))})
        except subprocess.TimeoutExpired:
            status, tail, failing = "KILLED (suite hung: timeout)", [], []
        results.append({"mutant": name, "status": status, "summary": tail, "failing": failing[:6]})
        print(f"{name}: {status} {failing[:3]}", flush=True)
        shutil.rmtree(work, ignore_errors=True)
    return results


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default="orig")
    parser.add_argument("--only", default="")
    parser.add_argument("--out", default="")
    args = parser.parse_args()
    base = HERE / args.base
    only = {t for t in args.only.split(",") if t}
    results = run(base, only)
    out = HERE / (args.out or f"results-{args.base}.json")
    out.write_text(json.dumps(results, indent=1), encoding="utf-8")
    survivors = [r["mutant"] for r in results if r["status"] == "SURVIVED"]
    print(f"\n{len(results)} mutants, {len(survivors)} survived: {survivors}")


if __name__ == "__main__":
    main()
