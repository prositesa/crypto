"""Read supplementary runtime evidence only; never import product code or rerun tests."""

import argparse
import base64
from collections import Counter
import hashlib
import json
from pathlib import Path
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--log", required=True)
parser.add_argument("--inputs", required=True)
parser.add_argument("--inputs-sha", required=True)
parser.add_argument("--out", required=True)
args = parser.parse_args()
input_path = Path(args.inputs).resolve(strict=True)
input_raw = input_path.read_bytes()
assert sha(input_raw) == args.inputs_sha
inputs = json.loads(input_raw)
log_path = Path(args.log).resolve(strict=True)
log_raw = log_path.read_bytes()
lines = [
    line.removeprefix("PAPER-CONFIG-PROOF ")
    for line in log_raw.decode("utf-8").splitlines()
    if line.startswith("PAPER-CONFIG-PROOF ")
]
assert len(lines) == 1, "exactly one supplementary proof line required"
proof = json.loads(lines[0])
assert proof["complete"] and proof["pytest_exit"] == 0
assert proof["inputs_sha256"] == args.inputs_sha
assert proof["canonical_sha256"] == inputs["canonical_sha256"]
assert (
    proof["plugin_sha256"]
    == inputs["plugin_sha256"]
    == sha((HERE / "paper_config_proof.py").read_bytes())
)
assert proof["source_after"] == proof["runtime_after"] == inputs["canonical"]
assert proof["inputs_unchanged"] and proof["canonical_unchanged"] and proof["plugin_unchanged"]
assert (
    proof["runtime_root"] == inputs["runtime_root"]
    and proof["source_root"] == inputs["source_root"]
)
assert proof["pytest_rootpath"] == inputs["runtime_root"]
assert (
    proof["pytest_inipath"].replace("\\", "/")
    == inputs["runtime_root"].replace("\\", "/") + "/pyproject.toml"
)
assert proof["deselected"] == inputs["expected_deselection"]
assert proof["selected_arguments"] == inputs["selectors"]
assert not proof["collection_reports"]
for group in ("production", "auxiliary"):
    assert set(proof[group]) == set(inputs[group])
    for name, relative in inputs[group].items():
        actual = proof[group][name]
        expected_path = (inputs["runtime_root"].rstrip("/\\") + "/" + relative).replace("\\", "/")
        assert actual["path"].replace("\\", "/") == expected_path
        assert actual["sha256"] == inputs["canonical"][relative]
assert set(proof["test_modules"]) == set(inputs["test_modules"])
for relative, actual in proof["test_modules"].items():
    expected_path = (inputs["runtime_root"].rstrip("/\\") + "/" + relative).replace("\\", "/")
    assert actual["path"].replace("\\", "/") == expected_path
    assert actual["sha256"] == inputs["canonical"][relative]
xml_raw = base64.b64decode(proof["xml_base64"], validate=True)
assert sha(xml_raw) == proof["xml_sha256"]
tree = ET.fromstring(xml_raw)
cases = list(tree.iter("testcase"))
ids = [case.attrib["classname"].replace(".", "/") + ".py::" + case.attrib["name"] for case in cases]
assert ids == proof["xml_nodeids"]
assert sorted(ids) == sorted(proof["collected"])
assert len(set(ids)) == len(ids) > 0
assert all(
    not any(child.tag in {"failure", "error", "skipped"} for child in case) for case in cases
)
assert Counter((r["nodeid"], r["when"]) for r in proof["phases"]) == Counter(
    (nodeid, phase) for nodeid in ids for phase in ("setup", "call", "teardown")
)
assert all(r["outcome"] == "passed" and not r["wasxfail"] for r in proof["phases"])
current = {}
for relative, digest in inputs["canonical"].items():
    path = ROOT / relative
    assert path.is_file() and not path.is_symlink() and not path.is_junction()
    assert path.resolve(strict=True) == path.absolute()
    current[relative] = sha(path.read_bytes())
assert len(current) == 945 and current == inputs["canonical"]
output = Path(args.out).absolute()
assert output.is_relative_to(HERE.parent) and output.resolve() == output
output.mkdir(exist_ok=False)
(output / "proof.json").write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8")
(output / "tests.xml").write_bytes(xml_raw)
receipt = {
    "schema": "r11-paper-config-runtime-readback-v1",
    "leg": inputs["leg"],
    "complete": True,
    "log": str(log_path),
    "log_sha256": sha(log_raw),
    "inputs": str(input_path),
    "inputs_sha256": sha(input_raw),
    "canonical_sha256": inputs["canonical_sha256"],
    "all945_current_exact": True,
    "tests": len(ids),
    "passed": len(ids),
    "failures": 0,
    "errors": 0,
    "skipped": 0,
    "deselected": proof["deselected"],
    "collected": proof["collected"],
    "production_origins": len(proof["production"]),
    "auxiliary_origins": len(proof["auxiliary"]),
    "hypothesis": proof["hypothesis"],
    "xml_sha256": sha(xml_raw),
    "outerRunExitAndGateSummaryAlsoRequired": True,
    "readerImportedProductOrRanTests": False,
}
(output / "receipt.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
print(
    json.dumps(
        {
            "readbackOnly": True,
            "receipt": str(output / "receipt.json"),
            "tests": len(ids),
            "passed": len(ids),
            "deselected": len(proof["deselected"]),
        }
    )
)
