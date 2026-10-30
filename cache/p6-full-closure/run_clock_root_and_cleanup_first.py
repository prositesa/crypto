from pathlib import Path
import ast
import json
import subprocess
import sys

root = Path("C:/Users/NSDAA/CRYPTO")
base = root / ".cache/p6-full-closure/account-custody-v1"
frozen = base / "clock-root-native-first"
manifest = json.loads((frozen / "manifest.json").read_text(encoding="utf-8"))
assert manifest["head"] == "5e10df9f3fb2aecc11894c56996ba1154f30335f"
assert manifest["archive_sha256"] == "7b874463a314b53c5269ea6bb513eedcd963d8b0b9698e75aee2d2ad07704094"
assert manifest["file_count"] == 1959
probe = json.loads((base / "clock-probe-v2/selectors.json").read_text(encoding="utf-8"))
helper = json.loads((base / "helper-clock/ready-static.json").read_text(encoding="utf-8"))
new = [entry["selector"] for entry in probe] + helper["new_clock_selectors"]
assert len(new) == 19 and sum(entry["literal_cases"] for entry in probe) == 32
baseline = ["tests/unit/brain/test_account_context_cleanup.py::test_existing_provider_cleanup_survives_another_provider_retirement_debt"]
scopes = [("P6-CLOCK-ROOT-FIRST-5e1", new), ("P6-ACCOUNT-CLEANUP-BASELINE-5e1", baseline)]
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
                    assert "request" not in [name.strip() for name in arg.value.split(",")]
(base / "clock-root-first-selectors.json").write_text(json.dumps({
    "head": manifest["head"], "zip": manifest["archive_sha256"], "files": 1959, "scopes": scopes,
    "new_clock_cases_static": 62, "cleanup_baseline_expected": "Actual causal RED must be preserved before source repair; never readiness",
    "literal_AST": True, "reserved_request_absent": True,
}, indent=2) + "\n", encoding="utf-8", newline="\n")
for label, chosen in scopes:
    subprocess.run([sys.executable, "-I", str(root / ".cache/p6-full-closure/frozen_native.py"), "pytest", str(frozen), label, "B", *chosen], cwd=root, check=True)
