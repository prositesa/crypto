"""H6 r2 mutation run on the COPY (.cache/review/H6/work): budget and REST weight mutants.

Each mutant is applied to one file of the copy, the selected tests run (-x), the file is restored.
Never touches the real tree.
"""

import os
import subprocess
import sys
import time
from pathlib import Path

WORK = Path(r"C:/Users/NSDAA/CRYPTO/.cache/review/H6/work")
PY = r"C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe"
TESTS = [
    "tests/unit/binance_market",
    "tests/unit/binance_read/test_budget.py",
    "tests/unit/binance_read/test_loopback_faults.py",
    "tests/unit/binance_read/test_coin_m_read.py",
    "tests/unit/domain/test_candles.py",
    "tests/unit/marketdata/test_history_bootstrap.py",
    "tests/unit/marketdata/test_snapshots.py",
    "tests/unit/marketdata/test_candle_keeper.py",
    "tests/unit/marketdata/test_refresh.py",
    "tests/unit/marketdata/test_reconcile.py",
    "tests/unit/ctl/test_market_plan_diagnostics.py",
    "tests/unit/ctl/test_market_real_wiring.py",
]
EP = "src/trader/adapters/binance/market_endpoints.py"
BU = "src/trader/adapters/binance/budget.py"
CL = "src/trader/adapters/binance/client.py"
MC = "src/trader/adapters/binance/market_client.py"
CA = "src/trader_domain/candles.py"
HI = "src/trader/marketdata/history.py"
SN = "src/trader/marketdata/snapshots.py"
RF = "src/trader/marketdata/refresh.py"
CK = "src/trader/marketdata/candle_keeper.py"
RC = "src/trader/marketdata/reconcile.py"

MUTANTS = [
    ("W01 depth 1000 costs 10", EP, "{5: 2, 10: 2, 20: 2, 50: 2, 100: 5, 500: 10, 1000: 20}",
     "{5: 2, 10: 2, 20: 2, 50: 2, 100: 5, 500: 10, 1000: 10}"),
    ("W02 depth 500 costs 5", EP, "{5: 2, 10: 2, 20: 2, 50: 2, 100: 5, 500: 10, 1000: 20}",
     "{5: 2, 10: 2, 20: 2, 50: 2, 100: 5, 500: 5, 1000: 20}"),
    ("W03 klines <=499 costs 1", CA, "((99, 1), (499, 2), (1_000, 5))", "((99, 1), (499, 1), (1_000, 5))"),
    ("W04 klines 100 costs 1 (live, not DOC)", CA, "((99, 1), (499, 2), (1_000, 5))",
     "((100, 1), (499, 2), (1_000, 5))"),
    ("W05 klines 500 costs 2 (live, not DOC)", CA, "((99, 1), (499, 2), (1_000, 5))",
     "((99, 1), (500, 2), (1_000, 5))"),
    ("W06 premiumIndex all costs 5", EP, "_WEIGHT_PREMIUM_ALL_SYMBOLS: Final = 10",
     "_WEIGHT_PREMIUM_ALL_SYMBOLS: Final = 5"),
    ("W07 dapi premiumIndex costs 1", EP,
     "    host=HostKind.COIN_M,\n    weight=_WEIGHT_PREMIUM_ALL_SYMBOLS,",
     "    host=HostKind.COIN_M,\n    weight=_WEIGHT_PREMIUM_ONE_SYMBOL_USD_M,"),
    ("W08 bookTicker all costs 2", EP, "_WEIGHT_BOOK_ALL_SYMBOLS: Final = 5",
     "_WEIGHT_BOOK_ALL_SYMBOLS: Final = 2"),
    ("W09 tradingSchedule costs 1", EP, "_WEIGHT_TRADING_SCHEDULE: Final = 5",
     "_WEIGHT_TRADING_SCHEDULE: Final = 1"),
    ("W10 dapi bookTicker header trusted", EP,
     "        \"DOC 2026-10-10, answer is an array with a pair and a lastUpdateId (plan D22)\"\n    ),\n    weight_header_reliable=False,",
     "        \"DOC 2026-10-10, answer is an array with a pair and a lastUpdateId (plan D22)\"\n    ),\n    weight_header_reliable=True,"),
    ("B01 lane cap ignores the fraction", BU,
     "return int(Decimal(limit_per_minute) * Decimal(str(fraction)))", "return int(limit_per_minute)"),
    ("B02 429 default wait 1 s", BU, "THROTTLE_DEFAULT_S: Final = WEIGHT_WINDOW_S", "THROTTLE_DEFAULT_S: Final = 1"),
    ("B03 418 default wait 60 s", BU, "BAN_MINIMUM_S: Final = 120", "BAN_MINIMUM_S: Final = 60"),
    ("B04 a later 418 may shorten a ban", BU,
     "self._banned_until = max(self._banned_until or 0, now + seconds * NS_PER_S)",
     "self._banned_until = now + seconds * NS_PER_S"),
    ("B05 observed header ignored", BU, "        return max(own, observation.value + newer)", "        return own"),
    ("C01 418 does not ban the other budgets", CL, "                    other.ban(retry_after)", "                    pass"),
    ("C02 Retry-After of 3+ digits ignored", CL, "RETRY_AFTER_MAX_DIGITS: Final = 9", "RETRY_AFTER_MAX_DIGITS: Final = 2"),
    ("M01 closed-set identity check removed", MC,
     "        if not any(endpoint is row for row in MARKET_ENDPOINTS.values()):",
     "        if False:"),
    ("H01 pacer never waits", HI,
     "            if self._used == 0 or self._used + weight <= self._limit:", "            if True:"),
    ("H02 pages charged 1 to the pacer", HI,
     "            charge = await run.pacer.acquire(request.weight)", "            charge = await run.pacer.acquire(1)"),
    ("H03 refused page not refunded", HI, "            run.pacer.refund(charge)  # nothing was sent", "            pass"),
    ("S01 snapshot spacing 0", SN, "SPACING_NS: Final = 250 * NS_PER_MS", "SPACING_NS: Final = 0"),
    ("S02 snapshots in flight 8", SN, "MAX_IN_FLIGHT: Final = 2", "MAX_IN_FLIGHT: Final = 8"),
    ("S03 refusal does not block other snapshots", SN,
     "            self._blocked_until_ns = max(self._blocked_until_ns, now + wait)", "            pass"),
    ("F01 mark fallback every 1 s", RF, "FALLBACK_PERIOD_NS: Final = 10 * NS_PER_S", "FALLBACK_PERIOD_NS: Final = 1 * NS_PER_S"),
    ("K01 keeper reads in flight 20", CK, "MAX_READS: Final = 2", "MAX_READS: Final = 20"),
    ("R01 throttle holds only the host that failed", RC,
     "            for each in VENUES:  # one pool pays for both hosts\n                self._next_at[each]",
     "            for each in (venue,):  # one pool pays for both hosts\n                self._next_at[each]"),
]


def run_tests() -> tuple[bool, str]:
    env = dict(os.environ)
    env["PYTHONPATH"] = f"{WORK / 'src'};{WORK}"
    proc = subprocess.run(
        [PY, "-m", "pytest", "-x", "-q", "-p", "no:cacheprovider", "--rootdir", str(WORK), *TESTS],
        cwd=WORK, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=900,
    )
    lines = [line for line in proc.stdout.splitlines() if line.strip()]
    failed = [line for line in lines if line.startswith("FAILED") or " failed" in line or "error" in line.lower()]
    return proc.returncode == 0, (failed[0] if failed else (lines[-1] if lines else ""))[:200]


def main() -> None:
    chosen = sys.argv[1:]
    if not chosen or chosen == ["baseline"]:
        ok, tail = run_tests()
        print("baseline green:", ok, tail, flush=True)
        if chosen == ["baseline"]:
            return
    for label, rel, old, new in MUTANTS:
        if chosen and chosen != ["baseline"] and label.split()[0] not in chosen:
            continue
        path = WORK / rel
        original = path.read_text(encoding="utf-8")
        if original.count(old) != 1:
            print(f"{label}: SKIPPED (pattern found {original.count(old)} times)", flush=True)
            continue
        path.write_text(original.replace(old, new), encoding="utf-8")
        started = time.time()
        try:
            ok, tail = run_tests()
        finally:
            path.write_text(original, encoding="utf-8")
        verdict = "SURVIVED" if ok else "killed"
        print(f"{label}: {verdict} ({time.time() - started:.0f}s) {tail}", flush=True)


main()
