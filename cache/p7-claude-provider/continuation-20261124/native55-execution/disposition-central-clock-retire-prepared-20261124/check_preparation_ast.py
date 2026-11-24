"""Development-only stdlib AST/byte proof. Does not import or execute the driver."""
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
assert constants["HEAD"] == "cc65b761f283a0f2f3a05a7db52199abe2ef1ab7"
assert constants["BASE"] == "b9f4383aabb7d1e8dd11b2e149edb893a3632bf4"
assert constants["ORIGINAL_HELPER"] == "72f14ef8d78515c004adccf66977c97ca4754ee09f553a6261d841564e9def5b"
assert constants["ORIGINAL_NATIVE"] == "5053bb040b0557e1dd5036fa86471a6a1b1f3ef6938c069f9a3be2fb1164150d"
calls = [node for node in ast.walk(tree) if isinstance(node, ast.Call)]
assert not any(isinstance(node.func, ast.Attribute) and node.func.attr in
               {"unlink", "rmdir", "rmtree", "kill", "terminate", "Popen", "ls_remote"}
               for node in calls)
assert len([node for node in calls if isinstance(node.func, ast.Attribute)
            and node.func.attr == "run_receipted"]) == 1
assert len([node for node in calls if isinstance(node.func, ast.Attribute)
            and node.func.attr == "cleanup"]) == 1
assert len([node for node in calls if isinstance(node.func, ast.Attribute)
            and node.func.attr == "archive_logs"]) == 1
assert len([node for node in calls if isinstance(node.func, ast.Attribute)
            and node.func.attr == "parse_ack"]) == 1
assert not (area / "delivery.json").exists()
assert not (area / "evidence").exists()
assert not (area / "RETIREMENT_SOURCE.json").exists()
assert not (area / "RETIREMENT_RESULT.json").exists()
proof = {
    "format": "p7.central-clock-retirement-preparation-static.v1",
    "recorded_at_utc": datetime.datetime.now(datetime.UTC).isoformat(),
    "driver": str(driver),
    "driver_sha256": hashlib.sha256(raw).hexdigest(),
    "driver_AST": "PASS_NO_DRIVER_EXECUTION_OR_IMPORT",
    "head": constants["HEAD"], "base": constants["BASE"],
    "original_helper_sha256": constants["ORIGINAL_HELPER"],
    "original_native_program_sha256": constants["ORIGINAL_NATIVE"],
    "actual_source_review_sha256": constants["REVIEW_SHA"],
    "workflow_pins": constants["WORKFLOW"],
    "README_sha256": hashlib.sha256((area / "README.txt").read_bytes()).hexdigest(),
    "static_checker_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
    "runtime_delivery_present": False,
    "root_ack_created": False,
    "runtime": "UNRUN", "SSH": "UNRUN", "cleanup": "UNRUN",
    "native_case_accepted": False, "phase_accepted": False,
}
(area / "PREPARATION_STATIC.json").write_text(
    json.dumps(proof, indent=2) + "\n", encoding="utf-8", newline="\n")
print(json.dumps(proof, indent=2))
