"""Read retained actual runtime evidence; never run tests or alter product bytes."""
from datetime import UTC, datetime
import hashlib
import json
from pathlib import Path
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
FIRST = HERE / "market-source-runtime-freeze-2615af67de1243f49b993cf5438f5403"
FINAL = HERE / "market-source-repair-freeze-e7f85c95eb6a43b7b6abaed7a45b888c"
FOLDERS = {
    "first_windows": HERE / "market-source-values-windows-a990d15eed5d4e2ab3eb58b144294217",
    "first_linux": HERE / "market-source-values-import-recheck-linux-62a93cc48cd1433fa1fe921f629cbc5a",
    "repair_windows": HERE / "market-source-repair-windows-9132a8b953894fe6a8062cdfbe31a600",
    "repair_linux": HERE / "market-source-repair-import-recheck-linux-b3d2be443ff84ce5bd95ba2913e3382f",
}

def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()

def read(path: Path) -> dict:
    return json.loads(path.read_bytes())

def cases(folder: Path) -> dict[str, str]:
    result = {}
    for case in ET.parse(folder / "tests.xml").iter("testcase"):
        name = case.attrib["classname"].replace(".", "/") + ".py::" + case.attrib["name"]
        assert name not in result
        result[name] = next((x.tag for x in case if x.tag in {"failure", "error", "skipped"}), "passed")
    return result

first, final = read(FIRST / "receipt.json"), read(FINAL / "receipt.json")
receipts = {key: read(folder / "receipt.json") for key, folder in FOLDERS.items()}
actual = {key: cases(folder) for key, folder in FOLDERS.items()}
assert len(actual["first_windows"]) == 822 and len(actual["first_linux"]) == 2895
claim = read(HERE / "market-source-first-runtime-repair-claim/receipt.json")
failed = set(claim["actual_failure_ids"])
assert len(failed) == 4
for leg in ("windows", "linux"):
    old, new = actual["first_" + leg], actual["repair_" + leg]
    assert {key for key, value in old.items() if value != "passed"} == failed
    assert len(new) == 148 and set(new) <= set(old)
    assert all(value == "passed" for value in new.values()) and failed <= set(new)
    assert set(new) == {key for key in old if key.split("::")[0] in final["runtime_test_modules"]}
    original_claim_sha = claim[leg + "_receipt_sha256"]
    assert sha((FOLDERS["first_" + leg] / "receipt.json").read_bytes()) == original_claim_sha
assert set(actual["repair_windows"]) == set(actual["repair_linux"])
win, lin = receipts["repair_windows"], receipts["repair_linux"]
assert win["passed"] and win["identities_complete"] and win["pytest_success"]
assert win["before"] == win["after"] == read(FINAL / "windows-pins.json")
assert lin["focused_acceptance"] and lin["error"] is None
assert lin["watched_count"] == 933 and lin["files_unchanged"]
assert lin["hashes_before"] == lin["hashes_after"] == final["canonical_hashes_before"]
assert lin["site_file_unchanged"] and lin["pins_file_unchanged"]
assert lin["result"]["cleanup"]["exit"] == 0 and lin["result"]["exit"] == 0
assert lin["result"]["identities_complete"] and lin["result"]["complete"]
assert not lin["phase_acceptance"]
assert final["source_pins"] == first["source_pins"]
current = {name: sha((ROOT / name).read_bytes()) for name in final["canonical_hashes_before"]}
assert current == final["canonical_hashes_before"]
proofs = {}
for label, folder in FOLDERS.items():
    for name in ("receipt.json", "tests.xml", "imports.json", "collection.json", "identity.json", "run.log", "stdout.txt", "stderr.txt"):
        path = folder / name
        if path.is_file():
            proofs[path.relative_to(HERE).as_posix()] = sha(path.read_bytes())
report = {
    "utc": datetime.now(UTC).isoformat(),
    "status": "ROOT_READ_ACTUAL_FIRST_REDS_AND_REPAIRED_COMPONENT_COVERAGE",
    "proof_sha256": proofs,
    "first_windows": {"tests": 822, "passed": 818, "failed": 4, "deselected": 1, "retained_status": "RED"},
    "first_linux": {"tests": 2895, "passed": 2891, "failed": 4, "deselected": 0, "retained_status": "RED"},
    "repair_each_os": {"tests": 148, "passed": 148, "failed": 0, "error": 0, "skip": 0, "deselected": 0},
    "repaired_failure_ids": sorted(failed),
    "same_exact_148_ids_on_both_os": True,
    "joined_unique_covered": {"windows": 822, "linux": 2895},
    "joined_coverage_is_not_a_fresh_full_run": True,
    "final_freeze": {"path": str(FINAL / "receipt.json"), "sha256": sha((FINAL / "receipt.json").read_bytes())},
    "source15_exact_first_runtime": True,
    "all933_before_after_current_exact": True,
    "unchanged_outside_claim": 900,
    "linux_owned_cleanup_exit": 0,
    "phase_acceptance": False,
    "router_deploy": False,
    "limits": "Finite native market source prerequisite only; no all69 coverage, actual ENTRY, full temporal/prelude, durable restoration or full R11 gate/mutation acceptance.",
}
target = HERE / "market-source-root-runtime-evidence.json"
with target.open("x", encoding="utf-8") as stream:
    json.dump(report, stream, indent=2)
    stream.write("\n")
print(json.dumps({"receipt": str(target), "sha256": sha(target.read_bytes()), "joined_unique_covered": report["joined_unique_covered"], "phase_acceptance": False}))
