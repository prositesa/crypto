"""Read-only Git blob/normalization proof; never rewrite the ledger or index."""

from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import subprocess

ROOT = Path("C:/Users/NSDAA/CRYPTO")
CACHE = ROOT / ".cache/p4-impl/R11/resume-20261019/stage-a-native-v1"
PATH = "scripts/linux_ledger.json"
environment = dict(os.environ)
environment["GIT_OPTIONAL_LOCKS"] = "0"


def git(*arguments, payload=None, allowed=(0,)):
    result = subprocess.run(
        ["git", "-c", "core.fsmonitor=false", *arguments], input=payload,
        cwd=ROOT, env=environment, capture_output=True, check=False
    )
    if result.returncode not in allowed:
        raise ValueError(f"read-only git command failed: {arguments}; exit{result.returncode}")
    return result


def details(data):
    return {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest(),
            "CRLF": data.count(b"\r\n"), "LF": data.count(b"\n"),
            "bareCR": data.count(b"\r") - data.count(b"\r\n"),
            "bareLF": data.count(b"\n") - data.count(b"\r\n")}


local = (ROOT / PATH).read_bytes()
normalized = local.replace(b"\r\n", b"\n")
head = git("rev-parse", "HEAD").stdout.decode("ascii").strip()
revisions = (head, "75d065e4", "72cd73388b5e62567d435903a814b14b41c4ad87")
blobs = {}
for revision in revisions:
    full = git("rev-parse", revision).stdout.decode("ascii").strip()
    blob = git("show", f"{full}:{PATH}").stdout
    blob_id = git("rev-parse", f"{full}:{PATH}").stdout.decode("ascii").strip()
    blobs[full] = {**details(blob), "gitBlobId": blob_id,
                   "exactNormalizedLocalBytes": blob == normalized,
                   "exactFullJsonDocument": json.loads(blob) == json.loads(local)}

attributes = git("check-attr", "text", "eol", "filter", "working-tree-encoding", "--", PATH).stdout.decode("utf-8")
config = git("config", "--show-origin", "--get", "core.autocrlf").stdout.decode("utf-8").strip()
clean_blob = git("hash-object", "--path", PATH, "--stdin", payload=local).stdout.decode("ascii").strip()
raw_blob = git("hash-object", "--no-filters", "--stdin", payload=local).stdout.decode("ascii").strip()
diff_exit = git("diff", "--no-ext-diff", "--quiet", "--", PATH, allowed=(0, 1)).returncode
head_details = blobs[head]
checks = {
    "originalRawGateLedgerUnchanged": details(local)["sha256"] == "0e2b85488931d7e807baaccea0b5aee5a41385072fa241c0f6e15efbd2ef59aa",
    "onlyCRLFToLFDifferenceForEveryRequestedRevision": all(row["exactNormalizedLocalBytes"] for row in blobs.values()),
    "allJsonKeysValuesAndTypesUnchanged": all(row["exactFullJsonDocument"] for row in blobs.values()),
    "gitCleanFilterHashExactlyHeadBlob": clean_blob == head_details["gitBlobId"],
    "rawHashDiffersFromCleanBlob": raw_blob != clean_blob,
    "gitReportsNoWorkingTreeLedgerDiff": diff_exit == 0,
    "ledgerNotRewrittenByThisCheck": (ROOT / PATH).read_bytes() == local,
}
assert all(checks.values()), checks
result = {
    "schema": "same-r11-ledger-publication-newline-independent-v1",
    "atUtc": datetime.now(timezone.utc).isoformat(), "status": "EXACT_CRLF_LF_NORMALIZATION_ONLY",
    "head": head, "path": PATH, "checks": checks,
    "rawWorkingTree": details(local), "LFNormalizedWorkingTree": details(normalized),
    "headAndHistoricalBlobs": blobs,
    "gitAttributes": attributes, "coreAutocrlfOriginAndValue": config,
    "gitattributesPin": details((ROOT / ".gitattributes").read_bytes()),
    "gitCleanFilterBlobId": clean_blob, "gitRawUnfilteredBlobId": raw_blob,
    "gitDiffQuietExit": diff_exit,
    "meaning": "The selected publication receipt's exact local-byte comparison for this one file correctly fails: local retains204CRLF line endings while repository blobs have204LF line endings. Applying only CRLF-to-LF produces exact complete bytes of currentHEAD and both requested historical commits. This is no ledger-content change, no relaxation of gate fingerprints/counts, and not an exact raw-byte publication claim.",
    "publicationDisposition": "Keep original46/47receipt unchanged; exclude this ledger from raw-byte-exact subset and reference this separate normalization proof. Raw gate ledger0e2b8548 remains retained unchanged.",
    "nonActions": ["No ledger rewrite", "No source/HANDOFF/memory/index/ref/config mutation", "No tests/gate/sync/deploy", "Only this cache proof/helper written"]
}
destination = CACHE / "ledger-publication-newline-independent-v1.json"
assert not destination.exists()
destination.write_text(json.dumps(result, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")
print(json.dumps({"path": str(destination.relative_to(ROOT)), "status": result["status"],
                  "receiptSha256": hashlib.sha256(destination.read_bytes()).hexdigest(),
                  "raw": result["rawWorkingTree"], "normalized": result["LFNormalizedWorkingTree"],
                  "revisions": len(blobs), "allChecks": all(checks.values())}))
