"""Create an isolated NEVER-MERGE control restoring only the two original batch sizes."""
import ast
import copy
import hashlib
import json
from pathlib import Path
import subprocess

CANON = Path("C:/Users/NSDAA/CRYPTO")
SOURCE = CANON / ".cache/integration/inputs/okx-funding-batch-20261125"
CONTROL = CANON / ".cache/integration/inputs/okx-funding-outcome-ten-negative-20261125"
AREA = CANON / ".cache/integration/okx-funding-batch-20261125"


def git(root, *args):
    return subprocess.run(["git", "-C", str(root), *args], check=True,
                          capture_output=True, text=True, timeout=60).stdout.strip()


head = git(SOURCE, "rev-parse", "HEAD")
assert head == "4344ad828cddda6e42608fc4c7492efad494cfdf"
assert not git(SOURCE, "status", "--porcelain", "--untracked-files=no")
if not CONTROL.exists():
    git(CANON, "worktree", "add", "-b", "codex/okx-funding-outcome-ten-negative-never-merge-20261125", str(CONTROL), head)
else:
    assert git(CONTROL, "rev-parse", "HEAD") == head
    assert git(CONTROL, "branch", "--show-current") == "codex/okx-funding-outcome-ten-negative-never-merge-20261125"
    assert not git(CONTROL, "status", "--porcelain", "--untracked-files=no")
path = CONTROL / "deploy/router/venues.py"
body = path.read_bytes()
assert hashlib.sha256(body).hexdigest() == "956880684144cd7294a88d22c4cb163d503a843bbd702b3f637b7abdb6a8afc0"
tree = ast.parse(body)
node = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "okx_funding_patch")
changed = copy.deepcopy(node)
steps = [value.args[2] for value in ast.walk(changed)
         if isinstance(value, ast.Call) and isinstance(value.func, ast.Name) and value.func.id == "range"
         and len(value.args) == 3 and isinstance(value.args[2], ast.Constant) and value.args[2].value == 5]
uppers = [value.slice.upper.right for value in ast.walk(changed)
          if isinstance(value, ast.Subscript) and isinstance(value.value, ast.Name) and value.value.id == "ordered"
          and isinstance(value.slice, ast.Slice) and isinstance(value.slice.upper, ast.BinOp)
          and isinstance(value.slice.upper.op, ast.Add) and isinstance(value.slice.upper.right, ast.Constant)
          and value.slice.upper.right.value == 5]
assert len(steps) == len(uppers) == 1
numbers = steps + uppers
for value in numbers:
    value.value = 10
lines = body.decode().splitlines(keepends=True)
lines[node.lineno - 1:node.end_lineno] = [ast.unparse(changed) + "\n"]
control_body = "".join(lines).encode()
expected = copy.deepcopy(tree)
expected.body = [changed if item is node or isinstance(item, ast.FunctionDef) and item.name == node.name else item for item in expected.body]
assert ast.dump(expected) == ast.dump(ast.parse(control_body))
path.write_bytes(control_body)
hf = CONTROL / "docs/HANDOFF.md"
hf.write_text(hf.read_text(encoding="utf-8") + "\n- **OKX-FUNDING TEN NEGATIVE / NEVER MERGE / Root Codex recorder-health-20261125 / win-naji:** Existing isolated claim's causal control restores ONLY the two original ten-family literals; all other runtime AST and exact realTLS complete-output oracle are held. One official x86 diagnostic must expose actual local HTTP200/code50025 and the incomplete family union. No source/deploy/phase acceptance; retain refs and terminal evidence before owned cleanup.\n", encoding="utf-8")
git(CONTROL, "add", "deploy/router/venues.py", "docs/HANDOFF.md")
git(CONTROL, "commit", "-m", "test: restore ten-family OKX batch as never-merge negative control")
record = {"kind": "NEVER_MERGE_CAUSAL_CONTROL", "parent": head, "head": git(CONTROL, "rev-parse", "HEAD"),
          "worktree": str(CONTROL), "only_runtime_AST_delta": "two integers5 restored to original10 in okx_funding_patch",
          "control_source_sha256": hashlib.sha256(control_body).hexdigest(),
          "unchanged_oracle_sha256": hashlib.sha256((CONTROL / "tests/unit/scaffold/test_venues_okx_funding_patch.py").read_bytes()).hexdigest()}
with (AREA / "outcome-ten-family-negative-source.json").open("xb") as stream:
    stream.write((json.dumps(record, indent=2) + "\n").encode())
print(json.dumps(record))
