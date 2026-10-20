"""Read three actual packets without relabeling either original full leg GREEN."""
import ast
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
SCOPE_HASH = "724e3e866daea0e455fe6ad7698181df135f7d8bd7db2de5da6efc696b175c75"
OS_HASH = "f0e22995e994a1041b7ca3c79679b44794b0d50c2c9f3488e816e1089d2fc253"
CA_HASH = "4a5a906f373e25ec788a79d4c69cdf36f9125dd6adbab592ccb84b161c8e8941"
IMPORT_HASH = "d31e2e34554caa9e1fc1f2710d765d6443d0f8d3728fe01946860c316f98229f"
CANONICAL_HASH = "74aace33498255e918e5df2479625c067cedd39df99a0780b3ed59ec1e526cec"
SITE_HASH = "df0b3221da299e9908eb6bc3fda0fa69af4a221446201a4648c5ef54e14fa5af"
TARGET_HELPER_HASH = "e42af7335ead778f08f3194b36c97b913acd6be957ef34dd1793ad362de074bc"
VAULT_NODE = "tests/unit/ctl/test_real_wiring.py::test_the_key_check_never_reads_the_blob_of_the_private_key_on_the_windows_vault"
ENTRY_MODULE = "tests/unit/ctl/test_market_entry.py"
TARGET = "tests/unit/marketdata/test_hub_startup.py::test_the_hub_needs_no_ctl_code_to_run"
SITE_DESTINATION = "/opt/venv/lib/python3.14/site-packages/r11-clock-hooks-project.pth"
GATE = dict(max_examples=500, derandomize=True, database_none=True, deadline_none=True)
proof_paths = []


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    proof_paths.append(path)
    return json.loads(path.read_bytes())


def pinned(name, digest):
    path = HERE / name
    assert sha(path) == digest, name
    return read(path)


def xml_rows(path):
    proof_paths.append(path)
    tree = ET.parse(path)
    result = {}
    for row in tree.iter("testcase"):
        node = row.attrib["classname"].replace(".", "/") + ".py::" + row.attrib["name"]
        assert node not in result
        assert row.find("error") is None and row.find("skipped") is None
        failures = row.findall("failure")
        assert len(failures) <= 1
        result[node] = failures[0] if failures else None
    assert result
    return result


def unique(values):
    assert len(values) == len(set(values))
    return set(values)


def child_source(helper):
    tree = ast.parse(helper.read_bytes())
    assignments = [node for node in ast.walk(tree) if isinstance(node, ast.Assign)
                   and any(isinstance(t, ast.Name) and t.id == "child" for t in node.targets)]
    assert len(assignments) == 1
    return ast.literal_eval(assignments[0].value)


def check_origins(proof, prod, aux, modules, expected, prefix):
    assert set(proof["production"]) == set(prod)
    assert set(proof["auxiliary"]) == set(aux)
    assert set(proof["test_modules"]) == modules
    for key, items in (("production", prod), ("auxiliary", aux)):
        for module, path in items.items():
            actual = proof[key][module]
            assert Path(actual["path"]) == prefix / path
            assert actual["sha256"] == expected[path]
    for path, actual in proof["test_modules"].items():
        assert Path(actual["path"]) == prefix / path
        assert actual["sha256"] == expected[path]
    assert proof["hypothesis"] == GATE


def check_linux_packet(folder, receipt, proof, expected, expected_exit):
    assert receipt["error"] is None and receipt["phase_acceptance"] is False
    assert receipt["expected"] == expected and receipt["pins_file_unchanged"] is True
    assert receipt["hashes_before"] == receipt["hashes_after"] == canonical
    assert receipt["watched_count"] == 926 and receipt["files_unchanged"] is True
    assert proof["source_hashes_after"] == expected and proof["pytest_exit"] == expected_exit
    assert proof["python"].startswith("3.14.8 ") and proof["platform"] == "linux"
    assert (proof["uid"], proof["gid"]) == (1000, 1000)
    assert proof["executable"] == "/opt/venv/bin/python"
    assert proof["pycache_prefix"] == "/tmp/runtime-clock-hooks-pycache"
    assert receipt["result"]["exit"] == expected_exit


def check_container(folder, receipt, helper, prefix, label, expected_exit, site=None):
    container = receipt["result"]["container_id"]
    assert len(container) == 64 and all(c in "0123456789abcdef" for c in container)
    assert folder.name.startswith(prefix)
    owner = folder.name.removeprefix(prefix)
    raw = read(folder / ("cleanup-inspect-" + container[:12] + ".json"))
    assert raw["command"] == ["docker", "inspect", container] and raw["exit"] == 0
    inspected = json.loads(raw["stdout"])
    assert len(inspected) == 1
    actual = inspected[0]
    assert actual["Id"] == container and actual["Image"] == IMAGE
    assert actual["Config"]["Labels"][label] == owner
    assert actual["Config"]["User"] == "1000:1000"
    assert actual["Config"]["WorkingDir"] == "/repo"
    assert actual["HostConfig"]["NetworkMode"] == "none"
    assert actual["HostConfig"]["Tmpfs"] == {"/tmp": "rw,mode=1777", "/repo/.cache": "rw,mode=1777"}
    mounts = {row["Destination"]: row for row in actual["Mounts"]}
    assert len(mounts) == len(actual["Mounts"])
    assert set(mounts) == ({"/repo", "/evidence", SITE_DESTINATION} if site else {"/repo", "/evidence"})
    for destination, source, writable in (("/repo", ROOT, False), ("/evidence", folder, True)):
        assert mounts[destination]["Type"] == "bind"
        assert Path(mounts[destination]["Source"]).resolve() == source
        assert mounts[destination]["RW"] is writable
    if site:
        mount = mounts[SITE_DESTINATION]
        assert mount["Type"] == "bind" and mount["RW"] is False
        assert Path(mount["Source"]).resolve() == site
    request = read(folder / "request.json")
    command = request["command"]
    assert command.count(IMAGE) == 1
    assert actual["Config"]["Cmd"] == command[command.index(IMAGE) + 1:]
    actual_code = actual["Config"]["Cmd"]
    assert actual_code.count("-c") == 1
    assert actual_code[actual_code.index("-c") + 1] == child_source(helper)
    state = actual["State"]
    assert state["Status"] == "exited" and state["Running"] is False and state["Pid"] == 0
    assert state["ExitCode"] == expected_exit and state["OOMKilled"] is False
    cleanup = receipt["result"]["cleanup"]
    assert cleanup["exit"] == 0 and cleanup["command"] == ["docker", "rm", "-f", container]
    assert cleanup["stdout"].strip() == container
    return container


assert len(sys.argv) == 4, "supply original Linux, original Windows, targeted Linux folders"
linux, windows, targeted = (Path(name).resolve(strict=True) for name in sys.argv[1:])
assert linux.parent == windows.parent == targeted.parent == HERE
scope = pinned("runtime-clock-hooks-runner-scope.json", SCOPE_HASH)
os_diagnosis = pinned("runtime-clock-hooks-os-scope-diagnosis.json", OS_HASH)
ca = pinned("runtime-clock-hooks-windows-ca-diagnosis.json", CA_HASH)
imp = pinned("runtime-clock-hooks-linux-isolated-import-diagnosis.json", IMPORT_HASH)
canonical = pinned("runtime-clock-hooks-canonical-freeze.json", CANONICAL_HASH)
assert len(canonical) == 926
assert all(sha(ROOT / path) == digest for path, digest in canonical.items())
assert linux == (ROOT / imp["folder"]).resolve()
assert windows == (ROOT / ca["folder"]).resolve()
assert imp["failed_nodeid"] == TARGET
assert scope["os_diagnosis_sha256"] == OS_HASH
assert scope["explicit_unverified_debt"] == os_diagnosis["explicit_unverified_debt"]
for folder, diagnosis in ((linux, imp), (windows, ca)):
    for name, digest in diagnosis["raw_sha256"].items():
        path = folder / name
        assert sha(path) == digest
        proof_paths.append(path)
expected = read(HERE / scope["linux_pins_file"])
expected_windows = read(HERE / scope["windows_pins_file"])
expected_target = read(HERE / "runtime-clock-hooks-import-recheck-pins.json")
assert (len(expected), len(expected_windows), len(expected_target)) == (91, 68, 20)
for mapping in (expected, expected_windows, expected_target):
    assert all(canonical[path] == digest for path, digest in mapping.items())
prod, win_prod, aux = scope["production"], scope["windows_production"], scope["auxiliary"]
target_aux = {name: path for name, path in aux.items() if name in {
    "tests.unit.marketdata.hubrig", "tests.unit.marketdata.owned_clock_support"}}
assert (len(prod), len(win_prod), len(aux), len(target_aux)) == (17, 15, 5, 2)
win_modules, linux_selected = set(scope["windows_test_modules"]), set(scope["test_modules"])
arch = set(scope["linux_architecture"])
assert len(win_modules) == 48 and len(linux_selected) == 67 and len(arch) == 5
assert win_modules == set(os_diagnosis["exact_proposed_windows"]["test_modules"])
assert linux_selected == set(os_diagnosis["exact_proposed_linux"]["test_modules"])
assert prod == os_diagnosis["exact_proposed_linux"]["production"]
assert win_prod == os_diagnosis["exact_proposed_windows"]["production"]
assert aux == os_diagnosis["exact_proposed_linux"]["auxiliary"] == os_diagnosis["exact_proposed_windows"]["auxiliary"]
assert win_modules < linux_selected and len(linux_selected - win_modules) == 19
assert ENTRY_MODULE not in linux_selected | win_modules
linux_modules = linux_selected | {node.split("::")[0] for node in arch}
assert len(linux_modules) == 69
assert set(expected) == set(prod.values()) | set(aux.values()) | linux_modules
assert set(expected_windows) == set(win_prod.values()) | set(aux.values()) | win_modules
assert set(expected_target) == set(prod.values()) | set(target_aux.values()) | {TARGET.split("::")[0]}
helpers = {"linux": HERE / "check_runtime_clock_hooks_linux.py",
           "windows": HERE / "check_runtime_clock_hooks_windows.py",
           "targeted": HERE / "check_runtime_clock_hooks_import_linux.py"}
assert sha(helpers["targeted"]) == TARGET_HELPER_HASH
lr, lp = read(linux / "receipt.json"), read(linux / "imports.json")
wr, wp, wc = (read(windows / name) for name in ("receipt.json", "identity.json", "collection.json"))
tr, tp = read(targeted / "receipt.json"), read(targeted / "imports.json")
for name, receipt in (("linux", lr), ("windows", wr)):
    assert receipt["helper_sha256"] == scope["outputs"][helpers[name].name]["sha256"] == sha(helpers[name])
assert tr["helper_sha256"] == TARGET_HELPER_HASH
assert lr["pins_file_sha256"] == sha(HERE / scope["linux_pins_file"])
assert wr["pins_sha256"] == sha(HERE / scope["windows_pins_file"])
assert tr["pins_file_sha256"] == sha(HERE / "runtime-clock-hooks-import-recheck-pins.json")
check_linux_packet(linux, lr, lp, expected, 1)
check_linux_packet(targeted, tr, tp, expected_target, 0)
check_origins(lp, prod, aux, linux_modules, expected, Path("/repo"))
check_origins(tp, prod, target_aux, {TARGET.split("::")[0]}, expected_target, Path("/repo"))
check_origins(wp, win_prod, aux, win_modules, expected_windows, ROOT)
check_origins(wc, win_prod, aux, win_modules, expected_windows, ROOT)
assert wr["before"] == wr["after"] == wp["source_hashes_after"] == expected_windows
assert wr["unchanged"] is True and wr["passed"] is False and wr["exit"] == 1
assert wr["identities_complete"] is False and "error" not in wr and "proof_error" not in wr
assert wp["pytest_exit"] == 1 and wp["python"].startswith("3.14.6 ") and wp["platform"] == "win32"
assert wp["dont_write_bytecode"] is True and Path(wp["pycache_prefix"]) == windows / "fresh-cache"
assert Path(wp["executable"]).resolve() == (ROOT / ".venv/Scripts/python.exe").resolve()
assert (windows / "child.py").read_text(encoding="utf-8") == child_source(helpers["windows"])
assert lr["focused_acceptance"] is False and lr["result"]["complete"] is False
assert tr["focused_acceptance"] is True and tr["result"]["complete"] is True
assert lr["tests"] == scope["test_modules"] + scope["linux_architecture"]
assert tr["tests"] == [TARGET]
excluded = scope["linux_expected_deselection"]
assert excluded == [VAULT_NODE]
assert lp["deselected"] == lr["expected_deselection"] == excluded
assert wp["deselected"] == wc["deselected"] == [] and wr["expected_deselection"] is None
assert tp["deselected"] == tr["expected_deselection"] == []
lrows, wrows, trows = (xml_rows(folder / "tests.xml") for folder in (linux, windows, targeted))
li, wi, ti = set(lrows), set(wrows), set(trows)
assert len(li) == 3460 and len(wi) == 2862 and ti == {TARGET}
assert li == unique(lp["collected"]) == unique(lr["result"]["collected_nodeids"])
assert wi == unique(wp["collected"]) == unique(wc["collected"])
assert ti == unique(tp["collected"]) == unique(tr["result"]["collected_nodeids"])
lfail = {node for node, error in lrows.items() if error is not None}
wfail = {node for node, error in wrows.items() if error is not None}
tfail = {node for node, error in trows.items() if error is not None}
lpass, wpass, tpass = li - lfail, wi - wfail, ti - tfail
assert lfail == {TARGET} and not tfail
assert len(lpass) == 3459 and len(wpass) == 2779 and len(wfail) == 83
assert lr["result"]["junit_counts"] == dict(tests=3460, failures=1, errors=0, skipped=0)
assert wr["counts"] == dict(tests=2862, failures=83, errors=0, skipped=0)
assert tr["result"]["junit_counts"] == dict(tests=1, failures=0, errors=0, skipped=0)
assert lrows[TARGET].attrib["message"] == imp["failure"]["message"]
assert hashlib.sha256((lrows[TARGET].text or "").encode()).hexdigest() == imp["failure"]["traceback_sha256"]
assert wfail == set(ca["failed_nodeids"])
ca_rows = {row["nodeid"]: row for row in ca["per_failed_node"]}
assert set(ca_rows) == wfail
for node in wfail:
    error = wrows[node]
    assert error.attrib["message"] == ca["strict_common_cause"]["message"]
    assert hashlib.sha256((error.text or "").encode()).hexdigest() == ca_rows[node]["traceback_sha256"]
assert wfail <= lpass and len(wfail & lpass) == 83
assert TARGET in wpass
assert (lpass | tpass) == li and lpass.isdisjoint(tpass)
assert VAULT_NODE not in li | wi | ti
assert wi == {node for node in li if node.split("::")[0] in win_modules}
assert arch <= li and wi.isdisjoint(arch)
assert {node for node in li if node.split("::")[0] in {item.split("::")[0] for item in arch}} == arch
for os_name in ("windows", "linux"):
    prior = os_diagnosis["actual_failed_attempts"][os_name]
    folder = (ROOT / prior["folder"]).resolve(strict=True)
    assert folder.parent == HERE
    raw_hashes = prior["raw_sha256"] if os_name == "windows" else prior["raw_hashes"]
    for name, digest in raw_hashes.items():
        path = folder / name
        assert sha(path) == digest
        proof_paths.append(path)
    if os_name == "windows":
        assert prior["pytest_collected"] == prior["per_node_pass_credit"] == 0
        assert not (folder / "tests.xml").exists()
    else:
        first = read(folder / "imports.json")
        assert first["pytest_exit"] == 3 and first["deselected"] == excluded
        assert li == unique(first["collected"]) and len(first["collected"]) == 3460
site = HERE / "runtime-clock-hooks-project-source.pth"
assert site.is_file() and not site.is_symlink() and not site.is_junction()
assert site.read_bytes() == b"/repo/src\n" and sha(site) == SITE_HASH
assert Path(tr["site_path_file"]).resolve() == site and tr["site_path_sha256"] == SITE_HASH
assert tr["site_file_unchanged"] is True
containers = {
    "linux": check_container(linux, lr, helpers["linux"], "runtime-clock-hooks-linux-",
                             "crypto.p4.runtime-clock-hooks.owner", 1),
    "targeted": check_container(targeted, tr, helpers["targeted"], "runtime-clock-hooks-import-recheck-linux-",
                                "crypto.p4.clock-hooks-import-recheck.owner", 0, site),
}
for folder in (linux, targeted):
    for name in ("run.log", "container.json"):
        proof_paths.append(folder / name)
for name in ("stdout.txt", "stderr.txt", "child.py"):
    proof_paths.append(windows / name)
proof_paths += list(helpers.values()) + [site]
assert all(sha(ROOT / path) == digest for path, digest in canonical.items())
result = {
    "utc": datetime.now(UTC).isoformat(),
    "scope": "Actual bounded clock-hook evidence union; originals remain RED, no full R11 or ENTRY/source authority",
    "linux": {"folder": linux.name, "tests": 3460, "actual_passed": 3459, "actual_failed": 1,
              "original_full_leg_status": "RED", "original_exit": 1, "original_focused_acceptance": False,
              "original_complete": False, "actual_errors": 0, "actual_skipped": 0,
              "all926_before_after_current_exact": True, "production_origins": 17, "actual_auxiliary_origins": 5,
              "collected_module_origins": 69, "actual_deselections": excluded,
              "owned_container": containers["linux"], "actual_raw_cleanup_verified": True},
    "windows": {"folder": windows.name, "tests": 2862, "actual_passed": 2779, "actual_failed": 83,
                "original_full_leg_status": "RED", "original_exit": 1, "original_passed_flag": False,
                "original_identities_complete_flag": False, "actual_errors": 0, "actual_skipped": 0,
                "production_origins": 15, "actual_auxiliary_origins": 5, "collected_module_origins": 48,
                "actual_deselections": [], "known_ca_failure_ids": sorted(wfail),
                "windows_pass_credit_for_83_failures": 0, "all83_exact_ids_actual_pass_in_original_linux": True},
    "linux_recheck": {"folder": targeted.name, "tests": 1, "passed": 1, "actual_passed": 1, "actual_failed": 0,
                      "target": TARGET, "actual_exit": 0, "actual_complete": True, "production_origins": 17,
                      "actual_auxiliary_origins": 2, "collected_module_origins": 1,
                      "readonly_site_path_sha256": SITE_HASH, "site_file_unchanged": True,
                      "owned_container": containers["targeted"], "actual_raw_cleanup_verified": True},
    "unique_linux_successful_nodes": len(lpass | tpass),
    "original_linux_3459_not_repeated": True,
    "original_windows_2779_not_repeated": True,
    "node_set_relationship": "Original Linux3460 IDs equal first actual collection; Windows2862 equals Linux restricted48. Linux3459 successful rows plus exact targeted1 PASS cover3460 unique Linux IDs; original LinuxRED is unchanged. Every83 WindowsCA failure separately passes in originalLinux, not Windows.",
    "original_collection_failed_attempts_pass_credit": 0,
    "unverified_os_debt": os_diagnosis["explicit_unverified_debt"],
    "expected": expected, "expected_windows": expected_windows, "expected_targeted": expected_target,
    "proof_sha256": {path.relative_to(HERE).as_posix(): sha(path) for path in dict.fromkeys(proof_paths)},
    "phase_acceptance": False,
    "complete_runtime_source_or_entry_authority": False,
}
out = HERE / "runtime-clock-hooks-root-evidence.json"
with out.open("x", encoding="utf-8", newline="\n") as stream:
    json.dump(result, stream, indent=2)
    stream.write("\n")
print(json.dumps({"path": str(out), "sha256": sha(out), "linux_original_passed": 3459,
                  "windows_original_passed": 2779, "windows_original_failed": 83,
                  "linux_targeted_passed": 1, "unique_linux_successful_nodes": 3460}))
