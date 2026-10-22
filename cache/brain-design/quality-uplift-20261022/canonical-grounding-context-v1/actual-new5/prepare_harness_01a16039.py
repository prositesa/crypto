"""Reuse accepted isolated harness; remove all pytest/test execution branches."""

from pathlib import Path
import ast
import hashlib
import json

here = Path(__file__).resolve().parent
parent = here.parent
inner_before = (parent / "run_inner.py").read_bytes()
inner = inner_before.decode("utf-8")
old = '"tests/unit/brain/test_brain_grounding.py", "tests/unit/brain/test_brain_context.py"]'
new = '"tests/unit/brain/test_brain_grounding.py", "tests/unit/brain/test_brain_context.py",\n        "tests/unit/brain/provider_dispatch_fixture.py"]'
assert inner.count(old) == 1
inner = inner.replace(old, new).replace("new4", "candidate5")
start = inner.index("    import pytest\n")
end = inner.rindex("\nfor relative, expected in pins.items():")
removed = inner[start:end]
assert "pytest.main(" in removed and "selected-node-families" in removed
inner = inner[:start] + '''    assert not any(name == "tests" or name.startswith("tests.") for name in sys.modules)
    assert not any(name == "trader_harness" or name.startswith("trader_harness.") for name in sys.modules)
    assert not (root / "src/trader_harness").exists()
    proof = dict(import_proof)
    proof.update({"kind": "production-import-only-B", "production_import": import_proof,
                  "tests_executed": 0, "test_modules_or_fixture_loaded": False,
                  "cases": 0, "leg": "B", "utf8_mode": sys.flags.utf8_mode})
    code = 0
''' + inner[end:]
assert "import pytest" not in inner and "pytest.main(" not in inner
assert "selected-node-families" not in inner
inner = inner.replace("import xml.etree.ElementTree as ET\n", "")
ast.parse(inner)
(here / "run_inner.py").write_bytes(inner.encode("utf-8"))
host_before = (parent / "run_linux.py").read_bytes()
host = host_before.decode("utf-8")
host = host.replace('"pytest.ini", "selected-node-families.json", ', "")
host = host.replace('label = "pytest-B" if runtime else "statics"', 'label = "production-import-B" if runtime else "statics"')
host = host.replace('"scope": "CACHE ONLY NEW4 namespace placement; root-selected12 families only; no canonical138/old87 runtime claim"',
                    '"scope": "CACHE ONLY NEW5 actual preparation; statics5 or production import only; ZERO tests; no full138/old33/87 runtime claim"')
assert "selected-node-families" not in host and "pytest.ini" not in host
ast.parse(host)
(here / "run_linux.py").write_bytes(host.encode("utf-8"))
proof = {"parent_inner_sha256": hashlib.sha256(inner_before).hexdigest(),
         "parent_host_sha256": hashlib.sha256(host_before).hexdigest(),
         "inner_sha256": hashlib.sha256(inner.encode("utf-8")).hexdigest(),
         "host_sha256": hashlib.sha256(host.encode("utf-8")).hexdigest(),
         "removed_pytest_branch_sha256": hashlib.sha256(removed.encode("utf-8")).hexdigest(),
         "change": "candidate4->5 static targets; preserve first fresh production import; remove entire pytest collection/run branch and JUnit import; host label/import-only metadata; no test invocation remains"}
(here / "harness-provenance.json").write_bytes((json.dumps(proof, indent=2) + "\n").encode("utf-8"))
print(json.dumps(proof, sort_keys=True))
