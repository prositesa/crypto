"""RC-KR3 mutation round on a COPY of tape_recorder.py (adversarial review, 2026-10-16).

Each mutation replaces exact text of tape_recorder.orig.py (each `old` must occur exactly once), writes the result to
work/tape_recorder.py and runs work/tests/test_tape_recorder.py. A mutation the suite does not fail is a SURVIVOR.
Run: C:/Python314/python.exe -I mutate.py   (from any folder; offline; touches only this folder)
"""

import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ORIG = (HERE / "tape_recorder.orig.py").read_text(encoding="utf-8")
WORK = HERE / "work"

MUTATIONS = [
    ("M01 pacing measured from now, not from the last slot",
     [("self.next_at = slot + KRAKEN_MIN_GAP_S", "self.next_at = now + KRAKEN_MIN_GAP_S")]),
    ("M02 HTTP 403 no longer pauses", [("if status in (403, 429) or", "if status in (429,) or")]),
    ("M03 apiLimitExceeded no longer pauses", [(' or error == "apiLimitExceeded":', ":")]),
    ("M04 any '1015' in a text body pauses (Ray ID false positive)",
     [('CLOUDFLARE_1015_RE = re.compile(r"(?<![0-9A-Za-z])1015(?![0-9A-Za-z])")', 'CLOUDFLARE_1015_RE = re.compile(r"1015")')]),
    ("M05 a longer Retry-After ignored", [("pause = max(KRAKEN_PAUSE_S, retry_after_s(headers))", "pause = KRAKEN_PAUSE_S")]),
    ("M06 the pause is not checked before a request",
     [("        if now < self.paused_until:\n            return None\n", "        if False:\n            return None\n")]),
    ("M07 the pause is not checked again after the slot wait",
     [("            if time.monotonic() < self.paused_until:\n                return None  # another",
       "            if False:\n                return None  # another")]),
    ("M08 depth sides sorted the wrong way", [("reverse=best_is_highest)[:depth]", "reverse=not best_is_highest)[:depth]")]),
    ("M09 depth trusts Kraken's order (no sort)",
     [("return sorted(valid, key=lambda lv: lv[0], reverse=best_is_highest)[:depth]", "return valid[:depth]")]),
    ("M10 status writes every pass (not changes only)",
     [("                    if not changed and not gone:\n                        row = {}",
       "                    if False:\n                        row = {}")]),
    ("M11 status writes the full list every pass", [("full_day = utc_day(received)", 'full_day = ""')]),
    ("M12 status drops the gone names", [(' | ({"gone": gone} if gone else {})', "")]),
    ("M13 subscribe chunk 500", [("KRAKEN_SUBSCRIBE_CHUNK = 200", "KRAKEN_SUBSCRIBE_CHUNK = 500")]),
    ("M14 subscribe takes the change event after the sends (a listing during them is lost)",
     [("                changed = self.changed  # taken before the sends, so an update during them is not missed\n", ""),
      ("                await changed.wait()", "                await self.changed.wait()")]),
    ("M15 the old connection's subscribe task is not cancelled", [("                            feeder.cancel()", "                            pass")]),
    ("M16 a delisting wakes subscribe", [("        if added:\n            self.changed.set()", "        if added or gone:\n            self.changed.set()")]),
    ("M17 expired PF_ kept", [('        and not i.get("isExpired")\n', "")]),
    ("M18 symbol prefix match instead of full match", [('KRAKEN_SYMBOL_RE.fullmatch(i["symbol"])', 'KRAKEN_SYMBOL_RE.match(i["symbol"])')]),
    ("M19 ping every 20 s", [("KRAKEN_PING_S = 30.0", "KRAKEN_PING_S = 20.0")]),
    ("M20 main does not pass stable_s", [("        stable_s=KRAKEN_STABLE_S,\n", "")]),
    ("M21 a stable connection does not restart the backoff",
     [("            if stable_s is not None and opened is not None and now_ms() - opened >= stable_s * 1000:\n                backoff = 1.0",
       "            if False:\n                backoff = 1.0")]),
    ("M22 Binance backoff no longer restarts on connect",
     [("                    if stable_s is None:\n                        backoff = 1.0", "                    if False:\n                        backoff = 1.0")]),
    ("M23 usdt taken from the mark, not the index", [('(t.get("indexPrice") for t in rows', '(t.get("markPrice") for t in rows')]),
    ("M24 Bybit retCode not checked", [(' and body.get("retCode") == 0 else None', " else None")]),
    ("M25 OKX code not checked", [(' and body.get("code") == "0" else None', " else None")]),
    ("M26 Kraken REST without Accept-Encoding gzip", [('"Accept-Encoding": "gzip"}', '"X-No": "gzip"}')]),
    ("M27 the new folders gzip inline (worker.run in the loop thread)", [("        worker.start()", "        worker.run()")]),
    ("M28 main lets go of the lock before the gzip workers end",
     [("    join_gzip_workers()\n    log.info(\"recorder stopped\")", "    log.info(\"recorder stopped\")")]),
    ("M29 Kraken depth not evenly spaced",
     [("                await wait_until(stop, began + (i + 1) * gap)\n            log.info(\"kraken depth",
       "                await wait_until(stop, began + i * gap)\n            log.info(\"kraken depth")]),
    ("M30 instruments not retried every minute until a read works",
     [("(KRAKEN_INSTRUMENTS_EVERY_S if symbols else KRAKEN_RETRY_S)", "KRAKEN_INSTRUMENTS_EVERY_S")]),
    ("M31 snapshot trades counted as live trades", [("self.counts[where + kind] += 1", "self.counts[kind] += 1")]),
    ("M32 error text not cut to 2,000 characters", [("return exc.code, text[:2000], headers", "return exc.code, text, headers")]),
    ("M33 tickers every 120 s", [("KRAKEN_TICKERS_EVERY_S = 60.0", "KRAKEN_TICKERS_EVERY_S = 120.0")]),
    ("M34 funding every 600 s", [("FUNDING_EVERY_S = 300.0", "FUNDING_EVERY_S = 600.0")]),
    ("M35 Binance funding for one symbol only",
     [('"bn": f"{FAPI}/fapi/v1/premiumIndex",', '"bn": f"{FAPI}/fapi/v1/premiumIndex?symbol=BTCUSDT",')]),
    ("M36 observe never called", [("                                observe(parsed, len(message))", "                                pass")]),
    ("M37 Kraken WebSocket v2 URL", [('KRAKEN_WS = "wss://futures.kraken.com/ws/v1"', 'KRAKEN_WS = "wss://futures.kraken.com/ws/v2"')]),
    ("M38 gzip worker does not catch OSError",
     [("                    except (OSError, EOFError, ValueError, zlib.error) as exc:\n                        log.error",
       "                    except (EOFError, ValueError, zlib.error) as exc:\n                        log.error")]),
    ("M39 a non-success Kraken answer is returned", [(' or body.get("result") != "success":', ":")]),
    ("M40 status 'changed' compares names only",
     [("changed = [state[k] for k in sorted(state) if last.get(k) != state[k]]", "changed = [state[k] for k in sorted(state) if k not in last]")]),
    ("M41 Kraken trade rows written in the liquidations folder", [('"trades", lambda: KRAKEN_WS, stop, kraken.subscribe, base="kraken",',
                                                                  '"trades", lambda: KRAKEN_WS, stop, kraken.subscribe, base="liquidations",')]),
    ("M42 the subscribe argument passed as a feed name, not the coroutine (no subscribe at all)",
     [("feeder = None if subscribe is None else asyncio.create_task(subscribe(ws))", "feeder = None")]),
    ("M43 gzip answers never decompressed", [('.lower() == "gzip":\n        raw = gzip.decompress(raw)', '.lower() == "never":\n        raw = gzip.decompress(raw)')]),
    ("M44 a JSON error body kept as text",
     [("        with contextlib.suppress(ValueError):\n            return exc.code, json.loads(text), headers\n", "")]),
    ("M45 Retry-After read case-sensitively", [('if k.lower() == "retry-after"', 'if k == "Retry-After"')]),
    ("M46 tickers row without serverTime", [('row = {"rt": received, "st": body.get("serverTime"), "usdt": usdt, "rows": rows}',
                                             'row = {"rt": received, "usdt": usdt, "rows": rows}')]),
    ("M47 alerts not logged", [('            if message.get("event") == "alert":', '            if message.get("event") == "alert-none":')]),
    ("M48 instruments update with an empty list",
     [("        if symbols:\n            trades.update(symbols)", "        if True:\n            trades.update(symbols)")]),
    ("M49 one floor coin swapped (ADA for AVAX)", [('"PF_TAOUSD", "PF_ADAUSD",', '"PF_TAOUSD", "PF_AVAXUSD",')]),
    ("M50 Kraken pause 300 s", [("KRAKEN_PAUSE_S = 600.0", "KRAKEN_PAUSE_S = 300.0")]),
    ("M51 Kraken spacing 0.25 s", [("KRAKEN_MIN_GAP_S = 0.5", "KRAKEN_MIN_GAP_S = 0.25")]),
    ("M52 depth 25 levels", [("KRAKEN_DEPTH_LEVELS = 20", "KRAKEN_DEPTH_LEVELS = 25")]),
    ("M53 stable threshold 60 s", [("KRAKEN_STABLE_S = 30.0", "KRAKEN_STABLE_S = 60.0")]),
    ("M54 status every 600 s", [("KRAKEN_STATUS_EVERY_S = 300.0", "KRAKEN_STATUS_EVERY_S = 600.0")]),
    ("M55 depth pass every 3600 s", [("KRAKEN_DEPTH_EVERY_S = 1800.0", "KRAKEN_DEPTH_EVERY_S = 3600.0")]),
    ("M56 tradeable false kept", [("        and i.get(\"tradeable\") is not False\n", "")]),
    ("M57 a gzip worker per folder without its lock (two at once)", [("        with self.gzip_lock:\n            for path in sorted(self.folder.glob(\"*.jsonl\")):",
                                                                       "        if True:\n            for path in sorted(self.folder.glob(\"*.jsonl\")):")]),
    ("M59 Retry-After without the one-hour cap (inf pauses Kraken REST for ever)",
     [("return min(max(0.0, float(value)), KRAKEN_RETRY_AFTER_MAX_S) if value else 0.0",
       "return max(0.0, float(value)) if value else 0.0")]),
    ("M58 the gzip worker gzips today's file too", [("                if path.stem < day:\n                    try:\n                        gzip_day(path)\n                    except (OSError, EOFError",
                                                     "                if path.stem <= day:\n                    try:\n                        gzip_day(path)\n                    except (OSError, EOFError")]),
]


def run(text: str) -> tuple[bool, float, str]:
    (WORK / "tape_recorder.py").write_text(text, encoding="utf-8", newline="\n")
    began = time.monotonic()
    try:
        done = subprocess.run([sys.executable, "-I", "-m", "unittest", "discover", "-s", "tests", "-t", ".",
                               "-p", "test_tape_recorder.py"], cwd=WORK, capture_output=True, text=True, timeout=180)
        tail = (done.stderr.strip().splitlines() or [""])[-1]
        return done.returncode == 0, time.monotonic() - began, tail
    except subprocess.TimeoutExpired:
        return False, time.monotonic() - began, "TIMEOUT"


def main() -> None:
    passed, _, tail = run(ORIG)
    print(f"baseline: {'green' if passed else 'RED'} ({tail})")
    if not passed:
        sys.exit(1)
    survivors = []
    for name, edits in MUTATIONS:
        text = ORIG
        for old, new in edits:
            assert text.count(old) == 1, (name, old, text.count(old))
            text = text.replace(old, new)
        passed, took, tail = run(text)
        verdict = "SURVIVED" if passed else "killed"
        if passed:
            survivors.append(name)
        print(f"{verdict:8} {took:5.1f}s  {name}  [{tail}]")
    (WORK / "tape_recorder.py").write_text(ORIG, encoding="utf-8", newline="\n")
    print(f"\n{len(MUTATIONS)} mutations, {len(MUTATIONS) - len(survivors)} killed, {len(survivors)} survived")
    for name in survivors:
        print("  survivor:", name)


if __name__ == "__main__":
    main()
