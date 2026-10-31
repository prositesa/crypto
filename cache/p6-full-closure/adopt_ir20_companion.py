from pathlib import Path
import ast
import copy
import hashlib
import json
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8")
repo = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_9d669769-6a3-9")
base = Path("C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/account-custody-v1/clock-probe-root-first/ephemeral-observer-production-preflight-v1/source5/IR20-pending-repair")
py = "C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe"
sha = lambda data: hashlib.sha256(data).hexdigest()
ready_path = base / "READY.json"
assert sha(ready_path.read_bytes()) == "3db1715c816c7ea4c57766f5bc7b34d0b3f07004a804d4f5bb76c638def16aec"
ready = json.loads(ready_path.read_text(encoding="utf-8"))
kernel = repo / ready["source"]
assert sha(kernel.read_bytes()) == ready["sha256"]
old = subprocess.check_output(["git", "show", "HEAD:deploy/router/supervisor.py"], cwd=repo)
assert sha(old) == ready["preimage"]
old_tree, new_tree = ast.parse(old.decode("utf-8")), ast.parse(kernel.read_text(encoding="utf-8"))
def method(tree):
    cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "Supervisor")
    return next(n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name == "_helper_allows")
restored = copy.deepcopy(new_tree)
cls = next(n for n in restored.body if isinstance(n, ast.ClassDef) and n.name == "Supervisor")
index = next(i for i, n in enumerate(cls.body) if isinstance(n, ast.FunctionDef) and n.name == "_helper_allows")
cls.body[index] = copy.deepcopy(method(old_tree))
assert ast.dump(restored) == ast.dump(old_tree)
assert sha((repo / "tests/unit/deploy/test_brain_clock_observer_lifecycle.py").read_bytes()) == ready["proof"]["old_causal_test_frozen"]
image = repo / "deploy/router/supervisor_image.py"
before = image.read_bytes()
assert sha(before) == "405eacb67cee8602f0117f8e34329586a27b62394ca2625369c98ccc4cf7dc1f"
assert before.count(ready["preimage"].encode()) == 1
after = before.replace(ready["preimage"].encode(), ready["sha256"].encode())
assert image.read_bytes() == before
image.write_bytes(after)
original_image_tree, changed_image_tree = ast.parse(before.decode("utf-8")), ast.parse(after.decode("utf-8"))
assignment = next(n for n in changed_image_tree.body if isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name) and n.target.id == "KERNEL_SHA")
assert isinstance(assignment.value, ast.Constant) and assignment.value.value == ready["sha256"]
assignment.value.value = ready["preimage"]
assert ast.dump(changed_image_tree) == ast.dump(original_image_tree)
records = []
commands = [
    [py, "-I", "-B", "-m", "ruff", "check", "--no-cache", "--output-format", "json", "deploy/router/supervisor_image.py"],
    [py, "-I", "-B", "-m", "ruff", "format", "--check", "deploy/router/supervisor_image.py"],
    [py, "-I", "-B", "-m", "mypy", "--strict", "--follow-imports=silent", "--cache-dir", str(base / "ROOT-image-mypy-cache"), "deploy/router/supervisor_image.py"],
]
for index, command in enumerate(commands):
    result = subprocess.run(command, cwd=repo, text=True, encoding="utf-8", capture_output=True, check=False)
    item = {"argv": command, "exit": result.returncode, "stdout": result.stdout, "stderr": result.stderr}
    (base / f"ROOT-companion-static-{index}.json").write_text(json.dumps(item, indent=2) + "\n", encoding="utf-8")
    records.append(item)
    assert result.returncode == 0, item
assert sha(kernel.read_bytes()) == ready["sha256"] and image.read_bytes() == after
proof = {
    "state": "ROOT_IR20_SOURCE_AND_COMPANION_STATIC_REVIEWED_NATIVE_UNRUN",
    "kernel_sha256": ready["sha256"],
    "image_before_sha256": sha(before), "image_after_sha256": sha(after),
    "Kernel_only_method_AST_delta": True, "Image_only_KERNEL_SHA_literal_AST_delta": True,
    "actual_source_order": "_helper_allows calls _helper_tick first; it polls original barrier/deadline and binds actual native group. Structural owner/death/uncertain checks and their invalidation remain exact. Healthy unbound returnsFalse without invalidation; bound path still requires barrier.poll. No group flags/PID/UID/caps/grants added.",
    "causal_test_unchanged": ready["proof"]["old_causal_test_frozen"],
    "original_native_failed_result": ready["actual_causal_RED"]["sha256"],
    "companion_static": records,
    "next": ready["next_focused_selector"], "expected_cases": 1,
    "phase_or_merge_ready": False,
}
proof_path = base / "ROOT-source-companion-review.json"
assert not proof_path.exists()
proof_path.write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8", newline="\n")
print(json.dumps({"proof_sha256": sha(proof_path.read_bytes()), "kernel_sha256": sha(kernel.read_bytes()), "image_sha256": sha(image.read_bytes()), "static": "GREEN; native UNRUN"}))
