"""Bind R11's expected-reader delta to the original qualifying source, not a label."""

import ast
import hashlib
import json
from pathlib import Path
import subprocess
import sys

BASE = "18f92bba19c5e41ef5e85a999b8754b4837258db"
PATH = "tests/unit/brain/test_admin_accounts.py"
TARGET = "test_static_only_brain_admin_activate_writes_account_activate"
READER = "trader/agent/brain/health.py"
DOCS = {"docs/HANDOFF.md", "docs/spec/lessons.md", "docs/spec/mistakes-ledger.md"}
REPO = Path("C:/Users/NSDAA/CRYPTO")
OUTPUT = REPO / ".cache/p7-claude-provider/continuation-20261124/b6-followup-parent-inspection-20261125"


def git(*args: str) -> bytes:
    return subprocess.check_output(["git", *args], cwd=REPO)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


head = git("rev-parse", "--verify", sys.argv[1] + "^{commit}").decode().strip()
changed = set(git("diff", "--name-only", BASE, head).decode().splitlines())
assert PATH in changed and changed <= DOCS | {PATH}
before = git("show", BASE + ":" + PATH)
after = git("show", head + ":" + PATH)
assert sha(before) == "39bca51ddddf92ce49127973f065c80daae000cc5e8ec33640814d7e5271d542"
assert sha(after) == "8c7a65f7b805a5898f0de61213848d92e09610183252270cbafa6f4e15ca8c4f"
old_tree, new_tree = ast.parse(before), ast.parse(after)
function = next(n for n in new_tree.body if isinstance(n, ast.FunctionDef) and n.name == TARGET)
assertion = next(
    node for node in function.body
    if isinstance(node, ast.Assert) and isinstance(node.test, ast.Compare)
    and isinstance(node.test.left, ast.Name) and node.test.left.id == "version2"
)
expected_set = assertion.test.comparators[0]
assert isinstance(expected_set, ast.Set)
added = [n for n in expected_set.elts if isinstance(n, ast.Constant) and n.value == READER]
assert len(added) == 1
expected_set.elts.remove(added[0])
assert ast.dump(old_tree, include_attributes=False) == ast.dump(new_tree, include_attributes=False)
old_result_path = REPO / ".cache/integration/qualifications/QUAL-P7-ACCOUNT-IMPORTERS-18F92-B-20261125/result.json"
old_result = json.loads(old_result_path.read_bytes())
assert old_result["head"] == BASE and old_result["status"] == "RED"
assert old_result["identity"] == "PROVEN_CLEAN_AND_UNCHANGED"
proof = {
    "format": "p7.r11.expectation-leaf.delta-proof.v1",
    "original_qualifying_head": BASE,
    "head": head,
    "changed_paths": sorted(changed),
    "all_other_tracked_source_blobs_held": True,
    "changed_test_file_before_sha256": sha(before),
    "changed_test_file_after_sha256": sha(after),
    "whole_test_module_AST_exact_after_removing_one_new_expected_reader": True,
    "test_node": TARGET,
    "unchanged_501_result_archive": old_result["archive_sha256"],
    "reuse_scope": "Original 501 passes have unchanged source/collection inputs; changed node requires its own current Linux result. Not a new whole-gate pass.",
    "runtime_image_and_tool_input_recheck": "Required when joining the new Linux receipt; no runtime acceptance from this static proof.",
    "phase_or_qualification_grant": False,
}
target = OUTPUT / ("R11_LEAF_DELTA_" + head[:10] + ".json")
assert not target.exists()
target.write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"proof": str(target), "sha256": sha(target.read_bytes()), "head": head}))
