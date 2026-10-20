"""Read actual finite native-risk test packets; no test rerun or product import."""
import argparse
import ast
from collections import Counter
from datetime import UTC, datetime
import hashlib
import json
from pathlib import Path
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def read(path: Path) -> dict:
    return json.loads(path.read_bytes())


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--freeze", required=True, help="explicit receipt path=sha256")
parser.add_argument("--windows", required=True, help="explicit packet directory below this cache folder")
parser.add_argument("--linux", required=True, help="explicit packet directory below this cache folder")
args = parser.parse_args()
freeze_name, freeze_digest = args.freeze.rsplit("=", 1)
freeze_path = Path(freeze_name).resolve(strict=True)
assert freeze_path.is_relative_to(HERE) and freeze_path.name == "receipt.json"
assert not freeze_path.is_symlink() and not freeze_path.is_junction()
assert sha(freeze_path.read_bytes()) == freeze_digest
freeze = read(freeze_path)
expected = freeze["canonical_hashes_before"]
assert len(expected) == 941 and freeze["protected_base_count"] == 935
scope = read(HERE / "risk-instrument-runner-scope-proposal.json")
assert sha((HERE / "risk-instrument-runner-scope-proposal.json").read_bytes()) == freeze["scope_proposal"]["sha256"]
folders = {leg: Path(getattr(args, leg)).resolve(strict=True) for leg in ("windows", "linux")}
assert all(folder.parent == HERE and not folder.is_symlink() and not folder.is_junction() for folder in folders.values())
results, proofs, identities = {}, {}, {}
for leg, folder in folders.items():
    receipt, inputs = read(folder / "receipt.json"), read(folder / "inputs.json")
    identity_name = "identity.json" if leg == "windows" else "imports.json"
    proof, collection = read(folder / identity_name), read(folder / "collection.json")
    pins = read(freeze_path.parent / f"{leg}-pins.json")
    assert inputs["expected"] == pins and inputs["tests"] == scope["selectors"][leg]
    assert receipt["helper_sha256"] == freeze["wrapper_pins"][leg]
    helper = HERE / f"check_risk_instrument_{leg}.py"
    assert sha(helper.read_bytes()) == receipt["helper_sha256"]
    before = receipt["canonical_hashes_before" if leg == "windows" else "hashes_before"]
    after = receipt["canonical_hashes_after" if leg == "windows" else "hashes_after"]
    assert before == after == expected and receipt["watched_count"] == 941
    assert proof["source_hashes_after"] == pins
    assert proof["collected"] == collection["collected"]
    assert proof["deselected"] == collection["deselected"] == []
    assert proof["pytest_exit"] == 0
    assert proof["hypothesis"] == {"max_examples": 500, "derandomize": True, "database_none": True, "deadline_none": True}
    assert proof["production"].keys() == inputs["production"].keys()
    assert proof["auxiliary"].keys() == inputs["auxiliary"].keys()
    assert len(proof["production"]) == 32 and len(proof["auxiliary"]) == 8
    for group in ("production", "auxiliary"):
        for name, relative in inputs[group].items():
            actual = proof[group][name]
            wanted_path = str(ROOT / relative) if leg == "windows" else "/repo/" + relative
            assert actual["path"] == wanted_path and actual["sha256"] == pins[relative]
    assert set(proof["test_modules"]) == set(inputs["test_modules"])
    for relative, actual in proof["test_modules"].items():
        wanted_path = str(ROOT / relative) if leg == "windows" else "/repo/" + relative
        assert actual["path"] == wanted_path and actual["sha256"] == pins[relative]
    tree = ET.parse(folder / "tests.xml")
    cases = list(tree.iter("testcase"))
    ids = [case.attrib["classname"].replace(".", "/") + ".py::" + case.attrib["name"] for case in cases]
    assert len(set(ids)) == len(ids) > 0 and sorted(ids) == sorted(proof["collected"])
    assert all(not any(child.tag in {"failure", "error", "skipped"} for child in case) for case in cases)
    identities[leg] = set(ids)
    row = {"tests": len(ids), "passed": len(ids), "failures": 0, "errors": 0, "skipped": 0,
           "deselected": 0, "module_counts": dict(sorted(Counter(name.split("::", 1)[0] for name in ids).items())),
           "selected_external_pins": len(pins), "production_origins": 32, "auxiliary_origins": 8,
           "identity_complete": True}
    raw_names = ["receipt.json", "inputs.json", "child.py", identity_name, "collection.json", "tests.xml"]
    if leg == "windows":
        assert receipt["passed"] and receipt["identities_complete"] and receipt["pytest_success"]
        assert receipt["canonical_unchanged"] and receipt["inputs_unchanged"] and receipt["unchanged"]
        assert receipt["before"] == receipt["after"] == pins
        log = (folder / "stdout.txt").read_text(encoding="utf-8")
        row["command_utf16_units"] = receipt["command_utf16_units"]
        raw_names += ["stdout.txt", "stderr.txt"]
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
        helper_tree = ast.parse(helper.read_bytes())
        label_node = next(node for node in helper_tree.body if isinstance(node, ast.Assign)
                          and any(isinstance(target, ast.Name) and target.id == "LABEL" for target in node.targets))
        label = ast.literal_eval(label_node.value)
        assert inspected["Config"]["Labels"][label] == request["owner_run_id"]
        command = request["command"]
        assert inspected["Config"]["Cmd"] == command[command.index(inspected["Image"]) + 1:]
        assert all(actual["cleanup"]["execution_proof"][key] for key in
                   ("command_matches", "mounts_match", "network_none", "user_matches_image", "working_directory", "tmpfs_matches", "stopped", "cleanup_exact_id"))
        state = inspected["State"]
        assert state["Status"] == "exited" and state["Running"] is False and state["Pid"] == 0
        assert state["OOMKilled"] is False and state["ExitCode"] == 0
        assert inspected["HostConfig"]["NetworkMode"] == "none"
        assert inspected["Config"]["User"] == "1000:1000"
        removed = read(folder / f"cleanup-rm-{cid[:12]}.json")
        assert removed["exit"] == 0 and removed["stdout"].strip() == actual["cleanup"]["stdout"].strip() == cid
        assert proof["uid"] == proof["gid"] == 1000
        log = (folder / "run.log").read_text(encoding="utf-8")
        row.update(owned_cleanup_exact=True, container_exit=0, command_utf16_units=request["command_utf16_units"])
        raw_names += ["run.log", "image-inspect.json", "image.json", "request.json", "create.json", "container.json",
                      f"cleanup-inspect-{cid[:12]}.json", f"cleanup-rm-{cid[:12]}.json"]
    row["raw_result_line"] = next(line for line in reversed(log.splitlines()) if " passed" in line)
    results[leg] = row
    for name in raw_names:
        path = folder / name
        assert path.is_file() and not path.is_symlink() and not path.is_junction()
        proofs[path.relative_to(HERE).as_posix()] = sha(path.read_bytes())
extra = identities["linux"] - identities["windows"]
expected_extra = {name for name in scope["selectors"]["linux"] if name.startswith("tests/architecture/")}
assert not identities["windows"] - identities["linux"]
assert extra == expected_extra and len(extra) == 5
assert {name: sha((ROOT / name).read_bytes()) for name in expected} == expected
report = {"utc": datetime.now(UTC).isoformat(), "status": "ROOT_READ_ACTUAL_FOCUSED_RISK_INSTRUMENT_COMPONENT_GREEN",
          "freeze": {"path": str(freeze_path), "sha256": freeze_digest}, "legs": results,
          "exact_linux_extra_case_ids": sorted(extra), "all941_before_after_current_exact": True,
          "protected_base_count": 935, "raw_proof_sha256": proofs,
          "phase_acceptance": False, "router_deploy": False,
          "limits": "Historical unmapped-host originals only; no complete69/preludes/compiler/ENTRY/effective config/guard/durable restoration/fullR11 acceptance. Both OS share exact unit IDs; Linux adds only five actual architecture nodes."}
target = HERE / "risk-instrument-root-runtime-evidence.json"
with target.open("x", encoding="utf-8", newline="\n") as stream:
    json.dump(report, stream, indent=2)
    stream.write("\n")
print(json.dumps({"receipt": str(target), "sha256": sha(target.read_bytes()), "legs": results}))
