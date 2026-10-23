"""Audit the saved MV8 test union and final source/fixture provenance, without reruns."""

import ast
import hashlib
import json
from pathlib import Path
import subprocess
import xml.etree.ElementTree as ET

ROOT = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/codex-mv8-public")
OUT = Path(__file__).resolve().parent
CANONICAL = Path("C:/Users/NSDAA/CRYPTO")
runs = ["rest-r1", "rest-r2", "rest-r3", "okx-r4", "streams-r5", "faults-tiers-r6"]
latest = {}
records = []
for name in runs:
    cases = list(ET.parse(OUT / f"{name}.xml").getroot().iter("testcase"))
    record = {"name": name, "passed": 0, "failed": 0, "errors": 0, "skipped": 0}
    for case in cases:
        state = ("failed" if case.find("failure") is not None else "errors" if case.find("error") is not None
                 else "skipped" if case.find("skipped") is not None else "passed")
        record[state] += 1
        node = case.attrib["classname"] + "::" + case.attrib["name"]
        latest[node] = {"state": state, "run": name}
    records.append(record)
okx = {node: value for node, value in latest.items() if ".adapters.okx." in node}
boundary = {node: value for node, value in latest.items() if ".boundary." in node}
checks = json.loads((OUT / "final-checks.json").read_text(encoding="utf-8"))
current = {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
           for name in checks["source_pins_after"]}
assert current == checks["source_pins_after"]
assert all(row["state"] == "passed" for row in okx.values())
assert all(row["state"] == "passed" for row in boundary.values())
mutations = json.loads((OUT / "mutations.json").read_text(encoding="utf-8"))
assert all(row["killed"] and row["restored"] for row in mutations)
fixtures = {}
for path in (ROOT / "tests/fixtures/okx").iterdir():
    canonical = CANONICAL / ".cache/mv-design/fixtures/okx" / path.name
    assert path.read_bytes() == canonical.read_bytes(), path.name
    fixtures[path.name] = hashlib.sha256(path.read_bytes()).hexdigest()
old = subprocess.run(["git", "show", "464b04513:src/trader_domain/risk_inputs.py"], cwd=ROOT,
                     capture_output=True, check=True).stdout.decode("utf-8")
new = (ROOT / "src/trader_domain/risk_inputs.py").read_text(encoding="utf-8")
def normalized(source):
    tree = ast.parse(source)
    tree.body = [node for node in tree.body if not (isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant)
                                                   and isinstance(node.value.value, str))]
    for node in tree.body:
        if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.target.id == "MAX_BRACKET_TIERS":
            node.value = ast.Constant(0)
    return ast.dump(tree, include_attributes=False)
assert normalized(old) == normalized(new)
report = {"status": "FOCUSED_GREEN_FULL_GATES_PENDING", "branch": "codex/mv8-public-read",
          "worktree": str(ROOT), "runs": records, "distinct_okx_tests_passed": len(okx),
          "distinct_boundary_tests_passed": len(boundary), "latest_okx_nodes": okx,
          "four_mutations_killed_and_restored": True, "fixture_bytes_match_saved_capture": fixtures,
          "final_source_and_test_pins_unchanged": True, "pins": current,
          "l0_ast_unchanged_except_resource_capacity": True,
          "other_final_checks": checks["checks"],
          "pending": ["Root review of branch before PR creation", "Authoritative Linux gate(a)",
                      "Coordinated ARM64 gate(b)",
                      "MV12 explicitly consumes rich codec batches and raw tier/amount metadata; bind quantity_step from the same native instrument risk spec"],
          "limits": ["No live capture/credentials/write path", "No canonical product edits",
                     "No shared transport/native identity changes", "Ledger unchanged",
                     "Per-IP endpoint pools conservatively combine per-instrument vendor dimensions",
                     "Last inclusive venue quantity cap is conservatively refused by the native half-open cap"]}
(OUT / "result.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
print(json.dumps({key: report[key] for key in ("status", "distinct_okx_tests_passed", "distinct_boundary_tests_passed",
    "four_mutations_killed_and_restored", "final_source_and_test_pins_unchanged", "l0_ast_unchanged_except_resource_capacity")}, indent=2))
