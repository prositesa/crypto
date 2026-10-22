"""Prepare only root-granted NEW5; preserve accepted source33/packet epochs."""

from pathlib import Path
import ast
import copy
import hashlib
import json
import shutil
import subprocess

here = Path(__file__).resolve().parent
parent = here.parent
quality = parent.parent
repo = quality.parents[2]
grant_path = quality / "canonical-actual-new5-root-preparation-scope.json"
grant_raw = grant_path.read_bytes()
assert hashlib.sha256(grant_raw).hexdigest() == "36bb5e7008a8f267fbbe3143073384849e7fc14f892297b7f87e64527e296b81"
grant = json.loads(grant_raw)
for relative, expected in grant["review_pins"].items():
    assert hashlib.sha256((quality / relative).read_bytes()).hexdigest() == expected
source = here / "source"
assert not source.exists()
source.mkdir()
parent_packet = json.loads((parent / "packet.json").read_bytes())
base = {}
for relative, item in parent_packet["base29_raw_exact"].items():
    if relative.startswith("src/trader_harness/"):
        continue
    original = parent / "source" / relative
    raw = original.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == item["sha256"]
    assert (repo / relative).read_bytes() == raw
    target = source / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(raw)
    base[relative] = {"path": original.relative_to(repo).as_posix(), "sha256": item["sha256"],
                      "actual_bytes_equal_at_preparation": True}
assert len(base) == 26
new = []
for relative in grant["exact_candidate5"]:
    if relative.endswith("provider_dispatch_fixture.py"):
        original = parent / "source/src/trader_harness/providers/dispatch.py"
        raw = original.read_bytes()
        assert hashlib.sha256(raw).hexdigest() == "8fa028aa3d14f52f8e0d6819f1ea70a79216a60c5891b1e49b7edc5426d3d168"
        transformed = raw
        change = "raw exact dispatch87, test-only fixture"
    else:
        original = parent / "source" / relative
        raw = original.read_bytes()
        assert hashlib.sha256(raw).hexdigest() == parent_packet["source33_pins"][relative]
        text = raw.decode("utf-8")
        if relative.startswith("src/"):
            assert text.startswith('"""Cache-only ')
            transformed = text.replace('"""Cache-only ', '"""', 1).encode("utf-8")
            change = "remove exact first module docstring Cache-only prefix only"
        else:
            before = "from trader_harness.providers.dispatch import dispatch_role_once"
            after = "from tests.unit.brain.provider_dispatch_fixture import dispatch_role_once"
            assert text.count(before) == 1
            transformed = text.replace(before, after).encode("utf-8")
            change = "dispatch import module only, plus allowlisted import sorting/whitespace"
    target = source / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(transformed)
    new.append({"path": relative, "origin": original.relative_to(repo).as_posix(),
                "origin_sha256": hashlib.sha256(raw).hexdigest(), "change": change})
history = here / "history/pre-import-sort-source5"
for item in new:
    target = history / item["path"]
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes((source / item["path"]).read_bytes())

operation = here / "history/import-format-operation"
operation.mkdir(parents=True)
common = ["docker", "run", "--rm", "--interactive", "--pull=never", "--platform", "linux/amd64",
          "--network", "none", "--read-only", "--user", "1000:1000", "--cap-drop", "ALL",
          "--security-opt", "no-new-privileges", "--mount", "type=bind,source=" + str(source) + ",target=/source,readonly",
          "--workdir", "/source", "--entrypoint", "/opt/venv/bin/ruff",
          "sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba"]
operations = []
for index, relative in enumerate(grant["exact_candidate5"][2:4], 1):
    path = source / relative
    raw = path.read_bytes()
    for stage, arguments in [("imports", ["check", "--select", "I", "--fix"]), ("format", ["format"])]:
        command = common + arguments + ["--no-cache", "--config", "/source/pyproject.toml", "--stdin-filename", relative, "-"]
        done = subprocess.run(command, input=raw, capture_output=True, timeout=60, check=False)
        stem = f"{index}-{stage}"
        (operation / (stem + ".stdout.txt")).write_bytes(done.stdout)
        (operation / (stem + ".stderr.txt")).write_bytes(done.stderr)
        operations.append({"file": relative, "stage": stage, "command": command, "exit": done.returncode,
                           "input_sha256": hashlib.sha256(raw).hexdigest(),
                           "stdout_sha256": hashlib.sha256(done.stdout).hexdigest(),
                           "stderr_sha256": hashlib.sha256(done.stderr).hexdigest()})
        assert done.returncode == 0
        ast.parse(done.stdout)
        raw = done.stdout
    path.write_bytes(raw)
(operation / "receipt.json").write_bytes((json.dumps(operations, indent=2) + "\n").encode("utf-8"))

def normalized(tree, relative, reverse=False):
    tree = copy.deepcopy(tree)
    if reverse and relative.startswith("src/"):
        assert isinstance(tree.body[0], ast.Expr) and isinstance(tree.body[0].value, ast.Constant)
        tree.body[0].value.value = "Cache-only " + tree.body[0].value.value
    edges = []
    nonimports = []
    for node in tree.body:
        if isinstance(node, ast.ImportFrom):
            module = node.module
            if reverse and module == "tests.unit.brain.provider_dispatch_fixture":
                module = "trader_harness.providers.dispatch"
            edges.extend(("from", module, node.level, alias.name, alias.asname) for alias in node.names)
        elif isinstance(node, ast.Import):
            edges.extend(("import", alias.name, 0, "", alias.asname) for alias in node.names)
        else:
            nonimports.append(node)
    return {"nonimport_AST": ast.dump(ast.Module(body=nonimports, type_ignores=tree.type_ignores), include_attributes=False),
            "import_bindings": sorted(edges, key=repr)}

proofrows = []
for item in new:
    raw = (source / item["path"]).read_bytes()
    origin = (repo / item["origin"]).read_bytes()
    old, current = ast.parse(origin), ast.parse(raw)
    if item["path"].endswith("provider_dispatch_fixture.py"):
        assert raw == origin
        assert not any(isinstance(n, ast.FunctionDef) and n.name.startswith("test_") for n in ast.walk(current))
    else:
        assert normalized(old, item["path"]) == normalized(current, item["path"], reverse=True)
    item["final_sha256"] = hashlib.sha256(raw).hexdigest()
    proofrows.append({"path": item["path"], "origin_sha256": item["origin_sha256"],
                      "final_sha256": item["final_sha256"], "inverse_whole_AST_import_bindings_exact": True,
                      "functions": sum(isinstance(n, ast.FunctionDef) and n.name.startswith("test_") for n in ast.walk(current)),
                      "assertions": sum(isinstance(n, ast.Assert) for n in ast.walk(current))})
assert sum(r["functions"] for r in proofrows) == 46
assert sum(r["assertions"] for r in proofrows) == 146
assert len(list(p for p in source.rglob("*") if p.is_file())) == 31
assert not (source / "src/trader_harness").exists()
for relative, item in base.items():
    assert hashlib.sha256((source / relative).read_bytes()).hexdigest() == item["sha256"]

def resolve(module):
    for relative in ["src/" + module.replace(".", "/") + ".py", module.replace(".", "/") + ".py",
                     "src/" + module.replace(".", "/") + "/__init__.py", module.replace(".", "/") + "/__init__.py"]:
        if (source / relative).is_file():
            return relative
    return None

todo = ["trader_domain.brain_grounding", "trader_domain.brain_context", "tests.unit.brain.test_brain_grounding",
        "tests.unit.brain.test_brain_context", "tests.unit.brain.provider_dispatch_fixture"]
graph = {}
while todo:
    name = todo.pop()
    if name in graph:
        continue
    relative = resolve(name)
    assert relative is not None, name
    edges = []
    for node in ast.walk(ast.parse((source / relative).read_bytes())):
        if isinstance(node, ast.Import):
            edges.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            assert node.level == 0
            edges.append(node.module)
            edges.extend(node.module + "." + alias.name for alias in node.names if resolve(node.module + "." + alias.name))
    graph[name] = {"path": relative, "imports": sorted(set(edges))}
    for edge in edges:
        if edge == "trader" or edge.startswith(("trader.", "trader_", "tests.")) or edge == "tests":
            assert not edge.startswith("trader_harness"), (name, edge)
            assert resolve(edge), (name, edge)
            todo.append(edge)
assert len(graph) == 26
pins = {p.relative_to(source).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(source.rglob("*")) if p.is_file()}
origins = {"grant_path": grant_path.relative_to(repo).as_posix(), "grant_sha256": hashlib.sha256(grant_raw).hexdigest(),
           "base26": base, "new5": new}
(here / "origins.json").write_bytes((json.dumps(origins, indent=2) + "\n").encode("utf-8"))
(here / "pins.json").write_bytes((json.dumps(pins, indent=2) + "\n").encode("utf-8"))
(here / "inverse-proof.json").write_bytes((json.dumps({"source31_pins": pins, "base26_raw_exact": True,
    "new5": proofrows, "all_project_graph": graph, "missing_or_harness_edges": [],
    "only_docstring_prefix_and_dispatch_import_changes": True, "runtime_execution": False}, indent=2) + "\n").encode("utf-8"))
shutil.copytree(parent / "architecture-helpers", here / "architecture-helpers")
shutil.copyfile(parent / "architecture-helper-pins.json", here / "architecture-helper-pins.json")
print(json.dumps({"source31": len(pins), "base26": len(base), "new5": new,
                  "inverse_proof_sha256": hashlib.sha256((here / "inverse-proof.json").read_bytes()).hexdigest()}, sort_keys=True))
