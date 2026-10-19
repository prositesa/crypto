"""Root read disposition only; no compiler/source implementation or runtime."""
import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent
source = HERE / "temporal-compiler-concrete-api.json"
raw = source.read_bytes()
assert hashlib.sha256(raw).hexdigest() == "cca8d01c44ffb88c5ea3ee26c6671e281e3d1d322aaaa93319568ab422dfa7bf"
md = (HERE / "temporal-compiler-concrete-api.md").read_bytes()
assert hashlib.sha256(md).hexdigest() == "2aa531454d569728e2aa508c0065c1b79c83b4dd19b2b3a0840ffeda40edc45a"
proposal = json.loads(raw)
pins = {}
for name, expected in proposal["read_pins"].items():
    actual = hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
    pins[name] = {"historical_proposal": expected, "current": actual, "exact": actual == expected}
changed = {name for name, value in pins.items() if not value["exact"]}
assert changed == {"src/trader/risk/memory_store.py"}
assert pins["src/trader/risk/memory_store.py"]["current"] == "e08e883a20f46c59265c6a7e3a74f5297f6fd8f52d2b49a912e9f423f150b1e1"
result = {
    "utc": datetime.now(UTC).isoformat(),
    "status": "ROOT_FULL_READ_DISPOSITION_NOT_API_ADOPTION_OR_CODE_AUTHORIZATION",
    "proposal_sha256": hashlib.sha256(raw).hexdigest(),
    "coverage": "All69 identifiers exactly once:38T+4A+18P+9K;18P already included",
    "mixed_clock_interpretation": "Current actual BarClock consumers consume ONE pair. Preserve later adopted source-read-contract v4 root_bar_clock_choice: original and final Z=T//MS-ceil(u_at_after/MS). Apply both actual lower and upper guards to this consumed scalar. No counterfactual lower-uncertainty extra restriction unless a real variable-u consumer or explicit later full-family requirement actually exists.",
    "reason": "The initial upper bracket uncertainty must be consumed before real StageA derive/V2. Existing scalar kernels do not consume a family indexed by every monotonic point. Stronger-looking counterfactual restrictions would change the actual admitted contract.",
    "source_selector_precision": "Evaluator static rank and independent verifier freshness eligibility are distinct actual algorithms; preserve both, not a generic helper replacing one.",
    "cannot_adopt_complete_compiler_yet": "Private actual root/source association, original corrected quality UTC, common virtual/account ledger, actual outcomes/faults/closed-equity/pooled-Kelly/resume producers and closed prelude coordinator are still missing. No caller empty operation tuple or coverage/complete bool is proof.",
    "next_scope": "Finish current source prerequisites first; then concrete actual same-root clock owner/all hooks. Pure scalar arithmetic may be separately claimed later but cannot create partial executable ENTRY certification.",
    "historical19_pins_current_read": pins,
    "known_current_delta": "Only memory root initial captures changed by separately adopted prerequisite; original full proposal stays immutable.",
    "product_calls": 0, "tests_run": 0, "source_edits": 0,
}
out = HERE / "temporal-compiler-concrete-root-disposition.json"
with out.open("x", encoding="utf-8", newline="\n") as stream:
    json.dump(result, stream, indent=2); stream.write("\n")
print(json.dumps({"artifact": str(out), "sha256": hashlib.sha256(out.read_bytes()).hexdigest(), "pins": len(pins), "historical_delta": len(changed)}))
