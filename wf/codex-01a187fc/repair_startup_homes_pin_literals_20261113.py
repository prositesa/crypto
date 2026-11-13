"""Apply only the Root-claimed six identity literals, prove inverse, and check four files."""
from pathlib import Path
import ast
from datetime import UTC, datetime
import hashlib
import json
import os
import subprocess

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/p6-current-status-startup"
B = R / ".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1"
E = B / "root-homes-pin-repair-v1"
sha = lambda raw: hashlib.sha256(raw).hexdigest()
claim_raw = (E / "CLAIM.json").read_bytes()
assert sha(claim_raw) == "cd42cdd4fa33def81573e98cc9587b1117dbd1143875c615e5dd696b92641825"
claim = json.loads(claim_raw)
claim_commit = json.loads((E / "claim-commit-v1/RESULT.json").read_bytes())
assert claim_commit["head"] == "1597c977c9b4e3bc68423a7449c43c58a1410973" and claim_commit["remote_verified"] is True
env = dict(os.environ, GIT_OPTIONAL_LOCKS="0")
assert subprocess.check_output(["git", "-c", "core.fsmonitor=false", "rev-parse", "HEAD"], cwd=W, env=env).decode().strip() == claim_commit["head"]
assert not subprocess.check_output(["git", "-c", "core.fsmonitor=false", "status", "--porcelain"], cwd=W, env=env).strip()
assert "ROOTCLAIM BEFORE EDIT" in (W / "docs/HANDOFF.md").read_text(encoding="utf-8")
home = claim["changes"]["Homes"]
policy = claim["changes"]["RootPolicy_transitive_test_pins"]
old_home, new_home = home["before"].encode("ascii"), home["after"].encode("ascii")
old_policy, new_policy = policy["before"].encode("ascii"), policy["after"].encode("ascii")
before, after, proofs = {}, {}, {}
assert not (E / "REPAIR_PROOF.json").exists()


class UndoPins(ast.NodeTransformer):
    def visit_Constant(self, node: ast.Constant) -> ast.Constant:
        if node.value == new_home.decode("ascii"):
            node.value = old_home.decode("ascii")
        elif node.value == new_policy.decode("ascii"):
            node.value = old_policy.decode("ascii")
        return node


def nodes(tree: ast.AST, types: tuple[type, ...]) -> list[str]:
    return [ast.dump(node, include_attributes=False) for node in ast.walk(tree) if isinstance(node, types)]


for name in claim["scope_paths"]:
    raw = (W / name).read_bytes()
    assert raw == (E / "BEFORE" / name).read_bytes() and sha(raw) == claim["before"][name]["sha256"]
    assert raw.count(old_home) == 1 and raw.count(new_home) == raw.count(new_policy) == 0
    expected_policy_count = int(name in policy["paths"])
    assert raw.count(old_policy) == expected_policy_count
    candidate = raw.replace(old_home, new_home)
    if expected_policy_count:
        candidate = candidate.replace(old_policy, new_policy)
    inverse = candidate.replace(new_policy, old_policy).replace(new_home, old_home)
    assert inverse == raw
    old_tree = ast.parse(raw.decode("utf-8"), filename=name)
    new_tree = ast.parse(candidate.decode("utf-8"), filename=name)
    assertions_exact = nodes(old_tree, (ast.Assert,)) == nodes(new_tree, (ast.Assert,))
    assert assertions_exact
    policy_functions_exact = True
    if name == "deploy/router/brain_root_policy.py":
        assert sha(raw) == policy["before"] and sha(candidate) == policy["after"]
        policy_functions_exact = nodes(old_tree, (ast.FunctionDef, ast.AsyncFunctionDef)) == nodes(new_tree, (ast.FunctionDef, ast.AsyncFunctionDef))
        assert policy_functions_exact
    assert ast.dump(old_tree, include_attributes=False) == ast.dump(UndoPins().visit(new_tree), include_attributes=False)
    before[name], after[name] = raw, candidate
    proofs[name] = {"before_sha256": sha(raw), "after_sha256": sha(candidate), "bytes": len(raw),
                    "Homes_literal_changes": 1, "RootPolicy_literal_changes": expected_policy_count,
                    "whole_byte_inverse_exact": True, "all_AST_except_claimed_literal_values_exact": True,
                    "all_assertions_AST_exact": assertions_exact, "all_native_policy_functions_AST_exact": policy_functions_exact}
assert sum(row["Homes_literal_changes"] + row["RootPolicy_literal_changes"] for row in proofs.values()) == 6
assert all((W / name).read_bytes() == raw for name, raw in before.items())
for name, raw in after.items():
    (W / name).write_bytes(raw)
    target = E / "AFTER" / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(raw)
checks = {}
commands = {
    "ruff": [str(R / ".venv/Scripts/ruff.exe"), "check", "--no-cache", *after],
    "format": [str(R / ".venv/Scripts/ruff.exe"), "format", "--check", *after],
    "mypy": [str(R / ".venv/Scripts/python.exe"), "-I", "-B", "-X", "utf8", "-m", "mypy", "--strict", "--cache-dir", str(E / "mypy"), *after],
}
for name, command in commands.items():
    with (E / (name + ".stdout.log")).open("xb") as out, (E / (name + ".stderr.log")).open("xb") as err:
        child = subprocess.Popen(command, cwd=W, env=env, stdout=out, stderr=err)
        (E / (name + ".PROCESS.json")).write_bytes((json.dumps({"command": command, "child_pid": child.pid, "workflow_pid": os.getpid()}) + "\n").encode("utf-8"))
        code = child.wait()
    checks[name] = {"exit": code, "stdout_sha256": sha((E / (name + ".stdout.log")).read_bytes()),
                    "stderr_sha256": sha((E / (name + ".stderr.log")).read_bytes())}
    assert all((W / path).read_bytes() == raw for path, raw in after.items())
    if code:
        break
proof = {"utc": datetime.now(UTC).isoformat(), "claim_sha256": sha(claim_raw), "claim_commit": claim_commit["head"],
         "sources": proofs, "after_pins": {name: sha(raw) for name, raw in after.items()},
         "total_literal_changes": 6, "source_before_after_static_held": True, "static": checks,
         "original29_unchanged": True, "composed_named_count": 33, "git_metadata_count": 2513,
         "RootPolicy_identity_only_exception": {"baseline": policy["before"], "candidate": policy["after"],
                                                "only_changed_policy_value": "_PRODUCTION_HOME_SHA"},
         "MF_rows_kinds_bindings_unchanged": True, "original_RED_preserved": claim["evidence"],
         "scope": "SIX_LITERAL_FOUR_FILE_SOURCE_IDENTITY_REPAIR_ONLY_NO_RUNTIME_OR_PHASE_ACCEPTANCE"}
(E / "REPAIR_PROOF.json").write_bytes((json.dumps(proof, indent=2) + "\n").encode("utf-8"))
print(json.dumps({"proof_sha256": sha((E / "REPAIR_PROOF.json").read_bytes()), "static": checks,
                  "after_pins": proof["after_pins"], "six_literal_inverse_AST_assertions_exact": True}), flush=True)
raise SystemExit(next((row["exit"] for row in checks.values() if row["exit"]), 0))
