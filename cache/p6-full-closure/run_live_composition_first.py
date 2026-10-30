from pathlib import Path
import ast
import json
import subprocess
import sys

root = Path("C:/Users/NSDAA/CRYPTO")
base = root / ".cache/p6-full-closure/parallel-closure-20261030/live-composition-adoption"
frozen = base / "native-first"
manifest = json.loads((frozen / "manifest.json").read_text(encoding="utf-8"))
assert manifest["head"] == "4df8a60a249f7521d8bcb7faa4b040d3febfb24d"
assert manifest["archive_sha256"] == "e5cb7bf8a47341112e5c97f0b7d47b3f775c49c1e52d5f6313850c8d70844b87"
assert manifest["file_count"] == 1947
startup = json.loads((root / ".cache/p6-full-closure/parallel-closure-20261030/startup-control-composition/selectors.json").read_text(encoding="utf-8"))
factory = json.loads((root / ".cache/p6-full-closure/installed-projection-v1/core-factory/source-edd0a67fcafeeb90-86bee8960e938329/ready-static.json").read_text(encoding="utf-8"))
new = startup.get("new", startup.get("new_selectors"))
assert isinstance(new, list)
functional = [entry["selector"] for entry in new]
functional += [entry["selector"] for entry in startup["affected_old"]]
functional += factory["new_selectors"] + factory["direct_affected_old_selectors"]
assert len(functional) == 30 and len(set(functional)) == 30
arch = [
    "tests/architecture/test_import_contracts.py::test_the_real_tree_keeps_every_contract",
    "tests/architecture/test_import_contracts.py::test_the_linter_analysed_the_whole_source_tree",
    "tests/architecture/test_tripwires.py::test_step_1b_scope_law_holds_in_src",
    "tests/architecture/test_tripwires.py::test_every_text_open_and_decode_names_utf8",
]
scopes = [
    ("P6-LIVE-COMPOSITION-ARCH-4df", arch),
    ("P6-LIVE-COMPOSITION-FIRST-4df", functional),
]
for _, selectors in scopes:
    for selector in selectors:
        name, *parts = selector.split("::")
        parsed = ast.parse((frozen / "source" / name).read_text(encoding="utf-8"))
        for part in parts:
            matches = [node for node in parsed.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == part]
            assert len(matches) == 1, selector
        for node in ast.walk(parsed):
            if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute) or node.func.attr != "parametrize":
                continue
            arg = node.args[0] if node.args else next(value.value for value in node.keywords if value.arg == "argnames")
            if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                assert "request" not in [name.strip() for name in arg.value.split(",")], selector
packet = {
    "head": manifest["head"], "archive_sha256": manifest["archive_sha256"],
    "file_count": 1947, "scopes": scopes, "new_startup_cases_static": 19,
    "old_lifecycle_affected_cases_static": 17, "new_factory_cases_static": 11,
    "old_factory_affected_cases_static": 3, "functional_total_static": 50,
    "qualification": "First new scope plus changed lifecycle and factory callers only. Native result authoritative for collection; whole Phase6 acceptance remains OPEN.",
    "literal_ast_selectors": True, "reserved_request_absent": True,
    "dependency_reason": "New startup ControlWorker and production_brain installation imports plus changed run/factory behavior.",
}
(base / "native-first-selectors.json").write_text(json.dumps(packet, indent=2) + "\n", encoding="utf-8", newline="\n")
runner = root / ".cache/p6-full-closure/frozen_native.py"
for label, selectors in scopes:
    subprocess.run([sys.executable, "-I", str(runner), "pytest", str(frozen), label, "B", *selectors], cwd=root, check=True)
