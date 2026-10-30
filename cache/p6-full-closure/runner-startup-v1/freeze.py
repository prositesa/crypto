import ast
import copy
import hashlib
import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).parent))
from static import OWN, OUT, PY, ROOT, WORK, run

INPUTS = (
    "deploy/router/brain_root_policy.py", "deploy/router/brain_spawn_helper.py",
    "deploy/router/brain_release.py", "src/trader_domain/brain_specs.py",
    "src/trader_domain/brain_catalog.py", "src/trader_domain/brain_wire.py",
    "src/trader_domain/clock.py", "src/trader_harness/supervisor/runner.py",
    "src/trader_harness/supervisor/link.py", "src/trader_harness/supervisor/attest_client.py",
)
FROZEN_TEST = "tests/unit/brain/test_invocation_session.py"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def hashes():
    return {name: digest((WORK / name).read_bytes()) for name in (*OWN, *INPUTS, FROZEN_TEST)}


def git_blob(name):
    value = subprocess.run(["git", "show", "HEAD:" + name], cwd=WORK, capture_output=True, check=True)
    return value.stdout


def methods(tree):
    result = {}
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            result[node.name] = node
        elif isinstance(node, ast.ClassDef):
            for child in node.body:
                if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    result[node.name + "." + child.name] = child
    return result


def main():
    before = hashes()
    original = git_blob("src/trader_harness/supervisor/invocation.py")
    current = (WORK / "src/trader_harness/supervisor/invocation.py").read_bytes()
    old, new = methods(ast.parse(original)), methods(ast.parse(current))
    allowed = {"InvocationSession.__init__", "InvocationSession._work"}
    kept = []
    for name, node in old.items():
        if name not in allowed:
            if ast.dump(node) != ast.dump(new[name]):
                raise ValueError("unleased old method changed: " + name)
            kept.append(name)
    normalized = copy.deepcopy(new["InvocationSession._work"])
    for call in ast.walk(normalized):
        if isinstance(call, ast.Call) and isinstance(call.func, ast.Name) and call.func.id == "BrainRunner":
            call.args[0] = ast.Attribute(value=ast.Name(id="self", ctx=ast.Load()), attr="_scope", ctx=ast.Load())
    if ast.dump(normalized) != ast.dump(old["InvocationSession._work"]):
        raise ValueError("work guards/mapping changed beyond scope adapter")
    if git_blob(FROZEN_TEST) != (WORK / FROZEN_TEST).read_bytes():
        raise ValueError("frozen original receiver tests changed")
    selectors = {}
    for name in OWN:
        raw = (WORK / name).read_bytes()
        if b"\r" in raw:
            raise ValueError("LF required: " + name)
        tree = ast.parse(raw.decode("utf-8"), filename=name)
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute) or node.func.attr != "parametrize" or not node.args:
                continue
            arg = node.args[0]
            if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                names = [part.strip() for part in arg.value.split(",")]
            elif isinstance(arg, (ast.Tuple, ast.List)):
                names = [part.value for part in arg.elts if isinstance(part, ast.Constant)]
            else:
                continue
            if "request" in names:
                raise ValueError("reserved pytest selector name: " + name)
        if "/test_" in name:
            selectors[name] = [name + "::" + node.name for node in tree.body if isinstance(node, ast.FunctionDef) and node.name.startswith("test_")]
    commands = (
        ("final-ruff", [str(PY), "-I", "-m", "ruff", "check", "--no-cache", *OWN]),
        ("final-mypy", [str(PY), "-I", "-m", "mypy", "--strict", "--follow-imports=silent", "--cache-dir", str(OUT / "mypy-cache"), *OWN]),
        ("diff-check", ["git", "diff", "--check"]),
    )
    checks = []
    for label, command in commands:
        result = run(label, command)
        checks.append({"name": label, "exit_code": result.returncode, "log": str(OUT / (label + ".log"))})
        if result.returncode:
            raise ValueError("failed static check: " + label)
    for name in OWN:
        text = (WORK / name).read_text(encoding="utf-8")
        result = run("final-format-" + Path(name).stem, [str(PY), "-I", "-m", "ruff", "format", "--no-cache", "--stdin-filename", name, "-"], text)
        if result.returncode or result.stdout != text:
            raise ValueError("format check failed: " + name)
    after = hashes()
    if before != after:
        raise ValueError("source/input changed during qualification")
    receipt = {
        "schema": 1, "at_utc": datetime.now(UTC).isoformat(), "status": "STATIC_GREEN_NATIVE_UNRUN",
        "worktree": str(WORK), "owned_files": {name: after[name] for name in OWN},
        "inputs": {name: after[name] for name in INPUTS}, "identity_before_equals_after": True,
        "preimage_invocation_sha256": digest(original), "original_unchanged_methods": kept,
        "work_guard_ast_normalized_matches_preimage": True,
        "original_receiver_test_sha256": after[FROZEN_TEST], "original_receiver_tests_byte_exact": True,
        "selectors": selectors, "checks": checks, "format": "Ruff via stdin only --no-cache, AST preserving",
        "native_runs": 0, "provider_calls": 0, "git_mutations": 0,
        "selfcheck_findings": {"reader_atime": "SOURCE_REPAIRED_NATIVE_UNRUN", "mediator_reap": "SOURCE_REPAIRED_NATIVE_UNRUN"},
        "remaining": ["ROOT native/version/rootUID/handshake and target gates/review",
                      "Core installed pin projection + shared publication from local /run/brain/startup remains OPEN",
                      "IMAGE finite CLI settings/glue/MANIFEST/grants remain ROOT-owned",
                      "Official credential/HOME binding, control/signin/canary producers remain OPEN",
                      "RootPolicy atime input repair advancing under its existing owner; use exact frozen input hash",
                      "Whole Phase6 acceptance/release/deployment OPEN"],
    }
    (OUT / "ready-static.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({"status": receipt["status"], "owned_files": len(OWN), "old_methods_held": len(kept), "identity": True, "receipt": str(OUT / "ready-static.json")}))


if __name__ == "__main__":
    main()
