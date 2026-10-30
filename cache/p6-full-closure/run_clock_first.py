from pathlib import Path
import ast
import json
import subprocess
import sys

root = Path("C:/Users/NSDAA/CRYPTO")
base = root / ".cache/p6-full-closure/installed-projection-v1/router-clock-domain"
frozen = base / "native-first"
manifest = json.loads((frozen / "manifest.json").read_text(encoding="utf-8"))
assert manifest["head"] == "82ee79102060313c720e23befcf7d2ab70402ff9"
assert manifest["archive_sha256"] == "5023dcd60f6f9dc227cb195e0c4029c17f0dbdc09bc1fdf2033443c83df89df2"
assert manifest["file_count"] == 1949
selectors = json.loads((base / "selectors.json").read_text(encoding="utf-8"))["function_selectors"]
affected = [
    "tests/unit/service/test_brain_installation.py::test_only_actual_projection_tree_changes_existing_spec_fields_and_absent_stays_absent",
    "tests/unit/service/test_brain_installation.py::test_closed_projection_rejects_partial_mismatched_or_fabricated_rows",
]
arch = [
    "tests/architecture/test_import_contracts.py::test_the_real_tree_keeps_every_contract",
    "tests/architecture/test_import_contracts.py::test_the_linter_analysed_the_whole_source_tree",
    "tests/architecture/test_tripwires.py::test_step_1b_scope_law_holds_in_src",
    "tests/architecture/test_tripwires.py::test_every_text_open_and_decode_names_utf8",
]
scopes = [("P6-CLOCK-ARCH-FIRST-82e", arch), ("P6-CLOCK-FIRST-82e", selectors + affected)]
for _, chosen in scopes:
    for selector in chosen:
        name, *parts = selector.split("::")
        parsed = ast.parse((frozen / "source" / name).read_text(encoding="utf-8"))
        for part in parts:
            assert sum(isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == part for node in parsed.body) == 1, selector
        for node in ast.walk(parsed):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "parametrize":
                arg = node.args[0] if node.args else next(value.value for value in node.keywords if value.arg == "argnames")
                if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                    assert "request" not in [value.strip() for value in arg.value.split(",")]
(base / "first-native-selector-packet.json").write_text(json.dumps({
    "head": manifest["head"], "zip_sha256": manifest["archive_sha256"], "files": 1949, "scopes": scopes,
    "scope_reason": "New measured-domain implementation/imports plus two old closed-projection grammar consumers affected by exact global namespace literal. No replay of unchanged startup, factory, atomic publication or whole test files.",
    "literal_selectors_AST": True, "reserved_request_absent": True, "actual_target": "UNRUN until separate official router-pytest",
}, indent=2) + "\n", encoding="utf-8", newline="\n")
for label, chosen in scopes:
    subprocess.run([sys.executable, "-I", str(root / ".cache/p6-full-closure/frozen_native.py"), "pytest", str(frozen), label, "B", *chosen], cwd=root, check=True)
