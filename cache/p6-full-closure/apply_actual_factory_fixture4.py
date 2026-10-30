from pathlib import Path
import ast
import copy
import hashlib
import json
import subprocess

root = Path("C:/Users/NSDAA/CRYPTO")
repo = root / ".claude/worktrees/wf_9d669769-6a3-9"
base = root / ".cache/p6-full-closure/account-custody-v1/core-startup-recovery/source-repair"
proposal_path = base / "oldfactory-fixture-proposal-v1/PROPOSAL.json"
assert hashlib.sha256(proposal_path.read_bytes()).hexdigest() == "5e58df82859a9f4de5d776d7f7d2144b5dbacce4f06ccc2877a1bcb3f45ad235"
proposal = json.loads(proposal_path.read_text(encoding="utf-8"))
patch = Path(proposal["patch_path"])
assert hashlib.sha256(patch.read_bytes()).hexdigest() == "cd050dab88a6ebac7bf48e3c69d8ee2cad6b2030be5a0fc431589de34bedfbd3"
evidence = base / "actual-fixture4-repair"
evidence.mkdir()
before = {}
for row in proposal["files"]:
    name = row["path"]
    before[name] = (repo / name).read_bytes()
    assert hashlib.sha256(before[name]).hexdigest() == row["before_sha256"]
    saved = evidence / "before" / name
    saved.parent.mkdir(parents=True, exist_ok=True)
    saved.write_bytes(before[name])
subprocess.run(["git", "apply", "--check", str(patch)], cwd=repo, check=True)
subprocess.run(["git", "apply", str(patch)], cwd=repo, check=True)
proof = {}
for row in proposal["files"]:
    name = row["path"]
    data = (repo / name).read_bytes()
    assert hashlib.sha256(data).hexdigest() == row["proposed_sha256"], name
    old = ast.parse(before[name].decode("utf-8"))
    new = ast.parse(data.decode("utf-8"))
    normal = copy.deepcopy(new)
    changed = {item["name"]: item["fixture_argument_only"] for item in row["changed_functions"]}
    if row["only_new_import"]:
        imports = [node for node in normal.body if isinstance(node, ast.ImportFrom)
                   and node.module == "tests.unit.service.test_brain_account_context"
                   and len(node.names) == 1 and node.names[0].name == "files"
                   and node.names[0].asname == "account_context_files"]
        assert len(imports) == 1
        normal.body.remove(imports[0])
    for node in normal.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name in changed:
            argument = changed[node.name]
            args = [item for item in node.args.args if item.arg == argument]
            assert len(args) == 1
            assert node.args.args[-1] is args[0] and not node.args.defaults
            node.args.args.remove(args[0])
    assert ast.dump(old, include_attributes=False) == ast.dump(normal, include_attributes=False), name
    proof[name] = {"before": row["before_sha256"], "after": row["proposed_sha256"],
                   "whole_module_AST_exact_except_leased_fixture_args_import": True}
record = {"format": "p6.actual-factory-fixture4-applied.v1", "files": proof,
          "actual_failure_raw": "71597bcd4058a6cb4d14cfe588609c65d0c83298454a3141955716c02452e58f",
          "native": "UNRUN; 17failed+3newlychangedfixturedependency=20ARM; 5unchangedARMretained",
          "production_changed": False, "barrier_WIP": "separate owned source3/newtest1 not touched or staged"}
(evidence / "applied-proof.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8", newline="\n")
paths = [row["path"] for row in proposal["files"]]
python = str(root / ".venv/Scripts/python.exe")
for label, args in (
    ("ruff", [python, "-I", "-m", "ruff", "check", "--no-cache", *paths]),
    ("format", [python, "-I", "-m", "ruff", "format", "--check", *paths]),
    ("mypy", [python, "-I", "-m", "mypy", "--strict", *paths]),
):
    with (evidence / (label + ".log")).open("w", encoding="utf-8", newline="\n") as stream:
        done = subprocess.run(args, cwd=repo, stdout=stream, stderr=subprocess.STDOUT, check=False)
    record.setdefault("static", {})[label] = {"exit": done.returncode}
    (evidence / "applied-proof.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8", newline="\n")
    assert done.returncode == 0, (label, evidence / (label + ".log"))
record["state"] = "STATIC_READY_NOT_NATIVE_OR_COMMITTED"
(evidence / "applied-proof.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8", newline="\n")
print(json.dumps(record))
