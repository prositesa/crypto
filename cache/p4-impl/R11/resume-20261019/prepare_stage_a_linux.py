"""Prepare the reviewed bounded Linux runner for the newly claimed files; no run."""
import ast
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
reference = HERE / "check_cash_memory_linux.py"
raw = reference.read_bytes()
assert hashlib.sha256(raw).hexdigest() == "786b65fa47da73867278267855c9f5ddf95620116acc161af7aec24d37f3a897"
source = raw.decode("utf-8")
tree = ast.parse(source)
old_production = next(ast.literal_eval(node.value) for node in tree.body if isinstance(node, ast.Assign)
                      and any(isinstance(name, ast.Name) and name.id == "PRODUCTION" for name in node.targets))
production = {
    "trader.risk.stage_a": "src/trader/risk/stage_a.py",
    "trader_domain.risk_evaluate": "src/trader_domain/risk_evaluate.py",
    "trader_domain.risk_stats": "src/trader_domain/risk_stats.py",
    "trader_domain.risk_replay": "src/trader_domain/risk_replay.py",
    "trader_domain.risk_limits": "src/trader_domain/risk_limits.py",
    "trader_domain.risk_inputs": "src/trader_domain/risk_inputs.py",
    "trader_domain.candles": "src/trader_domain/candles.py",
    "trader_domain.risk_records": "src/trader_domain/risk_records.py",
    "trader_domain.venues": "src/trader_domain/venues.py",
}
tests = ("tests/unit/risk/test_stage_a.py", "tests/architecture/test_risk_static.py",
         "tests/architecture/test_tripwires.py")
replacement = {
    "PRODUCTION = ": "PRODUCTION = " + repr(production),
    "TEST_MODULES = ": "TEST_MODULES = " + repr(tests),
    "TESTS = ": "TESTS = (TEST_MODULES[0], TEST_MODULES[1]+'::test_the_risk_code_has_no_network_chance_clock_environment_or_benchmark', TEST_MODULES[2]+'::test_step_1b_scope_law_holds_in_src', TEST_MODULES[2]+'::test_no_import_time_side_effect_and_no_mutable_global_in_src')",
    "NEW_FILES = ": "NEW_FILES = frozenset({'src/trader/risk/stage_a.py', 'tests/unit/risk/test_stage_a.py'})",
}
lines = source.splitlines()
for prefix, value in replacement.items():
    matching = [i for i, line in enumerate(lines) if line.startswith(prefix)]
    assert len(matching) == 1
    lines[matching[0]] = value
source = "\n".join(lines) + "\n"
old_loop = "for name,path in " + repr(list(old_production.items())) + ":"
assert source.count(old_loop) == 1
source = source.replace(old_loop, "for name,path in " + repr(list(production.items())) + ":")
source = source.replace("cash-memory", "stage-a")
source = source.replace("mandatory same-root captured cash budget", "original Stage A derivation association")
source = source.replace(" and memory controls only", " only")
source = source.replace("eight-source/four-test-module", "nine-source/three-test-module")
source = source.replace("8source+4test-module", "9source+3test-module")
source = source.replace("!= 909", "!= 911").replace("expected909", "expected911")
source = source.replace("!= 910", "!= 913").replace("expected910", "expected913")
source = source.replace("910inputs", "913inputs")
source = source.replace("one new stage-a test explicitly included", "two new source/test files explicitly included")
source = source.replace("whole affected memory and new cash memory tests", "new original Stage A producer tests")
source = source.replace("one-source freshness", "source freshness")
source = source.replace("Focused R11 mandatory same-root budget at captured original financial facts only; no final source freshness or phase acceptance",
                        "Focused R11 original Stage A derivation association only; no source authority or phase acceptance")
target = HERE / "check_stage_a_linux.py"
with target.open("x", encoding="utf-8", newline="\n") as stream:
    stream.write(source)
ast.parse(source)
print(json.dumps({"path": str(target), "sha256": hashlib.sha256(target.read_bytes()).hexdigest(),
                  "reference_sha256": hashlib.sha256(raw).hexdigest(), "ran_tests": False}))
