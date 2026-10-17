"""RC-KR3 mutation round 2 (2026-10-17) on the REVISED tape_recorder.py in rev/ (the copy of .cache/recorder after
the revision to the hardened plan). It keeps every mutant of mutate.py that still applies (each `old` must occur
exactly once in rev/tape_recorder.py), re-words those whose code moved, retires those whose behaviour the revised
plan reverses (with the reason), and adds N01.. for each new requirement: the interim reserve guard, the write-error
survival, the Kraken ready rule, the per-product trade_snapshot gaps, the subscribe/unsubscribe diff, the
settlement-aligned funding snapshots, --selftest and cli().

Each mutant: rev/ is copied to work2/<tag>/, one mutant applied, and the tape_recorder test files run
(tests/test_tape_recorder*.py, the websockets stub). A mutant the suite does not fail is a SURVIVOR.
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
TARGET = "tape_recorder.py"

RETIRED = {
    "M16 a delisting wakes subscribe": "the revised plan (PLAT-10) wants it: a delisting is unsubscribed on the open "
                                       "socket; the inverse is N33",
}
REWORDED = {
    "M20 main does not pass stable_s": [("stable_s=KRAKEN_STABLE_S, ready=kraken_ready,", "ready=kraken_ready,")],
    "M28 main lets go of the lock before the gzip workers end": [("    join_gzip_workers()\n    GUARD.close()", "    GUARD.close()")],
    "M36 observe never called": [("for extra in observe(parsed, len(message)) or ():", "for extra in ():")],
}

NEW = [
    # the interim reserve guard (6.4 head)
    ("N01 pause below the reserve + 10 GB, not + 20 GB", [("RESERVE_PAUSE_BYTES = 20 * 10**9", "RESERVE_PAUSE_BYTES = 10 * 10**9")]),
    ("N02 no hysteresis: resume at the pause level", [("RESERVE_RESUME_BYTES = 30 * 10**9", "RESERVE_RESUME_BYTES = 20 * 10**9")]),
    ("N03 a 5 % reserve", [("RESERVE_FRACTION = 0.10", "RESERVE_FRACTION = 0.05")]),
    ("N04 the governor warning at + 40 GB", [("RESERVE_WARN_BYTES = 60 * 10**9", "RESERVE_WARN_BYTES = 40 * 10**9")]),
    ("N05 statvfs only every 10 minutes", [("RESERVE_CHECK_EVERY_S = 60.0", "RESERVE_CHECK_EVERY_S = 600.0")]),
    ("N06 free read as the whole filesystem", [("free, total = st.f_bavail * st.f_frsize, st.f_blocks * st.f_frsize",
                                                "free, total = st.f_blocks * st.f_frsize, st.f_blocks * st.f_frsize")]),
    ("N07 the paused ERROR on every call", [("RESERVE_COMPLAIN_EVERY_S = 3600.0", "RESERVE_COMPLAIN_EVERY_S = 0.0")]),
    ("N08 day files ignore the guard", [("        if not GUARD.allow(force=force):\n            GUARD.drop(self.label)",
                                         "        if False:\n            GUARD.drop(self.label)")]),
    ("N09 no statvfs before a new day file", [("force, self.checked_day = day != self.checked_day, day",
                                               "force, self.checked_day = False, day")]),
    ("N10 dropped rows not counted", [("            GUARD.drop(self.label)\n", "            pass\n")]),
    ("N11 the resume row has another reason", [('row = {"reason": "disk_reserve", "from"', 'row = {"reason": "disk", "from"')]),
    ("N12 a clean stop while paused writes no row", [("        if self.paused:\n            self._end(self.wall())",
                                                      "        if False:\n            self._end(self.wall())")]),
    ("N13 metric files ignore the guard", [("        if fresh and not GUARD.allow():", "        if False:")]),
    ("N14 metric files advance while paused (the rows are lost)", [
        ("            return 0  # self.last stays", "            self.last = int(fresh[-1][\"timestamp\"])\n            return 0")]),
    ("N15 a failing statvfs pauses (fail closed)", [
        ("writing on\", type(exc).__name__, exc)\n            return\n        free, total",
         "writing on\", type(exc).__name__, exc)\n            self.paused = True\n            return\n        free, total")]),
    ("N16 the days left never estimated", [('days = f"{left / rate / 86_400:.1f}" if rate > 0 else',
                                           'days = f"{left / rate / 86_400:.1f}" if False else')]),
    ("N17 the governor warning on every reading", [("                self.warned is None or now - self.warned >= RESERVE_WARN_EVERY_S):",
                                                    "                True):")]),
    ("N18 a paused guard is never left", [("        elif self.paused and free > reserve + RESERVE_RESUME_BYTES:",
                                           "        elif False:")]),
    # write errors
    ("N19 a write error ends the caller", [("        except OSError as exc:\n            now = time.monotonic()",
                                            "        except ZeroDivisionError as exc:\n            now = time.monotonic()")]),
    ("N20 the day file is not opened again after a failed write", [
        ('            handle, self.handle, self.day = self.handle, None, ""', "            handle = None")]),
    # the Kraken ready rule
    ("N21 any message closes the gap (no ready rule)", [("                            if ready is None or ready(parsed):",
                                                         "                            if True:")]),
    ("N22 the reconnect gap closes at connect even with a ready rule", [
        ("                    if down_since is not None and ready is None:", "                    if down_since is not None:")]),
    ("N23 an event frame counts as ready", [
        ('return isinstance(message, dict) and "event" not in message and message.get("feed") in ("trade", "trade_snapshot")',
         'return isinstance(message, dict) and message.get("feed") in ("trade", "trade_snapshot")')]),
    ("N24 trade_snapshot does not count as ready", [('message.get("feed") in ("trade", "trade_snapshot")\n\n\ndef trade_time',
                                                    'message.get("feed") in ("trade",)\n\n\ndef trade_time')]),
    ("N25 main passes no ready rule", [("stable_s=KRAKEN_STABLE_S, ready=kraken_ready,", "stable_s=KRAKEN_STABLE_S,")]),
    # per-product trade_snapshot gaps
    ("N26 a gap row for every snapshot of a known product", [("if last is not None and known and min(known) > last:",
                                                             "if last is not None and known:")]),
    ("N27 a snapshot that reaches exactly back counts as a gap", [("and min(known) > last:", "and min(known) >= last:")]),
    ("N28 the gap ends at the newest snapshot trade", [('"to": min(known)}]', '"to": max(known)}]')]),
    ("N29 observer gap rows are not written", [("                                    gaps.write(json.dumps(extra), received)",
                                                "                                    pass")]),
    ("N30 live trades do not move the last trade time", [
        ('                self.seen(message.get("product_id"), [trade_time(message)])', "                pass")]),
    ("N31 the last trade time takes the oldest", [("max(known + [self.last_trade.get(product, known[0])])",
                                                  "min(known + [self.last_trade.get(product, known[0])])")]),
    ("N32 a boolean time counts as a trade time", [("return value if isinstance(value, int) and not isinstance(value, bool) else None",
                                                   "return value if isinstance(value, int) else None")]),
    # the subscribe/unsubscribe diff
    ("N33 a delisting does not wake subscribe", [("        if added or gone:\n            self.changed.set()",
                                                  "        if added:\n            self.changed.set()")]),
    ("N34 gone products are never unsubscribed", [("                gone = sorted(sent - self.symbols)", "                gone = []")]),
    ("N35 an unsubscribed product stays in the sent set", [("                    sent.difference_update(chunk)", "                    pass")]),
    ("N36 unsubscribe chunks of 500", [("                for i in range(0, len(gone), KRAKEN_SUBSCRIBE_CHUNK):\n"
                                        "                    chunk = gone[i:i + KRAKEN_SUBSCRIBE_CHUNK]",
                                        "                for i in range(0, len(gone), 500):\n                    chunk = gone[i:i + 500]")]),
    # settlement-aligned funding snapshots (PLAT-16)
    ("N37 no T - 120 s snapshot", [("FUNDING_SETTLE_OFFSETS_S = (-300, -120, 30, 120)", "FUNDING_SETTLE_OFFSETS_S = (-300, 30, 120)")]),
    ("N38 T + 60 s instead of T + 30 s", [("FUNDING_SETTLE_OFFSETS_S = (-300, -120, 30, 120)", "FUNDING_SETTLE_OFFSETS_S = (-300, -120, 60, 120)")]),
    ("N39 a free-running timer, not the UTC grid", [("        grid = (now // every + 1) * every", "        grid = now + every")]),
    ("N40 OKX settlement from nextFundingTime (the one after)", [('"ok": "fundingTime"}', '"ok": "nextFundingTime"}')]),
    ("N41 instants already past are scheduled", [("                if instant > now:\n", "                if True:\n")]),
    ("N42 the settlement times are never learned", [
        ("                schedule.learn(settlement_times(venue, row[\"rows\"], received), received)", "                pass")]),
    ("N43 no horizon on settlement times", [("        if now < t <= now + FUNDING_HORIZON_MS:", "        if t > now:")]),
    ("N44 the settle tags are not written", [('extra = {"slot": slot} | ({"settle": tags} if tags else {})', 'extra = {"slot": slot}')]),
    ("N45 the start snapshot is labelled as a slot", [("    slot, tags = None, []\n", "    slot, tags = 0, []\n")]),
    ("N46 stale instants are not forgotten", [("        for instant in [i for i in self.extras if i <= now]:\n            del self.extras[instant]",
                                              "        for instant in []:\n            del self.extras[instant]")]),
    ("N47 the wait ignores the slot (fixed 300 s)", [("await wait_until(stop, time.monotonic() + (slot - now) / 1000)",
                                                     "await wait_until(stop, time.monotonic() + FUNDING_EVERY_S)")]),
    # --selftest and cli()
    ("N48 cli runs the recorder on unknown arguments", [("    if args:\n        print(USAGE, file=sys.stderr)\n        return 2",
                                                        "    if False:\n        print(USAGE, file=sys.stderr)\n        return 2")]),
    ("N49 the selftest accepts any websockets version", [
        ('              lambda: (getattr(websockets, "__version__", None) == WEBSOCKETS_VERSION,',
         "              lambda: (True,")]),
    ("N50 the selftest does not restore the tape root", [("        ROOT, GUARD, urllib.request.urlopen, websockets.connect, log.disabled = saved[:5]",
                                                         "        GUARD, urllib.request.urlopen, websockets.connect, log.disabled = saved[1:5]")]),
    ("N51 the selftest leaves the network open", [("        urllib.request.urlopen = refused_urlopen\n", "")]),
    ("N52 the selftest says PASS on a failure", [("    return 0 if not failed else 1\n\n\ndef cli", "    return 0\n\n\ndef cli")]),
    ("N53 main never closes the guard", [("    GUARD.close()\n    log.info(\"recorder stopped\")", "    log.info(\"recorder stopped\")")]),
    # the lock file (2026-10-17): opened for append, truncated only by the holder after its flock
    ("N54 the lock reopened with \"w\" (a refused start empties the holder's pid line)", [
        ('    handle = open(path, "a", encoding="ascii")', '    handle = open(path, "w", encoding="ascii")')]),
]


def mutants() -> list[tuple[str, list[tuple[str, str]], str]]:
    out = []
    for name, edits in mutate.MUTATIONS:
        if name in RETIRED:
            out.append((name, [], "RETIRED: " + RETIRED[name]))
        else:
            out.append((name, REWORDED.get(name, edits), ""))
    out += [(name, edits, "") for name, edits in NEW]
    return out


def run_one(name: str, edits: list[tuple[str, str]]) -> dict:
    tag = name.split()[0]
    text = (BASE / TARGET).read_text(encoding="utf-8")
    for old, new in edits:
        if text.count(old) != 1:
            return {"mutant": name, "status": f"NOT APPLIED (pattern found {text.count(old)} times)", "pattern": old[:120]}
        text = text.replace(old, new)
    work = WORK / tag
    if work.exists():
        shutil.rmtree(work)
    shutil.copytree(BASE, work, ignore=shutil.ignore_patterns("__pycache__"))
    (work / TARGET).write_text(text, encoding="utf-8", newline="\n")
    began = time.monotonic()
    try:
        done = subprocess.run([sys.executable, "-I", "-B", "-m", "unittest", "discover", "-s", "tests", "-t", ".",
                               "-p", "test_tape*.py"], cwd=work, capture_output=True, text=True, timeout=300)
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
                           "test_tape*.py"], cwd=BASE, capture_output=True, text=True, timeout=300)
    print(f"baseline on rev/: {'green' if base.returncode == 0 else 'RED'} ({base.stderr.strip().splitlines()[-1]})", flush=True)
    if base.returncode != 0:
        sys.exit(1)
    jobs = [(n, e, note) for n, e, note in mutants() if not only or n.split()[0] in only]
    results = [{"mutant": n, "status": note} for n, e, note in jobs if note]
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        for result in pool.map(lambda job: run_one(job[0], job[1]), [(n, e) for n, e, note in jobs if not note]):
            results.append(result)
            print(f"{result['status'][:30]:30} {result['mutant']}  {result.get('failing', [])[:2]}", flush=True)
    order = {n: i for i, (n, _, _) in enumerate(mutants())}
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
