"""Root read of actual focused genesis runs, no test rerun or product import."""
import ast
from collections import Counter
from datetime import UTC, datetime
import hashlib
import json
from pathlib import Path
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
FREEZE = HERE / "virtual-account-runtime-freeze-84536828a69641d18780550602742758"
FOLDERS = {
    "windows": HERE / "virtual-account-windows-e272751fe99c405f8889f48faa52a0d1",
    "linux": HERE / "virtual-account-import-recheck-linux-cfcc2e966ecc4a03a22c8a77dee875cf",
}
DEBT = "tests/unit/risk/test_memory_store.py::test_actual_minimal_exit_bypasses_entry_lease_and_nonterminating_hold_projection"

def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()

def read(path: Path) -> dict:
    return json.loads(path.read_bytes())

freeze = read(FREEZE / "receipt.json")
assert sha((FREEZE / "receipt.json").read_bytes()) == "8bc42d50e3dc1848ba2814665d4b45edca1cf1ae9c0bd97b61294ab81c5f27a4"
expected = freeze["canonical_hashes_before"]
assert len(expected) == 940 and freeze["unchanged_outside_claim"] == 930
results, proofs, identities = {}, {}, {}
for leg, folder in FOLDERS.items():
    receipt, inputs = read(folder / "receipt.json"), read(folder / "inputs.json")
    proof = read(folder / ("identity.json" if leg == "windows" else "imports.json"))
    collection = read(folder / "collection.json")
    pins = read(FREEZE / f"{leg}-pins.json")
    assert inputs["expected"] == pins and inputs["tests"] == freeze["runtime_selectors"][leg]
    assert receipt["helper_sha256"] == freeze["wrapper_pins"][leg]
    assert sha((HERE / f"check_virtual_account_{leg}.py").read_bytes()) == receipt["helper_sha256"]
    before = receipt["canonical_hashes_before" if leg == "windows" else "hashes_before"]
    after = receipt["canonical_hashes_after" if leg == "windows" else "hashes_after"]
    assert before == after == expected and receipt["watched_count"] == 940
    assert proof["source_hashes_after"] == pins
    assert proof["collected"] == collection["collected"]
    assert proof["deselected"] == collection["deselected"] == ([DEBT] if leg == "windows" else [])
    assert proof["pytest_exit"] == 0
    assert proof["hypothesis"] == {"max_examples": 500, "derandomize": True, "database_none": True, "deadline_none": True}
    assert proof["production"].keys() == inputs["production"].keys()
    assert proof["auxiliary"].keys() == inputs["auxiliary"].keys()
    for group in ("production", "auxiliary"):
        for name, relative in inputs[group].items():
            actual = proof[group][name]
            wanted_path = str(ROOT / relative) if leg == "windows" else "/repo/" + relative
            assert actual["path"] == wanted_path and actual["sha256"] == pins[relative]
    assert set(proof["test_modules"]) == set(inputs["test_modules"])
    for relative, actual in proof["test_modules"].items():
        assert actual["sha256"] == pins[relative]
    tree = ET.parse(folder / "tests.xml")
    cases = list(tree.iter("testcase"))
    ids = [case.attrib["classname"].replace(".", "/") + ".py::" + case.attrib["name"] for case in cases]
    assert len(set(ids)) == len(ids) and sorted(ids) == sorted(proof["collected"])
    assert all(not any(child.tag in {"failure", "error", "skipped"} for child in case) for case in cases)
    module_counts = dict(sorted(Counter(name.split("::", 1)[0] for name in ids).items()))
    identities[leg] = set(ids)
    row = {"tests": len(ids), "passed": len(ids), "failures": 0, "errors": 0, "skipped": 0,
           "deselected": len(proof["deselected"]), "module_counts": module_counts,
           "selected_external_pins": len(pins), "production_origins": len(proof["production"]),
           "auxiliary_origins": len(proof["auxiliary"]), "identity_complete": True}
    if leg == "windows":
        assert receipt["passed"] and receipt["identities_complete"] and receipt["pytest_success"]
        assert receipt["canonical_unchanged"] and receipt["inputs_unchanged"] and receipt["unchanged"]
        assert receipt["before"] == receipt["after"] == pins
        log = (folder / "stdout.txt").read_text(encoding="utf-8")
        row["command_utf16_units"] = receipt["command_utf16_units"]
    else:
        assert receipt["focused_acceptance"] and receipt["error"] is None
        assert receipt["canonical_freeze_unchanged"] and receipt["files_unchanged"]
        assert receipt["site_file_unchanged"] and receipt["pins_file_unchanged"]
        actual = receipt["result"]
        assert actual["identities_complete"] and actual["complete"] and actual["pytest_success"]
        assert actual["container_execution_verified"] and actual["inputs_unchanged"]
        assert actual["exit"] == actual["cleanup"]["exit"] == 0
        cid = actual["container_id"]
        raw = read(folder / f"cleanup-inspect-{cid[:12]}.json")
        inspected = json.loads(raw["stdout"])[0]
        assert raw["exit"] == 0 and inspected["Id"] == cid
        assert inspected["Image"] == "sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba"
        request = read(folder / "request.json")
        helper_tree = ast.parse((HERE / "check_virtual_account_linux.py").read_bytes())
        label_node = next(node for node in helper_tree.body if isinstance(node, ast.Assign)
                          and any(isinstance(target, ast.Name) and target.id == "LABEL" for target in node.targets))
        label = ast.literal_eval(label_node.value)
        assert inspected["Config"]["Labels"][label] == request["owner_run_id"]
        command = request["command"]
        assert inspected["Config"]["Cmd"] == command[command.index(inspected["Image"]) + 1:]
        state = inspected["State"]
        assert state["Status"] == "exited" and state["Running"] is False and state["Pid"] == 0
        assert state["OOMKilled"] is False and state["ExitCode"] == 0
        assert inspected["HostConfig"]["NetworkMode"] == "none"
        assert inspected["Config"]["User"] == "1000:1000"
        assert actual["cleanup"]["stdout"].strip() == cid
        assert proof["uid"] == proof["gid"] == 1000
        log = (folder / "run.log").read_text(encoding="utf-8")
        row["owned_cleanup_exact"] = True
        row["container_exit"] = 0
        row["command_utf16_units"] = request["command_utf16_units"]
    row["raw_result_line"] = next(line for line in reversed(log.splitlines()) if " passed" in line)
    results[leg] = row
    for path in folder.iterdir():
        if path.is_file():
            proofs[path.relative_to(HERE).as_posix()] = sha(path.read_bytes())

assert results["windows"]["tests"] == 342 and results["linux"]["tests"] == 379
extra = identities["linux"] - identities["windows"]
assert not identities["windows"] - identities["linux"]
assert DEBT in extra
assert all(name == DEBT or name.startswith("tests/unit/ctl/test_virtual_account_wiring.py::")
           or name.startswith("tests/architecture/") for name in extra)
assert len(extra) == 37
assert Counter(name.split("::", 1)[0] for name in extra) == {
    "tests/unit/ctl/test_virtual_account_wiring.py": 31,
    "tests/architecture/test_tripwires.py": 3,
    "tests/architecture/test_import_contracts.py": 2,
    "tests/unit/risk/test_memory_store.py": 1,
}
assert {name: sha((ROOT / name).read_bytes()) for name in expected} == expected
initial = read(HERE / "virtual-account-first-infra-evidence.json")
assert all(row["functional_tests_executed"] == 0 for row in initial["legs"].values())
report = {"utc": datetime.now(UTC).isoformat(), "status": "ROOT_READ_ACTUAL_FOCUSED_GENESIS_COMPONENT_GREEN",
          "freeze": {"path": str(FREEZE / "receipt.json"), "sha256": sha((FREEZE / "receipt.json").read_bytes())},
          "legs": results, "exact_linux_extra_case_ids": sorted(extra),
          "all940_before_after_current_exact": True, "unchanged_outside_claim": 930,
          "source5_test4_exact_first_runtime": True,
          "raw_proof_sha256": proofs,
          "first_infra": {"path": str(HERE / "virtual-account-first-infra-evidence.json"), "sha256": sha((HERE / "virtual-account-first-infra-evidence.json").read_bytes()), "retained_status": "INFRA_NO_FUNCTIONAL_CASE_CREDIT"},
          "phase_acceptance": False, "router_deploy": False,
          "limits": "Flat ephemeral config/genesis only, no guard lifecycle/complete69/preludes/compiler/ENTRY/durable restoration/fullR11 acceptance. Windows omits Linux-only native factory; exact one old Proactor deselection covered by Linux."}
target = HERE / "virtual-account-root-runtime-evidence.json"
with target.open("x", encoding="utf-8", newline="\n") as stream:
    json.dump(report, stream, indent=2)
    stream.write("\n")
print(json.dumps({"receipt": str(target), "sha256": sha(target.read_bytes()), "legs": results}))
