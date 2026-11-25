"""Prepare reviewed public-data deployment metadata without activating it."""
import hashlib
import json
from pathlib import Path
import subprocess

CANON = Path("C:/Users/NSDAA/CRYPTO")
SOURCE = CANON / ".claude/worktrees/history-fullspeed-20261125"
OUT = CANON / ".cache/integration/public-data-final-20261125"
OUT.mkdir(parents=True, exist_ok=True)


def write(name, value):
    (OUT / name).write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")


guard_path = CANON / ".cache/sync-router/public_release_receipts.py"
guard = guard_path.read_text(encoding="utf-8")
old_config = "'.cache/integration/public-market-20261124/qualified-release.json'"
new_config = "'.cache/integration/public-data-final-20261125/qualified-release.json'"
old_payload = "    'scripts/public_market_reconcile.py', 'scripts/public_deribit_recorder.py',"
assert guard.count(old_config) == 1 and guard.count(old_payload) == 1
candidate = guard.replace(old_config, new_config).replace(
    old_payload, old_payload + "\n    'scripts/public_liquidation_recorder.py',"
)
(OUT / "public_release_receipts.candidate.py").write_text(candidate, encoding="utf-8")

manifest_path = CANON / ".cache/sync-router/manifest.json"
manifest = json.loads(manifest_path.read_bytes())
original = {entry["name"]: entry for entry in manifest["entries"]}
assert len(original) == len(manifest["entries"]) == 19
entries = [entry for entry in manifest["entries"] if entry["name"] != "public_market_history"]
startup = original["start_public_market"]
history = original["public_market_history"]
startup["restart"] = ["sh", startup["dst"]]
history["restart"] = ["sh", startup["dst"], "restart", "archive", "FRESH_ARCHIVE_PID_REQUIRED"]
liquidation = {
    "name": "public_liquidation_recorder",
    "src": "repo/scripts/public_liquidation_recorder.py",
    "dst": "/data/recorder/public_liquidation_recorder.py",
    "mode": "0644",
    "test": startup["test"].copy(),
    "after": ["/data/recorder/venv/bin/python", "-I", "/data/recorder/public_liquidation_recorder.py", "--help"],
    "restart": None,
}
index = entries.index(startup)
entries.insert(index, liquidation)
entries.insert(index + 2, history)
manifest["entries"] = entries
assert len(entries) == 20 and manifest["auto_deploy"] is False
write("manifest.candidate.json", manifest)

head = subprocess.run(["git", "-C", str(SOURCE), "rev-parse", "HEAD"], check=True, capture_output=True, text=True, timeout=30).stdout.strip()
payload = [
    "scripts/public_market_recorder.py", "scripts/public_market_history.py",
    "scripts/public_market_reconcile.py", "scripts/public_deribit_recorder.py",
    "scripts/public_liquidation_recorder.py", "deploy/router/start-public-market.sh",
    "deploy/router/start-recorder.sh",
    ".cache/integration/public-market-20261124/pinned-market-symbols.json",
    ".cache/integration/public-market-20261124/DIAG-PUBLIC-PLAN-a755/aggTrades-plan.json",
]
files = []
for relative in payload:
    root = CANON if relative.startswith(".cache/") else SOURCE
    files.append({"path": relative, "sha256": hashlib.sha256((root / relative).read_bytes()).hexdigest()})
review_relative = ".cache/integration/public-data-final-20261125/review-8928e6f.json"
review_path = CANON / review_relative
write("qualified-release.pending.json", {
    "format": 1, "status": "PREPARED_ONLY_NOT_DEPLOYABLE_UNTIL_ALL4_GREEN_AND_MERGED",
    "qualified_head": head, "merged_commit": None,
    "qualifications": [f".cache/integration/qualifications/QUAL-PUBLIC-8928-{target}-{leg}/result.json" for target in ("X86", "NATIVE") for leg in ("A", "B")],
    "review": {"path": review_relative, "sha256": hashlib.sha256(review_path.read_bytes()).hexdigest() if review_path.exists() else None},
    "files": files,
    "restart_contract": "Capture and validate fresh actual archive PID immediately before official deployment; no historical PID reuse.",
})
write("metadata-candidate-proof.json", {
    "head": head,
    "original_guard_sha256": hashlib.sha256(guard_path.read_bytes()).hexdigest(),
    "original_manifest_sha256": hashlib.sha256(manifest_path.read_bytes()).hexdigest(),
    "candidate_guard_sha256": hashlib.sha256((OUT / "public_release_receipts.candidate.py").read_bytes()).hexdigest(),
    "candidate_manifest_sha256": hashlib.sha256((OUT / "manifest.candidate.json").read_bytes()).hexdigest(),
    "selected_deploy_order": ["public_liquidation_recorder", "start_public_market", "public_market_history"],
    "active_metadata_changed": False,
})
print("Prepared candidates only:", OUT)
