"""Scratch mutation runner (hardening fix): edits ONLY the copy under .cache/h_fix2/tree.

Each mutant: (file relative to the copy, exact old text, new text, tests to run). The runner checks
that the old text occurs exactly once, applies the edit, runs the tests with the copy first on the
path, restores the file and prints KILLED (tests failed) or SURVIVED with the first failing test.
Run: python -I -X utf8 mutate.py [NAME ...]
"""

import os
import pathlib
import subprocess
import sys

TREE = pathlib.Path("C:/Users/NSDAA/CRYPTO/.cache/h_fix2/tree")
PY = "C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe"

R = "src/trader/marketdata/reconcile.py"
Q = "src/trader_domain/market_quality.py"
P = "src/trader/marketdata/publisher.py"
B = "src/trader/marketdata/book_sync.py"
SUP = "src/trader/marketdata/supervisor.py"
LINK = "src/trader/marketdata/link.py"
ROT = "src/trader/marketdata/rotation.py"
WS = "src/trader/adapters/base/transport/ws_transport.py"
SES = "src/trader/marketdata/session.py"
HIST = "src/trader/marketdata/history.py"
REND = "src/trader/admin/ctl/market_render.py"

T_RECON = "tests/unit/marketdata/test_reconcile.py"
T_PUB = "tests/unit/marketdata/test_publisher.py"
T_RULES = "tests/unit/domain/test_market_quality_rules.py"
T_THR = "tests/unit/marketdata/test_hub_throttled_grace.py"
T_REPLAY = "tests/integration/marketdata/test_replay_throttled.py"
T_LOST = "tests/unit/marketdata/test_book_lost_depth.py"
T_SUPROT = "tests/unit/marketdata/test_supervisor_rotation.py"

MUTANTS: dict[str, tuple[str, str, str, list[str]]] = {
    # --- H1-01 / H4-F2: the throttled grace, the class of a seeded top, the covering proof ---
    "grace_8000": (
        "src/trader/config/keys.py",
        "    default=30000,\n    source=(\n        \"Phase 3 decision D12: the same grace",
        "    default=8000,\n    source=(\n        \"Phase 3 decision D12: the same grace",
        [T_REPLAY],
    ),
    "grace_8000_hub": (
        "src/trader/config/keys.py",
        "    default=30000,\n    source=(\n        \"Phase 3 decision D12: the same grace",
        "    default=8000,\n    source=(\n        \"Phase 3 decision D12: the same grace",
        [T_THR],
    ),
    "reseed_realtime": (
        R,
        "source_class=SourceClass.REALTIME if realtime else SourceClass.THROTTLED,",
        "source_class=SourceClass.REALTIME,",
        [T_RECON],
    ),
    "reseed_realtime_hub": (
        R,
        "source_class=SourceClass.REALTIME if realtime else SourceClass.THROTTLED,",
        "source_class=SourceClass.REALTIME,",
        [T_THR],
    ),
    "cover_needs_grace": (
        Q,
        "        and proof.rest_update_id <= local_id\n        and proof.top_matches\n    ]",
        "        and proof.rest_update_id <= local_id\n        and proof.top_matches\n"
        "        and now_mono_ns - proof.verified_at_mono_ns >= policy.verify_grace_ms * NS_PER_MS\n"
        "    ]",
        [T_PUB],
    ),
    "cover_ignores_ahead": (
        Q,
        "        and proof.rest_update_id <= local_id\n        and proof.top_matches\n    ]",
        "        and proof.top_matches\n    ]",
        [T_RULES, T_PUB],
    ),
    "cover_ignores_mismatch": (
        Q,
        "        and proof.rest_update_id <= local_id\n        and proof.top_matches\n    ]",
        "        and proof.rest_update_id <= local_id\n    ]",
        [T_RULES, T_PUB],
    ),
    "cover_oldest": (
        Q,
        "    return max(covering, key=lambda proof: proof.verified_at_mono_ns, default=None)",
        "    return min(covering, key=lambda proof: proof.verified_at_mono_ns, default=None)",
        [T_RULES, T_PUB],
    ),
    "followup_latest_only": (
        R,
        "            row = next(\n                (\n                    kept\n"
        "                    for kept in self._ledger.rows(item.symbol)\n"
        "                    if kept.verified_at_mono_ns == item.verified_at_mono_ns\n"
        "                ),\n                None,\n            )",
        "            row = self._ledger.latest(item.symbol)\n"
        "            if row is not None and row.verified_at_mono_ns != item.verified_at_mono_ns:\n"
        "                row = None",
        [T_RECON],
    ),
    "rows_two": (
        R,
        "        self._ledger = ProofLedger(rows_for(settings))",
        "        self._ledger = ProofLedger()",
        [T_RECON],
    ),
    # --- H4-F1: early proofs ---
    "no_early_proof": (
        P,
        "        not facts.throttled\n        and verdict.state is DataState.STALE",
        "        False\n        and verdict.state is DataState.STALE",
        [T_PUB],
    ),
    "no_early_proof_replay": (
        P,
        "        not facts.throttled\n        and verdict.state is DataState.STALE",
        "        False\n        and verdict.state is DataState.STALE",
        ["tests/integration/marketdata/test_replay_no_flap.py"],
    ),
    "early_proof_for_throttled": (
        P,
        "        not facts.throttled\n        and verdict.state is DataState.STALE",
        "        True\n        and verdict.state is DataState.STALE",
        [T_PUB],
    ),
    "pending_ignored": (
        Q,
        "    if facts.proof_pending:\n        evidence.append",
        "    if False:\n        evidence.append",
        [T_RULES, T_PUB],
    ),
    "ask_after_failure": (
        R,
        "        if not self._listings.listing(venue) or venue in self._failed_last:",
        "        if not self._listings.listing(venue):",
        [T_RECON],
    ),
    "ask_inside_throttle": (
        R,
        "        if due - now_mono_ns > EARLY_PROOF_SPACING_NS:\n"
        "            self._counters.early_proofs_refused += 1\n            return False",
        "        if False:\n            self._counters.early_proofs_refused += 1\n            return False",
        [T_RECON],
    ),
    "ask_no_bound": (
        R,
        "            return now_mono_ns - asked <= EARLY_PROOF_WAIT_NS",
        "            return True",
        [T_RECON],
    ),
    "answered_by_an_older_read": (
        R,
        "        if asked is not None and asked <= started:",
        "        if asked is not None:",
        [T_RECON],
    ),
    "failed_read_keeps_ask": (
        R,
        "            self._asked_at.pop(venue, None)  # no early proof comes from a failing host",
        "            self._answered(venue, started)  # no early proof comes from a failing host",
        [T_RECON],
    ),
    "inflight_ask_pushed_back": (
        R,
        "        if venue in self._asked_at:  # asked while this read was out: the next read answers it\n"
        "            self._next_at[venue] = min(self._next_at[venue], started + EARLY_PROOF_SPACING_NS)\n",
        "",
        [T_RECON],
    ),
    "ask_not_scheduled": (
        R,
        "        self._next_at[venue] = min(self._next_at.get(venue, due), due)\n",
        "",
        [T_RECON],
    ),
    # --- H2-1: lost depth events and the ticker guard ---
    "malformed_not_pulled": (
        B,
        "            self._pull_book(entry, SyncReason.DEPTH_LOST, receipt.mono_ns)",
        "            pass",
        [T_LOST],
    ),
    "ingest_malformed_silent": (
        "src/trader/marketdata/ingest.py",
        "                self._malformed(decoded, frame, source)\n",
        "",
        ["tests/unit/marketdata/test_ingest.py"],
    ),
    "hub_malformed_unwired": (
        SES,
        "                malformed_sink=self._sync.on_malformed,\n",
        "",
        ["tests/unit/marketdata/test_hub_verdicts.py"],
    ),
    "ticker_guard_off": (
        B,
        "        if ahead and entry.generation.last_frame_ns - ahead[0][1] > self._grace_ns:",
        "        if False:",
        [T_LOST],
    ),
    "ticker_guard_wall_clock": (
        B,
        "        if ahead and entry.generation.last_frame_ns - ahead[0][1] > self._grace_ns:",
        "        if ahead and now - ahead[0][1] > self._grace_ns:",
        [T_LOST],
    ),
    "ticker_never_settled": (
        B,
        "            _settle_ahead(entry.ahead, serving.last_update_id)\n",
        "",
        [T_LOST],
    ),
    "throttled_row_ahead": (
        B,
        "        if event.stream in source.throttled:\n            return\n        entry = generation",
        "        entry = generation",
        [T_LOST],
    ),
    # --- H3-F1: a failed replacement of a rotation ---
    "rotation_drops_failure": (
        SUP,
        "                    if ended_unopened:\n"
        "                        retry_after_ns = self._replacement_wait(new.task)\n",
        "",
        [T_SUPROT],
    ),
    "replacement_counts": (
        LINK,
        "        return self._judge(failure, 0)",
        "        return self.fail(0, failure)",
        ["tests/unit/marketdata/test_link.py"],
    ),
    "rotation_retry_fixed": (
        ROT,
        "            self._not_before_ns = now_mono_ns + max(ROTATION_RETRY_NS, retry_after_ns)",
        "            self._not_before_ns = now_mono_ns + ROTATION_RETRY_NS",
        ["tests/unit/marketdata/test_rotation.py"],
    ),
    "ban_not_all_hosts": (
        SUP,
        "        if decision.ban_all_hosts:\n"
        "            self._s.budget.block_all_until(self._clock.monotonic_ns() + wait)\n"
        "        return wait",
        "        return wait",
        [T_SUPROT],
    ),
    "replacement_not_reported": (
        SUP,
        "        wait = decision.delay_ns\n        if decision.report_status is not None:\n"
        "            wait = max(wait, self._report_throttle(decision) * NS_PER_S)\n"
        "        if decision.ban_all_hosts:\n            self._s.budget.block_all_until(self._clock",
        "        wait = decision.delay_ns\n"
        "        if decision.ban_all_hosts:\n            self._s.budget.block_all_until(self._clock",
        [T_SUPROT],
    ),
    # --- H3-F2: a connect cancelled after its handshake finished ---
    "connect_race_leaks": (
        WS,
        "        except asyncio.CancelledError:\n            _abort_when_opened(task)\n",
        "        except asyncio.CancelledError:\n",
        ["tests/contract/stream/test_ws_transport_cancel.py"],
    ),
    # --- H6-F1: the reserve of the shared pool ---
    "pool_room_always": (
        SES,
        "        return pool.used_estimate + weight <= pool.cap_non_protect - reserve",
        "        return True",
        ["tests/unit/marketdata/test_hub_pool_reserve.py"],
    ),
    "pool_no_pending": (
        SES,
        "        reserve = self._urgent_reserve + pending * self._snapshot_weight",
        "        reserve = self._urgent_reserve",
        ["tests/unit/marketdata/test_hub_pool_reserve.py"],
    ),
    "pacer_ignores_room": (
        HIST,
        "            if self._room is not None and not self._room(weight):",
        "            if False:",
        ["tests/unit/marketdata/test_history_bootstrap.py"],
    ),
    "pace_rule_removed": (
        "src/trader/config/consistency.py",
        "    issues += _history_pace(values)\n",
        "",
        ["tests/unit/config/test_history_keys.py"],
    ),
    "urgent_weight_89": (
        "src/trader_domain/market_ports.py",
        "URGENT_READS_WEIGHT: Final = 90",
        "URGENT_READS_WEIGHT: Final = 89",
        ["tests/unit/marketdata/test_hub_pool_reserve.py"],
    ),
    # --- H6-F2: the wait of a 429 or a 418 ---
    "client_drops_asked_wait": (
        "src/trader/adapters/binance/market_client.py",
        "            asked_wait_s=outcome.retry_after_s if waiting else None,",
        "            asked_wait_s=None,",
        ["tests/unit/binance_market/test_market_client_failures.py"],
    ),
    "reader_drops_waits": (
        "src/trader/sys/marketcheck/runner.py",
        "                asked_wait_s=error.asked_wait_s,",
        "                asked_wait_s=None,",
        ["tests/unit/marketcheck/test_runner.py"],
    ),
    "notice_ignores_pool": (
        REND,
        "        known += [w for w in (pool.ban_remaining_s, pool.throttle_remaining_s) if w is not None]",
        "        pass",
        ["tests/unit/ctl/test_market_render.py"],
    ),
    "notice_ignores_asked": (
        REND,
        "    seconds = max([minimum if asked is None else asked, *known])",
        "    seconds = max([minimum, *known])",
        ["tests/unit/ctl/test_market_render.py"],
    ),
    "probe_rounds_down": (
        "src/trader/admin/ctl/market_real_wiring.py",
        "        return -(-left_ns // NS_PER_S) if left_ns > 0 else None",
        "        return left_ns // NS_PER_S if left_ns > 0 else None",
        ["tests/unit/ctl/test_market_real_wiring.py"],
    ),
    # --- H7-F1: a listing that was not read ---
    "watch_calls_unread_unlisted": (
        "src/trader/sys/marketcheck/runner.py",
        "        unknown=result.unknown if every_listing_read else (),",
        "        unknown=result.unknown,",
        ["tests/unit/ctl/test_market_listing_unread.py"],
    ),
    "check_ignores_unread": (
        "src/trader/sys/marketcheck/checks_hub.py",
        "    if watch.unread:",
        "    if False:",
        ["tests/unit/ctl/test_market_listing_unread.py"],
    ),
    "book_head_not_listed": (
        "src/trader/admin/ctl/market_render_observe.py",
        '        found = "not listed" if listings_read else "listing not read"',
        '        found = "not listed"',
        ["tests/unit/ctl/test_market_listing_unread.py"],
    ),
    # --- H7-F2: the first line of bootstrap --run ---
    "bootstrap_old_first_line": (
        "src/trader/admin/ctl/market_plan.py",
        "    if not run:\n        return first.lines()",
        "    if True:\n        return first.lines()",
        ["tests/unit/ctl/test_market_bootstrap.py"],
    ),
    "plan_total_without_check": (
        "src/trader/admin/ctl/market_render_history.py",
        "    checks = 1 if item.symbols and item.frames else 0",
        "    checks = 0",
        ["tests/unit/ctl/test_market_bootstrap.py"],
    ),
}


def run(name: str) -> str:
    path, old, new, tests = MUTANTS[name]
    file = TREE / path
    original = file.read_bytes()
    text = original.decode("utf-8")
    count = text.count(old)
    if count != 1:
        return f"== {name}: BAD MUTANT (old text found {count} times)"
    file.write_bytes(text.replace(old, new).encode("utf-8"))
    env = {**os.environ, "PYTHONPATH": str(TREE / "src")}
    env.pop("PYTHONUTF8", None)
    try:
        result = subprocess.run(
            [PY, "-m", "pytest", *tests, "-q", "-x", "-p", "no:cacheprovider"],
            cwd=TREE,
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=1200,
            check=False,
        )
    finally:
        file.write_bytes(original)
    failed = [line for line in result.stdout.splitlines() if line.startswith("FAILED")]
    tail = [line for line in result.stdout.splitlines() if " passed" in line or " failed" in line]
    verdict = "KILLED" if result.returncode != 0 else "SURVIVED"
    first = failed[0] if failed else (tail[-1] if tail else result.stdout[-300:])
    return f"== {name}: {verdict} (exit {result.returncode}) {first}"


def baseline() -> None:
    files = sorted({test for _, _, _, tests in MUTANTS.values() for test in tests})
    env = {**os.environ, "PYTHONPATH": str(TREE / "src")}
    env.pop("PYTHONUTF8", None)
    result = subprocess.run(
        [PY, "-m", "pytest", *files, "-q", "-p", "no:cacheprovider"],
        cwd=TREE,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=3000,
        check=False,
    )
    print("baseline exit", result.returncode, result.stdout.splitlines()[-1])


if __name__ == "__main__":
    if sys.argv[1:] == ["baseline"]:
        baseline()
        sys.exit(0)
    for each in sys.argv[1:] or list(MUTANTS):
        print(run(each), flush=True)
