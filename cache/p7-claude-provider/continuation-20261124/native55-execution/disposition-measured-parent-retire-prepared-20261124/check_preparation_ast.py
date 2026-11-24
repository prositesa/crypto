"""Development-only stdlib AST/byte proof, no driver import or execution."""
import ast
import datetime
import hashlib
import json
from pathlib import Path

area = Path(__file__).resolve().parent
driver = area / "run_retire.py"
raw = driver.read_bytes()
tree = ast.parse(raw, filename=str(driver))
constants = {}
for node in tree.body:
    if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
        try:
            constants[node.targets[0].id] = ast.literal_eval(node.value)
        except (ValueError, TypeError):
            pass
assert "HEAD" not in constants
assert constants["BASE"] == "cc65b761f283a0f2f3a05a7db52199abe2ef1ab7"
assert constants["HELPER_SHA"] == "4d6860330ff4eb56da5117f3a04ffe1422fe1102d419ba2052478646e6f34e41"
assert constants["NATIVE_SHA"] == "b31f9eb465edf229750b596bfd47c83ff3fa34f4e563447444f29e2d012740f4"
calls = [node for node in ast.walk(tree) if isinstance(node, ast.Call)]
assert not any(isinstance(node.func, ast.Attribute) and node.func.attr in
               {"unlink", "rmdir", "rmtree", "kill", "terminate", "Popen", "ls_remote"}
               for node in calls)
for name in ("run_receipted", "cleanup", "archive_logs", "parse_ack", "verify_delivery"):
    assert len([node for node in calls if isinstance(node.func, ast.Attribute)
                and node.func.attr == name]) == 1
for name in ("delivery.json", "evidence", "RETIREMENT_SOURCE.json", "RETIREMENT_RESULT.json"):
    assert not (area / name).exists()
old = area.parent / "disposition-central-clock-retire-prepared-20261124/run_retire.py"
assert hashlib.sha256(old.read_bytes()).hexdigest() == "311c99c63241233a797d201ea3c7638c9d90030db04713975b650ead519e7edc"
proof = {
    "format": "p7.measured-parent-retirement-preparation-static.v1",
    "recorded_at_utc": datetime.datetime.now(datetime.UTC).isoformat(),
    "driver": str(driver), "driver_sha256": hashlib.sha256(raw).hexdigest(),
    "driver_AST": "PASS_NO_DRIVER_EXECUTION_OR_IMPORT",
    "head_binding": "ONLY_ACTUAL_FUTURE_ADOPTED_QUALIFIED_NEW_CENSUS_DELIVERY_NO_PLACEHOLDER",
    "base": constants["BASE"], "helper_sha256": constants["HELPER_SHA"],
    "native_program_sha256": constants["NATIVE_SHA"],
    "prior_clock_review_sha256": constants["CLOCK_REVIEW_SHA"],
    "qualify_and_receipt_pins": constants["WORKFLOW_FIXED"],
    "pregate": "ACTUAL_INSTALLED_DELIVERY_PIN_JOINED_TO_NEW_ACTUAL_TOOL_REVIEW_CONTROLS_NOT_CANDIDATE_ASSUMPTION",
    "old311c_driver_byteheld": True,
    "README_sha256": hashlib.sha256((area / "README.txt").read_bytes()).hexdigest(),
    "static_checker_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
    "runtime_delivery_present": False, "root_ack_created": False,
    "runtime": "UNRUN", "SSH": "UNRUN", "cleanup": "UNRUN",
    "native_case_accepted": False, "phase_accepted": False,
}
(area / "PREPARATION_STATIC.json").write_text(
    json.dumps(proof, indent=2) + "\n", encoding="utf-8", newline="\n")
print(json.dumps(proof, indent=2))
