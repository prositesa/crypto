"""Pure-function reproductions of the ledger comparison of scripts/linux_gate.py."""
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, sys.argv[1])
from scripts import linux_gate as g  # noqa: E402

green_exits = {step: 0 for step, _ in g.expected_steps()}

# R1: a NEW failure hidden by a NEW entry that names a later owner (the ledger grew)
real, problems = g.load_ledger(Path(sys.argv[1]) / "scripts" / "linux_ledger.json")
assert problems == []
new = g.PytestEntry("tests/unit/config/test_bootstrap.py::test_x", "failed", "A", "L6", "planted")
grown = g.Ledger(pytest=(*real.pytest, new), mypy=real.mypy, skips=real.skips)
obs = g.Observed(step_exits=dict(green_exits), skips={"A": Counter(), "B": Counter()})
obs.failures = {e.key for e in grown.pytest}
obs.mypy_errors = [g.MypyError(e.file, 1, e.code, e.message) for e in real.mypy for _ in range(e.count)]
obs.skips = {leg: Counter({s.reason: s.ceiling for s in real.skips}) for leg in g.LEGS}
print("R1 grown ledger at L5:", g.compare(grown, obs, "L5"))
print("R1 baseline ledger at L5 (same run):", g.compare(real, obs, "L5")[0])

# R2: an entry of the task's own owner at that task's own label
own = g.PytestEntry("tests/t.py::test_a", "failed", "A", "L5", "r")
o2 = g.Observed(step_exits=dict(green_exits), skips={"A": Counter(), "B": Counter()})
o2.failures = {own.key}
print("R2 own L5 entry at label L5:", g.compare(g.Ledger(pytest=(own,)), o2, "L5"))

# R3: an entry of an EARLIER task under a label that is not L<n>
early = g.PytestEntry("tests/t.py::test_a", "failed", "A", "L2", "r")
o2.failures = {early.key}
print("R3 L2 entry at label 'final':", g.compare(g.Ledger(pytest=(early,)), o2, "final"))
print("R3 L2 entry at label 'l5':", g.compare(g.Ledger(pytest=(early,)), o2, "l5"))

# R4: a leg that wrote no report (the interpreter ended with status 0) under an empty ledger
setup = {"snapshot": {"exit": 0}, "install": {"exit": 0}}
tools = {name: {"exit": 0, "tail": ""} for name in g.TOOL_COMMANDS}
results = {"tools": {"steps": {**setup, **tools}}}
for leg in g.LEGS:
    results[f"pytest-{leg}"] = {"steps": {**setup, f"pytest-{leg}": {"exit": 0, "tail": "no report was written", "report": None}}}
print("R4 no report in either leg, empty ledger, label L8:", g.compare(g.Ledger(), g.observe(results), "L8"))

# R6: skip slack below the ceiling is only a note
sk = g.Ledger(skips=(g.SkipEntry("needs the Windows APIs", 113, "L7", "w"),))
o6 = g.Observed(step_exits=dict(green_exits), skips={leg: Counter({"needs the Windows APIs": 100}) for leg in g.LEGS})
print("R6 113 ceiling, 100 seen:", g.compare(sk, o6, "L6"))

# R7: an xfailed test and a deselected test leave no trace in the comparison
rec = g.PytestRecorder()
from types import SimpleNamespace as N
rec.test_report(N(nodeid="t.py::broken", when="call", outcome="skipped", longrepr=None, wasxfail="planted"))
print("R7 recorder failures after an xfailed failure:", rec.document(0, 7)["failures"], rec.document(0, 7)["outcomes"])
