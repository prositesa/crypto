"""Read the retained actual first RED without rewriting its report or running tests."""
import hashlib
import json
from pathlib import Path
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parent
FOLDER = HERE / "market-source-values-windows-a990d15eed5d4e2ab3eb58b144294217"
receipt = json.loads((FOLDER / "receipt.json").read_bytes())
identity = json.loads((FOLDER / "identity.json").read_bytes())
collection = json.loads((FOLDER / "collection.json").read_bytes())
cases = list(ET.parse(FOLDER / "tests.xml").iter("testcase"))
xml_ids = [case.attrib["classname"].replace(".", "/") + ".py::" + case.attrib["name"] for case in cases]
mapping = (
    len(set(xml_ids)) == len(set(identity["collected"])) == len(cases) == 822
    and sorted(xml_ids) == sorted(identity["collected"])
    and identity["collected"] == collection["collected"]
)
failures = [
    {"nodeid": node, "message": child.attrib.get("message", "")}
    for node, case in zip(xml_ids, cases, strict=True)
    for child in case
    if child.tag in ("failure", "error")
]
assert mapping and len(failures) == 4 and receipt["unchanged"]
result = {
    "actual_first_runtime": True,
    "leg": "Windows3.14.6",
    "original_receipt_sha256": hashlib.sha256((FOLDER / "receipt.json").read_bytes()).hexdigest(),
    "collected": 822,
    "passed": 818,
    "failed": 4,
    "errors": 0,
    "skipped": 0,
    "deselected": identity["deselected"],
    "case_mapping_complete": mapping,
    "pins_unchanged": receipt["unchanged"],
    "pytest_exit": identity["pytest_exit"],
    "failures": failures,
    "original_identities_complete": receipt["identities_complete"],
    "identity_field_note": "Original wrapper includes pytest_exit==0 in identities_complete. Actual RED therefore reports false; independent raw XML/collection identity is complete. Original output remains unchanged.",
    "classification": "Observed duplicate result flag oracle; standby book fixture asks before native canary/prepare; legacy Root arity6 assertion now7 at two parameters. Diagnosis is not a repair or passing recheck.",
    "product_edits": False,
    "phase_acceptance": False,
}
with (HERE / "market-source-first-windows-root-read.json").open("x", encoding="utf-8") as stream:
    json.dump(result, stream, indent=2)
print(json.dumps({"case_mapping_complete": mapping, "tests": 822, "passed": 818, "failed": 4, "pins_unchanged": True}))
