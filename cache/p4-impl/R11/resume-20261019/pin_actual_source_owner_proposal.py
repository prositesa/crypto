"""Read explicit sources only; no product imports or runtime calls."""
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
paths = (
    "src/trader/marketdata/publisher.py", "src/trader/marketdata/state.py",
    "src/trader/marketdata/session.py", "src/trader/marketdata/clock_sync.py",
    "src/trader_domain/market_quality.py", "src/trader_domain/market_ports.py",
    "src/trader_domain/risk_inputs.py", "src/trader_domain/risk_ports.py",
    "src/trader_domain/risk_ceilings.py", "src/trader/risk/memory_store.py",
    "src/trader_domain/clock.py", "src/trader_domain/clock_plan.py",
    "src/trader/risk/stage_a.py", "src/trader_domain/risk_replay.py",
    "src/trader/adapters/paper/__init__.py", "src/trader/config/settings.py",
    ".cache/p4-impl/R11/resume-20261019/source-read-contract.json",
    ".cache/p4-impl/R11/resume-20261019/source-read-contract.md",
    ".cache/p4-impl/R11/resume-20261019/source-temporal-inventory.json",
    ".cache/p4-impl/R11/resume-20261019/application-design.md",
    ".cache/p4-impl/R11/resume-20261019/clock-plan-api.json",
    ".cache/p4-impl/R11/resume-20261019/clock-plan-root-adoption.json",
)
def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()
proposal_path = HERE / "actual-source-owner-collector-api.json"
original = proposal_path.read_bytes()
history = HERE / "actual-source-owner-history"
history.mkdir(exist_ok=True)
archive = history / f"first-{sha(original)[:8]}.json"
if archive.exists():
    assert archive.read_bytes() == original
else:
    with archive.open("xb") as stream:
        stream.write(original)
proposal = json.loads(original)
assert proposal["source_pins"] == {}
proposal["source_pins"] = {path: {"sha256": sha((ROOT / path).read_bytes()), "bytes": (ROOT / path).stat().st_size} for path in paths}
proposal["source_read_scope"] = "Explicit22source/design files; current source bytes pinned, no product imports/test/runtime/Git/router calls. Application design is historical proposal, actual source seams take precedence."
proposal["root_decisions_required"] = [
    "Adopt or reject the proposed new producer original-judgment UTC/mono convention; legacy M0+laterU remains unavailable.",
    "Choose actual owner injection and mandatory governed writer/capture hooks; no mutable Phase3/ClockSync escape.",
    "Define the concrete private virtual-account ledger producer; independently paired DTOs are not proof of common accounting."
]
proposal_path.write_bytes((json.dumps(proposal, indent=2) + "\n").encode("utf-8"))
for name in ("actual-source-owner-collector-api.json", "actual-source-owner-collector-api.md"):
    raw = (HERE / name).read_bytes()
    print(json.dumps({"path": str((HERE / name).relative_to(ROOT)), "sha256": sha(raw), "bytes": len(raw)}))
print(json.dumps({"source_pin_count": len(proposal["source_pins"]), "tests": 0, "runtime": 0}))
