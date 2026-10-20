"""Read-only independent artifact review; execute no product/helper/test module."""

from pathlib import Path
from hashlib import sha256
from collections import Counter
from datetime import datetime, timezone
import base64
import json
import xml.etree.ElementTree as ET

root = Path(r"C:\Users\NSDAA\CRYPTO")
base = root / ".cache/p4-impl/R11/resume-20261019"


def pin(path):
    raw = path.read_bytes()
    return {"path": path.relative_to(root).as_posix(), "sha256": sha256(raw).hexdigest(), "bytes": len(raw)}


results, identities = {}, {}
for leg, name, outer_name in (
    ("windows", "paper-config-windows-readback-v1", "paper-config-finite-windows-first-result.json"),
    ("linux", "paper-config-linux-readback-v2", "paper-config-finite-linux-second-result.json"),
):
    folder = base / name
    receipt = json.loads((folder / "receipt.json").read_bytes())
    proof = json.loads((folder / "proof.json").read_bytes())
    input_raw = Path(receipt["inputs"]).read_bytes()
    inputs = json.loads(input_raw)
    assert sha256(input_raw).hexdigest() == receipt["inputs_sha256"] == proof["inputs_sha256"]
    canonical = inputs["canonical"]
    assert len(canonical) == 945
    assert receipt["complete"] is True and proof["complete"] is True and proof["pytest_exit"] == 0
    assert proof["source_after"] == proof["runtime_after"] == canonical
    log = Path(receipt["log"])
    log_raw = log.read_bytes()
    assert sha256(log_raw).hexdigest() == receipt["log_sha256"]
    markers = [line.removeprefix("PAPER-CONFIG-PROOF ") for line in log_raw.decode().splitlines() if line.startswith("PAPER-CONFIG-PROOF ")]
    assert len(markers) == 1 and json.loads(markers[0]) == proof
    xml_raw = (folder / "tests.xml").read_bytes()
    assert xml_raw == base64.b64decode(proof["xml_base64"], validate=True)
    assert sha256(xml_raw).hexdigest() == proof["xml_sha256"] == receipt["xml_sha256"]
    cases = list(ET.fromstring(xml_raw).iter("testcase"))
    ids = [case.attrib["classname"].replace(".", "/") + ".py::" + case.attrib["name"] for case in cases]
    assert sorted(ids) == sorted(proof["collected"]) == sorted(receipt["collected"])
    assert len(set(ids)) == len(ids) == receipt["tests"] == receipt["passed"]
    assert not any(child.tag in {"failure", "error", "skipped"} for case in cases for child in case)
    assert Counter((row["nodeid"], row["when"]) for row in proof["phases"]) == Counter((node, phase) for node in ids for phase in ("setup", "call", "teardown"))
    assert all(row["outcome"] == "passed" and not row["wasxfail"] for row in proof["phases"])
    assert proof["selected_arguments"] == inputs["selectors"]
    assert proof["deselected"] == inputs["expected_deselection"] == receipt["deselected"]
    assert not proof["collection_reports"] and proof["inputs_unchanged"] and proof["canonical_unchanged"] and proof["plugin_unchanged"]
    for group in ("production", "auxiliary"):
        assert set(proof[group]) == set(inputs[group])
        for module, relative in inputs[group].items():
            actual = proof[group][module]
            expected = (inputs["runtime_root"].rstrip("/\\") + "/" + relative).replace("\\", "/")
            assert actual["path"].replace("\\", "/") == expected and actual["sha256"] == canonical[relative]
    assert set(proof["test_modules"]) == set(inputs["test_modules"])
    for relative, actual in proof["test_modules"].items():
        assert actual["path"].replace("\\", "/") == (inputs["runtime_root"].rstrip("/\\") + "/" + relative).replace("\\", "/")
        assert actual["sha256"] == canonical[relative]
    outer_path = base / outer_name
    outer = json.loads(outer_path.read_bytes())
    assert outer["exit"] == 0 and outer["all945BeforeAfterExact"]
    for key in ("stdout", "stderr"):
        row = outer[key]
        raw = Path(row["path"]).read_bytes()
        assert sha256(raw).hexdigest() == row["sha256"] and len(raw) == row["bytes"]
    if leg == "linux":
        assert proof["pytest_rootpath"] == "/work" and proof["pytest_inipath"] == "/work/pyproject.toml"
    plugin = base / ("paper-config-runtime-proof-candidate-v1" if leg == "windows" else "paper-config-runtime-proof-candidate-v2") / "paper_config_proof.py"
    assert sha256(plugin.read_bytes()).hexdigest() == proof["plugin_sha256"]
    results[leg] = {"receipt": pin(folder / "receipt.json"), "proof": pin(folder / "proof.json"), "xml": pin(folder / "tests.xml"), "log": pin(log), "outerResult": pin(outer_path), "tests": len(ids), "phases": len(proof["phases"]), "all945BeforeAfterExact": True, "beforeEvidence": "Pinned plugin validates both inventories in configure before collection; outer launch independently asserts exact before+after. Pre-inventory maps are STATE-only, not serialized proof fields.", "productionOrigins": len(proof["production"]), "auxiliaryOrigins": len(proof["auxiliary"]), "testModules": len(proof["test_modules"]), "deselected": proof["deselected"], "hypothesis": proof["hypothesis"], "plugin": pin(plugin), "rootConfig": None if leg == "windows" else {"rootpath": proof["pytest_rootpath"], "inipath": proof["pytest_inipath"]}}
    identities[leg] = set(ids)

run = root / ".cache/linux-gate/R11-PAPER-CONFIG-FOCUSED/run-0002"
summary = json.loads((run / "summary.json").read_bytes())
assert summary["verdict"] == "GREEN" and not summary["findings"]
assert all(summary["steps"][name]["exit"] == 0 for name in ("snapshot", "install", "pytest-A"))
native = summary["steps"]["pytest-A"]["report"]
assert native["exit_status"] == 0 and native["outcomes"] == {"passed": 430} and native["deselected"] == 0 and not native["failures"] and not native["skips"]
assert not identities["windows"] - identities["linux"]
extras = identities["linux"] - identities["windows"]
assert len(extras) == 67
groups = Counter(node.split("::")[0] for node in extras)
assert groups["tests/unit/ctl/test_paper_config_wiring.py"] == 30
assert groups["tests/unit/ctl/test_virtual_account_wiring.py"] == 31
assert sum(count for name, count in groups.items() if name.startswith("tests/architecture/")) == 5
known = "tests/unit/risk/test_memory_store.py::test_actual_minimal_exit_bypasses_entry_lease_and_nonterminating_hold_projection"
assert known in extras
first_path = base / "paper-config-finite-linux-first-result.json"
first = json.loads(first_path.read_bytes())
assert first["exit"] == 1 and first["all945BeforeAfterExact"]
for key in ("stdout", "stderr"):
    row = first[key]
    assert sha256(Path(row["path"]).read_bytes()).hexdigest() == row["sha256"]
drift = [name for name, digest in canonical.items() if sha256((root / name).read_bytes()).hexdigest() != digest]
report = {"status": "READ_ONLY_FINITE_RUNTIME_PEER_CLEARED", "at": datetime.now(timezone.utc).isoformat(), "legs": results, "linuxAuthoritativeFiniteSummary": pin(run / "summary.json"), "linuxSetupAndReportExits": [summary["steps"][name]["exit"] for name in ("snapshot", "install", "pytest-A")], "firstLinuxInfraRedRetained": pin(first_path), "firstLinuxInfraAcceptedAsPassing": False, "crossOS": {"windows": 363, "linux": 430, "shared": 363, "extraLinux": dict(groups), "oldKnownWindowsDeselectionPassesLinux": True}, "current945Drift": drift, "helperRepair": "Separate v2 cache helper/input/reader; explicit runtime -c/--rootdir and equals-form custom options. New plugin/reader assert runtime rootpath/inipath. Windows valid first run v1 preserved without repeat.", "scope": "Finite local configured-model custody only; full authoritative gate still next. Genuine independent post-genesis signing-negative owner integration and legitimate positive ABA remain explicit coverage debt. FeeSource/current ENTRY remain CLOSED; fullR11 qualityUTC/effectiveconfig18P/guard/lifecycle/preludes/compiler/recheck/durability/mutations incomplete.", "sourceEdits": 0, "helperExecution": 0, "productImports": 0, "pytestCollection": 0, "testsRepeated": 0}
output = base / "paper-config-finite-runtime-independent-peer-review-v1.json"
output.open("x", encoding="utf-8").write(json.dumps(report, indent=2) + "\n")
print(output.name, sha256(output.read_bytes()).hexdigest(), len(output.read_bytes()))
print(json.dumps({"windows": 363, "linux": 430, "shared": 363, "current945Drift": drift, "phaseCounts": {leg: data["phases"] for leg, data in results.items()}, "extraLinux": dict(groups)}))
