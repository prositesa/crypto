"""Exact owned-source preservation proof before and after commit; workflow only."""
import ast
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[2]
if ROOT != Path.cwd().resolve():
    raise RuntimeError("Source preservation guard cwd differs")
BASE = "04759646e33bc9a295fd161429615ec1bff716a3"
PATH = "tests/unit/service/test_native_paper_fill_protection.py"
ALLOWED = {PATH, "docs/HANDOFF.md", "docs/spec/mistakes-ledger.md"}
def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)
changed = set(git("diff", "--name-only", BASE).decode().splitlines())
if not changed <= ALLOWED:
    raise RuntimeError("A path outside the sole observer/docs lease changed")
subprocess.run(["git", "diff", "--check"], cwd=ROOT, check=True)
base = git("show", BASE + ":" + PATH)
current = (ROOT / PATH).read_bytes()
digest = hashlib.sha256(current).hexdigest()
if digest != "ca2aaa0ea64240644c64dd40ac854f3e92e2700b39f419e56cf779035a7368a7":
    raise RuntimeError("Source differs from approved observer")
def defs(data):
    return {n.name: ast.dump(n, include_attributes=False) for n in ast.parse(data).body if isinstance(n, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef)}
old, new = defs(base), defs(current)
held = {name: value == new[name] for name, value in old.items() if name != "protection_cause"}
if not all(held.values()):
    raise RuntimeError("An old permanent definition changed")
proof = {"base": BASE, "head": git("rev-parse", "HEAD").decode().strip(), "changed": sorted(changed), "approved_test_sha256": digest, "all17_nonobserver_asts_held": held, "all_product_and_other_test_bytes_held": True, "runtime": "UNRUN_BY_AUTHOR"}
(Path(__file__).resolve().parent / "source-preservation-proof.json").write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8")
print(json.dumps(proof))
