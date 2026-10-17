"""Scratch (T18): apply each mutation by text edit in a SANDBOX copy of the tree, run the named test
files, restore the file. Mutations touch the copy only, never the files other agents use.

Usage: python -I -X utf8 .cache/t18/mutate.py [--keep] [name-prefix ...]   (no names: all)
"""

import os
import pathlib
import shutil
import subprocess
import sys
import time

REAL = pathlib.Path("C:/Users/NSDAA/CRYPTO")
ROOT = REAL / ".cache" / "t18_mut"
PY = REAL / ".venv" / "Scripts" / "python.exe"

SRC_BOOK = "src/trader_domain/order_book.py"
SRC_QUALITY = "src/trader_domain/market_quality.py"
SRC_TOPCHECK = "src/trader/marketdata/topcheck.py"
SRC_SYNC = "src/trader/marketdata/book_sync.py"
SRC_RECONCILE = "src/trader/marketdata/reconcile.py"
SRC_SESSION = "src/trader/marketdata/session.py"
SRC_LINK = "src/trader/marketdata/link.py"
SRC_STORE = "src/trader/marketdata/candle_store.py"

T = "tests/integration/marketdata/"
FAULTS = T + "test_replay_faults.py"
FLAP = T + "test_replay_no_flap.py"
SPOT = T + "test_replay_spot_rule.py"
RESUME = T + "test_replay_resume.py"
BACKFILL = T + "test_replay_backfill.py"

Edit = tuple[str, str, str]
MUTATIONS: dict[str, tuple[list[Edit], list[str]]] = {
    "00 baseline (no edit: must SURVIVE)": ([], [T]),
    "01 chain check removed (drop event, reorder two events)": (
        [(SRC_BOOK, "        if delta.prev_id != last_update_id:\n            self._counters.gaps += 1", "        if False:\n            self._counters.gaps += 1")],
        [FAULTS],
    ),
    "02 duplicate event is not ignored (IGNORED_OLD removed)": (
        [(SRC_BOOK, "        if delta.last_id <= last_update_id:\n            self._counters.events_ignored_old += 1", "        if False:\n            self._counters.events_ignored_old += 1")],
        [FAULTS],
    ),
    "03 top cross-check never finds a mismatch (corrupt top quantity)": (
        [(SRC_TOPCHECK, "            elif cover.quote == entry.quote:", "            elif True:")],
        [FAULTS],
    ),
    "04 top cross-check streak never reaches the limit": (
        [(SRC_SYNC, "        if entry.topcheck.streak >= TOPCHECK_MISMATCH_LIMIT:", "        if False:")],
        [FAULTS],
    ),
    "05 crossed book is accepted": (
        [(SRC_BOOK, "        if self._bids.best() >= self._asks.best():\n            return ApplyOutcome.CROSSED", "        if False:\n            return ApplyOutcome.CROSSED")],
        [FAULTS],
    ),
    "06 crossed ticker is not CROSSED": (
        [(SRC_QUALITY, "    elif top.is_crossed:\n        found.append(_Finding(DataState.CROSSED, Reason.CROSSED_TOP))", "    elif False:\n        found.append(_Finding(DataState.CROSSED, Reason.CROSSED_TOP))")],
        [FAULTS],
    ),
    "07 REST ahead of the local state is not a GAP": (
        [(SRC_QUALITY, "    if proof.rest_update_id > local_id:\n        return _Finding(DataState.GAP, Reason.REST_AHEAD)", "    if False:\n        return _Finding(DataState.GAP, Reason.REST_AHEAD)")],
        [FAULTS],
    ),
    "08 reconciler does not repair a symbol whose REST top is ahead": (
        [(SRC_RECONCILE, "        elif standing.top_ahead:\n            self._counters.gaps += 1", "        elif False:\n            self._counters.gaps += 1")],
        [FAULTS],
    ),
    "09 a lost link is not DISCONNECTED": (
        [(SRC_QUALITY, "    if phase in (LinkPhase.RECONNECTING, LinkPhase.CLOSED) or (\n        phase is LinkPhase.CONNECTING and facts.ever_live\n    ):", "    if False:")],
        [FAULTS],
    ),
    "10 a lost link keeps its books": (
        [(SRC_SYNC, "        self._counters.links_lost += 1\n        self._drop_link(link)", "        self._counters.links_lost += 1")],
        [FAULTS],
    ),
    "11 a frozen mark is never STALE": (
        [(SRC_QUALITY, "    if age_ns > limit_ms * NS_PER_MS:\n        return _make(\n            InputKind.MARK,", "    if False:\n        return _make(\n            InputKind.MARK,")],
        [FAULTS],
    ),
    "12 deviation hold doubled (3.1 s is no longer FAIL)": (
        [(SRC_QUALITY, "                    DataState.INVALID, _deviation_reason(mid, mark_price), policy.enter_hold_dev_ms\n", "                    DataState.INVALID, _deviation_reason(mid, mark_price), policy.enter_hold_dev_ms * 2\n")],
        [FAULTS],
    ),
    "13 deviation hold halved (2.9 s becomes FAIL)": (
        [(SRC_QUALITY, "                    DataState.INVALID, _deviation_reason(mid, mark_price), policy.enter_hold_dev_ms\n", "                    DataState.INVALID, _deviation_reason(mid, mark_price), policy.enter_hold_dev_ms // 2\n")],
        [FAULTS],
    ),
    "14 deviation is never INVALID": (
        [(SRC_QUALITY, "        if deviation > Decimal(policy.max_dev_bps):", "        if False:")],
        [FAULTS],
    ),
    "15 deviation is never even a warning": (
        [(SRC_QUALITY, "        elif deviation > Decimal(policy.warn_dev_bps):", "        elif False:")],
        [FAULTS],
    ),
    "16 absolute lag limit removed (feed 3.5 s late)": (
        [(SRC_QUALITY, "        if worst_ms > policy.max_lag_ms:", "        if False:")],
        [FAULTS],
    ),
    "17 measured lag is reported as STALE_MARKET_DATA, not ABNORMAL_LATENCY": (
        [(SRC_QUALITY, "        return NoTradeCode.STALE_MARKET_DATA\n    return NoTradeCode.ABNORMAL_LATENCY\n", "        return NoTradeCode.STALE_MARKET_DATA\n    return NoTradeCode.STALE_MARKET_DATA\n")],
        [FAULTS],
    ),
    "18 a symbol that stops while REST goes on keeps a live heartbeat (heartbeat check removed)": (
        [(SRC_QUALITY, "    if not heartbeat_ok:\n        return _make(InputKind.BOOK_TOP, DataState.STALE, (Reason.HEARTBEAT_MISSING,), since=since)", "    if False:\n        return _make(InputKind.BOOK_TOP, DataState.STALE, (Reason.HEARTBEAT_MISSING,), since=since)")],
        [FAULTS, FLAP],
    ),
    "20 silence without a proof is called QUIET": (
        [(SRC_QUALITY, "    if _proof_covers(proof, since, policy, now_mono_ns):", "    if True:")],
        [FLAP],
    ),
    "21 QUIET is never granted": (
        [(SRC_QUALITY, "    if _proof_covers(proof, since, policy, now_mono_ns):", "    if False:")],
        [FLAP],
    ),
    "22 a proof taken before the silence began counts": (
        [(SRC_QUALITY, "        proof.verified_at_mono_ns >= silence_start_ns\n", "        True\n")],
        [FLAP, FAULTS],
    ),
    "23 a proof is judged at once (grace removed)": (
        [(SRC_QUALITY, "    ready = [proof for proof in facts.proofs if now_mono_ns - proof.verified_at_mono_ns >= grace_ns]", "    ready = [proof for proof in facts.proofs if True]")],
        [FLAP, FAULTS],
    ),
    "24 Spot start rule (U <= L + 1 <= u) instead of the Futures one": (
        [(SRC_BOOK, "    if delta.first_id <= snapshot_id <= delta.last_id:\n        return JoinRule.STRADDLE", "    if delta.first_id <= snapshot_id + 1 <= delta.last_id:\n        return JoinRule.STRADDLE")],
        [SPOT],
    ),
    "25 Spot chain rule (U == previous u + 1) instead of pu == previous u": (
        [(SRC_BOOK, "        if delta.prev_id != last_update_id:\n            self._counters.gaps += 1", "        if delta.first_id != last_update_id + 1:\n            self._counters.gaps += 1")],
        [SPOT],
    ),
    "26 the pu == L successor join is removed": (
        [(SRC_BOOK, "    if delta.prev_id == snapshot_id:\n        return JoinRule.SUCCESSOR", "    if False:\n        return JoinRule.SUCCESSOR")],
        [SPOT],
    ),
    "27 invalidate_all leaves the store alone": (
        [(SRC_SESSION, "        count = self._store.invalidate_all(reason)\n", "        count = 0\n")],
        [RESUME],
    ),
    "28 invalidate_all keeps the books": (
        [(SRC_SESSION, "        self._sync.restart_books()\n        self._after_invalidation", "        self._after_invalidation")],
        [RESUME],
    ),
    "29 invalidate_all keeps the REST proofs": (
        [(SRC_SESSION, "        self._reconciler.reset()\n        self._clock_sync.invalidate()", "        self._clock_sync.invalidate()")],
        [RESUME],
    ),
    "30 invalidate_all does not measure the clock again": (
        [(SRC_SESSION, "        self._reconciler.reset()\n        self._clock_sync.invalidate()", "        self._reconciler.reset()")],
        [RESUME],
    ),
    "31 the resume guard misses a late tick": (
        [(SRC_LINK, "        if mono_delta > self._tick_ns + self._late_ns:", "        if False:")],
        [RESUME],
    ),
    "32 the resume guard misses a wall clock step": (
        [(SRC_LINK, "        if clock_step_detected(wall_delta, mono_delta):", "        if False:")],
        [RESUME],
    ),
    "33 a bar already held is added again": (
        [(SRC_STORE, "        index = series.find(opened)\n        if index is not None:\n            return self._collide(sym, series, index, candle)", "        index = series.find(opened)\n        if False:\n            return self._collide(sym, series, index, candle)")],
        [BACKFILL],
    ),
    "34 a held bar is always replaced (non-idempotent merge)": (
        [(SRC_STORE, "        if merged.replaced:\n            series.replace_at(index, candle)", "        if True:\n            series.replace_at(index, candle)")],
        [BACKFILL],
    ),
    "35 holes in the series are not looked for": (
        [(SRC_STORE, "        frame.gaps, created = sync_gap_states(frame.gaps, frame.series.gaps(), mono_ns)", "        frame.gaps, created = [], 0")],
        [BACKFILL],
    ),
    "37 the mark heartbeat limit is a twentieth of its value (NO-FLAP)": (
        [(SRC_QUALITY, "    if age_ns > limit_ms * NS_PER_MS:\n        return _make(\n            InputKind.MARK,", "    if age_ns > limit_ms * NS_PER_MS // 20:\n        return _make(\n            InputKind.MARK,")],
        [FLAP],
    ),
    "38 the connection silence limit is a hundredth of its value (NO-FLAP)": (
        [(SRC_QUALITY, "    if silence_ns > policy.conn_silence_ms * NS_PER_MS:", "    if silence_ns > policy.conn_silence_ms * NS_PER_MS // 100:")],
        [FLAP],
    ),
    "39 every silence needs a proof (FRESH is never granted) (NO-FLAP)": (
        [(SRC_QUALITY, "    if silence_ns <= limit_ms * NS_PER_MS:\n        return _make(InputKind.BOOK_TOP, DataState.FRESH,", "    if silence_ns <= 1:\n        return _make(InputKind.BOOK_TOP, DataState.FRESH,")],
        [FLAP],
    ),
    "36 a forming bar is stored as a closed bar": (
        [(SRC_STORE, "        if not event.closed:\n            counters.forming_seen += 1", "        if False:\n            counters.forming_seen += 1")],
        [BACKFILL],
    ),
}


def refresh_sandbox() -> None:
    if ROOT.exists():
        shutil.rmtree(ROOT)
    ignore = shutil.ignore_patterns("__pycache__", "*.pyc")
    for name in ("src", "tests", "docs", "config"):
        shutil.copytree(REAL / name, ROOT / name, ignore=ignore)
    shutil.copy2(REAL / "pyproject.toml", ROOT / "pyproject.toml")


def pytest(tests: list[str], extra: list[str]) -> tuple[str, float, str]:
    started = time.time()
    result = subprocess.run(  # noqa: S603
        [str(PY), "-m", "pytest", *tests, "-q", "-p", "no:cacheprovider", "--no-header", "--tb=no", "-rf", *extra],
        cwd=ROOT,
        env={**os.environ, "PYTHONPATH": str(ROOT / "src"), "PYTHONUTF8": "1"},
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=600,
        check=False,
    )
    failed = [line[7:].split(" - ")[0] for line in result.stdout.splitlines() if line.startswith("FAILED")]
    summary = result.stdout.strip().splitlines()[-1] if result.stdout.strip() else "no output"
    return ("; ".join(failed), time.time() - started, summary)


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
        failed, took, summary = pytest(tests, [])
        if failed:
            ids = failed.split("; ")
            short = [i.split("::", 1)[1] if "::" in i else i for i in ids]
            return f"KILLED by {len(ids)} test(s), e.g. {short[:3]} ({took:.0f}s) [{summary}]"
        return f"SURVIVED ({took:.0f}s) [{summary}]"
    finally:
        for rel, data in originals.items():
            (ROOT / rel).write_bytes(data)
            assert (ROOT / rel).read_bytes() == data


if __name__ == "__main__":
    args = sys.argv[1:]
    keep = "--keep" in args
    args = [a for a in args if a != "--keep"]
    if not (keep and ROOT.exists()):
        refresh_sandbox()
    names = [n for n in MUTATIONS if not args or any(n.startswith(a) for a in args)]
    if "--baseline" in sys.argv:
        pass
    for mutation in names:
        print(f"{mutation}: {run(mutation)}", flush=True)
