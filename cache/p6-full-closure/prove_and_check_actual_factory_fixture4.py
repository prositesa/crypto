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
proposal_path = base / "oldfactory-fixture-proposal-v1/PROPOSAL.json"
assert hashlib.sha256(proposal_path.read_bytes()).hexdigest() == "5e58df82859a9f4de5d776d7f7d2144b5dbacce4f06ccc2877a1bcb3f45ad235"
proposal = json.loads(proposal_path.read_text(encoding="utf-8"))
failed = evidence / "applied-proof-first-red.json"
assert not failed.exists()
failed.write_text(json.dumps({
    "state": "VERIFIER_ASSUMPTION_FAILURE_NO_NATIVE_NO_COMMIT",
    "attempt": "apply_actual_factory_fixture4.py exit1 at line49",
    "cause": "Verifier incorrectly required newly added fixture argument to be last. Leased proposal inserts named fixture among existing arguments; no last-position requirement exists.",
    "source_state": "Exact proposed patch was already applied; backups retained; not reapplied or reverted.",
    "fix": "Check uniquely named fixture argument then remove it for complete module AST comparison. Remaining arguments/defaults/annotations/bodies/decorators/payload/assertions must match original exactly.",
}, indent=2) + "\n", encoding="utf-8", newline="\n")
proof = {}
for row in proposal["files"]:
    name = row["path"]
    before = (evidence / "before" / name).read_bytes()
    after = (repo / name).read_bytes()
    assert hashlib.sha256(before).hexdigest() == row["before_sha256"]
    assert hashlib.sha256(after).hexdigest() == row["proposed_sha256"]
    old = ast.parse(before.decode("utf-8"))
    normal = copy.deepcopy(ast.parse(after.decode("utf-8")))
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
            args = [arg for arg in node.args.args if arg.arg == changed[node.name]]
            assert len(args) == 1
            node.args.args.remove(args[0])
    assert ast.dump(old, include_attributes=False) == ast.dump(normal, include_attributes=False), name
    proof[name] = {"before": row["before_sha256"], "after": row["proposed_sha256"],
                   "whole_module_AST_exact_except_leased_fixture_args_import": True}
record = {"format": "p6.actual-factory-fixture4-applied.v1", "files": proof,
          "actual_failure_raw": "71597bcd4058a6cb4d14cfe588609c65d0c83298454a3141955716c02452e58f",
          "native": "UNRUN; failed17+newlychangedfixturedependency3=ARM20; prior5unchangedretained",
          "production_changed": False, "barrier_WIP": "Separate source3/newtest1 not touched or staged",
          "first_verifier_failure_preserved": str(failed)}
def save():
    (evidence / "applied-proof.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8", newline="\n")
save()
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
    save()
    assert done.returncode == 0, (label, evidence / (label + ".log"))
record["state"] = "STATIC_READY_NOT_NATIVE_OR_COMMITTED"
save()
print(json.dumps(record))
