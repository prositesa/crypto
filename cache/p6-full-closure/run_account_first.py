from pathlib import Path
import ast
import json
import subprocess
import sys

root = Path("C:/Users/NSDAA/CRYPTO")
base = root / ".cache/p6-full-closure/account-custody-v1"
frozen = base / "native-first"
manifest = json.loads((frozen / "manifest.json").read_text(encoding="utf-8"))
assert manifest["head"] == "ec1365ec8c32cdba9ae11c3471efc6e958de3b0e"
assert manifest["archive_sha256"] == "c69f6365c9e07a0617c7f925e2a91c51a2f13f19b650bcdfcbea52d5ab5d07c1"
assert manifest["file_count"] == 1956
core = json.loads((base / "core-producer/selectors.json").read_text(encoding="utf-8"))
helper = json.loads((base / "helper/ready-static.json").read_text(encoding="utf-8"))["new_selectors"]
sbox = json.loads((base / "safebox/selectors.json").read_text(encoding="utf-8"))
new = [entry["selector"] for entry in core if entry["scope"] == "new"] + helper + sbox
affected = [entry["selector"] for entry in core if entry["scope"] == "affected-old"]
assert len(new) == 47 and len(affected) == 11
assert sum(entry["literal_cases"] for entry in core if entry["scope"] == "new") == 39
assert sum(entry["literal_cases"] for entry in core if entry["scope"] == "affected-old") == 23
arch = [
    "tests/architecture/test_import_contracts.py::test_the_real_tree_keeps_every_contract",
    "tests/architecture/test_import_contracts.py::test_the_linter_analysed_the_whole_source_tree",
    "tests/architecture/test_tripwires.py::test_step_1b_scope_law_holds_in_src",
    "tests/architecture/test_tripwires.py::test_every_text_open_and_decode_names_utf8",
    "tests/architecture/test_tripwires.py::test_no_import_time_side_effect_and_no_mutable_global_in_src",
    "tests/safebox/frozen/test_boundary.py::test_the_manifest_lists_exactly_the_safe_box_files",
    "tests/safebox/frozen/test_boundary.py::test_every_safe_box_file_matches_its_manifest_sha256",
    "tests/safebox/frozen/test_boundary.py::test_the_safe_box_imports_only_itself_the_stdlib_allow_list_and_its_lock",
    "tests/safebox/frozen/test_boundary.py::test_importing_every_safe_box_module_loads_no_trader_and_no_other_package",
]
scopes = [("P6-ACCOUNT-ARCH-FIRST-ec1", arch), ("P6-ACCOUNT-NEW-FIRST-ec1", new), ("P6-ACCOUNT-AFFECTED-CORE-ec1", affected)]
for _, chosen in scopes:
    for selector in chosen:
        name, *parts = selector.split("::")
        tree = ast.parse((frozen / "source" / name).read_text(encoding="utf-8"))
        for part in parts:
            assert sum(isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == part for node in tree.body) == 1, selector
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "parametrize":
                arg = node.args[0] if node.args else next(value.value for value in node.keywords if value.arg == "argnames")
                if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                    assert "request" not in [name.strip() for name in arg.value.split(",")], selector
(base / "first-native-selector-packet.json").write_text(json.dumps({
    "source": manifest["head"], "zip": manifest["archive_sha256"], "files": 1956,
    "scopes": scopes, "source_scope": "first source11 DATA/mechanics, no actual factories/RootClock/RO/UID/P0/provider/wholephase acceptance",
    "literal_AST_selectors": True, "reserved_request_absent": True,
    "reuse": "Old unchanged passing suites are not replayed; only 23 old Core cases affected by six changed runtime functions. Old credential helper fixtures await separately claimed retarget after actual new scope.",
}, indent=2) + "\n", encoding="utf-8", newline="\n")
for label, chosen in scopes:
    subprocess.run([sys.executable, "-I", str(root / ".cache/p6-full-closure/frozen_native.py"), "pytest", str(frozen), label, "B", *chosen], cwd=root, check=True)
