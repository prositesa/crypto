"""Read/hash-only freeze proof; never import installer or inspect account state."""

import ast
import hashlib
import json
from pathlib import Path


root = Path(__file__).resolve().parent
frozen = {
    "candidates-v4/install_verified_dsh.py": "9a205d9a028c8b427270244117a35dd9767c0246d967a92aa20f9036c1f057eb",
    "candidates-v4/test_install_verified_dsh.py": "88fbc0d8a172ca6287aa0f7026137242d93925cfcc5c66a48c3d06846c6f8ede",
    "candidates-v4b/install_verified_dsh.py": "48431cf38f44595aa3973aac819e4014d7040cd1dadbb2fb694fb8a90ab799a1",
    "candidates-v4b/test_install_verified_dsh.py": "e0822e8cb1e4d58eb68f9cbb3c839e22741f1b64f2248284e8d58950c1db7857",
}
pins = {}
for relative, expected in frozen.items():
    raw = (root / relative).read_bytes()
    actual = hashlib.sha256(raw).hexdigest()
    assert actual == expected, relative
    pins[relative] = {"sha256": actual, "bytes": len(raw)}


def definitions(path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    return {
        f"{node.name}.{child.name}": ast.dump(child, include_attributes=False)
        for node in tree.body
        if isinstance(node, ast.ClassDef)
        for child in node.body
        if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef))
    }


old = definitions(root / "candidates-v4b/test_install_verified_dsh.py")
new = definitions(root / "candidates-v4c/test_install_verified_dsh.py")
assert old.keys() == new.keys()
changed = [key for key in old if old[key] != new[key]]
assert changed == ["AsyncJobTests.test_repeated_start_cli_preserves_historical_worker_diagnostics"]
for directory in ("candidates-v3", "candidates-v4"):
    previous = definitions(root / directory / "test_install_verified_dsh.py")
    for key, value in previous.items():
        assert new[key] == value, (directory, key)

for name in ("install_verified_dsh.py", "test_install_verified_dsh.py"):
    raw = (root / "candidates-v4c" / name).read_bytes()
    pins["candidates-v4c/" + name] = {
        "sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw)
    }
assert pins["candidates-v4c/install_verified_dsh.py"] == pins["candidates-v4b/install_verified_dsh.py"]
receipt = {
    "status": "CACHE_FROZEN_PENDING_LINUX_AND_REAL_JOB",
    "pins": pins,
    "delta": changed,
    "old_v3_41_case_definitions_and_v4_10_job_definitions": "AST_EXACT",
    "oracle_repair": "Independent JSON copy captured before main; output and original return dictionary must both equal saved copy.",
    "observed_local_checks": {
        "unit": {"tool_chunk": "4f03dc", "exit": 0, "run": 53, "passed": 35, "platform_skips": 18, "seconds": 1.461},
        "ruff": {"tool_chunk": "a5cdee", "exit": 0, "scope": "E4,E7,E9,F,I"},
        "format": {"tool_chunk": "4bbba8", "exit": 0, "files": 2},
    },
    "limits": ["No router execution or adoption", "No vendor success claim from synthetic tests", "First v4 real-job nonterminal outcome remains HOLD; worker diagnostic pending"],
}
destination = root / "freeze-v4c.json"
destination.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"receipt": str(destination), "sha256": hashlib.sha256(destination.read_bytes()).hexdigest(), "pins": pins}, sort_keys=True))
