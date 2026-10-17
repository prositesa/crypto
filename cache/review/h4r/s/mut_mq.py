"""Boundary-flip mutants of every threshold comparison in market_quality.py, against the domain tests.

Each mutant is applied to the review copy, the five domain test files run (-x), the file restored.
"""
import pathlib, subprocess, sys, os, time
WORK = pathlib.Path("C:/Users/NSDAA/CRYPTO/.cache/review/h4r/work")
TARGET = WORK / "src/trader_domain/market_quality.py"
TESTS = [str(WORK / "tests/unit/domain" / f) for f in (
    "test_market_quality.py", "test_market_quality_aggregation.py", "test_market_quality_hardening.py",
    "test_market_quality_properties.py", "test_market_quality_rules.py")]
MUTANTS = [
    (1144, "lag_ms > policy", "lag_ms >= policy"),
    (1291, "silence_ns > policy", "silence_ns >= policy"),
    (1314, "waited_ns > deadline_ns", "waited_ns >= deadline_ns"),
    (1378, "age_ns > limit_ms", "age_ns >= limit_ms"),
    (1463, ">= grace_ns", "> grace_ns"),
    (1469, "rest_update_id > local_id", "rest_update_id >= local_id"),
    (1521, "silence_ns <= limit_ms", "silence_ns < limit_ms"),
    (1565, "age_ns <= policy", "age_ns < policy"),
    (1566, "verified_at_mono_ns >= silence_start_ns", "verified_at_mono_ns > silence_start_ns"),
    (1592, "price < record.min_price", "price <= record.min_price"),
    (1592, "price > record.max_price", "price >= record.max_price"),
    (1627, "price > high", "price >= high"),
    (1627, "price < low", "price <= low"),
    (1671, "deviation > Decimal(policy.max_dev_bps)", "deviation >= Decimal(policy.max_dev_bps)"),
    (1677, "deviation > Decimal(policy.warn_dev_bps)", "deviation >= Decimal(policy.warn_dev_bps)"),
    (1755, "resyncs_in_window > policy", "resyncs_in_window >= policy"),
    (1757, ">= TOPCHECK_MISMATCH_LIMIT", "> TOPCHECK_MISMATCH_LIMIT"),
    (1764, "verify_age_ns > policy", "verify_age_ns >= policy"),
    (1810, "due_since_ms > policy", "due_since_ms >= policy"),
    (1824, "latest < due_open", "latest <= due_open"),
    (1835, "hole_ns > policy", "hole_ns >= policy"),
    (1890, "listing_age_ns > listing_max_age_ns", "listing_age_ns >= listing_max_age_ns"),
    (1922, "stats.n < MIN_LAG_SAMPLES", "stats.n <= MIN_LAG_SAMPLES"),
    (1944, "p95 < -(uncertainty_ms + tolerance_ms)", "p95 <= -(uncertainty_ms + tolerance_ms)"),
    (1949, "worst_ms > policy.max_lag_ms", "worst_ms >= policy.max_lag_ms"),
    (1951, "worst_ms > policy.lag_warn_ms", "worst_ms >= policy.lag_warn_ms"),
    (1953, "excess > policy.lag_excess_fail_ms", "excess >= policy.lag_excess_fail_ms"),
    (1955, "excess > policy.lag_excess_warn_ms", "excess >= policy.lag_excess_warn_ms"),
    (1988, "median > policy.rest_rtt_fail_ms", "median >= policy.rest_rtt_fail_ms"),
    (1990, "median > policy.rest_rtt_warn_ms", "median >= policy.rest_rtt_warn_ms"),
    (2002, "stats.n < MIN_LAG_SAMPLES", "stats.n <= MIN_LAG_SAMPLES"),
    (2010, "p99 > policy.loop_lag_fail_ms", "p99 >= policy.loop_lag_fail_ms"),
    (2014, "p99 > policy.loop_lag_warn_ms", "p99 >= policy.loop_lag_warn_ms"),
    (2030, "stamp >= horizon", "stamp > horizon"),
    (2032, "count >= policy.reconnect_storm_n", "count > policy.reconnect_storm_n"),
    (2036, "count >= policy.reconnect_warn_n", "count > policy.reconnect_warn_n"),
    (2054, "> allowance_ns", ">= allowance_ns"),
    (2108, "share >= policy.global_stale_frac", "share > policy.global_stale_frac"),
    (2112, "share >= policy.global_warn_frac", "share > policy.global_warn_frac"),
    (2136, "state.rank <= DataState.LAGGING.rank", "state.rank < DataState.LAGGING.rank"),
    (2477, "now - track.pending_since_ns < hold_ns", "now - track.pending_since_ns <= hold_ns"),
    (2515, "now - track.clearing_since_ns < self._policy", "now - track.clearing_since_ns <= self._policy"),
    (1034, "self._samples[0][0] < horizon", "self._samples[0][0] <= horizon"),
    (1110, "stamp >= horizon", "stamp > horizon"),
    (1240, "stamp >= horizon", "stamp > horizon"),
    (1096, "recv_mono_ns >= self._next_point_ns", "recv_mono_ns > self._next_point_ns"),
    (1098, "current.n >= MIN_LAG_SAMPLES", "current.n > MIN_LAG_SAMPLES"),
    (858, "worst_age_ms >= values", "worst_age_ms > values"),
    (601, "found.state.rank > DataState.LAGGING.rank", "found.state.rank >= DataState.LAGGING.rank"),
    (456, "state.rank <= DataState.LAGGING.rank", "state.rank < DataState.LAGGING.rank"),
    (2485, "shown.state.rank >= DataState.LAGGING.rank", "shown.state.rank > DataState.LAGGING.rank"),
    (2529, "verdict.state.rank <= DataState.LAGGING.rank", "verdict.state.rank < DataState.LAGGING.rank"),
]
original = TARGET.read_text(encoding="utf-8")
lines = original.split("\n")
env = dict(os.environ, PYTHONPATH=str(WORK / "src"), PYTHONDONTWRITEBYTECODE="1")
results = []
try:
    for line_no, old, new in MUTANTS:
        text = lines[line_no - 1]
        if old not in text:
            results.append((line_no, old, "NOT FOUND")); continue
        mutated = lines.copy(); mutated[line_no - 1] = text.replace(old, new, 1)
        TARGET.write_text("\n".join(mutated), encoding="utf-8")
        t = time.time()
        proc = subprocess.run([sys.executable, "-m", "pytest", "-x", "-q", "-p", "no:cacheprovider", "--rootdir", str(WORK), *TESTS],
                              cwd=WORK, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600)
        killed = proc.returncode != 0
        failing = [l for l in proc.stdout.splitlines() if l.startswith("FAILED")][:1]
        results.append((line_no, f"{old} -> {new}", "KILLED " + (failing[0][7:90] if failing else "") if killed else "SURVIVED"))
        print(results[-1], f"{time.time()-t:.0f}s", flush=True)
finally:
    TARGET.write_text(original, encoding="utf-8")
print("SURVIVORS:")
for r in results:
    if r[2] in ("SURVIVED", "NOT FOUND"): print("  ", r)
