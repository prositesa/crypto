"""Host-only source/AST packaging. Never imports or executes project modules."""
from __future__ import annotations

import ast
import difflib
import hashlib
import io
import json
import subprocess
import tarfile
import tomllib
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
PACKET = Path(__file__).parent
FILES = PACKET / "files"
HEAD = "7ac30e00636721ca19de660dd564f409535466b9"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def functions(tree: ast.Module | ast.ClassDef, prefix: str = "") -> dict[str, str]:
    result = {}
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            result[prefix + node.name] = ast.dump(node, include_attributes=False)
        elif isinstance(node, ast.ClassDef):
            result.update(functions(node, prefix + node.name + "."))
    return result


proof: dict[str, object] = {
    "head": HEAD,
    "files": {},
    "static_projection_matches": True,
    "original_functions": {},
    "test_inventory": {},
    "historical_host_proof_error": "First metadata evaluator used literal_eval on parameter value string multiplication. It failed before readiness; corrected to count literal list/tuple elements. No source/test change and no test execution.",
}
allowed_changes = {
    "deploy/router/brain_spawn_helper.py": {"_serve_connection", "serve_connection"},
}
patch = []
counts = {"additions": 0, "deletions": 0}
for path in sorted(FILES.rglob("*")):
    if not path.is_file():
        continue
    relative = path.relative_to(FILES).as_posix()
    raw = path.read_bytes()
    prior = PACKET / "originals" / relative
    original = prior.read_bytes() if prior.exists() else b""
    if (PACKET / "static-projection" / relative).read_bytes() != raw:
        raise RuntimeError("static projection drift: " + relative)
    before = original.decode("utf-8").splitlines(keepends=True)
    after = raw.decode("utf-8").splitlines(keepends=True)
    delta = list(difflib.unified_diff(before, after, fromfile="a/" + relative, tofile="b/" + relative))
    patch.extend(delta)
    additions = sum(line.startswith("+") and not line.startswith("+++") for line in delta)
    deletions = sum(line.startswith("-") and not line.startswith("---") for line in delta)
    counts["additions"] += additions
    counts["deletions"] += deletions
    proof["files"][relative] = {
        "original_sha256": sha(original) if original else None,
        "candidate_sha256": sha(raw),
        "lines": len(after),
        "additions": additions,
        "deletions": deletions,
    }
    if path.suffix != ".py":
        continue
    tree = ast.parse(raw.decode("utf-8"))
    current = functions(tree)
    if original:
        old = functions(ast.parse(original.decode("utf-8")))
        changed = [name for name in old if old[name] != current.get(name)]
        if set(changed) != allowed_changes.get(relative, set()):
            raise RuntimeError("unapproved old function AST change: " + relative + repr(changed))
        proof["original_functions"][relative] = {
            "old_function_count": len(old),
            "unchanged_count": len(old) - len(changed),
            "changed_explicit": changed,
            "new": [name for name in current if name not in old],
        }
    if relative.startswith("tests/"):
        inventory = []
        for node in tree.body:
            if not isinstance(node, ast.FunctionDef) or not node.name.startswith("test_"):
                continue
            factor = 1
            parameter_names = []
            for decorator in node.decorator_list:
                if not isinstance(decorator, ast.Call) or not isinstance(decorator.func, ast.Attribute) or decorator.func.attr != "parametrize":
                    continue
                names = ast.literal_eval(decorator.args[0])
                names = [name.strip() for name in names.split(",")] if isinstance(names, str) else list(names)
                if "request" in names:
                    raise RuntimeError("reserved pytest parameter: " + relative)
                values = decorator.args[1]
                if not isinstance(values, (ast.List, ast.Tuple)):
                    raise RuntimeError("dynamic parameter collection requires separate qualification")
                parameter_names.extend(names)
                factor *= len(values.elts)
            inventory.append({"name": node.name, "literal_cases": factor, "literal_parameter_names": parameter_names})
        proof["test_inventory"][relative] = {
            "functions": inventory,
            "literal_cases": sum(item["literal_cases"] for item in inventory),
            "assert_count": sum(isinstance(node, ast.Assert) for node in ast.walk(tree)),
            "native_root_manual_functions": [node.name for node in tree.body if isinstance(node, ast.FunctionDef) and node.name in {"_root_storage_case", "_root_replay_fence_case"}],
        }

table = "src/trader_safebox/attestd/data/deciders.toml"
original_table = tomllib.loads((PACKET / "originals" / table).read_text(encoding="utf-8"))
candidate_table = tomllib.loads((FILES / table).read_text(encoding="utf-8"))
providers = []
for row in candidate_table["profiles"]:
    if row.pop("account_operation_timeout_ms", None) != 30000 or "account_operation_registration" in row:
        raise RuntimeError("incorrect budget or invented capture registration")
    providers.append(row["provider"])
if candidate_table != original_table:
    raise RuntimeError("other original private table fields changed")
proof["toml"] = {"all_original_values_exact": True, "budget_ms": 30000, "providers": providers, "capture_registrations_added": False}

policy = ast.parse((FILES / "deploy/router/brain_root_policy.py").read_text(encoding="utf-8"))
home_pin = next(ast.literal_eval(node.value) for node in policy.body if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.target.id == "_PRODUCTION_HOME_SHA")
if home_pin != proof["files"]["deploy/router/brain_account_homes.py"]["candidate_sha256"]:
    raise RuntimeError("native HOME factory source pin mismatch")
proof["home_factory_pin"] = home_pin

archive = subprocess.check_output(["git", "archive", HEAD, "src/trader_domain", "pyproject.toml"], cwd=ROOT)
base_inputs = {}
with tarfile.open(fileobj=io.BytesIO(archive)) as archive_file:
    for member in archive_file.getmembers():
        if member.isfile():
            data = archive_file.extractfile(member).read()
            if (PACKET / "static-projection" / member.name).read_bytes() != data:
                raise RuntimeError("static base/config input mismatch: " + member.name)
            base_inputs[member.name] = sha(data)
proof["static_base_inputs"] = base_inputs
proof["numstat_total"] = counts
proof["whole_goal_changed_lines"] = sum(counts.values())
proof["native_status"] = "UNRUN; source AST/static only, no project imports/test collection/execution"
(PACKET / "AST_SOURCE_PROOF.json").write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8")
(PACKET / "proposal.patch").write_text("".join(patch), encoding="utf-8", newline="\n")
print(json.dumps({"proof_sha256": sha((PACKET / "AST_SOURCE_PROOF.json").read_bytes()), "counts": counts, "literal_pytest_cases": sum(item["literal_cases"] for item in proof["test_inventory"].values())}))
