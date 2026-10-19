"""Root source-only provenance/shape readback; no product imports or calls."""
import ast
from datetime import UTC, datetime
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent
sha = lambda raw: hashlib.sha256(raw).hexdigest()
path = ROOT / "src/trader/risk/stage_a.py"
raw = path.read_bytes()
assert sha(raw) == "74292709ff7c65cd382823d1b490ff611da029895a77bd2e1b4738df8db342ae"
proposal = json.loads((HERE / "stage-a-originals-api.json").read_bytes())
for name, digest in proposal["source_pins"].items():
    assert sha((ROOT / name).read_bytes()) == digest
tree = ast.parse(raw)
derive_calls = [node for node in ast.walk(tree) if isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name) and node.func.id == "derive_inputs"]
assert len(derive_calls) == 1
required = {
    "DecisionBars": ["key", "bars"],
    "StageACapture": ["context_bytes", "context_hash", "release_sha256", "record_bytes", "series",
                      "decision_bars", "timeframe", "bar_clock", "method"],
}
for name, fields in required.items():
    node = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == name)
    actual = [member.target.id for member in node.body if isinstance(member, ast.AnnAssign)]
    assert actual == fields
    assert all(member.value is None for member in node.body if isinstance(member, ast.AnnAssign))
statics = json.loads((HERE / "stage-a-statics-final.json").read_bytes())
assert statics["source_sha256"] == sha(raw) and statics["passed"] is True
assert all(row["status"] == "fulfilled" and row["value"]["exit_code"] == 0 for row in statics["results"])
result = {
    "utc": datetime.now(UTC).isoformat(), "source_sha256": sha(raw), "bytes": len(raw),
    "scope": "Complete first source and entire final delta read, existing relevant kernel/type validation source read, AST/hash only",
    "all10_prerequisite_sources_exact": True, "required_dto_fields": required,
    "actual_public_derive_ast_calls": len(derive_calls),
    "review": [
        "Exact original model class, complete declared keys and private/extra metadata checked before validators can default-repair; RiskMethod exact raw annotations/nativeEWMA preserved and validated rather than regenerated.",
        "Native finite Decimal copies retain representation for originals; complete output equality uses numeric Decimal equality. Candles enforce public scalar/OHLC/bucket types and preserve negative-quality flags/order.",
        "Exact InstrumentKey/SeriesCompleteness/CoinSeries/BarClock copies; duplicate reference identities and forged tuple/mapping types fail without normalized keyed data.",
        "Every supplied used/unused decision bar matches key.symbol and actual decision timeframe. Complete original mapping order/missing/empty/unused rows retained.",
        "All3actual external anchors verified via public V2 replay; actual method matches stored policy and full derived method; same-evaluation TF and UTC-floor clock association enforced.",
        "Real public derive_inputs ONCE, comparing COMPLETE typed restored output, including omitted volatility/ATR metadata and full scenario/matrix/stress/method values.",
        "Source-read empty-data clock-domain concern corrected by public detached BarClock.last_closed(actualTF); missing-original attrs become validation ValueError. No new range/threshold or old kernel behavior changed.",
    ],
    "source_statics": "Ruff/checkformat/strict no-incremental mypy all exit0; initial static receipts/source stages preserved",
    "blockers": [], "tests_and_runtime_pending": True,
    "limits": "Preparatory association only: direct DTO untrusted, actual caller-supplied BarClock not a trusted read/upper-uncertainty proof; governing owner/complete compiler/engine/durability/fullR11 remain unfinished",
}
output = HERE / "stage-a-root-source-review.json"
with output.open("x", encoding="utf-8", newline="\n") as stream:
    json.dump(result, stream, indent=2); stream.write("\n")
print(json.dumps({"path": str(output), "sha256": sha(output.read_bytes()), "blockers": []}))
