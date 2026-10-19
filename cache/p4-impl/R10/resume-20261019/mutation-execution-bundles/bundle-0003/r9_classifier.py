from __future__ import annotations
import hashlib,json
from pathlib import Path
import xml.etree.ElementTree as ET
def sha(data:bytes)->str:
    return hashlib.sha256(data).hexdigest()

def parse_junit(path: Path) -> dict:
    if not path.is_file():
        return {"junit_missing": True}
    root = ET.parse(path).getroot()
    cases, skipped, failures = [], [], []
    errors = 0
    for case in root.iter("testcase"):
        name = (case.get("classname", ""), case.get("name", ""))
        cases.append(name)
        if case.find("skipped") is not None:
            skipped.append(name)
        errors += len(case.findall("error"))
        for failure in case.findall("failure"):
            message = failure.get("message", "")
            failures.append({"case": name, "type": failure.get("type", ""),
                "message": message[:2000], "assertion_failure":
                message.startswith(("assert ", "AssertionError", "Failed: DID NOT RAISE"))
                or "AssertionError" in failure.get("type", "")})
    # Collection/setup errors may live outside testcase, depending on pytest version.
    errors = max(errors, sum(int(suite.get("errors", "0")) for suite in root.iter("testsuite")))
    return {"tests": len(cases), "failures": len(failures), "errors": errors,
        "skipped": len(skipped), "case_inventory_sha256": sha(json.dumps(sorted(cases)).encode()),
        "skipped_inventory_sha256": sha(json.dumps(sorted(skipped)).encode()),
        "failure_details": failures}


def classify(result: dict, baseline: dict | None) -> str:
    if result.get("exit") == "timeout" or result.get("junit_missing") or result.get("errors", 0):
        return "infrastructure_error"
    if baseline is not None and any(result.get(key) != baseline.get(key) for key in
            ("tests", "case_inventory_sha256", "skipped_inventory_sha256")):
        return "test_inventory_changed"
    if result.get("exit") == 0 and result.get("tests", 0) > 0 and not result.get("failures"):
        return "passed" if baseline is None else "survived"
    if result.get("exit") == 1 and result.get("failures", 0) > 0 and not result.get("errors"):
        if all(item["assertion_failure"] for item in result["failure_details"]):
            return "killed" if baseline is not None else "baseline_failed"
        return "runtime_failure"
    return "infrastructure_error"

