"""Apply one mutation (by name), run the named tests, restore the file. Scratch only."""

import pathlib
import subprocess
import sys

ROOT = pathlib.Path("C:/Users/NSDAA/CRYPTO")
PY = str(ROOT / ".venv/Scripts/python.exe")

MUTANTS = {
    "grace8000": (
        "src/trader/config/keys.py",
        "    default=30000,\n    source=(\n        \"Phase 3 decision D12: the same grace",
        "    default=8000,\n    source=(\n        \"Phase 3 decision D12: the same grace",
        ["tests/unit/marketdata/test_hub_throttled_grace.py", "tests/unit/config/test_defaults.py"],
    ),
    "reseed_realtime": (
        "src/trader/marketdata/reconcile.py",
        "source_class=SourceClass.REALTIME if realtime else SourceClass.THROTTLED,",
        "source_class=SourceClass.REALTIME,",
        ["tests/unit/marketdata/test_hub_throttled_grace.py", "tests/unit/marketdata/test_reconcile.py"],
    ),
    "cover_needs_grace": (
        "src/trader_domain/market_quality.py",
        "        and proof.rest_update_id <= local_id\n        and proof.top_matches\n",
        "        and proof.rest_update_id <= local_id\n        and proof.top_matches\n"
        "        and now_mono_ns - proof.verified_at_mono_ns >= policy.verify_grace_ms * NS_PER_MS\n",
        ["tests/unit/domain/test_market_quality_rules.py", "tests/unit/marketdata/test_publisher.py"],
    ),
    "cover_ignores_ahead": (
        "src/trader_domain/market_quality.py",
        "        and proof.rest_update_id <= local_id\n        and proof.top_matches\n",
        "        and proof.top_matches\n",
        ["tests/unit/domain/test_market_quality_rules.py", "tests/unit/domain/test_market_quality_properties.py"],
    ),
    "no_early_proof": (
        "src/trader/marketdata/publisher.py",
        "        not facts.throttled\n        and verdict.state is DataState.STALE",
        "        False\n        and verdict.state is DataState.STALE",
        [
            "tests/unit/marketdata/test_publisher.py",
            "tests/integration/marketdata/test_replay_no_flap.py",
            "tests/integration/marketdata/test_replay_faults.py",
        ],
    ),
    "pending_ignored": (
        "src/trader_domain/market_quality.py",
        "    if facts.proof_pending:\n        evidence.append",
        "    if False:\n        evidence.append",
        ["tests/unit/domain/test_market_quality_rules.py", "tests/unit/marketdata/test_publisher.py"],
    ),
    "ask_after_failure": (
        "src/trader/marketdata/reconcile.py",
        "        if not self._listings.listing(venue) or venue in self._failed_last:",
        "        if not self._listings.listing(venue):",
        ["tests/unit/marketdata/test_reconcile.py"],
    ),
    "ask_inside_throttle": (
        "src/trader/marketdata/reconcile.py",
        "        if due - now_mono_ns > EARLY_PROOF_SPACING_NS:\n            self._counters.early_proofs_refused += 1\n            return False",
        "        if False:\n            self._counters.early_proofs_refused += 1\n            return False",
        ["tests/unit/marketdata/test_reconcile.py"],
    ),
    "ask_no_bound": (
        "src/trader/marketdata/reconcile.py",
        "            return now_mono_ns - asked <= EARLY_PROOF_WAIT_NS",
        "            return True",
        ["tests/unit/marketdata/test_reconcile.py"],
    ),
    "followup_latest_only": (
        "src/trader/marketdata/reconcile.py",
        "            row = next(\n                (\n                    kept\n                    for kept in self._ledger.rows(item.symbol)\n                    if kept.verified_at_mono_ns == item.verified_at_mono_ns\n                ),\n                None,\n            )",
        "            row = self._ledger.latest(item.symbol)\n            if row is not None and row.verified_at_mono_ns != item.verified_at_mono_ns:\n                row = None",
        ["tests/unit/marketdata/test_reconcile.py"],
    ),
    "rows_two": (
        "src/trader/marketdata/reconcile.py",
        "        self._ledger = ProofLedger(rows_for(settings))",
        "        self._ledger = ProofLedger()",
        ["tests/unit/marketdata/test_reconcile.py"],
    ),
}


def main(name: str) -> None:
    path, old, new, tests = MUTANTS[name]
    file = ROOT / path
    original = file.read_bytes()
    text = original.decode("utf-8")
    assert text.count(old) == 1, (name, text.count(old))
    file.write_bytes(text.replace(old, new).encode("utf-8"))
    try:
        result = subprocess.run(
            [PY, "-m", "pytest", *tests, "-q", "-p", "no:cacheprovider", "-x"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=900,
            check=False,
        )
        lines = [line for line in result.stdout.splitlines() if line.startswith("FAILED") or "passed" in line or "failed" in line]
        print(f"== {name}: exit {result.returncode}")
        for line in lines[-4:]:
            print("   ", line)
    finally:
        file.write_bytes(original)


if __name__ == "__main__":
    for each in sys.argv[1:] or MUTANTS:
        main(each)
