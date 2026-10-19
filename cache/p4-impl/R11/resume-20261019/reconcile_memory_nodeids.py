"""Reconcile actual focused JUnit cases with Linux collection and Windows repair runs."""
import argparse
import hashlib
import json
from pathlib import Path
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent


def meta(path):
    data = path.read_bytes()
    return {"path": path.relative_to(ROOT).as_posix(), "bytes": len(data),
            "sha256": hashlib.sha256(data).hexdigest()}


def rows(path):
    tree = ET.parse(path)
    result = {}
    for case in tree.findall(".//testcase"):
        key = case.attrib["classname"].replace(".", "/") + ".py::" + case.attrib["name"]
        if key in result:
            raise ValueError("duplicate JUnit node: " + key)
        status = "pass"
        for tag in ("failure", "error", "skipped"):
            if case.find(tag) is not None:
                status = tag
                break
        result[key] = status
    if not result:
        raise ValueError("empty JUnit file")
    return result


def checked(value):
    path = (ROOT / value).resolve(strict=True)
    if not path.is_relative_to(HERE) or path.is_symlink() or path.is_junction() or not path.is_file():
        raise ValueError("explicit regular R11 evidence input required")
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--linux", required=True)
    parser.add_argument("--windows-xml", action="append", required=True)
    args = parser.parse_args()
    folder = checked(args.linux + "/receipt.json").parent
    receipt = json.loads((folder / "receipt.json").read_bytes())
    imports = json.loads((folder / "imports.json").read_bytes())
    assert receipt["focused_acceptance"] and not receipt["phase_acceptance"]
    assert receipt["files_unchanged"] and receipt["watched_count"] == 904
    assert receipt["hashes_before"] == receipt["hashes_after"]
    collected = imports["collected"]
    assert len(collected) == len(set(collected))
    linux = rows(folder / "tests.xml")
    assert set(linux) == set(collected)
    assert set(linux.values()) == {"pass"}
    windows = {}
    history = []
    for name in args.windows_xml:
        path = checked(name)
        actual = rows(path)
        history.append({**meta(path), "nodes": actual})
        windows.update(actual)
    assert set(windows) == set(linux), {
        "windows_only": sorted(set(windows) - set(linux)),
        "linux_only": sorted(set(linux) - set(windows)),
    }
    assert set(windows.values()) == {"pass"}
    result = {"scope": "actual exact case sets; Windows union of initial and justified affected-only repairs; no second full Windows run or phase acceptance",
              "linux_evidence": [meta(folder / name) for name in ("receipt.json", "imports.json", "tests.xml")],
              "linux_collection_equals_junit": True,
              "windows_latest_per_node_equals_linux": True,
              "unique_passed": len(linux), "windows_ordered_runs": history,
              "linux_nodes": linux}
    target = folder / "nodeid-reconciliation.json"
    with target.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(result, stream, indent=2)
        stream.write("\n")
    print(json.dumps({"receipt": str(target), "exact_nodes": len(linux)}))


if __name__ == "__main__":
    main()
