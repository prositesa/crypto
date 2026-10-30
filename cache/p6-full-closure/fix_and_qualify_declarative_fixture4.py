from pathlib import Path
import ast
import copy
import hashlib
import json
import subprocess

root = Path("C:/Users/NSDAA/CRYPTO")
repo = root / ".claude/worktrees/wf_9d669769-6a3-9"
base = root / ".cache/p6-full-closure/account-custody-v1/core-startup-recovery/source-repair"
evidence = base / "actual-fixture4-repair"
proposal = json.loads((base / "oldfactory-fixture-proposal-v1/PROPOSAL.json").read_text(encoding="utf-8"))
proof = {}
for row in proposal["files"]:
    path = repo / row["path"]
    data = path.read_bytes()
    assert hashlib.sha256(data).hexdigest() == row["proposed_sha256"]
    saved = evidence / "first-proposal" / row["path"]
    saved.parent.mkdir(parents=True, exist_ok=True)
    saved.write_bytes(data)
    text = data.decode("utf-8")
    lines = text.splitlines()
    tree = ast.parse(text)
    changed = {item["name"]: item["fixture_argument_only"] for item in row["changed_functions"]}
    removals = []
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name in changed:
            args = [arg for arg in node.args.args if arg.arg == changed[node.name]]
            assert len(args) == 1
            arg = args[0]
            assert arg.lineno == arg.end_lineno
            assert lines[arg.lineno - 1].strip() == f"{changed[node.name]}: Path,"
            removals.append(arg.lineno - 1)
    for index in sorted(removals, reverse=True):
        del lines[index]
    text = "\n".join(lines) + "\n"
    tree = ast.parse(text)
    for node in sorted((node for node in tree.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
                        and node.name in changed), key=lambda node: node.lineno, reverse=True):
        lines.insert(node.lineno - 1, f'@pytest.mark.usefixtures("{changed[node.name]}")')
    text = "\n".join(lines) + "\n"
    normal = copy.deepcopy(ast.parse(text))
    original = ast.parse((evidence / "before" / row["path"]).read_text(encoding="utf-8"))
    if row["only_new_import"]:
        imports = [node for node in normal.body if isinstance(node, ast.ImportFrom)
                   and node.module == "tests.unit.service.test_brain_account_context"
                   and len(node.names) == 1 and node.names[0].name == "files"
                   and node.names[0].asname == "account_context_files"]
        assert len(imports) == 1
        normal.body.remove(imports[0])
    for node in normal.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name in changed:
            marks = [decorator for decorator in node.decorator_list
                     if isinstance(decorator, ast.Call)
                     and ast.unparse(decorator.func) == "pytest.mark.usefixtures"]
            assert len(marks) == 1
            assert len(marks[0].args) == 1 and not marks[0].keywords
            assert ast.literal_eval(marks[0].args[0]) == changed[node.name]
            node.decorator_list.remove(marks[0])
    assert ast.dump(original, include_attributes=False) == ast.dump(normal, include_attributes=False), row["path"]
    assert path.read_bytes() == data
    path.write_text(text, encoding="utf-8", newline="\n")
    proof[row["path"]] = {"before": row["before_sha256"], "after": hashlib.sha256(path.read_bytes()).hexdigest(),
                          "whole_module_AST_exact_after_only_new_fixture_marks_and_alias_imports_removed": True,
                          "original_signatures_bodies_assertions_payloads_parameter_decorators_held": True}
record = {"format": "p6.factory-fixture4-declarative-ready.v1", "claim_amendment": "3b7e21aa0",
          "files": proof, "original_static_RED_preserved": "ruff-first-red.log (14 F811/ARG001)",
          "mechanism": "8 new explicit usefixtures marks+3 existing fixture alias imports; original signatures restored",
          "production_changed": False, "native": "UNRUN; ARM20 and x86affected25",
          "state": "AST_READY_STATIC_CHECKS_PENDING"}
def save():
    (evidence / "declarative-ready.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8", newline="\n")
save()
paths = list(proof)
python = str(root / ".venv/Scripts/python.exe")
for label, args in (
    ("ruff", [python, "-I", "-m", "ruff", "check", "--no-cache", *paths]),
    ("format", [python, "-I", "-m", "ruff", "format", "--check", *paths]),
    ("mypy", [python, "-I", "-m", "mypy", "--strict", *paths]),
):
    with (evidence / ("declarative-" + label + ".log")).open("w", encoding="utf-8", newline="\n") as stream:
        done = subprocess.run(args, cwd=repo, stdout=stream, stderr=subprocess.STDOUT, check=False)
    record.setdefault("static", {})[label] = {"exit": done.returncode}
    save()
    assert done.returncode == 0, (label, evidence / ("declarative-" + label + ".log"))
record["state"] = "FROZEN_STATIC_READY_NATIVE_AND_COMMIT_PENDING"
save()
print(json.dumps(record))
