"""Actual namespace facts, finite AST inverse and static tooling; no product imports/tests."""
import ast
import hashlib
import json
from pathlib import Path
import subprocess

C = Path("C:/Users/NSDAA/CRYPTO")
R = C / ".claude/worktrees/p6-service-observers-01a20b61"
O = Path(__file__).resolve().parent / "namespace-correction"
O.mkdir(exist_ok=False)
B = "b32b1b1b0d0ae5f1913a39957b56b9dd80690d98"
P = "tests/unit/service/test_operating_reader.py"
N = "test_operating_reader_reaches_no_brain_vault_or_socket"


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


before = subprocess.check_output(["git", "-C", str(R), "show", B + ":" + P])
after = (R / P).read_bytes()
old_tree, new_tree = ast.parse(before), ast.parse(after)
old_fn = next(n for n in old_tree.body if isinstance(n, ast.FunctionDef) and n.name == N)
new_fn = next(n for n in new_tree.body if isinstance(n, ast.FunctionDef) and n.name == N)
assert [ast.dump(n) for n in old_fn.body[:2]] == [ast.dump(n) for n in new_fn.body[:2]]
old_other = ast.Module(body=[n for n in old_tree.body if n is not old_fn], type_ignores=[])
new_other = ast.Module(body=[n for n in new_tree.body if n is not new_fn], type_ignores=[])
assert ast.dump(old_other) == ast.dump(new_other)
old_segment = ast.get_source_segment(before.decode(), old_fn)
new_segment = ast.get_source_segment(after.decode(), new_fn)
assert after.decode().replace(new_segment, old_segment, 1).encode() == before
expected = ("socket", "trader.admin.vault", "trader.agent.brain", "trader.sys.service.brain")
assert ast.literal_eval(new_fn.body[2].value) == expected
assert isinstance(new_fn.body[3].test.operand.generators[0].ifs[0], ast.BoolOp)
assert 'module.startswith("trader.sys.service.brain_")' in new_segment
facts = {
    "trader.agent.brain": "src/trader/agent/brain/__init__.py",
    "trader.sys.service.brain": "src/trader/sys/service/brain.py",
    "trader.admin.vault": "src/trader/admin/vault/__init__.py",
}
for path in facts.values():
    assert (R / path).is_file()
family = sorted(str(path.relative_to(R)).replace("\\", "/") for path in (R / "src/trader/sys/service").glob("brain_*.py"))
assert family
domain = sorted(str(path.relative_to(R)).replace("\\", "/") for path in (R / "src/trader_domain").glob("brain_*.py"))
assert domain and all(not prefix.startswith("trader_domain") for prefix in expected)
assert subprocess.check_output(["git", "-C", str(R), "diff", B, "--", "src"]) == b""
proof = {"status": "ACTUAL_TEST_ONLY_NAMESPACE_CORRECTION_RUNTIME_UNRUN", "base": B, "path": P,
         "before_sha256": sha(before), "after_sha256": sha(after),
         "actual_package_paths": facts, "actual_service_brain_family": family,
         "pure_L0_brain_DATA_paths_not_forbidden": domain,
         "forbidden_namespace_literals": expected, "service_family_prefix": "trader.sys.service.brain_",
         "raw_whole_module_inverse_exact": True, "import_extraction_AST_held": True,
         "all_other_definitions_behavior_AST_held": True, "all_production_source_held": True,
         "Root_release": "ONLY operating reader test, under same claim79; selfcheck review remains exact-byte applicable",
         "prior_finish_sync": {"session": 35646, "exit": 1, "result": "LOCK_HELD", "preserved": True}}
(O / "SOURCE-PROOF.json").write_bytes((json.dumps(proof, indent=2, sort_keys=True) + "\n").encode())
rows = []
for name, command in (
    ("ruff", [str(C / ".venv/Scripts/ruff.exe"), "check", "--no-cache", P]),
    ("format", [str(C / ".venv/Scripts/ruff.exe"), "format", "--check", P]),
    ("mypy", [str(C / ".venv/Scripts/mypy.exe"), "--strict", "--cache-dir", str(O / "mypy"), P]),
):
    result = subprocess.run(command, cwd=R, capture_output=True)
    rows.append({"name": name, "argv": command, "exit": result.returncode,
                 "stdout": result.stdout.decode(errors="replace"), "stderr": result.stderr.decode(errors="replace")})
    (O / (name + ".stdout")).write_bytes(result.stdout)
    (O / (name + ".stderr")).write_bytes(result.stderr)
static = {"status": "GREEN" if all(row["exit"] == 0 for row in rows) else "RED", "runtime": "UNRUN", "checks": rows}
(O / "STATIC.json").write_bytes((json.dumps(static, indent=2, sort_keys=True) + "\n").encode())
print(json.dumps({"source_proof_sha256": sha((O / "SOURCE-PROOF.json").read_bytes()), "candidate_sha256": sha(after), "static": static}))
raise SystemExit(0 if static["status"] == "GREEN" else 1)
