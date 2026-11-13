"""Container-only invocation of the unmodified original scanner, with full conftest."""
from pathlib import Path
import ast
from dataclasses import asdict
import hashlib
import importlib
import importlib.metadata
import json
import os
import platform
import sys

R = Path("/src")
expected = json.loads(Path("/input/INPUTS.json").read_text(encoding="utf-8"))
sha = lambda raw: hashlib.sha256(raw).hexdigest()
assert platform.machine() == "x86_64" and sys.version.split()[0] == "3.14.8"
before = {name: sha((R / name).read_bytes()) for name in expected["source_pins"]}
assert before == expected["source_pins"]
targets = expected["target_sha256"]
assert len(targets) == 3
sys.path.insert(0, str(R))
scanner = importlib.import_module("tests.architecture.rules.scope")
conftest = importlib.import_module("tests.conftest")
assert Path(scanner.__file__).resolve() == R / "tests/architecture/rules/scope.py"
assert Path(conftest.__file__).resolve() == R / "tests/conftest.py" and conftest.PROJECT_ROOT == R
assert scanner.scan_scope_law.__code__.co_filename == str(R / "tests/architecture/rules/scope.py")
findings = []
for name, target_sha in targets.items():
    raw = (R / name).read_bytes()
    assert sha(raw) == before[name] == target_sha
    findings.extend(asdict(row) for row in scanner.scan_scope_law(ast.parse(raw.decode("utf-8"), filename=name), name))
loaded = {}
for module_name, module in tuple(sys.modules.items()):
    filename = getattr(module, "__file__", None)
    if filename is None:
        continue
    path = Path(filename).resolve()
    if path.is_relative_to(R):
        relative = path.relative_to(R).as_posix()
        assert relative in before, relative
        loaded[module_name] = {"path": relative, "sha256": sha(path.read_bytes())}
assert not any(module == "trader" or module.startswith(("trader.", "trader_")) for module in sys.modules)
after = {name: sha((R / name).read_bytes()) for name in before}
assert after == before
result = {"status": "ACTUAL_ORIGINAL_SCANNER_RAW_FINDINGS_ONLY_NO_TEST_OR_GATE", "targets": targets,
          "findings": findings, "finding_count": len(findings),
          "python": sys.version.split()[0], "machine": platform.machine(), "uid": os.geteuid(),
          "dependency_versions": {name: importlib.metadata.version(name) for name in ("pytest", "hypothesis")},
          "scanner_entry": "tests.architecture.rules.scope.scan_scope_law", "scanner_copied_or_modified": False,
          "real_full_conftest_imported": True, "conftest_stub_or_module_override": False,
          "loaded_local_modules": loaded, "source_pins_before": before, "source_pins_after": after,
          "all_source_inputs_before_after_exact": True, "target_product_module_imported": False,
          "pytest_or_other_tests_invoked": False, "grants_applied_or_changed": False}
print(json.dumps(result, indent=2))
