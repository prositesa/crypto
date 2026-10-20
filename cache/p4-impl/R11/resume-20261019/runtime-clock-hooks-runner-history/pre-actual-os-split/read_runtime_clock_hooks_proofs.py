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
scope = read(HERE / "runtime-clock-hooks-runner-scope.json")
expected = read(HERE / "runtime-clock-hooks-linux-pins.json")
canonical = read(HERE / "runtime-clock-hooks-canonical-freeze.json")
assert len(expected) == 92 and len(canonical) == 926
prod, aux = scope["production"], scope["auxiliary"]
assert len(prod) == 17 and len(aux) == 5
lr, lp = read(linux / "receipt.json"), read(linux / "imports.json")
wr, wp, wc = (read(windows / name) for name in ("receipt.json", "identity.json", "collection.json"))
assert lr["focused_acceptance"] is True and lr["phase_acceptance"] is False
assert lr["error"] is None and lr["result"]["complete"] is True
assert lr["expected"] == expected and lr["pins_file_unchanged"] is True
assert lr["hashes_before"] == lr["hashes_after"] == canonical and lr["files_unchanged"] is True
assert lr["watched_count"] == 926
assert all(sha(ROOT / path) == digest for path, digest in canonical.items())
assert all(canonical[path] == digest for path, digest in expected.items())
assert lp["source_hashes_after"] == expected and lp["pytest_exit"] == 0
assert lp["python"].startswith("3.14.8 ") and lp["platform"] == "linux"
assert (lp["uid"], lp["gid"]) == (1000, 1000)
assert lp["executable"] == "/opt/venv/bin/python"
assert lp["pycache_prefix"] == "/tmp/runtime-clock-hooks-pycache"
gate = dict(max_examples=500, derandomize=True, database_none=True, deadline_none=True)
assert lp["hypothesis"] == wp["hypothesis"] == wc["hypothesis"] == gate
for key, origins in (("production", prod), ("auxiliary", aux)):
    assert set(lp[key]) == set(wp[key]) == set(wc[key]) == set(origins)
    for module, path in origins.items():
        assert lp[key][module] == {"path": "/repo/" + path, "sha256": expected[path]}
        for proof in (wp, wc):
            actual = proof[key][module]
            assert Path(actual["path"]) == ROOT / path and actual["sha256"] == expected[path]
win_modules = set(scope["test_modules"])
arch = set(scope["linux_architecture"])
linux_modules = win_modules | {node.split("::")[0] for node in arch}
assert len(win_modules) == 68 and len(linux_modules) == 70
assert set(lp["test_modules"]) == linux_modules
assert set(wp["test_modules"]) == set(wc["test_modules"]) == win_modules
for path, actual in lp["test_modules"].items():
    assert actual == {"path": "/repo/" + path, "sha256": expected[path]}
for proof in (wp, wc):
    for path, actual in proof["test_modules"].items():
        assert Path(actual["path"]) == ROOT / path and actual["sha256"] == expected[path]
li, wi = cases(linux / "tests.xml"), cases(windows / "tests.xml")
assert li == set(lp["collected"]) == set(lr["result"]["collected_nodeids"])
assert len(li) == len(lp["collected"])
assert wi == set(wp["collected"]) == set(wc["collected"])
assert len(wi) == len(wp["collected"]) == len(wc["collected"])
excluded = scope["linux_expected_deselection"]
assert len(excluded) == 1 and excluded[0] in wi
assert lp["deselected"] == lr["expected_deselection"] == excluded
assert wp["deselected"] == wc["deselected"] == []
assert wr["expected_deselection"] is None
assert li == (wi - set(excluded)) | arch and wi.isdisjoint(arch)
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
wanted = {path: digest for path, digest in expected.items()
          if path in prod.values() or path in aux.values() or path in win_modules}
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
result = {"utc": datetime.now(UTC).isoformat(),
          "scope": "Actual adapter/ClockSync/Hub/admin clock-hook migration affected legs; no all-source/finalENTRY/fullR11 acceptance",
          "linux": {"folder": linux.name, "tests": len(li), "by_module": dict(Counter(node.split("::")[0] for node in li)),
                    "all926_before_after_current_exact": True, "production_origins": 17, "actual_auxiliary_origins": 5,
                    "collected_module_origins": 70, "owned_container": container,
                    "actual_raw_cleanup_verified": True, "actual_deselections": excluded},
          "windows": {"folder": windows.name, "tests": len(wi), "production_origins": 17,
                      "actual_auxiliary_origins": 5, "collected_module_origins": 68,
                      "command_exit0": True, "actual_deselections": []},
          "node_set_relationship": "Linux = Windows MINUS exact1 Windows-native-API node PLUS exact5architecture, no skips/errors/failures credited",
          "expected": expected, "proof_sha256": {path.relative_to(HERE).as_posix(): sha(path) for path in paths},
          "phase_acceptance": False, "complete_runtime_source_or_entry_authority": False}
out = HERE / "runtime-clock-hooks-root-evidence.json"
with out.open("x", encoding="utf-8", newline="\n") as stream:
    json.dump(result, stream, indent=2)
    stream.write("\n")
print(json.dumps({"path": str(out), "sha256": sha(out), "linux": len(li), "windows": len(wi)}))
