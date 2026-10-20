"""Isolated baseline probe of the concrete constructor-reset concern; no network."""
from datetime import UTC, datetime
import hashlib
import importlib
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(ROOT / "src"))
source = ROOT / "src/trader/risk/memory_store.py"
assert hashlib.sha256(source.read_bytes()).hexdigest() == "28d04be6f36e84c85c4f18a85ca3f874a0bcff1a7dcce2bd06e25aa3430d296b"
freeze = json.loads((HERE / "market-source-repair-freeze-e7f85c95eb6a43b7b6abaed7a45b888c/receipt.json").read_bytes())
before_hashes = {p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest() for p in freeze["canonical_hashes_before"]}
module = importlib.import_module("trader.risk.memory_store")
assert Path(module.__file__).resolve() == source
from trader.risk.clock_source import OwnedClockConfig
from trader.risk.memory_store import MemoryRiskRepository
from trader_domain.clock import ClockOffsetPolicy, ManualClock
from trader_domain.venues import VenueId

class UncalledTimeSource:
    async def server_time_ms(self) -> int:
        raise AssertionError("this constructor probe must make no source request")

config = OwnedClockConfig(source=VenueId.BINANCE, policy=ClockOffsetPolicy(),
                          clock=ManualClock(1_700_000_000_000_000_000), time_source=UncalledTimeSource())
repository = MemoryRiskRepository(states=(), ledgers=(), clock_config=config)
owner = repository.clock_source()
owner.invalidate()
original = repository._capture_root()
lock, admissions = repository._publication, repository._admissions
assert original.clock.snapshot.invalidated
exception = None
try:
    repository.__init__(states=(), ledgers=(), clock_config=config)
except Exception as exc:
    exception = {"type": type(exc).__name__, "message": str(exc)}
after = repository._capture_root()
after_hashes = {p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest() for p in before_hashes}
assert after_hashes == before_hashes
preserved = after is original and repository._publication is lock and repository._admissions is admissions
result = {"utc": datetime.now(UTC).isoformat(), "status": "BASELINE_INVARIANT_PASS" if preserved else "BASELINE_INVARIANT_RED",
          "source_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
          "actual_source_origin": str(Path(module.__file__).resolve()),
          "exception": exception, "original_root_preserved": after is original,
          "original_publication_lock_preserved": repository._publication is lock,
          "original_admission_registry_preserved": repository._admissions is admissions,
          "fixed_clock_owner_preserved": repository.clock_source() is owner,
          "invalidated_before": original.clock.snapshot.invalidated,
          "invalidated_after": after.clock.snapshot.invalidated,
          "all933_product_inputs_unchanged": after_hashes == before_hashes,
          "network_requests": 0, "pytest_cases": 0,
          "scope": "Actual same-instance constructor re-entry after a genuine owned invalidation; exploratory baseline control only, no genesis implementation or R11 acceptance."}
output = HERE / "virtual-account-constructor-baseline-probe.json"
with output.open("x", encoding="utf-8") as stream:
    json.dump(result, stream, indent=2)
    stream.write("\n")
print(json.dumps(result))
raise SystemExit(0 if preserved else 1)
