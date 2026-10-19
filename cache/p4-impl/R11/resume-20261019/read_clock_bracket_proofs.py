"""Read actual bracket XML/JSON/bytes independently; never imports product or runs tests."""
import argparse
from collections import Counter
from datetime import UTC, datetime
import hashlib
import json
from pathlib import Path
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent
IMAGE = "sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba"


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def cases(path):
    tree = ET.parse(path)
    rows = list(tree.iter("testcase"))
    assert not any(tree.findall(".//" + tag) for tag in ("error", "failure", "skipped"))
    ids = [row.attrib["classname"].replace(".", "/") + ".py::" + row.attrib["name"]
           for row in rows]
    assert ids and len(ids) == len(set(ids))
    return set(ids)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--linux", required=True)
    parser.add_argument("--windows", required=True)
    args = parser.parse_args()
    linux = Path(args.linux).resolve(strict=True)
    windows = Path(args.windows).resolve(strict=True)
    assert linux.parent == windows.parent == HERE
    expected = read(HERE / "clock-bracket-linux-pins.json")
    lr = read(linux / "receipt.json")
    lp = read(linux / "imports.json")
    wr = read(windows / "receipt.json")
    wp = read(windows / "identity.json")
    wc = read(windows / "collection.json")
    assert lr["focused_acceptance"] is True and lr["phase_acceptance"] is False
    assert lr["error"] is None and lr["result"]["complete"] is True
    assert lr["expected"] == expected and lr["pins_file_unchanged"] is True
    assert lr["hashes_before"] == lr["hashes_after"] and lr["watched_count"] == 911
    assert len(lr["hashes_after"]) == 911
    assert all(sha((ROOT / name).read_bytes()) == digest for name, digest in lr["hashes_after"].items())
    assert all(lr["hashes_after"][name] == digest for name, digest in expected.items())
    assert lp["source_hashes_after"] == expected and lp["pytest_exit"] == 0
    assert lp["python"].startswith("3.14.8 ") and lp["platform"] == "linux"
    assert (lp["uid"], lp["gid"]) == (1000, 1000)
    assert lp["executable"] == "/opt/venv/bin/python"
    assert lp["pycache_prefix"] == "/tmp/clock-bracket-pycache"
    assert lp["hypothesis"] == dict(max_examples=500, derandomize=True,
                                    database_none=True, deadline_none=True)
    assert set(lp["production"]) == {"trader_domain.clock"}
    origins = {"src/trader_domain/clock.py": lp["production"]["trader_domain.clock"]}
    origins.update(lp["test_modules"])
    assert set(origins) == set(expected)
    for name, origin in origins.items():
        assert origin == {"path": "/repo/" + name, "sha256": expected[name]}
    linux_ids, windows_ids = cases(linux / "tests.xml"), cases(windows / "tests.xml")
    assert linux_ids == set(lp["collected"]) == set(lr["result"]["collected_nodeids"])
    assert len(linux_ids) == len(lp["collected"])
    container = lr["result"]["container_id"]
    cleanup = read(linux / ("cleanup-inspect-" + container[:12] + ".json"))
    assert cleanup["exit"] == 0
    inspected = json.loads(cleanup["stdout"])
    assert len(inspected) == 1
    inspected = inspected[0]
    assert inspected["Id"] == container and inspected["Image"] == IMAGE
    assert inspected["Config"]["Labels"]["crypto.p4.clock-bracket.owner"] == linux.name.removeprefix("clock-bracket-linux-")
    assert inspected["Config"]["User"] == "1000:1000"
    assert inspected["HostConfig"]["NetworkMode"] == "none"
    mounts = {row["Destination"]: row for row in inspected["Mounts"]}
    assert mounts["/repo"]["RW"] is False and mounts["/evidence"]["RW"] is True
    assert inspected["State"]["ExitCode"] == 0 and inspected["State"]["OOMKilled"] is False
    assert lr["result"]["cleanup"]["exit"] == lr["result"]["exit"] == 0
    assert lr["result"]["cleanup"]["command"] == ["docker", "rm", "-f", container]
    assert wr["passed"] is True and wr["exit"] == 0 and "error" not in wr and "proof_error" not in wr
    wanted = {name: expected[name] for name in ("src/trader_domain/clock.py",
              "tests/unit/clock/test_offset_bracket.py", "tests/unit/clock/test_offset_snapshot.py")}
    assert wr["before"] == wr["after"] == wp["source_hashes_after"] == wanted
    assert wp["python"].startswith("3.14.6 ") and wp["platform"] == "win32"
    assert wp["dont_write_bytecode"] is True and Path(wp["pycache_prefix"]) == windows / "fresh-cache"
    assert wp["hypothesis"] == wc["hypothesis"] == lp["hypothesis"]
    assert windows_ids == set(wp["collected"]) == set(wc["collected"])
    assert len(wp["collected"]) == len(wc["collected"]) == len(windows_ids)
    assert wp["pytest_exit"] == 0 and windows_ids < linux_ids
    for name, origin in wp["test_modules"].items():
        assert Path(origin["path"]) == ROOT / name and origin["sha256"] == wanted[name]
    expected_async = {"tests/unit/clock/test_offset_estimator.py::" + name for name in (
        "test_the_async_round_gives_the_same_answer_as_the_sync_round",
        "test_the_async_round_counts_failures_like_the_sync_round")}
    assert expected_async <= linux_ids
    result = {"utc": datetime.now(UTC).isoformat(), "scope": "Actual focused component evidence only, no phase acceptance",
              "linux": {"folder": linux.name, "tests": len(linux_ids),
                        "by_module": dict(Counter(node.split("::")[0] for node in linux_ids)),
                        "all911_before_after_current_exact": True, "all6_actual_origins_exact": True,
                        "owned_container": container, "actual_raw_cleanup_verified": True},
              "windows": {"folder": windows.name, "tests": len(windows_ids),
                          "by_module": dict(Counter(node.split("::")[0] for node in windows_ids)),
                          "all3_pins_current_exact": True, "command_exit0": True,
                          "no_deselection": True, "unique_fresh_paths": True},
              "exact_windows_subset_linux": True, "both_existing_async_controls_on_linux": True,
              "expected": expected, "proof_sha256": {
                  str(path.relative_to(HERE)).replace("\\", "/"): sha(path.read_bytes())
                  for path in (linux / "receipt.json", linux / "imports.json", linux / "tests.xml",
                               windows / "receipt.json", windows / "collection.json", windows / "identity.json",
                               windows / "tests.xml")},
              "phase_acceptance": False, "source_owner_or_entry_authority": False}
    output = HERE / "clock-bracket-root-evidence.json"
    with output.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(result, stream, indent=2); stream.write("\n")
    print(json.dumps({"path": str(output), "sha256": sha(output.read_bytes()),
                      "linux_tests": len(linux_ids), "windows_tests": len(windows_ids)}))


if __name__ == "__main__":
    main()
