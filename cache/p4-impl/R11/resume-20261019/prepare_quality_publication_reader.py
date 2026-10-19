"""Finite adaptation of the accepted actual-proof reader; no product/test execution."""
import ast
import hashlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
raw = (HERE / "read_clock_plan_proofs.py").read_bytes()
assert hashlib.sha256(raw).hexdigest() == "146e42b2680549e7cf6c415ceaf6c7a90e497f6f7554493e1dec7e4035bf0b4b"
text = raw.decode("utf-8").replace("\r\n", "\n")
production = {
    "trader_domain.quality_publication": "src/trader_domain/quality_publication.py",
    "trader.marketdata.publisher": "src/trader/marketdata/publisher.py",
    "trader.marketdata.state": "src/trader/marketdata/state.py",
}
units = {"tests/unit/marketdata/" + name + ".py" for name in (
    "test_quality_publication", "test_publisher", "test_view", "test_state_listing",
    "test_state_unproven", "test_state_tops", "test_state_marks", "test_state_books",
)}
node = next(node for node in ast.parse(text).body if isinstance(node, ast.Assign)
    and isinstance(node.targets[0], ast.Name) and node.targets[0].id == "PRODUCTION")
lines = text.splitlines(keepends=True)
lines[node.lineno - 1:node.end_lineno] = ["PRODUCTION = " + repr(production) + "\n"]
text = "".join(lines)
old_units = '{"tests/unit/clock/test_clock_plan.py", "tests/unit/domain/test_clock.py"}'
assert text.count(old_units) == 3
text = text.replace(old_units, repr(units))
remove = '        "tests/architecture/test_tripwires.py::test_the_clock_module_really_reads_the_host_clock",\n'
assert text.count(remove) == 1
text = text.replace(remove, "", 1)
for before, after in (
    ("Read actual clock plan focused XML", "Read actual quality publication focused XML"),
    ("len(expected) == 5", "len(expected) == 12"),
    ("len(lr[\"hashes_after\"]) == 915", "len(lr[\"hashes_after\"]) == 917"),
    ("all915_before_after_current_exact", "all917_before_after_current_exact"),
    ("all5_actual_origins_exact", "all12_actual_origins_exact"),
    ("all4_actual_origins_and_pins_exact", "all11_actual_origins_and_pins_exact"),
    ("linux_equals_complete_windows_plus_exact4_architecture", "linux_equals_complete_windows_plus_exact3_architecture"),
    ("Actual clock scalar plan and paired-read prerequisite", "Actual legacy quality whole-pass producer publication"),
):
    assert text.count(before) == 1, before
    text = text.replace(before, after, 1)
text = text.replace("clock-plan", "quality-publication")
ast.parse(text)
target = HERE / "read_quality_publication_proofs.py"
with target.open("x", encoding="utf-8", newline="\n") as stream:
    stream.write(text)
print(hashlib.sha256(target.read_bytes()).hexdigest())
