"""Pin explicit read-only source/design inputs, no product imports."""
import ast
import hashlib
import json
from pathlib import Path
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
paths = (
    "src/trader_domain/clock.py", "src/trader/risk/memory_store.py",
    "src/trader/marketdata/clock_sync.py", "src/trader/marketdata/session.py",
    "src/trader/adapters/binance/adapter.py", "src/trader/admin/ctl/market_real_wiring.py",
    "src/trader_domain/quality_publication.py", "src/trader/marketdata/publisher.py",
    "src/trader/marketdata/state.py", "src/trader_domain/clock_plan.py",
    ".cache/p4-impl/R11/resume-20261019/source-read-contract.json",
    ".cache/p4-impl/R11/resume-20261019/quality-publication-root-adoption.json",
    ".cache/p4-impl/R11/resume-20261019/quality-publication-compatibility-amendment.json",
)
def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()
pins = {name: {"sha256": sha((ROOT / name).read_bytes()), "bytes": len((ROOT / name).read_bytes())} for name in paths}
for name in ("source-prerequisite-api.json", "source-root-clock-install-api.json"):
    path = HERE / name
    original = path.read_bytes()
    value = json.loads(original)
    assert value["source_pins"] == {}
    history = HERE / "source-prerequisite-history"
    history.mkdir(exist_ok=True)
    archive = history / f"first-{path.stem}-{sha(original)[:8]}.json"
    with archive.open("xb") as stream:
        stream.write(original)
    value["source_pins"] = pins
    value["root_choice"] = "A prerequisite ONLY; root directed exact noninstall probes plus locked root captures. No clock-owner/ENTRY acceptance and no optional alternate commit."
    value["source_read_scope"] = "13 explicit files; no product imports/tests/runtime/Git/router. Broader owner-install API remains unadopted background, not next code ownership."
    path.write_bytes((json.dumps(value, indent=2) + "\n").encode("utf-8"))
clock_ast = ast.parse((ROOT / "src/trader_domain/clock.py").read_bytes())
clock_functions = sum(isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) for node in ast.walk(clock_ast))
for name in ("source-prerequisite-api.json", "source-prerequisite-api.md", "source-root-clock-install-api.json"):
    raw = (HERE / name).read_bytes()
    print(json.dumps({"path": name, "sha256": sha(raw), "bytes": len(raw)}))
print(json.dumps({"source_pin_count": len(pins), "current_clock_function_count": clock_functions, "runtime": 0, "tests": 0}))
