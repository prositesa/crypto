"""Guard TEST-FIRST source preservation; optionally publish exact owned files."""
import ast
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import sys

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
if ROOT != Path.cwd().resolve():
    raise RuntimeError("Test source guard cwd differs")
BASE = "d9589a886ed72ed608646f548b5ecccdcfbe53ac"
PATH = "tests/unit/service/test_native_paper_protection.py"
ALLOWED = {PATH, "docs/HANDOFF.md", "docs/spec/mistakes-ledger.md"}
def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)
changed = set(git("diff", "--name-only", BASE).decode().splitlines())
if not changed <= ALLOWED:
    raise RuntimeError("A source path outside test-only lease changed")
subprocess.run(["git", "diff", "--check"], cwd=ROOT, check=True)
current = (ROOT / PATH).read_bytes()
digest = hashlib.sha256(current).hexdigest()
if digest != "d9db86dd3de176f5da125b999b9bd9e45b8b14eb8cd686ad835de4db8d54aec9":
    raise RuntimeError("Test differs from approved candidate")
def defs(data):
    return {node.name: ast.dump(node, include_attributes=False) for node in ast.parse(data).body if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef)}
old, new = defs(git("show", BASE + ":" + PATH)), defs(current)
held = {name: node == new[name] for name, node in old.items()}
if not all(held.values()):
    raise RuntimeError("An old protection control changed")
proof = {"base": BASE, "head": git("rev-parse", "HEAD").decode().strip(), "changed": sorted(changed), "test_sha256": digest, "all8_old_test_definitions_ast_held": held, "all_product_other_tests_scripts_held": True, "runtime_patch_applied": False, "runtime_by_author": "UNRUN"}
(HERE / "source-preservation-proof.json").write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8")
if "--commit" in sys.argv:
    results = json.loads((HERE / "static-actual-01/results.json").read_text())
    if any(results[name] != 0 for name in ("ruff", "format-check", "mypy")):
        raise RuntimeError("Actual test static not GREEN")
    handoff = ROOT / "docs/HANDOFF.md"
    text = handoff.read_text(encoding="utf-8")
    pending = "Current direct static/full frozenPG pending; Root alone runs ONE bounded old-product causal RED"
    if text.count(pending) != 1:
        raise RuntimeError("Expected exact owned test receipt")
    handoff.write_text(text.replace(pending, "Actual current AST/Ruff/stdin-format/strictMypy1 GREEN0; full frozen officialPG pending; Root alone runs ONE bounded old-product causal RED", 1), encoding="utf-8", newline="\n")
    def module(name, path):
        spec = importlib.util.spec_from_file_location(name, path)
        value = importlib.util.module_from_spec(spec)
        sys.modules[name] = value
        spec.loader.exec_module(value)
        return value
    guard = module("retirement_test_git_guard", Path("C:/Users/NSDAA/CRYPTO/.cache/p5-closure-20261123/checked_git_evidence.py"))
    commit = module("retirement_test_source_commit", Path("C:/Users/NSDAA/CRYPTO/_wf/codex-01a20b61/checked_commit.py"))
    if guard.git(ROOT, "remote", "get-url", "--push", "origin") != "https://github.com/prositesa/crypto.git":
        raise RuntimeError("Unexpected authorized remote")
    commit.pipeline(ROOT, "test: prove protection runtime retirement dependency", [PATH, "docs/HANDOFF.md", "docs/spec/mistakes-ledger.md"], "HEAD:codex/p5-runtime-retirement-test-20261125", guard.runner, expected_head="f567af9792d7dd0d373ddedec8d649905e0bce93", preflight=Path(__file__))
    print(json.dumps({"head": guard.git(ROOT, "rev-parse", "HEAD"), "status": guard.git(ROOT, "status", "--porcelain")}))
else:
    print(json.dumps(proof))
