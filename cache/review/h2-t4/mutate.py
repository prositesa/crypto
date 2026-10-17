"""Mutation harness for order_book.py on the COPY under .cache/review/h2-t4/work (never the real tree)."""

import hashlib
import json
import os
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
WORK = os.path.join(HERE, "work")
TARGET = os.path.join(WORK, "src", "trader_domain", "order_book.py")
ORIGINAL = os.path.join(HERE, "order_book.orig.py")
PY = "C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe"

MUTANTS = [
    # --- join rule
    ("M01", "_covers: U <= L <= u becomes U <= L < u", "return delta.first_id <= snapshot_id <= delta.last_id or delta.prev_id == snapshot_id", "return delta.first_id <= snapshot_id < delta.last_id or delta.prev_id == snapshot_id"),
    ("M02", "_covers: the pu == L branch removed", "return delta.first_id <= snapshot_id <= delta.last_id or delta.prev_id == snapshot_id", "return delta.first_id <= snapshot_id <= delta.last_id"),
    ("M03", "_covers: pu == L loosened to pu <= L", "or delta.prev_id == snapshot_id", "or delta.prev_id <= snapshot_id"),
    ("M04", "_covers: U <= L becomes U < L", "return delta.first_id <= snapshot_id <= delta.last_id or", "return delta.first_id < snapshot_id <= delta.last_id or"),
    ("M05", "load_snapshot keeps u > L instead of u >= L", "remaining = [delta for delta in self._buffer if delta.last_id >= snapshot_id]", "remaining = [delta for delta in self._buffer if delta.last_id > snapshot_id]"),
    ("M06", "load_snapshot keeps U >= L instead of u >= L", "remaining = [delta for delta in self._buffer if delta.last_id >= snapshot_id]", "remaining = [delta for delta in self._buffer if delta.first_id >= snapshot_id]"),
    ("M07", "chained: u <= last becomes u < last (duplicate not ignored)", "if delta.last_id <= last_update_id:", "if delta.last_id < last_update_id:"),
    ("M08", "chained: pu != last becomes pu > last (low gaps missed)", "if delta.prev_id != last_update_id:", "if delta.prev_id > last_update_id:"),
    ("M09", "chained: Spot rule U != last + 1", "if delta.prev_id != last_update_id:", "if delta.first_id != last_update_id + 1:"),
    ("M10", "seeded: u < L ignored becomes u <= L", "if delta.last_id < snapshot_id:", "if delta.last_id <= snapshot_id:"),
    ("M11", "seeded: never becomes SYNCED", "        if outcome is ApplyOutcome.APPLIED:\n            self._state = BookState.SYNCED\n        return outcome", "        return outcome"),
    ("M12", "integrity: crossed needs bid > ask (locked book accepted)", "if self._bids.best() >= self._asks.best():", "if self._bids.best() > self._asks.best():"),
    ("M13", "integrity: THIN needs len <= min_levels", "if len(self._bids.prices) < self._min_levels or len(self._asks.prices) < self._min_levels:", "if len(self._bids.prices) <= self._min_levels or len(self._asks.prices) <= self._min_levels:"),
    ("M14", "integrity: THIN ignores the ask side", "if len(self._bids.prices) < self._min_levels or len(self._asks.prices) < self._min_levels:", "if len(self._bids.prices) < self._min_levels:"),
    ("M15", "side: best bid is the first price", "return self.prices[-1] if self._is_bid else self.prices[0]", "return self.prices[0] if self._is_bid else self.prices[-1]"),
    ("M16", "frontier: a bid at the frontier is beyond", "(price < frontier if self._is_bid else price > frontier)", "(price <= frontier if self._is_bid else price > frontier)"),
    ("M17", "frontier: an ask at the frontier is beyond", "(price < frontier if self._is_bid else price > frontier)", "(price < frontier if self._is_bid else price >= frontier)"),
    ("M18", "set_level: removal leaves the price in the sorted list", "                del self.prices[bisect.bisect_left(self.prices, price)]", "                pass"),
    ("M19", "set_level: removal uses bisect_right", "del self.prices[bisect.bisect_left(self.prices, price)]", "del self.prices[bisect.bisect_right(self.prices, price) % len(self.prices)]"),
    ("M20", "set_level: existing prices inserted again", "        if price not in self.quantities:\n            bisect.insort(self.prices, price)", "        if quantity > _ZERO:\n            bisect.insort(self.prices, price)"),
    ("M21", "snapshot frontier: side with len == limit treated as complete", "if requested_limit is not None and len(levels) < requested_limit:", "if requested_limit is not None and len(levels) <= requested_limit:"),
    ("M22", "snapshot frontier: unknown limit treated as complete", "if requested_limit is not None and len(levels) < requested_limit:", "if requested_limit is None or len(levels) < requested_limit:"),
    ("M23", "buffer: overflow only above the maximum", "if len(self._buffer) >= self._max_buffer_events:", "if len(self._buffer) > self._max_buffer_events:"),
    ("M24", "buffer: EMPTY never becomes BUFFERING", "        if self._state is BookState.EMPTY:\n            self._state = BookState.BUFFERING\n        return self._state", "        return self._state"),
    ("M25", "load_snapshot: buffer keeps the dropped events", "        self._buffer = deque(remaining)\n", "        pass\n"),
    ("M26", "replay: an ignored duplicate stops the replay", "while outcome in (ApplyOutcome.APPLIED, ApplyOutcome.IGNORED_OLD) and self._buffer:", "while outcome is ApplyOutcome.APPLIED and self._buffer:"),
    ("M27", "view cache survives a version change", "if self._view_version != self._version:", "if self._view_version < 0:"),
    ("M28", "commit forgets the version bump", "        self._last_update_id = delta.last_id\n        self._version += 1\n", "        self._last_update_id = delta.last_id\n"),
    ("M29", "commit stores U as the last update id", "self._last_update_id = delta.last_id", "self._last_update_id = delta.first_id"),
    ("M30", "view frontier: truncation when len >= levels", "if levels is not None and len(side.prices) > levels:", "if levels is not None and len(side.prices) >= levels:"),
    ("M31", "depth_within: edge level excluded", "beyond_edge = price < edge if is_bid else price > edge", "beyond_edge = price <= edge if is_bid else price >= edge"),
    ("M32", "depth_within: edge equal to frontier counts as censored", "(edge < frontier if is_bid else edge > frontier)", "(edge <= frontier if is_bid else edge >= frontier)"),
    ("M33", "walk_book: censored without the frontier test", "censored=(not complete) and frontier is not None,", "censored=not complete,"),
    ("M34", "distance bps divides by the frontier", "distance = abs(touch - frontier) * _BPS_PER_UNIT / touch", "distance = abs(touch - frontier) * _BPS_PER_UNIT / frontier"),
    ("M35", "apply: SEEDED handled with the chain rule", "        if self._state is BookState.SYNCED:\n            return self._apply_chained(delta)", "        if self._state in _USABLE_STATES:\n            return self._apply_chained(delta)"),
    ("M36", "desync keeps the buffer", "        self._state = BookState.DESYNC\n        self._buffer.clear()", "        self._state = BookState.DESYNC"),
    ("M37", "reset does not count", "self._counters.resets += 1", "pass"),
    ("M38", "foreign symbol accepted", "if delta.symbol != self._symbol:", "if False:"),
    ("M39", "counters returns the live object", "copy = dataclasses.replace(self._counters)", "copy = self._counters"),
    ("M41", "load_snapshot tests the LAST buffered event for the join", "if remaining and not _covers(remaining[0], snapshot_id):", "if remaining and not _covers(remaining[-1], snapshot_id):"),
    ("M42", "install forgets the version bump", "        self._last_update_id = snapshot.last_update_id\n        self._version += 1\n", "        self._last_update_id = snapshot.last_update_id\n"),
    ("M45", "snapshot order check allows equal prices", "price >= previous if side is BookSide.BID else price <= previous", "price > previous if side is BookSide.BID else price < previous"),
    ("M46", "delta duplicate price check removed", "        if price in seen:\n            return f\"{name}: a price appears twice in one event\"", "        if False:\n            return f\"{name}: a price appears twice in one event\""),
    ("M47", "delta: pu == U accepted", "if self.prev_id >= self.first_id:", "if self.prev_id > self.first_id:"),
    ("M48", "level: zero quantity refused in events", "if quantity < _ZERO or (positive_quantity and quantity == _ZERO):", "if quantity <= _ZERO or (positive_quantity and quantity == _ZERO):"),
    ("M49", "MAX_UPDATE_ID off by one", "MAX_UPDATE_ID: Final = 2**63 - 1", "MAX_UPDATE_ID: Final = 2**63"),
    ("M52", "snapshot integrity: thin snapshot accepted", "        integrity = self._integrity_fault()\n        if integrity is not None:\n            self._count_integrity(integrity)\n            self._desync(f\"snapshot is", "        integrity = self._integrity_fault()\n        if integrity is ApplyOutcome.CROSSED:\n            self._count_integrity(integrity)\n            self._desync(f\"snapshot is"),
    ("M53", "commit returns APPLIED after a THIN/CROSSED desync", "        self._desync(f\"book is {integrity.value.lower()} after update id {delta.last_id}\")\n        return integrity", "        self._desync(f\"book is {integrity.value.lower()} after update id {delta.last_id}\")\n        return ApplyOutcome.APPLIED"),
    ("M55", "seeded: any event with u >= L is accepted", "        if not _covers(delta, snapshot_id):\n            self._counters.gaps += 1", "        if False:\n            self._counters.gaps += 1"),
    ("M56", "view frontier ignores truncation", "        return listed[-1][0]\n    return side.frontier", "        return side.frontier\n    return side.frontier"),
    ("M57", "view says complete_bid always", "complete_bid=bid_frontier is None,", "complete_bid=True,"),
    ("M58", "known depth bid measured from the ask touch", "known_depth_bps_bid=_distance_bps(bids[0][0], bid_frontier),", "known_depth_bps_bid=_distance_bps(asks[0][0], bid_frontier),"),
    ("M59", "unknown removal not counted", "                self.unknown_removals += 1", "                pass"),
    ("M60", "beyond-frontier not counted", "            self.levels_beyond_frontier += 1\n            return", "            return"),
    ("M61", "buffer refused state not counted", "            self._counters.refused_calls += 1\n            self._note(f\"buffer refused", "            self._note(f\"buffer refused"),
    ("M62", "stale snapshot keeps NOT the STALE state", "            self._state = BookState.STALE_SNAPSHOT\n            self._note(f\"snapshot {snapshot_id}", "            self._note(f\"snapshot {snapshot_id}"),
    ("M63", "is_usable includes DESYNC", "_USABLE_STATES: Final = frozenset({BookState.SEEDED, BookState.SYNCED})", "_USABLE_STATES: Final = frozenset({BookState.SEEDED, BookState.SYNCED, BookState.DESYNC})"),
    ("M64", "gap does not desync (SYNCED kept)", "            self._desync(f\"gap: prev_id {delta.prev_id} but last update id {last_update_id}\")\n            return ApplyOutcome.GAP", "            return ApplyOutcome.GAP"),
    ('M65', 'plan list: pu mismatch accepted (no chain check)', "if delta.prev_id != last_update_id:", "if False:"),
    ('M66', 'plan list: qty 0 inserted instead of removed', "        if quantity == _ZERO:\n            if price in self.quantities:", "        if False:\n            if price in self.quantities:"),
    ('M67', 'plan list: unknown-level removal raises', "                self.unknown_removals += 1", "                raise KeyError(price)"),
    ('M68', 'plan list: crossed check skipped', "        if self._bids.best() >= self._asks.best():\n            return ApplyOutcome.CROSSED", "        if False:\n            return ApplyOutcome.CROSSED"),
    ('M69', 'plan list: buffered events with u < L not dropped', "remaining = [delta for delta in self._buffer if delta.last_id >= snapshot_id]", "remaining = list(self._buffer)"),
    ('M70', 'plan list: buffer cleared when the snapshot arrives', "remaining = [delta for delta in self._buffer if delta.last_id >= snapshot_id]", "remaining = []"),
    ('M71', 'plan list: updates beyond the frontier applied', "        if frontier is not None and (price < frontier if self._is_bid else price > frontier):", "        if False:"),
    ('M72', 'plan list: complete flag always True (depth_within)', "return DepthBand(quantity, notional, complete=not reaches_frontier)", "return DepthBand(quantity, notional, complete=True)"),
    ('M73', 'plan list: complete flag always True (view)', "complete_ask=ask_frontier is None,", "complete_ask=True,"),
    ('M74', 'stale snapshot content installed anyway', "            self._state = BookState.STALE_SNAPSHOT\n            self._note(f\"snapshot {snapshot_id}", "            self._install(snapshot)\n            self._state = BookState.STALE_SNAPSHOT\n            self._note(f\"snapshot {snapshot_id}"),
]

FUZZ_RUNS = [
    ("exchange", 0, 40),
    ("clean", 0, 40),
    ("exchange_tamper", 0, 30),
    ("clean_tamper", 0, 30),
    ("chaos", 0, 240),
]


def sha(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


def run(cmd, env_extra=None, cwd=None, timeout=600):
    env = dict(os.environ)
    env["PYTHONPATH"] = os.path.join(WORK, "src")
    env["PYTHONUTF8"] = "1"
    if env_extra:
        env.update(env_extra)
    proc = subprocess.run(cmd, cwd=cwd or HERE, env=env, capture_output=True, text=True, encoding="utf-8", timeout=timeout)
    return proc.returncode, proc.stdout + proc.stderr


def repo_tests():
    code, out = run(
        [PY, "-m", "pytest", "tests/unit/domain/test_order_book.py", "tests/unit/domain/test_order_book_sync_replay.py",
         "tests/unit/domain/test_order_book_properties.py", "-q", "--no-header", "-p", "no:cacheprovider", "-x", "-rf",
         "--rootdir=.", "-c", "pyproject.toml"],
        cwd=WORK,
    )
    failed = re.findall(r"^FAILED (\S+)", out, re.M)
    errors = re.findall(r"^ERROR (\S+)", out, re.M)
    return code, (failed + errors)[:1], out[-300:]


def fuzz_suite():
    verdicts = []
    for mode, first, count in FUZZ_RUNS:
        code, out = run([PY, "-X", "utf8", os.path.join(HERE, "fuzz.py"), mode, str(first), str(count)])
        line = next((ln for ln in out.splitlines() if ln.startswith("mode=")), out[-200:])
        if code != 0:
            first_fail = next((ln for ln in out.splitlines() if ln.startswith("---") or "Error" in ln or "outcome" in ln or "differs" in ln), "")
            verdicts.append((mode, "KILLED", out.split("--- seed")[1][:160].replace("\n", " | ") if "--- seed" in out else out[-160:].replace("\n", " | ")))
            return verdicts
        verdicts.append((mode, "ok", line))
    return verdicts


def edge_suite():
    code, out = run([PY, "-X", "utf8", os.path.join(HERE, "edge.py")])
    fails = [ln for ln in out.splitlines() if ln.startswith("FAIL")]
    return code, fails[:2]


def replay_suite():
    code, out = run([PY, "-X", "utf8", os.path.join(HERE, "replay.py")])
    return code, out.splitlines()[-1][:160] if out else ""


def main():
    only = set(sys.argv[1:])
    original = open(ORIGINAL, encoding="utf-8").read()
    results = []
    assert sha(TARGET) == sha(ORIGINAL), "work copy differs from the pristine original at start"
    for ident, desc, old, new in MUTANTS:
        if only and ident not in only:
            continue
        count = original.count(old)
        if count != 1:
            results.append(dict(id=ident, desc=desc, status="BAD-MUTANT", detail=f"old text found {count} times"))
            print(ident, "BAD-MUTANT", count, flush=True)
            continue
        mutated = original.replace(old, new, 1)
        started = time.time()
        try:
            with open(TARGET, "w", encoding="utf-8", newline="") as handle:
                handle.write(mutated)
            code, failed, tail = repo_tests()
            repo = "killed" if code != 0 else "SURVIVED"
            fuzz = fuzz_suite()
            fuzz_status = "killed" if any(v[1] == "KILLED" for v in fuzz) else "SURVIVED"
            edge_code, edge_fails = edge_suite()
            edge = "killed" if edge_code != 0 else "survived"
            replay = ""
            if repo == "SURVIVED" and fuzz_status == "SURVIVED" and edge == "survived":
                rc, line = replay_suite()
                replay = "killed" if rc != 0 else "survived"
            entry = dict(
                id=ident, desc=desc, repo_tests=repo, repo_first_failure=failed[0] if failed else "",
                fuzz=fuzz_status, fuzz_mode=next((v[0] for v in fuzz if v[1] == "KILLED"), ""),
                fuzz_detail=next((v[2] for v in fuzz if v[1] == "KILLED"), ""),
                edge=edge, edge_first=edge_fails[0][:120] if edge_fails else "", replay=replay,
                seconds=round(time.time() - started, 1),
            )
        finally:
            with open(TARGET, "w", encoding="utf-8", newline="") as handle:
                handle.write(original)
        results.append(entry)
        print(json.dumps(entry), flush=True)
    assert sha(TARGET) == sha(ORIGINAL), "work copy not restored"
    with open(os.path.join(HERE, "mutation_results.json"), "w", encoding="utf-8") as handle:
        json.dump(results, handle, indent=1)
    survivors = [r for r in results if r.get("repo_tests") == "SURVIVED"]
    print(f"\nmutants run: {len(results)}; survived the repo tests: {len(survivors)}")
    for r in survivors:
        print(" ", r["id"], r["desc"], "| fuzz:", r["fuzz"], "| edge:", r["edge"], "| replay:", r["replay"])


if __name__ == "__main__":
    main()
