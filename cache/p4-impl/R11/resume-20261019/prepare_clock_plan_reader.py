"""Derive only finite evidence scope from the reviewed Stage A readback; never execute."""
import ast
import hashlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
raw = (HERE / "read_stage_a_proofs.py").read_bytes()
assert hashlib.sha256(raw).hexdigest() == "428f20ce69287157232133013aa9752ca532be891b23243495cd96aff3529368"
text = raw.decode("utf-8").replace("\r\n", "\n")
tree = ast.parse(text)
node = next(n for n in tree.body if isinstance(n, ast.Assign)
            and isinstance(n.targets[0], ast.Name) and n.targets[0].id == "PRODUCTION")
lines = text.splitlines(keepends=True)
lines[node.lineno - 1:node.end_lineno] = ["PRODUCTION = " + repr({
    "trader_domain.clock_plan": "src/trader_domain/clock_plan.py",
    "trader_domain.clock": "src/trader_domain/clock.py",
}) + "\n"]
text = "".join(lines).replace("stage-a", "clock-plan")
for before, after in (
    ("Read actual Stage A focused XML", "Read actual clock plan focused XML"),
    ("len(expected) == 12", "len(expected) == 5"),
    ("== 913", "== 915"),
    ("all913_before_after_current_exact", "all915_before_after_current_exact"),
    ("all12_actual_origins_exact", "all5_actual_origins_exact"),
    ("all10_actual_origins_and_pins_exact", "all4_actual_origins_and_pins_exact"),
    ("Actual Stage A original derivation association component, not full R11 acceptance",
     "Actual clock scalar plan and paired-read prerequisite, not full R11 acceptance"),
    ("linux_equals_complete_windows_plus_exact3_architecture",
     "linux_equals_complete_windows_plus_exact4_architecture"),
    ("set(wp[\"test_modules\"]) == {\"tests/unit/risk/test_stage_a.py\"}",
     "set(wp[\"test_modules\"]) == {\"tests/unit/clock/test_clock_plan.py\", \"tests/unit/domain/test_clock.py\"}"),
    ("all(node.startswith(\"tests/unit/risk/test_stage_a.py::\") for node in wi)",
     "all(node.split(\"::\")[0] in {\"tests/unit/clock/test_clock_plan.py\", \"tests/unit/domain/test_clock.py\"} for node in wi)"),
    ("\"tests/architecture/test_risk_static.py::test_the_risk_code_has_no_network_chance_clock_environment_or_benchmark\",",
     "\"tests/architecture/test_tripwires.py::test_no_host_clock_read_outside_the_clock_module\",\n        \"tests/architecture/test_tripwires.py::test_the_clock_module_really_reads_the_host_clock\","),
    ("path == \"tests/unit/risk/test_stage_a.py\"", "path in {\"tests/unit/clock/test_clock_plan.py\", \"tests/unit/domain/test_clock.py\"}"),
):
    assert before in text, before
    text = text.replace(before, after)
out = HERE / "read_clock_plan_proofs.py"
with out.open("x", encoding="utf-8", newline="\n") as stream:
    stream.write(text)
print(hashlib.sha256(out.read_bytes()).hexdigest())
