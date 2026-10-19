"""Adapt the accepted structured-path Windows runner; no product execution."""
import ast
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
reference = HERE / "check_clock_bracket_windows.py"
raw = reference.read_bytes()
assert hashlib.sha256(raw).hexdigest() == "10c959c9824f8ec9cf29e292d9a8778d5526ebd1e45712f780eefc4732d0081e"
source = raw.decode("utf-8")
tree = ast.parse(source)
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
tests = ("tests/unit/risk/test_stage_a.py",)
files_node = next(node for node in tree.body if isinstance(node, ast.Assign)
                  and any(isinstance(name, ast.Name) and name.id == "FILES" for name in node.targets))
old_files = ast.get_source_segment(source, files_node)
source = source.replace(old_files, "PRODUCTION = " + repr(production) + "\nTESTS = " + repr(tests)
                        + "\nFILES = tuple(PRODUCTION.values()) + TESTS", 1)
tree = ast.parse(source)
child_node = next(node for node in ast.walk(tree) if isinstance(node, ast.Assign)
                  and any(isinstance(name, ast.Name) and name.id == "child" for name in node.targets))
child = ast.literal_eval(child_node.value)
child = child.replace("root=Path.cwd();folder=Path(sys.argv[1]);expected=json.loads(sys.argv[2])",
                      "root=Path.cwd();folder=Path(sys.argv[1]);expected=json.loads(sys.argv[2]);production=json.loads(sys.argv[3]);tests=json.loads(sys.argv[4])")
old_origin = """clock=importlib.import_module('trader_domain.clock')
origin=Path(clock.__file__).resolve()
assert origin==root/'src/trader_domain/clock.py'
assert hashlib.sha256(origin.read_bytes()).hexdigest()==expected['src/trader_domain/clock.py']
"""
assert child.count(old_origin) == 1
child = child.replace(old_origin, "")
old_production = "'production':{'trader_domain.clock':{'path':str(origin),'sha256':expected['src/trader_domain/clock.py']}},"
assert child.count(old_production) == 1
child = child.replace(old_production, "'production':{},")
child = child.replace("def write_new(name,value):", """for name,relative in production.items():
    module=importlib.import_module(name);origin=Path(module.__file__).resolve()
    assert origin==root/relative
    digest=hashlib.sha256(origin.read_bytes()).hexdigest();assert digest==expected[relative]
    proof['production'][name]={'path':str(origin),'sha256':digest}
def write_new(name,value):""")
child = child.replace("assert name in expected and name.startswith('tests/unit/clock/')", "assert name in tests")
child = child.replace("assert set(proof['test_modules'])==set(expected)-{'src/trader_domain/clock.py'}",
                      "assert set(proof['test_modules'])==set(tests)")
old_tests = "'tests/unit/clock/test_offset_bracket.py','tests/unit/clock/test_offset_snapshot.py'"
assert child.count(old_tests) == 1
child = child.replace(old_tests, "*tests")
ast.parse(child)
old_child = ast.get_source_segment(source, child_node.value)
assert source.count(old_child) == 1
source = source.replace(old_child, repr(child), 1)
old_args = 'str(folder), json.dumps(expected)]'
assert source.count(old_args) == 1
source = source.replace(old_args, 'str(folder), json.dumps(expected), json.dumps(PRODUCTION), json.dumps(TESTS)]')
source = source.replace("clock-bracket", "stage-a")
source = source.replace("One isolated Windows run of reviewed bracket and synchronous snapshot tests.",
                        "One isolated Windows run of original Stage A association tests.")
source = source.replace("New pure bracket and complete synchronous snapshot module only; no async deselection, no phase acceptance",
                        "New original Stage A association module only;9actual production origins+1test, no phase acceptance")
assert "trader_domain.clock" not in source and "tests/unit/clock/" not in source
target = HERE / "check_stage_a_windows.py"
with target.open("x", encoding="utf-8", newline="\n") as stream:
    stream.write(source)
ast.parse(source)
print(json.dumps({"path": str(target), "sha256": hashlib.sha256(target.read_bytes()).hexdigest(),
                  "reference_sha256": hashlib.sha256(raw).hexdigest(), "ran_tests": False}))
