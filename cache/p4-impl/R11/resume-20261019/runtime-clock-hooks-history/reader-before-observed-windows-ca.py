"""Read actual hooked-runtime identities/XML/raw cleanup after both focused legs."""
from collections import Counter
from datetime import UTC, datetime
import hashlib
import json
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent
IMAGE = "sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba"
DIAGNOSIS_SHA256 = "f0e22995e994a1041b7ca3c79679b44794b0d50c2c9f3488e816e1089d2fc253"
SCOPE_SHA256 = "724e3e866daea0e455fe6ad7698181df135f7d8bd7db2de5da6efc696b175c75"
VAULT_NODE = "tests/unit/ctl/test_real_wiring.py::test_the_key_check_never_reads_the_blob_of_the_private_key_on_the_windows_vault"
ENTRY_MODULE = "tests/unit/ctl/test_market_entry.py"
def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
def read(path):
    return json.loads(path.read_bytes())
def cases(path):
    tree = ET.parse(path)
    assert not any(tree.findall(".//" + tag) for tag in ("error", "failure", "skipped"))
    result = [row.attrib["classname"].replace(".", "/") + ".py::" + row.attrib["name"]
              for row in tree.iter("testcase")]
    assert result and len(set(result)) == len(result)
    return set(result)
linux, windows = (Path(name).resolve(strict=True) for name in sys.argv[1:])
assert linux.parent == windows.parent == HERE
scope_path = HERE / "runtime-clock-hooks-runner-scope.json"
diagnosis_path = HERE / "runtime-clock-hooks-os-scope-diagnosis.json"
assert sha(scope_path) == SCOPE_SHA256 and sha(diagnosis_path) == DIAGNOSIS_SHA256
scope, diagnosis = read(scope_path), read(diagnosis_path)
assert diagnosis["schema"] == "r11-runtime-clock-hooks-os-scope-diagnosis-v1"
assert scope["os_diagnosis_sha256"] == DIAGNOSIS_SHA256
assert scope["explicit_unverified_debt"] == diagnosis["explicit_unverified_debt"]
assert scope["linux_pins_file"] == "runtime-clock-hooks-linux-pins-v2.json"
assert scope["windows_pins_file"] == "runtime-clock-hooks-windows-pins-v2.json"
linux_pins_path = HERE / scope["linux_pins_file"]
windows_pins_path = HERE / scope["windows_pins_file"]
expected, expected_windows = read(linux_pins_path), read(windows_pins_path)
canonical = read(HERE / "runtime-clock-hooks-canonical-freeze.json")
assert len(expected) == 91 and len(expected_windows) == 68 and len(canonical) == 926
prod, win_prod, aux = scope["production"], scope["windows_production"], scope["auxiliary"]
assert len(prod) == 17 and len(win_prod) == 15 and len(aux) == 5
assert prod == diagnosis["exact_proposed_linux"]["production"]
assert win_prod == diagnosis["exact_proposed_windows"]["production"]
assert aux == diagnosis["exact_proposed_linux"]["auxiliary"] == diagnosis["exact_proposed_windows"]["auxiliary"]
assert all(prod[module] == path for module, path in win_prod.items())
lr, lp = read(linux / "receipt.json"), read(linux / "imports.json")
wr, wp, wc = (read(windows / name) for name in ("receipt.json", "identity.json", "collection.json"))
linux_helper = HERE / "check_runtime_clock_hooks_linux.py"
windows_helper = HERE / "check_runtime_clock_hooks_windows.py"
assert lr["helper_sha256"] == scope["outputs"][linux_helper.name]["sha256"] == sha(linux_helper)
assert wr["helper_sha256"] == scope["outputs"][windows_helper.name]["sha256"] == sha(windows_helper)
assert lr["pins_file_sha256"] == sha(linux_pins_path)
assert wr["pins_sha256"] == sha(windows_pins_path)
assert lr["focused_acceptance"] is True and lr["phase_acceptance"] is False
assert lr["error"] is None and lr["result"]["complete"] is True
assert lr["expected"] == expected and lr["pins_file_unchanged"] is True
assert lr["hashes_before"] == lr["hashes_after"] == canonical and lr["files_unchanged"] is True
assert lr["watched_count"] == 926
assert all(sha(ROOT / path) == digest for path, digest in canonical.items())
assert all(canonical[path] == digest for path, digest in expected.items())
assert all(expected[path] == digest for path, digest in expected_windows.items())
assert lp["source_hashes_after"] == expected and lp["pytest_exit"] == 0
assert lp["python"].startswith("3.14.8 ") and lp["platform"] == "linux"
assert (lp["uid"], lp["gid"]) == (1000, 1000)
assert lp["executable"] == "/opt/venv/bin/python"
assert lp["pycache_prefix"] == "/tmp/runtime-clock-hooks-pycache"
gate = dict(max_examples=500, derandomize=True, database_none=True, deadline_none=True)
assert lp["hypothesis"] == wp["hypothesis"] == wc["hypothesis"] == gate
for key, origins, win_origins in (("production", prod, win_prod), ("auxiliary", aux, aux)):
    assert set(lp[key]) == set(origins)
    assert set(wp[key]) == set(wc[key]) == set(win_origins)
    for module, path in origins.items():
        assert lp[key][module] == {"path": "/repo/" + path, "sha256": expected[path]}
    for module, path in win_origins.items():
        for proof in (wp, wc):
            actual = proof[key][module]
            assert Path(actual["path"]) == ROOT / path and actual["sha256"] == expected_windows[path]
win_modules = set(scope["windows_test_modules"])
linux_selected_modules = set(scope["test_modules"])
arch = set(scope["linux_architecture"])
assert len(win_modules) == len(scope["windows_test_modules"]) == 48
assert len(linux_selected_modules) == len(scope["test_modules"]) == 67
assert win_modules == set(diagnosis["exact_proposed_windows"]["test_modules"])
assert linux_selected_modules == set(diagnosis["exact_proposed_linux"]["test_modules"])
assert arch == set(diagnosis["exact_proposed_linux"]["architecture_selectors"]) and len(arch) == 5
assert win_modules < linux_selected_modules
assert ENTRY_MODULE not in win_modules | linux_selected_modules
assert len(linux_selected_modules - win_modules) == 19
linux_modules = linux_selected_modules | {node.split("::")[0] for node in arch}
assert len(linux_modules) == 69
assert set(expected) == set(prod.values()) | set(aux.values()) | linux_modules
assert set(expected_windows) == set(win_prod.values()) | set(aux.values()) | win_modules
assert set(lp["test_modules"]) == linux_modules
assert set(wp["test_modules"]) == set(wc["test_modules"]) == win_modules
for path, actual in lp["test_modules"].items():
    assert actual == {"path": "/repo/" + path, "sha256": expected[path]}
for proof in (wp, wc):
    for path, actual in proof["test_modules"].items():
        assert Path(actual["path"]) == ROOT / path and actual["sha256"] == expected_windows[path]
li, wi = cases(linux / "tests.xml"), cases(windows / "tests.xml")
assert li == set(lp["collected"]) == set(lr["result"]["collected_nodeids"])
assert len(li) == len(lp["collected"])
assert wi == set(wp["collected"]) == set(wc["collected"])
assert len(wi) == len(wp["collected"]) == len(wc["collected"])
excluded = scope["linux_expected_deselection"]
assert excluded == diagnosis["exact_proposed_linux"]["expected_deselected"] == [VAULT_NODE]
assert VAULT_NODE not in li | wi
assert lp["deselected"] == lr["expected_deselection"] == excluded
assert wp["deselected"] == wc["deselected"] == []
assert wr["expected_deselection"] is None
assert arch <= li and wi.isdisjoint(arch)
assert {node for node in li if node.split("::")[0] in {item.split("::")[0] for item in arch}} == arch
assert wi == {node for node in li if node.split("::")[0] in win_modules}
# The first Linux attempt failed COLLECTION, but its recorded unique node set is
# immutable evidence of every originally executable node. It gives no PASS credit.
first_paths = []
for os_name in ("windows", "linux"):
    prior = diagnosis["actual_failed_attempts"][os_name]
    folder = (ROOT / prior["folder"]).resolve(strict=True)
    assert folder.parent == HERE
    original_hashes = prior["raw_sha256"] if os_name == "windows" else prior["raw_hashes"]
    for name, digest in original_hashes.items():
        original_path = folder / name
        assert sha(original_path) == digest
        first_paths.append(original_path)
    if os_name == "windows":
        assert prior["pytest_collected"] == prior["per_node_pass_credit"] == 0
        assert not (folder / "tests.xml").exists()
    else:
        first_imports_path = folder / "imports.json"
        first_imports = read(first_imports_path)
        assert first_imports["pytest_exit"] == 3
        assert first_imports["deselected"] == excluded
        original_nodes = first_imports["collected"]
        assert len(original_nodes) == len(set(original_nodes)) == prior["actual_successfully_collected_ids"] == 3460
        assert li == set(original_nodes)
container = lr["result"]["container_id"]
inspect_path = linux / ("cleanup-inspect-" + container[:12] + ".json")
raw = read(inspect_path)
assert raw["exit"] == 0
inspected = json.loads(raw["stdout"])
assert len(inspected) == 1
actual = inspected[0]
assert actual["Id"] == container and actual["Image"] == IMAGE
assert actual["Config"]["Labels"]["crypto.p4.runtime-clock-hooks.owner"] == linux.name.removeprefix("runtime-clock-hooks-linux-")
assert actual["Config"]["User"] == "1000:1000"
assert actual["HostConfig"]["NetworkMode"] == "none"
mounts = {row["Destination"]: row for row in actual["Mounts"]}
assert mounts["/repo"]["RW"] is False and mounts["/evidence"]["RW"] is True
assert Path(mounts["/repo"]["Source"]).resolve() == ROOT
assert Path(mounts["/evidence"]["Source"]).resolve() == linux
request = read(linux / "request.json")
requested_command = request["command"]
assert requested_command.count(IMAGE) == 1
assert actual["Config"]["Cmd"] == requested_command[requested_command.index(IMAGE) + 1:]
assert actual["State"]["Status"] == "exited" and actual["State"]["Running"] is False
assert actual["State"]["Pid"] == 0
assert actual["State"]["ExitCode"] == 0 and actual["State"]["OOMKilled"] is False
assert lr["result"]["cleanup"]["exit"] == lr["result"]["exit"] == 0
assert lr["result"]["cleanup"]["command"] == ["docker", "rm", "-f", container]
assert lr["result"]["cleanup"]["stdout"].strip() == container
assert wr["passed"] is True and wr["exit"] == 0
assert "error" not in wr and "proof_error" not in wr
wanted = expected_windows
assert wr["before"] == wr["after"] == wp["source_hashes_after"] == wanted
assert wr["identities_complete"] and wr["unchanged"]
assert wp["python"].startswith("3.14.6 ") and wp["platform"] == "win32"
assert wp["dont_write_bytecode"] is True
assert Path(wp["pycache_prefix"]) == windows / "fresh-cache"
assert wp["pytest_exit"] == 0
paths = [linux / name for name in ("receipt.json", "imports.json", "tests.xml", "container.json", "run.log")]
paths += [inspect_path]
paths += [linux / "request.json"]
paths += [windows / name for name in ("receipt.json", "identity.json", "collection.json", "tests.xml", "stdout.txt", "stderr.txt", "child.py")]
paths += [scope_path, diagnosis_path, linux_pins_path, windows_pins_path]
paths += [linux_helper, windows_helper]
paths += first_paths
result = {"utc": datetime.now(UTC).isoformat(),
          "scope": "Actual adapter/ClockSync/Hub/admin clock-hook migration affected legs; no all-source/finalENTRY/fullR11 acceptance",
          "linux": {"folder": linux.name, "tests": len(li), "by_module": dict(Counter(node.split("::")[0] for node in li)),
                    "all926_before_after_current_exact": True, "production_origins": 17, "actual_auxiliary_origins": 5,
                    "collected_module_origins": 69, "selected_test_modules": 67, "owned_container": container,
                    "actual_raw_cleanup_verified": True, "actual_deselections": excluded},
          "windows": {"folder": windows.name, "tests": len(wi), "production_origins": 15,
                      "actual_auxiliary_origins": 5, "collected_module_origins": 48,
                      "command_exit0": True, "actual_deselections": []},
          "node_set_relationship": "Linux equals immutable ACTUAL first failed-Linux collected3460 unique IDs; Windows equals that final Linux set restricted to exact48 supported modules. Linux keeps19 additional full modules and exact5architecture. No skips/errors/failures credited.",
          "original_failed_attempts_pass_credit": 0,
          "unverified_os_debt": diagnosis["explicit_unverified_debt"],
          "os_diagnosis_sha256": DIAGNOSIS_SHA256, "runner_scope_sha256": SCOPE_SHA256,
          "expected": expected, "expected_windows": expected_windows,
          "proof_sha256": {path.relative_to(HERE).as_posix(): sha(path) for path in paths},
          "phase_acceptance": False, "complete_runtime_source_or_entry_authority": False}
out = HERE / "runtime-clock-hooks-root-evidence.json"
with out.open("x", encoding="utf-8", newline="\n") as stream:
    json.dump(result, stream, indent=2)
    stream.write("\n")
print(json.dumps({"path": str(out), "sha256": sha(out), "linux": len(li), "windows": len(wi)}))
