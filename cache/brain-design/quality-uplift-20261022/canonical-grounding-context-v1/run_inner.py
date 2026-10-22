"""One isolated static or canonical-import/selected-test execution; no real port."""

import ast
import dataclasses
import hashlib
import importlib
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import types
import xml.etree.ElementTree as ET

assert platform.python_version() == "3.14.8" and platform.machine() == "x86_64"
assert os.getuid() == os.getgid() == 1000
assert os.path.expanduser("~") == "/home/tester"
assert sys.flags.utf8_mode == 1
root = Path("/tmp/source")
shutil.copytree("/prototype", root)
for path in root.rglob("*"):
    path.chmod(0o755 if path.is_dir() else 0o644)
os.chdir(root)
sys.path[:0] = [str(root / "src"), str(root)]
pins = json.loads(Path("/control/pins.json").read_bytes())
for relative, expected in pins.items():
    assert hashlib.sha256((root / relative).read_bytes()).hexdigest() == expected
new4 = ["src/trader_domain/brain_grounding.py", "src/trader_domain/brain_context.py",
        "tests/unit/brain/test_brain_grounding.py", "tests/unit/brain/test_brain_context.py"]
assert not (root / "src/trader_harness/providers/grounding.py").exists()
assert not (root / "src/trader_harness/providers/context.py").exists()

if sys.argv[1] == "statics":
    commands = [
        ["/opt/venv/bin/ruff", "check", "--no-cache", "--config", str(root / "pyproject.toml"), *new4],
        ["/opt/venv/bin/ruff", "format", "--check", "--no-cache", "--config", str(root / "pyproject.toml"), *new4],
        ["/opt/venv/bin/mypy", "--strict", "--config-file", str(root / "pyproject.toml"),
         "--no-incremental", "--cache-dir=/tmp/mypy", *new4],
    ]
    tools = []
    for command in commands:
        done = subprocess.run(command, capture_output=True, check=False)
        tools.append({"command": command, "exit": done.returncode,
                      "stdout": done.stdout.decode("utf-8", errors="backslashreplace"),
                      "stderr": done.stderr.decode("utf-8", errors="backslashreplace"),
                      "stdout_sha256": hashlib.sha256(done.stdout).hexdigest(),
                      "stderr_sha256": hashlib.sha256(done.stderr).hexdigest()})
    # The original source scanners need only PROJECT_ROOT from tests.conftest.
    # A metadata-only module avoids executing the actual project conftest/fixtures.
    # Scanner implementations themselves are copied byte-for-byte, not rewritten.
    helper_root = Path("/control/architecture-helpers")
    helper_pins = json.loads(Path("/control/architecture-helper-pins.json").read_bytes())
    for relative, expected in helper_pins.items():
        assert hashlib.sha256((helper_root / relative).read_bytes()).hexdigest() == expected
    sys.path.insert(0, str(helper_root))
    metadata = types.ModuleType("tests.conftest")
    metadata.PROJECT_ROOT = root
    sys.modules["tests.conftest"] = metadata
    from tests.architecture.rules.hygiene import scan_import_time_state, scan_suppressions
    from tests.architecture.rules.scope import scan_scope_law
    findings = []
    for relative in new4[:2]:
        text = (root / relative).read_bytes().decode("utf-8")
        tree = ast.parse(text, filename=relative)
        for scanner in (scan_import_time_state, scan_scope_law):
            findings.extend(dataclasses.asdict(row) for row in scanner(tree, relative))
        findings.extend(dataclasses.asdict(row) for row in scan_suppressions(text, relative))
    proof = {"kind": "statics3-plus-original-HYG-scope", "tools": tools,
             "architecture_findings": findings, "architecture_helper_pins": helper_pins,
             "scanner_exemptions_or_grants": [],
             "conftest_projection": "metadata-only PROJECT_ROOT; no original conftest executed"}
    code = int(any(row["exit"] != 0 for row in tools) or bool(findings))
else:
    assert sys.argv[1:] == ["runtime-B"]
    assert not any(name == "tests" or name.startswith("tests.") for name in sys.modules)
    assert not any(name.startswith("trader") for name in sys.modules)
    grounding = importlib.import_module("trader_domain.brain_grounding")
    context = importlib.import_module("trader_domain.brain_context")
    wire = importlib.import_module("trader_domain.brain_wire")
    outputs = importlib.import_module("trader_domain.brain_outputs")
    pack_module = importlib.import_module("trader_domain.brain_pack")
    catalog = importlib.import_module("trader_domain.brain_catalog")
    assert not any(name == "trader_harness" or name.startswith("trader_harness.") for name in sys.modules)
    assert not any(name == "trader" or name.startswith("trader.") for name in sys.modules)
    assert not any(name == "tests" or name.startswith("tests.") for name in sys.modules)
    assert context.GroundingContractError is grounding.GroundingContractError
    assert context.validate_transport_output is grounding.validate_transport_output
    assert context._checked_call is outputs._checked_call
    for module in (context, grounding):
        assert module.ProviderId is catalog.ProviderId
        assert module.BrainCallRequest is wire.BrainCallRequest
        assert module.BrainCallResult is wire.BrainCallResult
        assert module.EvidencePack is pack_module.EvidencePack
        for name in ("GroundingPolicy", "Parsed", "Abstain", "SchemaMode", "DEFAULT_GROUNDING"):
            assert getattr(module, name) is getattr(outputs, name)
    assert grounding.CallUsage is wire.CallUsage
    assert context.prepare_grounded_context.__kwdefaults__["policy"] is outputs.DEFAULT_GROUNDING
    assert grounding.validate_transport_output.__kwdefaults__["policy"] is outputs.DEFAULT_GROUNDING
    assert context.PreparedGroundedContext.__module__ == "trader_domain.brain_context"
    assert context.GroundedContextView.__module__ == "trader_domain.brain_context"
    assert grounding.GroundingContractError.__module__ == "trader_domain.brain_grounding"
    for module, relative in [(context, new4[1]), (grounding, new4[0])]:
        assert Path(module.__file__).resolve() == root / relative
    for name, module in tuple(sys.modules.items()):
        if name == "trader_domain" or name.startswith("trader_domain."):
            assert Path(module.__file__).resolve().is_relative_to(root / "src/trader_domain")
    import_proof = {"status": "CANONICAL_PRODUCTION_IMPORTED_BEFORE_TESTS_OR_DISPATCH",
                    "no_harness_or_core_or_tests_loaded": True,
                    "single_error_class_and_function_binding": True,
                    "shared_original_B1_B2_classes_and_policy_defaults": True,
                    "canonical_class_module_names": True,
                    "module_origins": {module.__name__: str(module.__file__) for module in (context, grounding)},
                    "source_pins": {p: pins[p] for p in new4[:2]},
                    "python": sys.version, "uid": os.getuid(), "home": os.path.expanduser("~")}
    print("CANONICAL_IMPORT_RESULT " + json.dumps(import_proof, sort_keys=True), flush=True)
    import pytest
    selected = json.loads(Path("/control/selected-node-families.json").read_bytes())
    expected = {node.split("::", 1)[1] for node in selected}
    assert len(expected) == 12
    collected, deselected = [], []
    class Proof:
        def pytest_deselected(self, items):
            deselected.extend(item.nodeid for item in items)

        def pytest_collection_finish(self, session):
            names = set()
            for item in session.items:
                path = Path(item.module.__file__).resolve()
                relative = path.relative_to(root).as_posix()
                assert relative in new4[2:]
                assert hashlib.sha256(path.read_bytes()).hexdigest() == pins[relative]
                family = item.originalname
                assert family in expected
                names.add(family)
                collected.append(item.nodeid)
            assert names == expected
    report = Path("/tmp/report-B.xml")
    code = pytest.main(["-c", "/control/pytest.ini", "--confcutdir=" + str(root / "tests"),
                        "--import-mode=importlib", "-p", "no:cacheprovider", "-q",
                        "--junitxml=" + str(report), *selected], plugins=[Proof()])
    xml = ET.parse(report).getroot()
    assert "trader_harness.providers.dispatch" in sys.modules
    assert "trader_harness.providers.context" not in sys.modules
    assert "trader_harness.providers.grounding" not in sys.modules
    proof = {"kind": "pytest-B-root-selected12-families", "production_import": import_proof,
             "exit": int(code), "cases": len(list(xml.iter("testcase"))),
             "failures": len(list(xml.iter("failure"))), "errors": len(list(xml.iter("error"))),
             "skips": len(list(xml.iter("skipped"))), "collected": collected,
             "deselected": deselected, "selected_families": selected,
             "dispatch_loaded_only_by_test_fixtures": True,
             "old_harness_grounding_context_not_loaded": True,
             "whole138_or_old87_execution_claim": False, "leg": "B", "utf8_mode": sys.flags.utf8_mode}

for relative, expected in pins.items():
    assert hashlib.sha256((root / relative).read_bytes()).hexdigest() == expected
proof.update({"python": sys.version, "machine": platform.machine(), "uid": os.getuid(),
              "home": os.path.expanduser("~"), "source_pins": pins,
              "external_network_model_account_actions": False})
print("CANONICAL_RESULT " + json.dumps(proof, sort_keys=True), flush=True)
raise SystemExit(code)
