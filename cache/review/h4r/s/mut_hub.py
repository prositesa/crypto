"""Boundary flips of hub-side thresholds against the hub tests that own them (review copy only)."""
import pathlib, subprocess, sys, os, time
WORK = pathlib.Path("C:/Users/NSDAA/CRYPTO/.cache/review/h4r/work")
T = "tests/unit/marketdata/"
MUTANTS = [
    ("src/trader/marketdata/publisher.py", 472, "mark.state.rank <= DataState.LAGGING.rank", "mark.state.rank < DataState.LAGGING.rank", [T + "test_publisher.py", T + "test_hub_verdicts.py"]),
    ("src/trader/marketdata/state.py", 790, "<= self._verdict_max_age_ns", "< self._verdict_max_age_ns", [T + "test_view.py", T + "test_state_unproven.py"]),
    ("src/trader/marketdata/state.py", 805, "<= self._verdict_max_age_ns", "< self._verdict_max_age_ns", [T + "test_view.py", T + "test_state_unproven.py"]),
    ("src/trader/marketdata/reconcile.py", 629, ">= RECOVERY_WINDOW_NS", "> RECOVERY_WINDOW_NS", [T + "test_reconcile.py"]),
    ("src/trader/marketdata/reconcile.py", 631, ">= self._settings.max_recoveries_per_hour", "> self._settings.max_recoveries_per_hour", [T + "test_reconcile.py"]),
    ("src/trader/marketdata/refresh.py", 395, "self._dead_since < self._dead_after_ns", "self._dead_since <= self._dead_after_ns", [T + "test_refresh.py"]),
    ("src/trader/marketdata/session.py", 1257, "<= policy.conn_silence_ms", "< policy.conn_silence_ms", [T + "test_session.py", T + "test_refresh.py", T + "test_hub_verdicts.py"]),
    ("src/trader/marketdata/reconcile.py", 578, "self._pending[0][0] <= now_mono_ns", "self._pending[0][0] < now_mono_ns", [T + "test_reconcile.py"]),
]
env = dict(os.environ, PYTHONPATH=str(WORK / "src"), PYTHONDONTWRITEBYTECODE="1")
for rel, line_no, old, new, tests in MUTANTS:
    path = WORK / rel
    original = path.read_bytes()
    lines = original.split(b"\n")
    if old.encode() not in lines[line_no - 1]:
        print("NOT FOUND", rel, line_no); continue
    lines[line_no - 1] = lines[line_no - 1].replace(old.encode(), new.encode(), 1)
    path.write_bytes(b"\n".join(lines))
    try:
        t = time.time()
        proc = subprocess.run([sys.executable, "-m", "pytest", "-x", "-q", "-p", "no:cacheprovider", "--rootdir", str(WORK), *[str(WORK / x) for x in tests]],
                              cwd=WORK, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900)
        failing = [l for l in proc.stdout.splitlines() if l.startswith("FAILED")][:1]
        print((rel.split("/")[-1], line_no, f"{old} -> {new}"), "KILLED " + (failing[0][7:100] if failing else proc.stdout.splitlines()[-1][:80]) if proc.returncode else "SURVIVED", f"{time.time()-t:.0f}s", flush=True)
    finally:
        path.write_bytes(original)
