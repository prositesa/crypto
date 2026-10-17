"""Hand-rolled mutation runner for task T9 (scratch): apply one edit, run the tests, restore."""

import subprocess
import sys
from pathlib import Path

import os
import shutil

REAL = Path("C:/Users/NSDAA/CRYPTO")
ROOT = REAL / ".cache/t9/mut"
SRC = ROOT / "src/trader_domain/market_quality.py"
KEYS = ROOT / "src/trader/config/keys.py"


def sync() -> None:
    """Copy what the mutation tests need into a private tree: the shared tree is never mutated."""
    if ROOT.exists():
        shutil.rmtree(ROOT)
    ROOT.mkdir(parents=True)
    ignore = shutil.ignore_patterns("__pycache__", "*.pyc")
    for name in ("src", "docs", "config"):
        shutil.copytree(REAL / name, ROOT / name, ignore=ignore)
    (ROOT / "tests/unit").mkdir(parents=True)
    for name in ("tests/__init__.py", "tests/conftest.py", "tests/unit/__init__.py", "pyproject.toml"):
        shutil.copy2(REAL / name, ROOT / name)
    for name in ("tests/unit/domain", "tests/unit/config"):
        shutil.copytree(REAL / name, ROOT / name, ignore=ignore)


sync()
TESTS = [
    "tests/unit/domain/test_market_quality.py",
    "tests/unit/domain/test_market_quality_rules.py",
    "tests/unit/domain/test_market_quality_aggregation.py",
    "tests/unit/domain/test_market_quality_properties.py",
    "tests/unit/config/test_market_data_keys.py",
    "tests/unit/config/test_defaults.py",
]
PY = str(REAL / ".venv/Scripts/python.exe")

MUTATIONS = [
    # (label, file, old, new)
    (
        "conn silence > to >=",
        SRC,
        "if silence_ns > policy.conn_silence_ms * NS_PER_MS:",
        "if silence_ns >= policy.conn_silence_ms * NS_PER_MS:",
    ),
    (
        "mark age > to >=",
        SRC,
        "    if age_ns > limit_ms * NS_PER_MS:\n        return _make(\n            InputKind.MARK,",
        "    if age_ns >= limit_ms * NS_PER_MS:\n        return _make(\n            InputKind.MARK,",
    ),
    (
        "mark default 4000 to 7000",
        KEYS,
        '"data.max_age_ms.mark",\n    default=4000,',
        '"data.max_age_ms.mark",\n    default=7000,',
    ),
    (
        "QUIET without a proof",
        SRC,
        "    if _proof_covers(proof, since, policy, now_mono_ns):",
        "    if True:",
    ),
    (
        "proof age ignored",
        SRC,
        "    return age_ns <= policy.verify_max_age_s * NS_PER_S and (\n"
        "        proof.verified_at_mono_ns >= silence_start_ns\n    )",
        "    return proof.verified_at_mono_ns >= silence_start_ns",
    ),
    (
        "proof before the silence accepted",
        SRC,
        "    return age_ns <= policy.verify_max_age_s * NS_PER_S and (\n"
        "        proof.verified_at_mono_ns >= silence_start_ns\n    )",
        "    return age_ns <= policy.verify_max_age_s * NS_PER_S",
    ),
    (
        "grace ignored",
        SRC,
        "proof for proof in facts.proofs if now_mono_ns - proof.verified_at_mono_ns >= grace_ns",
        "proof for proof in facts.proofs if now_mono_ns - proof.verified_at_mono_ns >= 0",
    ),
    (
        "grace boundary >= to >",
        SRC,
        "proof for proof in facts.proofs if now_mono_ns - proof.verified_at_mono_ns >= grace_ns",
        "proof for proof in facts.proofs if now_mono_ns - proof.verified_at_mono_ns > grace_ns",
    ),
    (
        "throttled floor replaced by realtime floor",
        SRC,
        "    floor_ms = policy.max_age_book_top_throttled_ms if throttled else policy.max_age_book_top_ms",
        "    floor_ms = policy.max_age_book_top_ms",
    ),
    (
        "throttled grace replaced by realtime grace",
        SRC,
        "    grace_ms = policy.verify_grace_throttled_ms if facts.throttled else policy.verify_grace_ms",
        "    grace_ms = policy.verify_grace_ms",
    ),
    (
        "session turns STALE into QUIET",
        SRC,
        "    if _proof_covers(proof, since, policy, now_mono_ns):\n        reason",
        "    if _proof_covers(proof, since, policy, now_mono_ns) or facts.session_no_trading:\n        reason",
    ),
    (
        "UNKNOWN mapped to PASS",
        SRC,
        "    if state is DataState.UNKNOWN:\n        return VerdictStatus.UNKNOWN\n    return VerdictStatus.FAIL",
        "    if state is DataState.UNKNOWN:\n        return VerdictStatus.PASS\n    return VerdictStatus.FAIL",
    ),
    (
        "EXCLUDED scored",
        SRC,
        "    if admission is Admission.EXCLUDED:\n        return excluded_verdict(",
        "    if admission is Admission.EXCLUDED and False:\n        return excluded_verdict(",
    ),
    (
        "hysteresis clear hold removed",
        SRC,
        "        if now - track.clearing_since_ns < self._policy.clear_hold_ns * factor:",
        "        if False:",
    ),
    (
        "hysteresis clear hold >= to >",
        SRC,
        "        if now - track.clearing_since_ns < self._policy.clear_hold_ns * factor:",
        "        if now - track.clearing_since_ns <= self._policy.clear_hold_ns * factor:",
    ),
    (
        "hysteresis long clear factor removed",
        SRC,
        "        factor = STRUCTURAL_CLEAR_FACTOR if track.long_clear else 1",
        "        factor = 1",
    ),
    (
        "hold of a statistical failure ignored",
        SRC,
        "            if now - track.pending_since_ns < hold_ns:",
        "            if False:",
    ),
    (
        "deviation against the index",
        SRC,
        "_ARITHMETIC.divide(_ARITHMETIC.abs(_ARITHMETIC.subtract(mid, mark)), mark)",
        "_ARITHMETIC.divide(_ARITHMETIC.abs(_ARITHMETIC.subtract(mid, mark_price.index)), mark_price.index)",
    ),
    (
        "absolute latency without uncertainty",
        SRC,
        "        worst_ms = p95 + uncertainty_ms",
        "        worst_ms = p95",
    ),
    (
        "breadth counts QUIET in the denominator",
        SRC,
        "    counted = [item for item in scored if item.own_state is not DataState.QUIET]",
        "    counted = list(scored)",
    ),
    (
        "tick check applied to the mark",
        SRC,
        "    if top is not None and mark is not None and _is_positive(mark.mark):",
        "    if mark is not None and _is_positive(mark.mark):\n"
        "        found.extend(_book_price_findings(record, mark.mark))\n"
        "    if top is not None and mark is not None and _is_positive(mark.mark):",
    ),
    (
        "latency max > to >=",
        SRC,
        "        if worst_ms > policy.max_lag_ms:",
        "        if worst_ms >= policy.max_lag_ms:",
    ),
    (
        "latency warn > to >=",
        SRC,
        "        elif worst_ms > policy.lag_warn_ms:",
        "        elif worst_ms >= policy.lag_warn_ms:",
    ),
    (
        "excess fail > to >=",
        SRC,
        "    if excess > policy.lag_excess_fail_ms:",
        "    if excess >= policy.lag_excess_fail_ms:",
    ),
    (
        "excess warn > to >=",
        SRC,
        "    elif excess > policy.lag_excess_warn_ms:",
        "    elif excess >= policy.lag_excess_warn_ms:",
    ),
    (
        "rest rtt fail > to >=",
        SRC,
        "        if median > policy.rest_rtt_fail_ms:",
        "        if median >= policy.rest_rtt_fail_ms:",
    ),
    (
        "rest rtt warn > to >=",
        SRC,
        "        elif median > policy.rest_rtt_warn_ms:",
        "        elif median >= policy.rest_rtt_warn_ms:",
    ),
    (
        "loop lag fail > to >=",
        SRC,
        "    if p99 > policy.loop_lag_fail_ms:",
        "    if p99 >= policy.loop_lag_fail_ms:",
    ),
    (
        "loop lag warn > to >=",
        SRC,
        "    if p99 > policy.loop_lag_warn_ms:",
        "    if p99 >= policy.loop_lag_warn_ms:",
    ),
    (
        "deviation fail > to >=",
        SRC,
        "        if deviation > Decimal(policy.max_dev_bps):",
        "        if deviation >= Decimal(policy.max_dev_bps):",
    ),
    (
        "deviation warn > to >=",
        SRC,
        "        elif deviation > Decimal(policy.warn_dev_bps):",
        "        elif deviation >= Decimal(policy.warn_dev_bps):",
    ),
    (
        "silence limit <= to <",
        SRC,
        "    if silence_ns <= limit_ms * NS_PER_MS:",
        "    if silence_ns < limit_ms * NS_PER_MS:",
    ),
    (
        "book verify age > to >=",
        SRC,
        "verify_age_ns is None or verify_age_ns > policy.verify_max_age_s * NS_PER_S",
        "verify_age_ns is None or verify_age_ns >= policy.verify_max_age_s * NS_PER_S",
    ),
    (
        "book resyncs > to >=",
        SRC,
        "facts.resyncs_in_window > policy.max_resyncs_per_hour",
        "facts.resyncs_in_window >= policy.max_resyncs_per_hour",
    ),
    (
        "backfill deadline > to >=",
        SRC,
        "        if hole_ns > policy.backfill_deadline_s * NS_PER_S:",
        "        if hole_ns >= policy.backfill_deadline_s * NS_PER_S:",
    ),
    (
        "storm >= to >",
        SRC,
        "    if count >= policy.reconnect_storm_n:",
        "    if count > policy.reconnect_storm_n:",
    ),
    (
        "burst >= to >",
        SRC,
        "    if count >= policy.reconnect_warn_n:",
        "    if count > policy.reconnect_warn_n:",
    ),
    (
        "reconnect window >= to >",
        SRC,
        "count = sum(1 for stamp in reconnect_mono_ns if stamp >= horizon)",
        "count = sum(1 for stamp in reconnect_mono_ns if stamp > horizon)",
    ),
    (
        "breadth fault >= to >",
        SRC,
        "    if share >= policy.global_stale_frac:",
        "    if share > policy.global_stale_frac:",
    ),
    (
        "breadth warn >= to >",
        SRC,
        "    if share >= policy.global_warn_frac:",
        "    if share > policy.global_warn_frac:",
    ),
    (
        "listing age > to >=",
        SRC,
        "if listing_age_ns is None or listing_age_ns > listing_max_age_ns:",
        "if listing_age_ns is None or listing_age_ns >= listing_max_age_ns:",
    ),
    (
        "overage > to >=",
        SRC,
        "    return lag_ms > policy.max_msg_age_ms",
        "    return lag_ms >= policy.max_msg_age_ms",
    ),
    (
        "subscription deadline > to >=",
        SRC,
        "waited_ns is not None and waited_ns > deadline_ns",
        "waited_ns is not None and waited_ns >= deadline_ns",
    ),
    (
        "clock step > to >=",
        SRC,
        "    return abs(wall_delta_ns - mono_delta_ns) > allowance_ns",
        "    return abs(wall_delta_ns - mono_delta_ns) >= allowance_ns",
    ),
    (
        "band high > to >=",
        SRC,
        "(high is not None and price > high)",
        "(high is not None and price >= high)",
    ),
    (
        "band low < to <=",
        SRC,
        "(low is not None and price < low)",
        "(low is not None and price <= low)",
    ),
    (
        "window prune < to <=",
        SRC,
        "while self._samples and self._samples[0][0] < horizon:",
        "while self._samples and self._samples[0][0] <= horizon:",
    ),
    (
        "rest rtt age >= to >",
        SRC,
        "[rtt for stamp, rtt in samples if stamp >= horizon]",
        "[rtt for stamp, rtt in samples if stamp > horizon]",
    ),
    (
        "ordering strict >= to >",
        SRC,
        "broken = low >= high if rule.strict else low > high",
        "broken = low > high if rule.strict else low > high",
    ),
    (
        "ordering non-strict > to >=",
        SRC,
        "broken = low >= high if rule.strict else low > high",
        "broken = low >= high if rule.strict else low >= high",
    ),
    (
        "latency class codes ignored",
        SRC,
        "    if kind in _LATENCY_KINDS:\n        return NoTradeCode.ABNORMAL_LATENCY",
        "    if False:\n        return NoTradeCode.ABNORMAL_LATENCY",
    ),
    (
        "floor ignores latency fail",
        SRC,
        "    if latency.status in (VerdictStatus.WARN, VerdictStatus.FAIL):",
        "    if latency.status in (VerdictStatus.WARN,):",
    ),
    (
        "gate opens on unknown feed",
        SRC,
        "state.rank <= DataState.LAGGING.rank and global_state in (\n"
        "        GlobalState.OK,\n        GlobalState.DEGRADED,\n    )",
        "state.rank <= DataState.LAGGING.rank and global_state in (\n"
        "        GlobalState.OK,\n        GlobalState.DEGRADED,\n        GlobalState.UNKNOWN,\n    )",
    ),
    (
        "missing input counted fresh",
        SRC,
        "    return _make(kind, DataState.UNKNOWN, (Reason.INPUT_MISSING,), since=now_mono_ns)",
        "    return _make(kind, DataState.FRESH, since=now_mono_ns)",
    ),
    (
        "silence cap removed",
        SRC,
        "    return min(max(wanted_ms, floor_ms), cap_ms)",
        "    return max(wanted_ms, floor_ms)",
    ),
    (
        "percentile rank off by one",
        SRC,
        "    return -(-percent * count // PERCENT_FULL)",
        "    return -(-percent * count // PERCENT_FULL) + 1 if count > 1 else 1",
    ),
    (
        "baseline never recorded",
        SRC,
        "                self._points.append((recv_mono_ns, current.p50))",
        "                pass",
    ),
    (
        "proof GAP check skipped",
        SRC,
        "    if proof.rest_update_id > local_id:\n        return _Finding(DataState.GAP, Reason.REST_AHEAD)",
        "    if False:\n        return _Finding(DataState.GAP, Reason.REST_AHEAD)",
    ),
    (
        "desync check skipped",
        SRC,
        "    if proof.rest_update_id == local_id and not proof.top_matches:",
        "    if False:",
    ),
    (
        "heartbeat check skipped",
        SRC,
        "    if not heartbeat_ok:\n        return _make(InputKind.BOOK_TOP, DataState.STALE",
        "    if False:\n        return _make(InputKind.BOOK_TOP, DataState.STALE",
    ),
    (
        "connection dependency skipped for top",
        SRC,
        "    if connection is DataState.DISCONNECTED:\n        return _make(\n            InputKind.BOOK_TOP,",
        "    if False:\n        return _make(\n            InputKind.BOOK_TOP,",
    ),
    (
        "empty side check skipped",
        SRC,
        "        if price == 0 and qty == 0:\n            empty_side = True",
        "        if False:\n            empty_side = True",
    ),
    ("crossed check skipped", SRC, "    elif top.is_crossed:", "    elif False:"),
    ("percent band skipped", SRC, "    if _band_breached(record, top, mark):", "    if False:"),
    (
        "hold of band removed",
        SRC,
        "_Finding(DataState.INVALID, Reason.OUTSIDE_PERCENT_BAND, policy.enter_hold_dev_ms)",
        "_Finding(DataState.INVALID, Reason.OUTSIDE_PERCENT_BAND)",
    ),
    (
        "hold of latency removed",
        SRC,
        "found.append(_Finding(DataState.STALE, Reason.LAG_ABOVE_MAX, policy.enter_hold_lag_ms))",
        "found.append(_Finding(DataState.STALE, Reason.LAG_ABOVE_MAX))",
    ),
    (
        "bar due without allowance",
        SRC,
        "due_open = last_closed_open_ms(exchange_now_ms, fact.timeframe, policy.max_age_bar_close_ms)",
        "due_open = last_closed_open_ms(exchange_now_ms, fact.timeframe, 0)",
    ),
    (
        "resync pending ignored",
        SRC,
        "    if resync_pending or step_detected:",
        "    if step_detected:",
    ),
    (
        "rest fallback mark not degraded",
        SRC,
        "        fresh_state = DataState.LAGGING\n",
        "        fresh_state = DataState.FRESH\n",
    ),
]

only = sys.argv[1:]
survivors = []
for label, path, old, new in MUTATIONS:
    if only and not any(item in label for item in only):
        continue
    original = path.read_bytes()
    text = original.decode("utf-8")
    if text.count(old) != 1:
        print(f"SKIPPED (snippet found {text.count(old)} times): {label}", flush=True)
        continue
    try:
        path.write_bytes(text.replace(old, new).encode("utf-8"))
        run = subprocess.run(
            [
                PY,
                "-X",
                "utf8",
                "-m",
                "pytest",
                "-x",
                "-q",
                "--tb=no",
                "-p",
                "no:cacheprovider",
                "--no-header",
                *TESTS,
            ],
            cwd=ROOT,
            env={**os.environ, "PYTHONPATH": f"{ROOT / 'src'};{ROOT}", "HYPOTHESIS_PROFILE": "dev"},
            capture_output=True,
            text=True,
            timeout=600,
            check=False,
        )
    finally:
        path.write_bytes(original)
    failed = [line for line in run.stdout.splitlines() if line.startswith("FAILED")]
    if failed:
        print(f"KILLED   | {label} | {failed[0][7:].split(' - ')[0]}", flush=True)
    else:
        tail = run.stdout.strip().splitlines()[-1] if run.stdout.strip() else run.stderr[-200:]
        print(f"SURVIVED | {label} | {tail}", flush=True)
        survivors.append(label)
print("survivors:", survivors)
