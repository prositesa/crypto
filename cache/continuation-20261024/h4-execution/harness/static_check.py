"""Static syntax/anchor receipt only. Never import or execute harness/target code."""

import ast
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path("C:/Users/NSDAA/CRYPTO")
HERE = ROOT / ".cache/continuation-20261024/h4-execution/harness"
ARCHIVE = ROOT / ".cache/continuation-20261024/linux-archives/P4-H4-ASSEMBLED"
SOURCE = ARCHIVE / "source"
FILES = ("common.py", "host.py", "inner.py", "fresh_pytest.py")


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def scopes(node, prefix=""):
    for child in ast.iter_child_nodes(node):
        name = prefix
        if isinstance(child, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            name = prefix + "." + child.name if prefix else child.name
            yield name, child
        yield from scopes(child, name)


def main():
    report = {
        "schema": "h4-harness-static-check-v1",
        "status": "STATIC_ONLY_RUNTIME_UNVERIFIED_PENDING_ROOT_REVIEW",
        "interpreter": sys.version,
        "harness_imports": 0,
        "harness_commands": 0,
        "Docker_runs": 0,
        "pytest_runs": 0,
        "mutant_executions": 0,
        "H4_credit": 0,
        "acceptance_complete": False,
        "syntax": {},
        "pins": {},
    }
    for name in (*FILES, "static_check.py"):
        raw = (HERE / name).read_bytes()
        ast.parse(raw, filename=name)
        compile(raw, name, "exec", dont_inherit=True)
        report["syntax"][name] = "AST_PARSED_AND_BUILTIN_COMPILED_NOT_EXECUTED"
    for name in (*FILES, "static_check.py", "README.md", "catalogue.schema.json", "smoke-proposal.json"):
        raw = (HERE / name).read_bytes()
        report["pins"][name] = {"sha256": sha(raw), "bytes": len(raw)}
    schema = json.loads((HERE / "catalogue.schema.json").read_bytes())
    proposal = json.loads((HERE / "smoke-proposal.json").read_bytes())
    if schema["properties"]["schema"]["const"] != "h4-pack-v1" or proposal["H4_credit"] != 0:
        raise ValueError("Wrong schema/proposal")
    manifest_raw = (ARCHIVE / "manifest.json").read_bytes()
    manifest = json.loads(manifest_raw)
    target = SOURCE / proposal["target_path"]
    original = target.read_bytes()
    if sha(original) != manifest["files"][proposal["target_path"]]:
        raise ValueError("Static reference target changed")
    for name in ("tests/unit/risk/test_settlement.py", "scripts/linux_gate.py", "tests/conftest.py"):
        if sha((SOURCE / name).read_bytes()) != manifest["files"][name]:
            raise ValueError("Static reference dependency changed: " + name)
    report["source_reference_only"] = {
        "head": manifest["head"], "manifest_sha256": sha(manifest_raw),
        "source_pins": {name: manifest["files"][name] for name in (proposal["target_path"], "tests/unit/risk/test_settlement.py", "scripts/linux_gate.py", "tests/conftest.py")},
        "not_released_for_execution": True,
    }
    text = original.decode("utf-8")
    report["proposed_smoke_static_checks"] = []
    for row in proposal["mutations"]:
        first, end = 0, len(text)
        if row["scope"] is not None:
            found = [node for name, node in scopes(ast.parse(text)) if name == row["scope"]]
            if len(found) != 1:
                raise ValueError("Proposed smoke scope is not unique")
            lines = text.splitlines(keepends=True)
            node = found[0]
            first = sum(map(len, lines[:node.lineno - 1]))
            end = sum(map(len, lines[:node.end_lineno]))
        piece = text[first:end]
        if piece.count(row["old"]) != 1:
            raise ValueError("Proposed smoke anchor is not unique")
        changed = (text[:first] + piece.replace(row["old"], row["new"], 1) + text[end:]).encode("utf-8")
        ast.parse(changed)
        compile(changed, proposal["target_path"], "exec", dont_inherit=True)
        item = {"id": row["id"], "scope_unique": True, "anchor_count": 1, "syntax_valid": True, "mutant_sha256_static_only": sha(changed), "expected_runtime_disposition_unverified": row["expected"]}
        if row["expected"] == "SURVIVED":
            item["whole_module_AST_identical"] = ast.dump(ast.parse(original), include_attributes=False) == ast.dump(ast.parse(changed), include_attributes=False)
            if not item["whole_module_AST_identical"]:
                raise ValueError("Proposed equivalent edit changed the AST")
        report["proposed_smoke_static_checks"].append(item)
    if target.read_bytes() != original:
        raise ValueError("Static reference source changed")
    report["static_reference_target_unchanged"] = True
    output = HERE / "static-verification.json"
    with output.open("xb") as handle:
        handle.write((json.dumps(report, indent=2, sort_keys=True) + "\n").encode("utf-8"))
    print(json.dumps({"receipt": str(output), "sha256": sha(output.read_bytes()), "status": report["status"]}))


if __name__ == "__main__":
    main()
