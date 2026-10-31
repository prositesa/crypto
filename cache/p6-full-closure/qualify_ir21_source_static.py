from pathlib import Path
import ast
import hashlib
import json
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8")
root = Path("C:/Users/NSDAA/CRYPTO")
repo = root / ".claude/worktrees/wf_9d669769-6a3-9"
base = root / ".cache/p6-full-closure/account-custody-v1/clock-probe-root-first/ephemeral-observer-production-preflight-v1/source5/IR21-proc-root-repair"
resuming_first_ruff_stop = base.exists()
if resuming_first_ruff_stop:
    assert not (base / "READY.json").exists()
    assert json.loads((base / "static-first-0.json").read_text(encoding="utf-8"))["exit"] == 1
else:
    base.mkdir()
sha = lambda data: hashlib.sha256(data).hexdigest()
claim_path = base.parent / "CLAIM-IR21-proc-root-structural-identity-repair.json"
assert sha(claim_path.read_bytes()) == "5274c6a4d49b581364e37f7116976a255afca24fbece4bf5c328041ea0a3725f"
claim = json.loads(claim_path.read_text(encoding="utf-8"))
probe = repo / "deploy/router/brain_clock_probe.py"
probe_sha = sha(probe.read_bytes())
old_probe_sha = claim["write_preimages"]["deploy/router/brain_clock_probe.py"]
previous_probe_sha = (
    json.loads(max(base.glob("static-*-0.json"), key=lambda p: p.stat().st_mtime_ns).read_text(encoding="utf-8"))["source"]["deploy/router/brain_clock_probe.py"]
    if resuming_first_ruff_stop else old_probe_sha
)
for name in ("deploy/router/brain_root_policy.py", "tests/unit/deploy/test_image_context.py"):
    path = repo / name
    before = path.read_bytes()
    original = subprocess.check_output(["git", "show", "HEAD:" + name], cwd=repo)
    assert sha(original) == claim["write_preimages"][name]
    assert before == original.replace(old_probe_sha.encode(), previous_probe_sha.encode())
    assert before.count(previous_probe_sha.encode()) == 1
    after = before.replace(previous_probe_sha.encode(), probe_sha.encode())
    assert path.read_bytes() == before
    path.write_bytes(after)
    restored = ast.parse(after.decode("utf-8"))
    class RestorePin(ast.NodeTransformer):
        def visit_Constant(self, node):
            if node.value == probe_sha:
                node.value = old_probe_sha
            return node
    assert ast.dump(RestorePin().visit(restored)) == ast.dump(ast.parse(original.decode("utf-8")))
files = ["deploy/router/brain_clock_probe.py", "deploy/router/brain_root_policy.py", "tests/unit/deploy/test_image_context.py", claim["new_test"]]
pins = {name: sha((repo / name).read_bytes()) for name in files}
old = ast.parse(subprocess.check_output(["git", "show", "HEAD:deploy/router/brain_clock_probe.py"], cwd=repo).decode("utf-8"))
new = ast.parse(probe.read_text(encoding="utf-8"))
restored = ast.parse(probe.read_text(encoding="utf-8"))
old_base = next(n for n in old.body if isinstance(n, ast.FunctionDef) and n.name == "_base_peer")
restored.body = [n for n in restored.body if not isinstance(n, ast.FunctionDef) or n.name != "_peer_stat_identities"]
index = next(i for i, n in enumerate(restored.body) if isinstance(n, ast.FunctionDef) and n.name == "_base_peer")
restored.body[index] = old_base
assert ast.dump(restored) == ast.dump(old)
py = "C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe"
commands = [
    [py, "-I", "-B", "-m", "ruff", "check", "--no-cache", *files],
    [py, "-I", "-B", "-m", "ruff", "format", "--check", *files],
    [py, "-I", "-B", "-m", "mypy", "--strict", "--follow-imports=silent", "--cache-dir", str(base / "mypy-cache"), *files],
]
attempt = len(list(base.glob("static-*-0.json"))) + 1
for index, command in enumerate(commands):
    result = subprocess.run(command, cwd=repo, capture_output=True, text=True, encoding="utf-8", check=False)
    item = {"argv": command, "exit": result.returncode, "stdout": result.stdout, "stderr": result.stderr, "source": pins}
    prefix = f"static-attempt{attempt}" if resuming_first_ruff_stop else "static-first"
    log = base / f"{prefix}-{index}.json"
    assert not log.exists()
    log.write_text(json.dumps(item, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"check": index, "exit": result.returncode, "stdout": result.stdout, "stderr": result.stderr}), flush=True)
    assert result.returncode == 0
assert all(sha((repo / name).read_bytes()) == pin for name, pin in pins.items())
proof = {
    "state": "IR21_SOURCE4_STATIC_READY_NATIVE_UNRUN",
    "claim_sha256": sha(claim_path.read_bytes()), "source": pins,
    "whole_Probe_AST_held_except_new_projection_helper_and_base_peer": True,
    "RootPolicy_and_context_AST_only_exact_Probe_pin": True,
    "existing_test_files_except_context_literal_frozen": True,
    "semantics": "Only proc-root's volatile nlink omitted from held-FD/path and long-lived snapshot identity. Root stable dev/ino/mode/uid/gid preserved; peer/ns full6-field identities/nlink preserved. Added exact3x6 source encoding guard. All actual procfs/FD/path/mount/credentials/ticks/pidfd/native domain/pre/post/source/exit0/reap-before-stamp logic unchanged. No coordinator global identity change or fake counter.",
    "new_DATA_cases": 18, "native_or_phase_acceptance": False,
    "next": "Commit coherent source with HANDOFF, freeze, literal selectors+parametrize preflight, actual new DATA invariants/context/fixture45, then exact-source untraced native Root observer wrapper; no positive stamp from diagnosis.",
}
(base / "READY.json").write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8", newline="\n")
print(json.dumps({"READY_sha256": sha((base / "READY.json").read_bytes()), "source": pins}))
