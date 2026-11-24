"""Metadata/Git-source reads only; never open the retained vendor artifact."""
from pathlib import Path
import hashlib
import json
import subprocess

ROOT = Path("C:/Users/NSDAA/CRYPTO")
AREA = Path(__file__).parent
OLD = ROOT / ".cache/p7-claude-provider/continuation-20261117"
BASE = "4177daafeb8bc5ec4c1b5c1b890641a857508b29"
before = json.loads((OLD / "two-build-before.json").read_text(encoding="utf-8"))
record = json.loads((OLD / "two-build-result.json").read_text(encoding="utf-8"))
paths = ["scripts/deploy/build_claude_bundle.py", "scripts/deploy/verify_claude_bundle.py", "scripts/linux-runner.Dockerfile", "requirements.lock", "requirements-dev.lock"]
rows = []
for name in paths:
    data = subprocess.check_output(["git", "show", BASE + ":" + name], cwd=ROOT)
    current = hashlib.sha256(data).hexdigest()
    rows.append({"path": name, "old_qualified_sha256": before["files"][name], "base_sha256": current, "byte_identical": current == before["files"][name]})
result = {
    "format": "p7.approved-vendor-materialization-source-audit.v1",
    "base": BASE,
    "old_qualified_source": before["head"],
    "rows": rows,
    "old_driver": {"path": str(OLD / "two_build.py"), "sha256": hashlib.sha256((OLD / "two_build.py").read_bytes()).hexdigest(), "recorded_sha256": record["helper_sha256"]},
    "old_raw_log": {"path": str(OLD / "two-build-raw.log"), "sha256": hashlib.sha256((OLD / "two-build-raw.log").read_bytes()).hexdigest(), "recorded_sha256": record["raw_sha256"]},
    "receipt": {"path": str(ROOT / ".cache/integration/receipts/P7-LINUX-TWO-BUILD-20261117.json"), "sha256": hashlib.sha256((ROOT / ".cache/integration/receipts/P7-LINUX-TWO-BUILD-20261117.json").read_bytes()).hexdigest(), "recorded_sha256": record["receipt_sha256"]},
    "retained_inputs_metadata_only": [{"path": str(ROOT / ".cache/p7-claude-provider/continuation-20261108/artifact" / name), "bytes": (ROOT / ".cache/p7-claude-provider/continuation-20261108/artifact" / name).stat().st_size, "green_sha256": row["sha256"]} for name, row in record["result"]["inputs"].items()],
    "artifact_content_opened_or_hashed": False,
    "materialization_executed": False,
}
(AREA / "SOURCE_AUDIT.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8", newline="\n")
print(json.dumps(result, indent=2))
