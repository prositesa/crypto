"""Bind actual qualifier/archive ABI; preserve R1; static source/artifact reads only."""

import ast
import hashlib
import json
import zipfile
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
OUT = Path(__file__).parent
OLD = OUT.parent


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


assert sha((OLD / "PACKAGE.json").read_bytes()) == "6d8384632a76ec42fa40802ebb925e5108c71a7e36e3466afc8148932f8fc812"
assert sha((OLD / "run_approved_native.py").read_bytes()) == "ccf41faf0b62a347c4caaf956766af97fa4b06df32511cb190d4f431f4651da2"
tool_root = ROOT / "_wf/claude-85437152"
source_rows = {}
for file, names in (("qualify.py", {"archive_logs", "collected_logs"}), ("run_with_receipt.py", {"selected_scope", "run_receipted"})):
    raw = (tool_root / file).read_bytes()
    tree = ast.parse(raw)
    source_rows[file] = {"path": str(tool_root / file), "sha256": sha(raw), "functions": {node.name: {"line": node.lineno, "source_sha256": sha(ast.get_source_segment(raw.decode(), node).encode())} for node in tree.body if isinstance(node, ast.FunctionDef) and node.name in names}}
    if file == "qualify.py":
        assert 'files = collected_logs(output, "workflow")' in raw.decode()
        assert 'files[f"receipts/{path.name}"] = path' in raw.decode()
    else:
        assert 'prefix = "PREGATE-LEG-A " if leg == "A" else "PREGATE-AFFECTED "' in raw.decode()
actual = []
for leg in ("B", "A"):
    label = "P7-CLI-DISPOSITION-DCD6-" + leg + "-20261124"
    result_path = ROOT / ".cache/integration/qualifications" / label / "result.json"
    result = json.loads(result_path.read_bytes())
    archive = Path(result["archive"])
    with zipfile.ZipFile(archive) as saved:
        pre = saved.read("workflow/pregate.stdout.txt").decode("utf-8")
        receipt_raw = saved.read("receipts/" + label + ".json")
    prefix = "PREGATE-LEG-A " if leg == "A" else "PREGATE-AFFECTED "
    selected_rows = [line[len(prefix):] for line in pre.splitlines() if line.startswith(prefix)]
    assert len(selected_rows) == 1
    selected = json.loads(selected_rows[0])
    assert result["required"] == selected
    assert any(line.startswith("PREGATE GREEN ") for line in pre.splitlines())
    receipt = json.loads(receipt_raw)
    assert receipt["state"] == "TERMINAL" and receipt["exit"] == 0
    assert receipt["before"]["head"] == receipt["after"]["head"] == result["head"]
    actual.append({"leg": leg, "result": str(result_path), "result_sha256": sha(result_path.read_bytes()), "archive": str(archive), "archive_sha256": result["archive_sha256"], "actual_member_names": ["workflow/pregate.stdout.txt", "receipts/" + label + ".json"], "unique_original_prefix": prefix, "selected": selected, "archived_receipt_sha256": sha(receipt_raw), "scope": "READ_ONLY_EXISTING_ARTIFACT_NOT_CURRENT_COHORT_QUALIFICATION"})
abi = {"format": "p7.original-qualifier-selected-scope-archive-abi.v1", "source": source_rows, "actual_existing_artifacts": actual, "current_cohort_review_contract": "UNBOUND_NO_ARTIFACT_SUPPLIED", "controls_runtime_review_executed": False}
(OUT / "ABI_PROOF.json").write_text(json.dumps(abi, indent=2) + "\n", encoding="utf-8")
static = json.loads((OUT / "STATIC.json").read_bytes())
assert static["AST"] == "PASS" and static["Ruff_exit"] == static["Mypy_exit"] == 0
driver = (OUT / "run_approved_native.py").read_bytes()
assert static["driver_sha256"] == sha(driver)
tree = ast.parse(driver)
review = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "current_cohort_review")
assert len(review.body) == 2 and isinstance(review.body[0], ast.Expr) and isinstance(review.body[1], ast.Raise)
assert "phase6.integrated-independent-privileged-source-review.v1" not in driver.decode()
assert "ACTUAL_SOURCE_CLOSED0" not in driver.decode()
old = json.loads((OLD / "PACKAGE.json").read_bytes())
package = {"format": "p7.current-cohort-brain-courier-cache-driver.v2", "status": "FROZEN_STATIC_REVIEW_CONTRACT_UNBOUND_EXECUTE_REFUSED", "supersedes": {"package": "../PACKAGE.json", "package_sha256": "6d8384632a76ec42fa40802ebb925e5108c71a7e36e3466afc8148932f8fc812", "driver_sha256": "ccf41faf0b62a347c4caaf956766af97fa4b06df32511cb190d4f431f4651da2", "reason": "DCD review grammar did not establish actual current cohort review authority; remove inferred codec, preserve old packet"}, "observed_cohort_head": old["observed_cohort_head"], "current_review_artifact": None, "current_review_producer_schema": "UNBOUND", "execution_review_adapter_unconditionally_refuses_AST": True, "official_B": None, "required_A": "ACTUAL_CURRENT_SELECTOR_PENDING", "native55_actual_terminal": old["native55_actual_terminal"], "finite_cases": ["brain-cli-approved-installed", "brain-cli-installed"], "default": "PLANONLY", "driver_sha256": sha(driver), "files": {name: sha((OUT / name).read_bytes()) for name in ("run_approved_native.py", "PLAN.md", "STATIC.json", "ABI_PROOF.json")}, "static": "AST/Ruff/format/strictMypy1 GREEN", "old_packet_immutable_verified": True, "driver_or_plan_executed": False, "source_runtime_product_imports_tests_SSH_native_review_controls": False}
(OUT / "PACKAGE.json").write_text(json.dumps(package, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"package_sha256": sha((OUT / "PACKAGE.json").read_bytes()), **package}, indent=2))
