"""Exact two-file successor preservation guard; optionally checked source commit."""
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
    raise RuntimeError("Successor guard cwd differs")
BASE = "83db567c7114f0ddf8d658543e190df3e8c0b139"
FILES = {
    "src/trader/sys/service/paper_runtime.py": "2d2c37d41ace3da860ac3caf9cd3f4373e7e3684d9e24349cec5ba92110f6227",
    "tests/unit/service/test_native_paper_initial_state.py": "2171ac3931b26bf797424fcc6b2c7660cdb2bf5c7eea1878ab86594eff466362",
}
def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)
allowed = set(FILES) | {"docs/HANDOFF.md", "docs/spec/mistakes-ledger.md"}
changed = set(git("diff", "--name-only", BASE).decode().splitlines())
if not changed <= allowed:
    raise RuntimeError("A file outside expanded two-path lease changed")
for path, digest in FILES.items():
    if hashlib.sha256((ROOT / path).read_bytes()).hexdigest() != digest:
        raise RuntimeError("Source differs from byte-exact ACKed successor")
regression = "tests/unit/service/test_native_paper_protection.py"
if hashlib.sha256((ROOT / regression).read_bytes()).hexdigest() != "d9db86dd3de176f5da125b999b9bd9e45b8b14eb8cd686ad835de4db8d54aec9":
    raise RuntimeError("Actual old causal control changed")
subprocess.run(["git", "diff", "--check"], cwd=ROOT, check=True)
proof = {"base": BASE, "head": git("rev-parse", "HEAD").decode().strip(), "changed": sorted(changed), "source_sha256": FILES, "old_regression_d9_held": True, "all_other_product_store_scripts_tests_held": True, "byte_inverse": json.loads((HERE / "inverse-proof.json").read_text()), "author_runtime": "UNRUN"}
(HERE / "source-preservation-proof.json").write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8")
if "--commit" in sys.argv:
    result = json.loads((HERE / "static-actual-01/results.json").read_text())
    if result["mypy"] != 0 or any(value != 0 for key, value in result.items() if key.endswith(("-ruff", "-format-check"))):
        raise RuntimeError("Actual two-source static not GREEN")
    handoff = ROOT / "docs/HANDOFF.md"
    text = handoff.read_text(encoding="utf-8")
    old = "Actual current strict static/full officialPG pending; Root alone runs changed causal case"
    if text.count(old) != 1:
        raise RuntimeError("Expected own pending source receipt")
    handoff.write_text(text.replace(old, "Actual current AST2/Ruff/stdin-format/strictMypy2 GREEN0; full frozen officialPG/importer scope pending; Root alone runs changed causal case", 1), encoding="utf-8", newline="\n")
    def module(name, path):
        spec = importlib.util.spec_from_file_location(name, path)
        value = importlib.util.module_from_spec(spec)
        sys.modules[name] = value
        spec.loader.exec_module(value)
        return value
    guard = module("retirement_successor_source_guard", Path("C:/Users/NSDAA/CRYPTO/.cache/p5-closure-20261123/checked_git_evidence.py"))
    commit = module("retirement_successor_source_commit", Path("C:/Users/NSDAA/CRYPTO/_wf/codex-01a20b61/checked_commit.py"))
    if guard.git(ROOT, "remote", "get-url", "--push", "origin") != "https://github.com/prositesa/crypto.git":
        raise RuntimeError("Unexpected authorized remote")
    commit.pipeline(ROOT, "fix: separate publisher reap from protection lifetime join", [*FILES, "docs/HANDOFF.md", "docs/spec/mistakes-ledger.md"], "HEAD:codex/p5-runtime-retirement-test-20261125", guard.runner, expected_head="22faa91c284a73290fdd08cf667de04310f7af9e", preflight=Path(__file__))
    print(json.dumps({"head": guard.git(ROOT, "rev-parse", "HEAD"), "status": guard.git(ROOT, "status", "--porcelain")}))
else:
    print(json.dumps(proof))
