"""Owned CACHE development generator; parse old glue as DATA, never execute it."""
import ast
import hashlib
from pathlib import Path
import re

area = Path(__file__).resolve().parent
old = area.parent / "disposition-central-clock-retire-prepared-20261124/run_retire.py"
raw = old.read_bytes()
assert hashlib.sha256(raw).hexdigest() == "311c99c63241233a797d201ea3c7638c9d90030db04713975b650ead519e7edc"
text = raw.decode("utf-8")
tree = ast.parse(text)
parts = {node.name: ast.get_source_segment(text, node) for node in tree.body if isinstance(node, ast.FunctionDef)}
prefix = '''"""Prepared CACHE glue: new measured-parent helper4d/nativeb31 guarded retirement.

No runtime delivery or ACK is created here. The future actual adopted source head,
review/tool controls and B/required-A proofs come only from the actual archived new
Census delivery. P6 Root authors its eight-field ACK after inspecting that Census.
The old311c/5053 package and historical81dd sources/inputs remain untouched.
"""
from __future__ import annotations

import datetime
import hashlib
import importlib.util
import json
from pathlib import Path
import stat
import sys
import traceback
import zipfile

C = Path("C:/Users/NSDAA/CRYPTO")
AREA = Path(__file__).resolve().parent
PARENT = C / ".cache/integration/frozen"
CENSUS_AREA = AREA.parent / "disposition-measured-parent-execution-20261124"
BASE = "cc65b761f283a0f2f3a05a7db52199abe2ef1ab7"
RUN = "DIAG-P7-NATIVE55-81DD-TEST2-20261124--role-f6ead8741072da43ee8fa67593c4c2c4"
HELPER_SHA = "4d6860330ff4eb56da5117f3a04ffe1422fe1102d419ba2052478646e6f34e41"
NATIVE_SHA = "b31f9eb465edf229750b596bfd47c83ff3fa34f4e563447444f29e2d012740f4"
CLOCK_REVIEW_SHA = "696970d8964b0e4752ab1e864a076038cf6e7b406ad2d8edcc7a73ba0becdff7"
WORKFLOW_FIXED = {
    "qualify.py": "50c090b87961a9316973973c723ccec509547ec99db4bb364457ba24c5ad6144",
    "run_with_receipt.py": "379f315c7b9e48f7474166dace0b93d35c2c16c32ac22312f81b2e899151aec0",
}
CLOCK_SCOPE = "OUTSIDE_PRODUCT_HORIZON_REMOTE_READ_METADATA"
CENSUS_NAMES = ("census.json", "census-report.json", "census.log")
'''
workflow = '''def check_workflow(delivery):
    rows = delivery["workflow_pins"]
    require(len(rows) == 3, "Complete shared workflow pins required")
    actual = {pinned_file(row).resolve(): row["sha256"] for row in rows}
    root = C / "_wf/claude-85437152"
    require(set(actual) == {(root / name).resolve() for name in
            ("qualify.py", "run_with_receipt.py", "pregate.py")}, "Unexpected shared workflow")
    require(all(actual[(root / name).resolve()] == digest for name, digest in WORKFLOW_FIXED.items()),
            "Installed qualifying/receipt API changed")
    # The actual installed pregate hash is supplied by actual delivery and is joined
    # to the new actual same-reviewer tool review/controls in Census.verify_delivery.
    # Candidateee47 is not presumed installed or approved by this preparation.
'''
proof = '''def qualified_proof(result, row):
    if result is None:
        return "NOT_REQUIRED_BY_FULL_OFFICIAL_PRE_GATE"
    receipt_path = regular(Path(result["receipt"]))
    return {"result": row, "head": result["head"], "base": result["base"],
            "label": result["label"], "leg": result["leg"], "required": result["required"],
            "archive": result["archive"], "archive_sha256": result["archive_sha256"],
            "receipt": str(receipt_path), "receipt_sha256": sha(receipt_path)}
'''
census = parts["verify_census"].replace('    result_path =', '    head = delivery["head"]\n    result_path =', 1)
census = re.sub(r"\bHEAD\b", "head", census).replace("ORIGINAL_NATIVE", "NATIVE_SHA")
main = parts["main"]
main = main.replace('"p7.central-clock-retirement-delivery.v1"', '"p7.measured-parent-retirement-delivery.v1"')
main = main.replace('    check_workflow(delivery)', '    head = delivery["head"]\n    require(delivery["base"] == BASE and head != BASE, "Actual new adopted head versus cc65 required")\n    check_workflow(delivery)', 1)
main = main.replace('label.startswith("P7-CLI-RETIRE-CC65-TEST2-")', 'label.startswith("P7-CLI-RETIRE-MP-TEST2-")')
old_verify = '    source, input_before, b_archive, a_archive = verify_source_delivery(delivery, q)'
new_verify = '''    census_driver = pinned_file(config["census_driver"], CENSUS_AREA / "run_census.py")
    validator = load("p7_measured_parent_census_validation", census_driver)
    validated = validator.verify_delivery(delivery, q)
    require(validated["head"] == head and validated["base"] == BASE, "Actual Census validation source differs")
    source, input_before = Path(validated["source"]), validated["identity"]
    require(sha(source / "scripts/linux_cli_incident_retire.py") == HELPER_SHA
            and delivery["native_program_sha256"] == NATIVE_SHA, "Measured-parent helper4d/nativeb31 differs")
    require(delivery["prior_clock_review"]["sha256"] == CLOCK_REVIEW_SHA,
            "Prior Clock review696 must remain separately reused")
    b_proof = qualified_proof(validated["B"], delivery["B_result"])
    a_proof = qualified_proof(validated["A"], delivery.get("A_result"))
    require(bool(validated["A_required"]) == (validated["A"] is not None),
            "Actual tool-selected A and actual archived A receipt must agree")'''
assert old_verify in main
main = main.replace(old_verify, new_verify)
main = re.sub(r"\bHEAD\b", "head", main).replace("ORIGINAL_NATIVE", "NATIVE_SHA")
main = main.replace('"x86_B_archive": b_archive, "x86_A": a_archive,', '"x86_B": b_proof, "x86_A": a_proof,')
main = main.replace('"p7_cc65_', '"p7_measured_parent_')
output = prefix + "\n\n" + "\n\n\n".join(parts[name] for name in
    ("require", "sha", "regular", "pinned_file", "load"))
output += "\n\n\n" + workflow + "\n\n" + proof
output += "\n\n" + parts["utc_metadata"] + "\n\n\n" + census + "\n\n\n" + main
output += '\n\n\nif __name__ == "__main__":\n    raise SystemExit(main())\n'
ast.parse(output)
with (area / "run_retire.py").open("x", encoding="utf-8", newline="\n") as stream:
    stream.write(output)
print(hashlib.sha256((area / "run_retire.py").read_bytes()).hexdigest())
