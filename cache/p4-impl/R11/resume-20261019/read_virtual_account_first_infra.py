"""Retain actual first collection infrastructure failures, without test credit."""
from datetime import UTC, datetime
import hashlib
import json
from pathlib import Path
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
FREEZE = HERE / "virtual-account-runtime-freeze-7c77c91bc12c4319a361ec024001788f"
FOLDERS = {
    "windows": HERE / "virtual-account-windows-41e655848ef34dc0bbb6f684d7148d40",
    "linux": HERE / "virtual-account-import-recheck-linux-50a80502f5594291abff6aa4d3cb0898",
}

def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()

freeze = json.loads((FREEZE / "receipt.json").read_bytes())
assert sha((FREEZE / "receipt.json").read_bytes()) == "6e2520d581a7dc93d865c3ac2ded57c857e986fadfd06f458d79237352ccd730"
expected = freeze["canonical_hashes_before"]
assert len(expected) == 940
rows = {}
proofs = {}
for leg, folder in FOLDERS.items():
    receipt = json.loads((folder / "receipt.json").read_bytes())
    identity_file = folder / ("identity.json" if leg == "windows" else "imports.json")
    identity = json.loads(identity_file.read_bytes())
    before = receipt["canonical_hashes_before" if leg == "windows" else "hashes_before"]
    after = receipt["canonical_hashes_after" if leg == "windows" else "hashes_after"]
    assert before == after == expected
    log = (folder / ("stdout.txt" if leg == "windows" else "run.log")).read_text(encoding="utf-8")
    assert "AssertionError: tests.unit.marketdata.hubrig" in log
    assert not (folder / "collection.json").exists()
    cases = list(ET.parse(folder / "tests.xml").iter("testcase"))
    assert len(cases) == 1 and cases[0].find("error") is not None
    assert identity["pytest_exit"] == 3
    assert identity["source_hashes_after"] == json.loads((FREEZE / f"{leg}-pins.json").read_bytes())
    assert len(set(identity["collected"])) == len(identity["collected"]) > 0
    row = {"status": "INFRA_COLLECTION_ASSERTION_NOT_PRODUCT_CASE_FAILURE",
           "collected_before_failed_auxiliary_check": len(identity["collected"]),
           "functional_tests_executed": 0, "junit_synthetic_errors": 1,
           "pytest_exit": 3, "identities_complete": False,
           "all940_before_after_exact": True,
           "cause": "unused tests.unit.marketdata.hubrig was incorrectly required already loaded"}
    if leg == "linux":
        container = json.loads((folder / "container.json").read_bytes())
        cleanup = container["cleanup"]
        assert cleanup["exit"] == 0 and cleanup["stdout"].strip() == container["container_id"]
        execution = cleanup["execution_proof"]
        assert all(execution[key] for key in ("command_matches", "mounts_match", "network_none", "user_matches_image", "working_directory", "tmpfs_matches", "stopped", "cleanup_exact_id"))
        assert execution["state"]["ExitCode"] == container["exit"] == 3
        row["owned_cleanup_exact"] = True
        row["actual_container_exit"] = 3
    rows[leg] = row
    for path in folder.iterdir():
        if path.is_file():
            proofs[path.relative_to(HERE).as_posix()] = sha(path.read_bytes())
current = {name: sha((ROOT / name).read_bytes()) for name in expected}
assert current == expected
report = {"utc": datetime.now(UTC).isoformat(), "status": "ROOT_READ_ACTUAL_FIRST_INFRA_NO_FUNCTIONAL_CASE_CREDIT",
          "first_freeze": {"path": str(FREEZE / "receipt.json"), "sha256": sha((FREEZE / "receipt.json").read_bytes())},
          "legs": rows, "all940_before_after_current_exact": True,
          "raw_proof_sha256": proofs, "product_test_edits": 0,
          "repair_scope": "Remove unused hubrig only from both actual-loaded AUX and selected external pins; retain all940/selector/child/source checks and every first INFRA packet.",
          "phase_acceptance": False, "router_deploy": False}
target = HERE / "virtual-account-first-infra-evidence.json"
with target.open("x", encoding="utf-8", newline="\n") as stream:
    json.dump(report, stream, indent=2)
    stream.write("\n")
print(json.dumps({"receipt": str(target), "sha256": sha(target.read_bytes()), "legs": rows}))
