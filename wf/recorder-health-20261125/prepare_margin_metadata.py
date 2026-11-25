"""Prepare exact corrective metadata; never activate or deploy anything."""
import ast
import copy
import difflib
import hashlib
import json
from pathlib import Path
import subprocess

CANON = Path("C:/Users/NSDAA/CRYPTO")
SOURCE = CANON / ".cache/integration/inputs/okx-margin-fcac753"
HEAD = "fcac7539efa78daa45496acdb9ef33e2c3c95783"
OUT = CANON / ".cache/integration/okx-margin-reload-20261125"
TEMPLATE = CANON / "_wf/recorder-health-20261125/activate_final_metadata.py"
TEMPLATE_SHA = "d2c81b51e35c0cafad2022470f0d192fd75ce5850dcdeaf6f336ac3076b25ef1"
SELECTED = ["start_public_market", "public_liquidation_recorder"]
PAYLOAD = [
    "scripts/public_market_recorder.py", "scripts/public_market_history.py",
    "scripts/public_market_reconcile.py", "scripts/public_deribit_recorder.py",
    "scripts/public_liquidation_recorder.py", "deploy/router/start-public-market.sh",
    "deploy/router/start-recorder.sh",
    ".cache/integration/public-market-20261124/pinned-market-symbols.json",
    ".cache/integration/public-market-20261124/DIAG-PUBLIC-PLAN-a755/aggTrades-plan.json",
]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(name, body):
    path = OUT / name
    if path.exists():
        assert path.read_bytes() == body, "existing candidate preserved: " + str(path)
        return
    with path.open("xb") as stream:
        stream.write(body)


def document(value):
    return (json.dumps(value, indent=2) + "\n").encode("utf-8")


def git(*args):
    return subprocess.run(["git", "-C", str(SOURCE), *args], check=True,
                          capture_output=True, text=True, timeout=30).stdout.strip()


assert sha(TEMPLATE) == TEMPLATE_SHA, "reviewed activation template changed"
assert git("rev-parse", "HEAD") == HEAD
assert not git("status", "--porcelain", "--untracked-files=no")
guard_path = CANON / ".cache/sync-router/public_release_receipts.py"
guard_bytes = guard_path.read_bytes()
guard = guard_bytes.decode("utf-8")
old_config = "'.cache/integration/public-data-final-20261125/qualified-release.json'"
new_config = "'.cache/integration/okx-margin-reload-20261125/qualified-release.json'"
assert guard.count(old_config) == 1
candidate = guard.replace(old_config, new_config, 1)
assert candidate.replace(new_config, old_config, 1) == guard
guard_tree = ast.parse(guard)
payload_values = [ast.literal_eval(node.value) for node in guard_tree.body
                  if isinstance(node, ast.Assign)
                  and any(isinstance(target, ast.Name) and target.id == "PAYLOAD"
                          for target in node.targets)]
assert payload_values == [set(PAYLOAD)] and len(PAYLOAD) == 9

manifest_path = CANON / ".cache/sync-router/manifest.json"
manifest_bytes = manifest_path.read_bytes()
original_manifest = json.loads(manifest_bytes)
manifest = copy.deepcopy(original_manifest)
original = {entry["name"]: entry for entry in original_manifest["entries"]}
assert len(original) == len(original_manifest["entries"]) == 20
assert original_manifest["auto_deploy"] is False
entries = [entry for entry in manifest["entries"]
           if entry["name"] != "public_liquidation_recorder"]
startup = next(entry for entry in entries if entry["name"] == "start_public_market")
collector = copy.deepcopy(original["public_liquidation_recorder"])
startup["restart"] = None
collector["restart"] = ["sh", startup["dst"], "restart", "liquidations",
                        "FRESH_LIQUIDATIONS_PID_REQUIRED"]
entries.insert(entries.index(startup) + 1, collector)
manifest["entries"] = entries
assert len(entries) == 20 and manifest["auto_deploy"] is False
updated = {entry["name"]: entry for entry in entries}
unchanged = [name for name in original if name not in SELECTED]
assert len(unchanged) == 18 and all(updated[name] == original[name] for name in unchanged)
assert {key: value for key, value in manifest.items() if key != "entries"} == {
    key: value for key, value in original_manifest.items() if key != "entries"
}
assert [entry["name"] for entry in entries if entry["name"] != "public_liquidation_recorder"] == [
    entry["name"] for entry in original_manifest["entries"]
    if entry["name"] != "public_liquidation_recorder"
]
assert [entry["name"] for entry in entries if entry["name"] in SELECTED] == SELECTED

files = []
for relative in PAYLOAD:
    root = CANON if relative.startswith(".cache/") else SOURCE
    files.append({"path": relative, "sha256": sha(root / relative)})
review_relative = ".cache/integration/okx-margin-reload-20261125/review-fcac753.json"
review_path = CANON / review_relative
review = json.loads(review_path.read_bytes())
assert review["head"] == HEAD and review["status"] == "CLOSED0_SOURCE_REVIEW_ONLY"
assert review["findings"] == []
config = {
    "format": 1, "status": "PREPARED_ONLY_NOT_DEPLOYABLE_UNTIL_ALL4_GREEN_AND_MERGED",
    "qualified_head": HEAD, "merged_commit": None,
    "qualifications": [f".cache/integration/qualifications/QUAL-MARGIN-FCAC753-{target}-{leg}/result.json"
                       for target in ("X86", "NATIVE") for leg in ("A", "B")],
    "review": {"path": review_relative, "sha256": sha(review_path)},
    "files": files,
    "restart_contract": "Capture a fresh actual collector PID immediately before official deployment; "
                        "validate its .liquidations.lock and original supervisor/session, then use "
                        "the original deploy engine and the reviewed physical pidfd join.",
}
assert sha(guard_path) == hashlib.sha256(guard_bytes).hexdigest()
assert sha(manifest_path) == hashlib.sha256(manifest_bytes).hexdigest()
OUT.mkdir(parents=True, exist_ok=True)
write("public_release_receipts.candidate.py", candidate.encode("utf-8"))
write("manifest.candidate.json", document(manifest))
write("qualified-release.pending.json", document(config))
write("guard-config-only.diff", "".join(difflib.unified_diff(
    guard.splitlines(keepends=True), candidate.splitlines(keepends=True),
    fromfile="active/public_release_receipts.py", tofile="candidate/public_release_receipts.py",
)).encode("utf-8"))
write("manifest-context.diff", "".join(difflib.unified_diff(
    manifest_bytes.decode("utf-8").splitlines(keepends=True),
    document(manifest).decode("utf-8").splitlines(keepends=True),
    fromfile="active/manifest.json", tofile="candidate/manifest.json",
)).encode("utf-8"))
write("metadata-candidate-proof.json", document({
    "head": HEAD, "source": str(SOURCE),
    "original_guard_sha256": hashlib.sha256(guard_bytes).hexdigest(),
    "original_manifest_sha256": hashlib.sha256(manifest_bytes).hexdigest(),
    "candidate_guard_sha256": sha(OUT / "public_release_receipts.candidate.py"),
    "candidate_manifest_sha256": sha(OUT / "manifest.candidate.json"),
    "pending_release_sha256": sha(OUT / "qualified-release.pending.json"),
    "reviewed_activation_template_sha256": TEMPLATE_SHA,
    "selected_deploy_order": SELECTED,
    "retained_manifest_entries": 20,
    "unchanged_nonselected_entries": unchanged,
    "guard_config_only_byte_inverse": True,
    "unchanged_guard_payload_and_all_checks": True,
    "active_metadata_changed": False,
}))
print("Prepared corrective candidates only:", OUT)
