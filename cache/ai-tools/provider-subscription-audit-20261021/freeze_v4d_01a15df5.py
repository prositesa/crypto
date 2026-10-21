"""Hash/AST-only cache successor proof; never import installer or access a router."""

import ast
import hashlib
import json
from pathlib import Path

root = Path(__file__).resolve().parent


def pin(path):
    raw = path.read_bytes()
    return {"sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw)}


def tree(directory, name):
    return ast.parse((root / directory / name).read_text(encoding="utf-8"))


def functions(parsed):
    return {
        node.name: ast.dump(node, include_attributes=False)
        for node in parsed.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
    }


def methods(parsed):
    return {
        f"{node.name}.{child.name}": ast.dump(child, include_attributes=False)
        for node in parsed.body if isinstance(node, ast.ClassDef)
        for child in node.body if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef))
    }


old_source = functions(tree("candidates-v4c", "install_verified_dsh.py"))
new_source = functions(tree("candidates-v4d", "install_verified_dsh.py"))
assert new_source.keys() - old_source.keys() == {"worker_job_lock"}
assert not (old_source.keys() - new_source.keys())
changed = [name for name in old_source if old_source[name] != new_source[name]]
assert changed == ["run_staged_job"]
old_test = methods(tree("candidates-v4c", "test_install_verified_dsh.py"))
new_test = methods(tree("candidates-v4d", "test_install_verified_dsh.py"))
for name, value in old_test.items():
    assert new_test[name] == value, name
added = sorted(new_test.keys() - old_test.keys())
assert len(added) == 3
pins = {
    directory + "/" + name: pin(root / directory / name)
    for directory in ("candidates-v4", "candidates-v4b", "candidates-v4c", "candidates-v4d")
    for name in ("install_verified_dsh.py", "test_install_verified_dsh.py")
}
assert pins["candidates-v4c/install_verified_dsh.py"]["sha256"] == "48431cf38f44595aa3973aac819e4014d7040cd1dadbb2fb694fb8a90ab799a1"
assert pins["candidates-v4c/test_install_verified_dsh.py"]["sha256"] == "38413feaaa785e183691e4d0020ce612c0b8a61b81f81c311f1d101f80438951"
receipt = {
    "status": "CACHE_FROZEN_PENDING_LINUX_AND_ACTUAL_JOB",
    "pins": pins,
    "source_delta": {"added": ["worker_job_lock"], "changed": changed, "other_definitions": "AST_EXACT"},
    "tests": {"previous_53_cases": "AST_EXACT", "added": added},
    "bounded_fix": "Worker retries lock ENTRY only for at most five seconds; unchanged nonblocking status, strict identity, terminal-absence guard, install900 then check90; no work retry.",
    "observed_local_checks": {
        "unit": {"tool_chunk": "962a7f", "exit": 0, "run": 56, "passed": 35, "platform_skips": 21, "seconds": 1.458},
        "ruff": {"tool_chunk": "5f3e6e", "exit": 0, "scope": "E4,E7,E9,F,I"},
        "format": {"tool_chunk": "4ed787", "exit": 0, "files": 2},
    },
    "limits": ["No router/adoption/vendor/model/account operation", "Concrete status-worker lock race not established as cause of historical nonterminal real job", "Actual Linux tests and real async job remain pending"],
}
destination = root / "freeze-v4d.json"
destination.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"receipt": str(destination), "sha256": pin(destination)["sha256"], "candidate_pins": {key: value for key, value in pins.items() if key.startswith("candidates-v4d/")}}, sort_keys=True))
