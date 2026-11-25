"""Create the owned NEVER-MERGE original-cursor negative control."""
import ast
import hashlib
import json
from pathlib import Path
import subprocess

CANON = Path("C:/Users/NSDAA/CRYPTO")
SOURCE = Path("C:/Users/NSDAA/.codex/worktrees/binance-oi-recovery-20261125/CRYPTO")
AREA = CANON / ".cache/integration/oi-recovery-20261125"
CONTROL = CANON / ".cache/integration/inputs/oi-stale-negative-20261125"
BRANCH = "codex/oi-stale-negative-never-merge-20261125"


def git(root, *args):
    return subprocess.run(["git", "-C", str(root), *args], check=True,
                          capture_output=True, text=True, timeout=60).stdout.strip()


def function(body, name):
    node = next(node for node in ast.parse(body).body
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name)
    return node, ast.get_source_segment(body, node)


head = git(SOURCE, "rev-parse", "HEAD")
assert head.startswith("f8ffadc8ea")
assert not CONTROL.exists()
assert CONTROL.resolve().is_relative_to((CANON / ".cache/integration/inputs").resolve())
git(CANON, "worktree", "add", "-b", BRANCH, str(CONTROL), head)
path = CONTROL / "deploy/router/tape_recorder.py"
before = path.read_bytes()
assert hashlib.sha256(before).hexdigest() == "ef58136082d44249dc85a5c06437abfddc0f85b03897fb11519d32dff610f0c7"
baseline = (AREA / "baseline-tape_recorder.py").read_bytes()
assert hashlib.sha256(baseline).hexdigest() == "adc6e05314d3438db1e571e75fa71ae3ec87edfdca39ef09b07961525dc2ceca"
_, old_function = function(baseline.decode(), "poll_symbol")
node, _ = function(before.decode(), "poll_symbol")
lines = before.decode().splitlines(keepends=True)
lines[node.lineno - 1:node.end_lineno] = [old_function + "\n"]
after = "".join(lines).encode()
old_tree, new_tree = ast.parse(before), ast.parse(after)
for tree in (old_tree, new_tree):
    tree.body = [node for node in tree.body if not isinstance(node, ast.AsyncFunctionDef) or node.name != "poll_symbol"]
assert ast.dump(old_tree) == ast.dump(new_tree)
path.write_bytes(after)
hf = CONTROL / "docs/HANDOFF.md"
hf.write_text("- **BINANCE OI CURSOR NEGATIVE / NEVER MERGE / Root Codex recorder-health-20261125 / win-naji:** Existing claimed task's isolated causal control restores ONLY original baseline poll_symbol into the returned producer. All other runtime AST and exact recovery test oracle are held. Run only official x86 diagnostic actual HTTP stale-recovery test; expected failure is the unchanged stale startTime/HTTP400 rather than fresh appended OI/taker records. This branch is never merge/deploy authority. Preserve its result and refs, then clean only its owned worktree after terminal archive.\n\n" + hf.read_text(encoding="utf-8"), encoding="utf-8")
git(CONTROL, "add", "deploy/router/tape_recorder.py", "docs/HANDOFF.md")
git(CONTROL, "commit", "-m", "test: restore expired OI cursor as never-merge causal control")
report = {"kind": "NEVER_MERGE_CAUSAL_CONTROL", "parent": head, "head": git(CONTROL, "rev-parse", "HEAD"),
          "branch": BRANCH, "worktree": str(CONTROL), "before_producer_sha256": hashlib.sha256(before).hexdigest(),
          "control_producer_sha256": hashlib.sha256(after).hexdigest(),
          "old_poll_symbol_sha256": hashlib.sha256(old_function.encode()).hexdigest(),
          "only_runtime_AST_delta": "poll_symbol restored byte-for-byte from immutable installed baseline",
          "oracle_selector": "tests/unit/scaffold/test_tape_statistics_recovery.py::test_actual_http_stale_recovery_preserves_prefix_gap_order_and_reopen"}
with (AREA / "cursor-negative-source.json").open("xb") as stream:
    stream.write((json.dumps(report, indent=2) + "\n").encode())
print(json.dumps(report))
