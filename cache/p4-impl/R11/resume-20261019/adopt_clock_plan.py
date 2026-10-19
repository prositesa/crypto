"""Root adoption after complete proposal/peer read and exact same-task claim sync."""
from datetime import UTC, datetime
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent
expected = {
    "clock-plan-api.json": "6579c393e225d29ebfb944d04c667439b340d691fe7cb9a9b1d461cd585bfe43",
    "clock-plan-api.md": "762ada0f4c4e2dd5a2d5be702f9410c6f4a8b00232a82b167b20e88c3877d872",
    "clock-plan-history/first-written/clock-plan-api.json": "895f5000b4ea48017218e4b4ba477b3dad8b045843dc823c3ef500d59f4f1670",
    "clock-plan-history/first-written/clock-plan-api.md": "d3783a45b56cd3979da788cc3ace7486dcca8c436c6f886033388671ad94723b",
    "clock-plan-history/reviewed-9b04c10c/clock-plan-api.json": "9b04c10c71a28528c5b85fb75cd9435bad1613518d35c10adc40cf97d8761687",
    "clock-plan-history/reviewed-9b04c10c/clock-plan-api.md": "bf116c6c6ff08a875d6f685d0f9f03a776de2c6eb033154f26a383b27c39f93b",
}
for path, digest in expected.items():
    assert hashlib.sha256((HERE / path).read_bytes()).hexdigest() == digest, path
proposal = json.loads((HERE / "clock-plan-api.json").read_bytes())
inputs = {}
for category in ("source_pins", "design_pins", "producer_and_old_test_pins"):
    for path, metadata in proposal[category].items():
        raw = (ROOT / path).read_bytes()
        assert hashlib.sha256(raw).hexdigest() == metadata["sha256"] and len(raw) == metadata["bytes"], path
        inputs[path] = metadata["sha256"]
assert len(inputs) == 24
assert not (ROOT / "src/trader_domain/clock_plan.py").exists()
assert not (ROOT / "tests/unit/clock/test_clock_plan.py").exists()
result = {
    "utc": datetime.now(UTC).isoformat(),
    "decision": "ADOPT_PURE_CLOCK_PLAN_AND_CONCRETE_PAIRED_READ_ONLY",
    "claim": "5acaa30f committed and normal sync completed before product coding",
    "root_review": "Complete initial JSON/Markdown read, complete final JSON and all Markdown/delta amendments read",
    "independent_review": "venues_review explicitly cleared exact6579/762 finiteAPI in direct root message; saved final artifact follows independently",
    "proposal_pins": expected,
    "all24_current_input_pins_exact_before_code": inputs,
    "exact_ownership": {
        "router_tests": ["src/trader_domain/clock.py", "src/trader_domain/clock_plan.py"],
        "recorder_review": ["tests/unit/clock/test_clock_plan.py"],
        "venues_review": "read/cache independent; no product edits/runtime",
        "root": "integration/HANDOFF/SAME existing Claude memory/Git/sync/focused evidence",
    },
    "conditions": [
        "Clock source only adds required ClockBracketRead and concrete SystemClock.read_bracket; every old definition/function byte/AST preserved",
        "Native mono/UTC/mono direct order, wrongtype TypeError/ownreverse ValueError before result; no Clock/ManualClock or legacy method changes",
        "Exact original snapshot class BEFORE public oracle dispatch and strict complete originals before repair; plan owns flat immutable scalar operands separately from outward originals",
        "Complete ordered selected-health component, lazy actually consumed float conversion only, no new clock/drift/bigint/latency/financial threshold",
        "Required dependency preserves SAME reference usable mask when consumed, not final stability alone; selected-only mode grants no count equality",
        "Final arithmetic checker only flat scalar operands and exact native read fields, currentU+offset and upperceiluncertainty; no projection/model/codec/provider/callback under final lock",
        "Direct plan untrusted, stable NO_TRADE match not ENTRY, no final>=reference chronology rule or new BarClock validity claims",
        "Genuine future owner constructs actual upper-ceil BarClock BEFORE derive/V2/StageA; no retrofit/context rewrite",
        "Source/test statics allowed after this adoption; no runtime until final source/test root+peer review and frozen external pins",
    ],
    "next_verification": "First Windows newtest+9oldcoretime, Linux same+4exact tripwires,915 canonical inputs, actual origins and raw ownedcontainer proof",
    "not_implemented_by_adoption": "actual owner/hooks/entryclock producer/complete69 including18P clauses/engine/recheck/lifecycle/durability/fullR11 gate and mutations",
    "source_owner_or_entry_authority": False,
    "phase_acceptance": False,
}
out = HERE / "clock-plan-root-adoption.json"
with out.open("x", encoding="utf-8", newline="\n") as stream:
    json.dump(result, stream, indent=2); stream.write("\n")
print(json.dumps({"path": str(out), "sha256": hashlib.sha256(out.read_bytes()).hexdigest(), "inputs": len(inputs)}))
