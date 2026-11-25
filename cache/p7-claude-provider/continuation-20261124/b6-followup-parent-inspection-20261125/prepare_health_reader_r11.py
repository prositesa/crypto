"""Prepare one expectation-only repair from the actual qualifying failure."""

import ast
import difflib
import hashlib
import json
from pathlib import Path
import subprocess

BASE = Path("C:/Users/NSDAA/CRYPTO/.cache/p7-claude-provider/continuation-20261124")
WORKTREE = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/p7-account-properties-01a20b62")
RELATIVE = "tests/unit/brain/test_admin_accounts.py"
OUTPUT = BASE / "b6-account-v2-health-reader-r11"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


before = (WORKTREE / RELATIVE).read_bytes()
text = before.decode("utf-8")
start = text.index("    assert version2 == {\n")
end = text.index("\n    }", start)
expectation = text[start:end]
needle = '        "trader/agent/brain/accounts.py",\n'
assert expectation.count(needle) == 1
changed = expectation.replace(needle, needle + '        "trader/agent/brain/health.py",\n')
after = (text[:start] + changed + text[end:]).encode("utf-8")
dump = lambda node: ast.dump(node, include_attributes=False)
old_assertions = [dump(n) for n in ast.walk(ast.parse(before)) if isinstance(n, ast.Assert)]
new_assertions = [dump(n) for n in ast.walk(ast.parse(after)) if isinstance(n, ast.Assert)]
assert len(old_assertions) == len(new_assertions)
assert sum(a != b for a, b in zip(old_assertions, new_assertions, strict=True)) == 1

health = (WORKTREE / "src/trader/agent/brain/health.py").read_bytes()
health_tree = ast.parse(health)
record_names = {"BrainAdminRecord", "BrainAdminRecordV2"}
constructors = []
for node in ast.walk(health_tree):
    if not isinstance(node, ast.Call):
        continue
    function = node.func
    if isinstance(function, ast.Name) and function.id in record_names:
        constructors.append(ast.unparse(node))
    if (
        isinstance(function, ast.Attribute)
        and isinstance(function.value, ast.Name)
        and function.value.id in record_names
    ):
        constructors.append(ast.unparse(node))
activations = [
    node for node in ast.walk(health_tree)
    if isinstance(node, ast.Attribute) and node.attr == "ACCOUNT_ACTIVATE"
]
appends = [
    ast.unparse(node.func) for node in ast.walk(health_tree)
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
    and node.func.attr == "append"
]
assert not constructors and not activations and not appends
owner_before = subprocess.check_output(
    ["git", "show", "dae78cd9de2721fbb19f8254dccdc2fd3ca72bf2:" + RELATIVE],
    cwd=WORKTREE,
)
assert owner_before == before
assert not OUTPUT.exists()
target = OUTPUT / "source" / RELATIVE
target.parent.mkdir(parents=True)
target.write_bytes(after)
(OUTPUT / "reader-expectation.patch").write_text(
    "".join(difflib.unified_diff(
        before.decode().splitlines(True), after.decode().splitlines(True),
        fromfile="a/" + RELATIVE, tofile="b/" + RELATIVE,
    )), encoding="utf-8",
)
for options in (["check", "--no-cache"], ["format", "--check", "--no-cache"]):
    command = [
        "C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe", *options,
        "--stdin-filename", RELATIVE, "-",
    ]
    result = subprocess.run(command, cwd=WORKTREE, input=after, capture_output=True)
    record = {
        "command": command, "exit": result.returncode,
        "stdout": result.stdout.decode("utf-8", "replace"),
        "stderr": result.stderr.decode("utf-8", "replace"),
    }
    (OUTPUT / ("STATIC_" + options[0].upper() + ".json")).write_text(
        json.dumps(record, indent=2) + "\n", encoding="utf-8",
    )
    assert result.returncode == 0
proof = {
    "format": "p7.v2.health-reader.expectation-only.cache.v1",
    "path": RELATIVE,
    "source_head": "18f92bba19c5e41ef5e85a999b8754b4837258db",
    "owner_head_at_read": "dae78cd9de2721fbb19f8254dccdc2fd3ca72bf2",
    "before_sha256": sha(before), "after_sha256": sha(after),
    "health_source_sha256": sha(health), "owner_before_exact": True,
    "changed_assertions": 1, "total_assertions": len(old_assertions),
    "all_other_assertion_AST_held": True,
    "actual_health_AST": {
        "admin_record_constructors": constructors,
        "ACCOUNT_ACTIVATE_references": len(activations), "append_calls": appends,
    },
    "change": "Add the existing read-only health.py consumer to V2 reference census only.",
    "protection": "All sole-writer/constructor/runtime-forbidden guards remain exact.",
    "static": "AST/Ruff/format GREEN; only one string literal changes; actual check after lease.",
    "first_actual_failure": "Qualifying B19:501PASS1FAIL; archive4306e398 retained.",
    "source_lease_runtime_or_phase_grant": False,
}
(OUTPUT / "PROOF.json").write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8")
print(json.dumps({
    "directory": str(OUTPUT), "proof_sha256": sha((OUTPUT / "PROOF.json").read_bytes()),
    "before": sha(before), "after": sha(after), "assertions_held": len(old_assertions) - 1,
}))
