"""Prepare released current R4 hooks and the actual direct precondition consumer."""

import ast
import difflib
import hashlib
import json
from pathlib import Path
import subprocess


CANON = Path("C:/Users/NSDAA/CRYPTO")
REPO = CANON / ".claude/worktrees/p6-version-01a20b61"
P5 = Path("C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO")
R4 = CANON / ".cache/integration/p6-version-simplify-01a20b61/native55-adapter/shared-adapter-r4-version-current"
OUT = CANON / ".cache/integration/p6-version-simplify-01a20b61/native55-adoption-20261124"
if OUT.exists():
    raise RuntimeError("Preserve prior adoption preparation")
if hashlib.sha256((R4 / "MANIFEST.json").read_bytes()).hexdigest() != "54ae80bade851089720192bc72f58baa258fac0285da3b1a4fd69122cc30bc85":
    raise RuntimeError("R4 manifest changed")


def git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, timeout=60).stdout


def functions(content):
    result = {}

    def visit(node, prefix=""):
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            result[prefix + node.name] = ast.dump(node, include_attributes=False)
        elif isinstance(node, ast.ClassDef):
            for child in node.body:
                visit(child, prefix + node.name + ".")
    for node in ast.parse(content).body:
        visit(node)
    return result


def diff_functions(old, new):
    first, second = functions(old), functions(new)
    return {"changed": sorted(name for name in first.keys() & second.keys() if first[name] != second[name]), "removed": sorted(first.keys() - second.keys()), "added": sorted(second.keys() - first.keys()), "unchanged": sum(first[name] == second[name] for name in first.keys() & second.keys())}


def replace_once(text, old, new):
    if text.count(old) != 1:
        raise RuntimeError(f"Expected one direct consumer anchor: {old[:80]}")
    return text.replace(old, new, 1)


head = git(REPO, "rev-parse", "HEAD").decode().strip()
if head != "7665e08ca8854fb9e91fc37195b4f0f82d7d062c" or git(REPO, "status", "--porcelain"):
    raise RuntimeError("Expected clean claimed VERSION carrier")
p5_head = git(P5, "rev-parse", "HEAD").decode().strip()
shared = ["scripts/linux_gate.py", "scripts/linux_si9_root_control.py"]
test_path = "tests/unit/scaffold/test_linux_gate_precondition.py"
if git(P5, "status", "--porcelain", "--", *shared, test_path):
    raise RuntimeError("Fresh P5 working changes require a new contextual join")
if git(P5, "diff", "6b09955d0baa8c5b7ca8f21f6a10afcd3f44bc5b", "HEAD", "--", *shared, test_path):
    raise RuntimeError("Fresh P5 shared source changed since measured R4 inputs")
OUT.mkdir(parents=True)
manifest = {"status": "CURRENT_SOURCE_CACHE_PREPARATION_NOT_ADOPTED", "claim_head": head, "p5_head": p5_head, "p5_shared_working_diff": [], "p5_shared_commit_delta_from_6b": [], "r4_manifest_sha256": hashlib.sha256((R4 / "MANIFEST.json").read_bytes()).hexdigest(), "rows": {}, "product_tests_run": False}
r4_manifest = json.loads((R4 / "MANIFEST.json").read_text(encoding="utf-8"))
for row in r4_manifest["rows"]:
    path = row["path"]
    old = (REPO / path).read_bytes()
    candidate = (R4 / path).read_bytes()
    actual_p5 = (P5 / path).read_bytes()
    if hashlib.sha256(old).hexdigest() != row["actual_version_sha256"] or hashlib.sha256(candidate).hexdigest() != row["candidate_sha256"]:
        raise RuntimeError("Actual VERSION/R4 bytes differ from measured packet")
    comparison = diff_functions(old, candidate)
    if comparison["changed"] != sorted(row["changed_functions"]) or comparison["removed"] or comparison["added"] != sorted(row["added_functions"]):
        raise RuntimeError("R4's actual function delta differs from its reviewed inventory")
    for kind, content in (("before", old), ("candidate", candidate), ("p5-current", actual_p5)):
        target = OUT / kind / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
    patch = "".join(difflib.unified_diff(old.decode().splitlines(True), candidate.decode().splitlines(True), fromfile="a/" + path, tofile="b/" + path)).encode()
    target = OUT / "patches" / (path.replace("/", "__") + ".patch")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(patch)
    manifest["rows"][path] = {"before_sha256": hashlib.sha256(old).hexdigest(), "candidate_sha256": hashlib.sha256(candidate).hexdigest(), "p5_current_sha256": hashlib.sha256(actual_p5).hexdigest(), "patch_sha256": hashlib.sha256(patch).hexdigest(), "version_function_delta": comparison, "p5_to_candidate_function_delta": diff_functions(actual_p5, candidate)}

old = (REPO / test_path).read_bytes()
source = old.decode()
source = replace_once(source, "CASES = (control.ROLE_CASE, control.METADATA_CASE, control.ADV12_CASE)", 'CASES = (control.ROLE_CASE, control.METADATA_CASE, control.ADV12_CASE, "cli-installed")')
source = replace_once(source, '        for name in PACKED:\n            (work / name).write_bytes((gate.ROOT / name).read_bytes())\n', '        packed = (*PACKED, "scripts/linux_cli_install_control.py") if case == "cli-installed" else PACKED\n        for name in packed:\n            (work / name).write_bytes((gate.ROOT / name).read_bytes())\n')
source = replace_once(source, '            def retire(self, _scope: object, *, metadata: bool = False) -> None:\n                events.append(f"retire metadata={metadata}")\n', '            def retire(\n                self, _scope: object, *, metadata: bool = False, cli: bool = False\n            ) -> None:\n                events.append(f"retire cli={cli}" if cli else f"retire metadata={metadata}")\n')
source = replace_once(source, '        module.run_installed_role = runner\n', '        def cli_runner() -> dict[str, Any]:\n            events.append("run_cli_install")\n            return {}\n\n        module.run_installed_role = runner\n        module.run_cli_install = cli_runner\n')
source = replace_once(source, '            gate, "load_job", lambda _path: (RouterJob("pytest", "A", (), case), 2, KEY)\n', '            gate,\n            "load_job",\n            lambda _path: (\n                RouterJob("pytest", "B" if case == "cli-installed" else "A", (), case),\n                2,\n                KEY,\n            ),\n')
source = replace_once(source, '    assert "run_installed_role" not in env.events  # no prefix, no child, no layout\n', '    assert "run_installed_role" not in env.events  # no prefix, no child, no layout\n    assert "run_cli_install" not in env.events\n')
source = replace_once(source, '        (control.ROLE_CASE, "parent-refused", ["ANCESTOR:prefix_parents"]),\n', '        (control.ROLE_CASE, "parent-refused", ["ANCESTOR:prefix_parents"]),\n        ("cli-installed", "parent-refused", ["ANCESTOR:prefix_parents"]),\n')
source = replace_once(source, '    assert env.events.index("fence") < env.events.index("run_installed_role")\n\n\n@pytest.mark.parametrize(\n    ("case", "name"),', '    expected_run = "run_cli_install" if case == "cli-installed" else "run_installed_role"\n    assert env.events.index("fence") < env.events.index(expected_run)\n    if case == "cli-installed":\n        assert env.events.count("run_cli_install") == 1\n        assert env.events.count("retire cli=True") == 1\n\n\n@pytest.mark.parametrize(\n    ("case", "name"),')
source = replace_once(source, '    assert dict(control.ROLE_PRECONDITIONS) == {\n', '    assert dict(control.ROLE_PRECONDITIONS) == {\n        "cli-installed": (\n            ("caps_required", ("PRESENT",)),\n            ("container", ("TRADER_TEST",)),\n            ("credentials", ("ROOT",)),\n            ("prefix_parents", ("ROOT_SAFE",)),\n        ),\n')
ast.parse(source)
target = OUT / "candidate" / test_path
target.parent.mkdir(parents=True, exist_ok=True)
target.write_bytes(source.encode())
target = OUT / "before" / test_path
target.parent.mkdir(parents=True, exist_ok=True)
target.write_bytes(old)
patch = "".join(difflib.unified_diff(old.decode().splitlines(True), source.splitlines(True), fromfile="a/" + test_path, tofile="b/" + test_path)).encode()
(OUT / "patches" / (test_path.replace("/", "__") + ".patch")).write_bytes(patch)
manifest["rows"][test_path] = {"before_sha256": hashlib.sha256(old).hexdigest(), "candidate_sha256": hashlib.sha256(source.encode()).hexdigest(), "patch_sha256": hashlib.sha256(patch).hexdigest(), "scope": "Add fourth literal closed CLI case/table and its real S3 fixed-source/legB/runner/retire fixture. Original3 cases remain unchanged semantically. Existing declared-fields case now covers CLI native parent read, and actual native parent refusal must precede CLI fixture dispatch."}
(OUT / "preparation.json").write_bytes((json.dumps(manifest, indent=2) + "\n").encode())
print(json.dumps({"status": manifest["status"], "p5_head": p5_head, "preparation_sha256": hashlib.sha256((OUT / "preparation.json").read_bytes()).hexdigest(), "function_deltas": {path: row.get("p5_to_candidate_function_delta") for path, row in manifest["rows"].items() if path in shared}}))
