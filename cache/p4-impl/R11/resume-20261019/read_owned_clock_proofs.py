"""Read actual internal owned clock focused XML and raw identity evidence; no product imports."""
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
PRODUCTION = {'trader.risk.clock_source': 'src/trader/risk/clock_source.py', 'trader.risk.memory_store': 'src/trader/risk/memory_store.py'}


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


def main():
    linux, windows = (Path(name).resolve(strict=True) for name in sys.argv[1:])
    assert linux.parent == windows.parent == HERE
    expected = read(HERE / "owned-clock-linux-pins.json")
    assert len(expected) == 7
    lr, lp = read(linux / "receipt.json"), read(linux / "imports.json")
    wr, wp, wc = (read(windows / name) for name in (
        "receipt.json", "identity.json", "collection.json"))
    assert lr["focused_acceptance"] is True and lr["phase_acceptance"] is False
    assert lr["error"] is None and lr["result"]["complete"] is True
    assert lr["expected"] == expected and lr["pins_file_unchanged"] is True
    assert lr["hashes_before"] == lr["hashes_after"] and lr["files_unchanged"] is True
    assert lr["hashes_before"] == read(HERE / "owned-clock-canonical-freeze.json")
    assert lr["watched_count"] == len(lr["hashes_after"]) == 921
    assert all(sha(ROOT / path) == digest for path, digest in lr["hashes_after"].items())
    assert all(lr["hashes_after"][path] == digest for path, digest in expected.items())
    assert lp["source_hashes_after"] == expected and lp["pytest_exit"] == 0
    assert lp["python"].startswith("3.14.8 ") and lp["platform"] == "linux"
    assert (lp["uid"], lp["gid"]) == (1000, 1000)
    assert lp["executable"] == "/opt/venv/bin/python"
    assert lp["pycache_prefix"] == "/tmp/owned-clock-pycache"
    gate = dict(max_examples=500, derandomize=True, database_none=True, deadline_none=True)
    assert lp["hypothesis"] == wp["hypothesis"] == wc["hypothesis"] == gate
    assert set(lp["production"]) == set(wp["production"]) == set(PRODUCTION)
    for module, path in PRODUCTION.items():
        assert lp["production"][module] == {"path": "/repo/" + path, "sha256": expected[path]}
        actual = wp["production"][module]
        assert Path(actual["path"]) == ROOT / path and actual["sha256"] == expected[path]
    assert set(lp["test_modules"]) == set(expected) - set(PRODUCTION.values())
    for path, actual in lp["test_modules"].items():
        assert actual == {"path": "/repo/" + path, "sha256": expected[path]}
    assert set(wp["test_modules"]) == {'tests/unit/risk/test_cash_memory.py', 'tests/unit/risk/test_owned_clock_source.py', 'tests/unit/risk/test_memory_store.py', 'tests/unit/risk/test_memory_publication_capture.py'}
    for path, actual in wp["test_modules"].items():
        assert Path(actual["path"]) == ROOT / path and actual["sha256"] == expected[path]
    li, wi = cases(linux / "tests.xml"), cases(windows / "tests.xml")
    assert li == set(lp["collected"]) == set(lr["result"]["collected_nodeids"])
    assert len(li) == len(lp["collected"])
    assert wi == set(wp["collected"]) == set(wc["collected"])
    assert len(wi) == len(wp["collected"]) == len(wc["collected"])
    assert all(node.split("::")[0] in {'tests/unit/risk/test_cash_memory.py', 'tests/unit/risk/test_owned_clock_source.py', 'tests/unit/risk/test_memory_store.py', 'tests/unit/risk/test_memory_publication_capture.py'} for node in wi)
    architecture = {
        "tests/architecture/test_tripwires.py::test_no_host_clock_read_outside_the_clock_module",
        "tests/architecture/test_tripwires.py::test_step_1b_scope_law_holds_in_src",
        "tests/architecture/test_tripwires.py::test_no_import_time_side_effect_and_no_mutable_global_in_src",
    }
    debt = 'tests/unit/risk/test_memory_store.py::test_actual_minimal_exit_bypasses_entry_lease_and_nonterminating_hold_projection'
    assert wp["deselected"] == wc["deselected"] == [debt]
    assert lp["deselected"] == []
    assert wr["expected_deselection"] == debt
    assert debt not in wi and debt in li
    assert li == wi | {debt} | architecture and wi.isdisjoint(architecture)
    assert Counter(node.split("::")[0] for node in li)["tests/unit/risk/test_memory_store.py"] == 55
    assert Counter(node.split("::")[0] for node in wi)["tests/unit/risk/test_memory_store.py"] == 54
    for nodes in (li, wi):
        counts = Counter(node.split("::")[0] for node in nodes)
        assert counts["tests/unit/risk/test_cash_memory.py"] == 23
        assert counts["tests/unit/risk/test_memory_publication_capture.py"] == 18
    container = lr["result"]["container_id"]
    inspect_path = linux / ("cleanup-inspect-" + container[:12] + ".json")
    raw = read(inspect_path)
    assert raw["exit"] == 0
    inspected = json.loads(raw["stdout"])
    assert len(inspected) == 1
    actual = inspected[0]
    assert actual["Id"] == container and actual["Image"] == IMAGE
    assert actual["Config"]["Labels"]["crypto.p4.owned-clock.owner"] == linux.name.removeprefix("owned-clock-linux-")
    assert actual["Config"]["User"] == "1000:1000"
    assert actual["HostConfig"]["NetworkMode"] == "none"
    mounts = {row["Destination"]: row for row in actual["Mounts"]}
    assert mounts["/repo"]["RW"] is False and mounts["/evidence"]["RW"] is True
    assert actual["State"]["ExitCode"] == 0 and actual["State"]["OOMKilled"] is False
    assert lr["result"]["cleanup"]["exit"] == lr["result"]["exit"] == 0
    assert lr["result"]["cleanup"]["command"] == ["docker", "rm", "-f", container]
    assert wr["passed"] is True and wr["exit"] == 0
    assert "error" not in wr and "proof_error" not in wr
    wanted = {path: digest for path, digest in expected.items()
              if path in PRODUCTION.values() or path in {'tests/unit/risk/test_cash_memory.py', 'tests/unit/risk/test_owned_clock_source.py', 'tests/unit/risk/test_memory_store.py', 'tests/unit/risk/test_memory_publication_capture.py'}}
    assert wr["before"] == wr["after"] == wp["source_hashes_after"] == wanted
    assert wr["identities_complete"] and wr["unchanged"]
    assert wp["python"].startswith("3.14.6 ") and wp["platform"] == "win32"
    assert wp["dont_write_bytecode"] is True
    assert Path(wp["pycache_prefix"]) == windows / "fresh-cache"
    assert wp["pytest_exit"] == 0
    paths = [linux / name for name in ("receipt.json", "imports.json", "tests.xml", "container.json", "run.log")]
    paths += [inspect_path]
    paths += [windows / name for name in ("receipt.json", "identity.json", "collection.json", "tests.xml", "stdout.txt", "stderr.txt", "child.py")]
    result = {
        "utc": datetime.now(UTC).isoformat(),
        "scope": "Actual internal owned clock root and bound controller; no complete runtime source closure, ENTRY or full R11 acceptance",
        "linux": {"folder": linux.name, "tests": len(li),
                  "by_module": dict(Counter(node.split("::")[0] for node in li)),
                  "all921_before_after_current_exact": True, "all7_actual_origins_exact": True,
                  "owned_container": container, "actual_raw_cleanup_verified": True},
        "windows": {"folder": windows.name, "tests": len(wi),
                    "all6_actual_origins_and_pins_exact": True, "command_exit0": True,
                    "exact_known_infrastructure_deselection": debt, "unique_fresh_paths": True},
        "linux_equals_windows_selected_plus_exact_known_debt_and3_architecture": True,
        "expected": expected,
        "proof_sha256": {path.relative_to(HERE).as_posix(): sha(path) for path in paths},
        "phase_acceptance": False, "complete_runtime_source_or_entry_authority": False,
    }
    out = HERE / "owned-clock-root-evidence.json"
    with out.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(result, stream, indent=2); stream.write("\n")
    print(json.dumps({"path": str(out), "sha256": sha(out), "linux": len(li), "windows": len(wi)}))


if __name__ == "__main__":
    main()
