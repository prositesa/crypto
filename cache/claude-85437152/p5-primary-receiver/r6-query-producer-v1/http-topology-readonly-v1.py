"""Metadata/topology-only diagnosis; no Git/ref/source/worktree mutation."""
from pathlib import Path
import ast
import hashlib
import json
import subprocess

root = Path("C:/Users/NSDAA/CRYPTO")
evidence = root / ".cache/claude-85437152/p5-primary-receiver/r6-query-producer-v1/http-topology-readonly-v1"
evidence.mkdir(exist_ok=True)
main = "1fcee1d928c1ac692082269c755084b80ec0e6b8"
head = "ff5cbfd1943b19e35c923ff16abe930c2192be89"
boundary = "67681bb8380c209ffbd70c0179a0f241ab149d23"
commands = []

def git(*argv: str) -> str:
    result = subprocess.run(["git", *argv], cwd=root, capture_output=True, check=False)
    commands.append({"argv": ["git", *argv], "exit": result.returncode, "stdout_sha256": hashlib.sha256(result.stdout).hexdigest(), "stderr": result.stderr.decode("utf-8")})
    assert result.returncode == 0
    return result.stdout.decode("utf-8")

bases = git("merge-base", "--all", main, head).splitlines()
counts = git("rev-list", "--left-right", "--count", main + "..." + head).strip().split()
own_paths = git("diff", "--name-only", boundary, head).splitlines()
commits = git("log", "--reverse", "--format=%H%x09%P%x09%s", boundary + ".." + head).splitlines()
direct = git("diff", "--name-only", main, head).splitlines()
three_dot = git("diff", "--name-only", main + "..." + head).splitlines()
tracked = git("ls-tree", "-r", "--name-only", head).splitlines()
per_path = {}
for path in own_paths:
    blob = git("ls-tree", head, "--", path).strip().split()
    inherited = git("diff", "--numstat", main, boundary, "--", path).strip()
    per_path[path] = {"head_blob": blob[2], "inherited_main_to_boundary_numstat": inherited or "IDENTICAL"}
gate = "scripts/linux_gate.py"
gate_main = git("show", main + ":" + gate)
gate_base = git("show", boundary + ":" + gate)
def top_node(text: str, name: str) -> ast.AST:
    return next(node for node in ast.parse(text).body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and node.name == name)
snapshot_same = ast.dump(top_node(gate_main, "snapshot"), include_attributes=False) == ast.dump(top_node(gate_base, "snapshot"), include_attributes=False)
head_transport_history = git("log", "-n", "3", "--format=%H%x09%s", head, "--", "src/trader/adapters/base/transport/httpx2_transport.py").splitlines()
report = {
    "owner": "/root/recovery_source", "scope": "SHORT_READONLY_GIT_TOPOLOGY_OWNERSHIP; no source/check/runtime qualification",
    "main_pin": main, "http_pin": head, "owned_boundary": boundary,
    "merge_bases": bases, "divergent_commits": {"main_only": int(counts[0]), "http_only": int(counts[1])},
    "direct_diff_paths": len(direct), "ambiguous_three_dot_paths": len(three_dot), "head_tracked_paths": len(tracked),
    "owned_commits": commits, "owned_paths": per_path, "owned_path_count": len(own_paths),
    "http_transport_source": {"changed_in_own_range": "src/trader/adapters/base/transport/httpx2_transport.py" in own_paths, "latest_inherited_commits": head_transport_history, "disposition": "Inherited funding provenance, not HTTP cleanup676/approved AnyIO own delta; exclude from bounded PR unless separately accepted prerequisite"},
    "gate_snapshot_original_AST_same_main_vs_boundary": snapshot_same,
    "recommendation": "Keep already pushed full HTTP branch as preserved recovery source; Root may claim ONE bounded review copy based on pinned current main and integrate only boundary676..head own hunks. Lifecycle/lock/dependency10 payload files are main-identical at boundary. Apply only original snapshot function hunk/new tests/imports to current main gate files, preserving main serial runner and other inherited changes. Union only task docs/AGENTS claims into current docs. Do not merge all inherited P5/SI9 train into HTTP PR, wholesale-replace linux_gate or force-push/reset the retained branch.",
    "ordinary_main_merge": "Can make one ancestry base after normal conflict resolution but cannot remove existing unmerged inherited P5/SI9 content; it does not make current HTTP branch a bounded source PR.",
    "acceptance": "No new tests or broad checks; current AnyIO wheel/metadata evidence reuse must be qualified by Root on exact bounded final composition; original HTTP failures and branch retained.",
    "protected_bootstrap": "No bytes read: metadata names only in Git name-only inventory",
    "preparation_failures": ["A prior git-show docs pipe to rg -m14 returned exit1 when rg closed early. No repository mutation; topology commands and current evidence source independently succeed.", "A prior diagnostic matched a very long LinterRun repr; output truncated. No product/Git mutation or acceptance consequence."],
    "commands": commands
}
(evidence / "TOPOLOGY_OWNERSHIP.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
print(json.dumps({"report": str(evidence / "TOPOLOGY_OWNERSHIP.json"), "sha256": hashlib.sha256((evidence / "TOPOLOGY_OWNERSHIP.json").read_bytes()).hexdigest(), "bases": len(bases), "divergence": report["divergent_commits"], "diffs": [len(direct), len(three_dot)], "own_commits": len(commits), "own_paths": len(own_paths), "snapshot_same": snapshot_same, "inherited_owned_paths": {p: v["inherited_main_to_boundary_numstat"] for p, v in per_path.items() if v["inherited_main_to_boundary_numstat"] != "IDENTICAL"}}))
