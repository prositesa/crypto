"""Read-only Git/qualification evidence; no product imports or test execution."""

import ast
import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
OUT = Path(__file__).parent
OLD = "98632d9da499b2ce39e69dac3a424396fcd31a38"
NOW = "4c2399027f0b965601146b8a547e6bbeddbb40fd"
TARGETS = (
    "tests/unit/brain/test_fixture_conformance.py",
    "tests/unit/brain/test_prep_claude.py",
    "tests/unit/brain/test_runner.py",
    "tests/integration/brain/test_core_runner_loopback.py",
)


def git(*args):
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, check=True).stdout


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


paths = git("ls-tree", "-r", "--name-only", NOW).decode().splitlines()
modules = {}
for path in paths:
    if not path.endswith(".py"):
        continue
    name = path.removeprefix("src/").removesuffix(".py").replace("/", ".")
    if name.endswith(".__init__"):
        name = name.removesuffix(".__init__")
    modules[name] = path
cache = {}


def blob(head, path):
    key = (head, path)
    if key not in cache:
        result = subprocess.run(["git", "show", head + ":" + path], cwd=ROOT, capture_output=True)
        cache[key] = result.stdout if result.returncode == 0 else None
    return cache[key]


def resolve(name):
    found = set()
    parts = name.split(".")
    for count in range(1, len(parts) + 1):
        path = modules.get(".".join(parts[:count]))
        if path and (count == len(parts) or path.endswith("/__init__.py")):
            found.add(path)
    return found


def deps(path):
    name = path.removeprefix("src/").removesuffix(".py").replace("/", ".")
    package = name.removesuffix(".__init__") if name.endswith(".__init__") else name.rpartition(".")[0]
    raw = blob(NOW, path)
    tree = ast.parse(raw)
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for row in node.names:
                found.update(resolve(row.name))
        elif isinstance(node, ast.ImportFrom):
            prefix = package.split(".")
            if node.level:
                prefix = prefix[:len(prefix) - node.level + 1]
                full = ".".join([*prefix, *([node.module] if node.module else [])])
            else:
                full = node.module or ""
            found.update(resolve(full))
            for row in node.names:
                if row.name != "*":
                    found.update(resolve(full + "." + row.name))
    return found


closures = {}
for target in TARGETS:
    visited, pending = set(), [target, "tests/conftest.py", "conftest.py"]
    while pending:
        path = pending.pop()
        if path in visited or path not in paths:
            continue
        visited.add(path)
        pending.extend(deps(path) - visited)
    rows = []
    for path in sorted(visited):
        old, new = blob(OLD, path), blob(NOW, path)
        rows.append({"path": path, "old_sha256": sha(old) if old is not None else None, "current_sha256": sha(new), "same": old == new})
    closures[target] = {"method": "Conservative static local import closure, includes package init, all AST import nodes including TYPE_CHECKING/lazy functions, global conftest; not execution proof", "module_count": len(rows), "changed": [row for row in rows if not row["same"]], "all_python_rows": rows}

relevant_results = []
for path in (ROOT / ".cache/integration/qualifications").glob("*/result.json"):
    try:
        body = json.loads(path.read_bytes())
    except (OSError, ValueError):
        continue
    if body.get("status") != "GREEN" or body.get("target") != "x86":
        continue
    required = body.get("required", [])
    covered = [target for target in TARGETS if any(target == item or target.startswith(item.rstrip("/") + "/") for item in required)]
    if not covered:
        continue
    relevant_results.append({"label": body.get("label"), "head": body.get("head"), "base": body.get("base"), "leg": body.get("leg"), "path": str(path), "sha256": sha(path.read_bytes()), "archive": body.get("archive"), "archive_sha256": body.get("archive_sha256"), "identity": body.get("identity"), "worktree_removed": body.get("worktree_removed"), "required": required, "covered_targets": covered})
record = {"format": "p7.provider-green-reuse-read.v1", "old_head": OLD, "current_head": NOW, "closures": closures, "qualification_results": relevant_results, "runtime_imports_tests_Docker_SSH": False}
(OUT / "READ.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"closures": {name: {"module_count": body["module_count"], "changed": body["changed"]} for name, body in closures.items()}, "relevant_results": [{key: value for key, value in row.items() if key != "required"} for row in relevant_results]}, indent=2))
