"""Correct v1's clipped-evidence assumption; no tests or source mutations."""

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import sys

ROOT = Path("C:/Users/NSDAA/CRYPTO")
CACHE = ROOT / ".cache/p4-impl/R11/resume-20261019/stage-a-native-v1"
RUN = ROOT / ".cache/linux-gate/R11-STAGE-A/run-0001"
sys.path.insert(0, str(ROOT))
sys.dont_write_bytecode = True
from scripts.linux_gate import failure_lines


def sha(path):
    data = path.read_bytes()
    return {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}


original_path = CACHE / "full-gate-independent-audit-v1.json"
original_pin = sha(original_path)
assert original_pin["sha256"] == "f0de9a008ebf0ca060546b0e4bd3cba6907ada27ff11fa7814949b29b3bd5867"
audit = json.loads(original_path.read_text(encoding="utf-8"))
assert audit["independentAuditFindings"] == ["allEvidenceFingerprintsIndependentlyRecomputed"]
assert all(sha(ROOT / path) == expected for path, expected in audit["rawSixPins"].items())
observed = json.loads((RUN / "observed-ledger.json").read_text(encoding="utf-8"))
saved = json.loads((RUN / "failures.json").read_text(encoding="utf-8"))["failures"]
saved_by_key = {(row["id"], row["kind"], row["leg"]): row for row in saved}
computed = []
for leg in ("A", "B"):
    log = (RUN / f"pytest-{leg}.log").read_text(encoding="utf-8")
    headers = list(re.finditer(r"^_{3,} (.+?) _{3,}$", log, re.MULTILINE))
    blocks = {match.group(1): log[match.end():headers[index + 1].start() if index + 1 < len(headers) else len(log)] for index, match in enumerate(headers)}
    for row in observed["pytest"]:
        if row["leg"] != leg:
            continue
        title = "ERROR collecting " + row["id"] if row["kind"] == "collect" else row["id"].rsplit("::", 1)[-1]
        normalized = failure_lines(blocks[title])
        digest = hashlib.sha256("\n".join(normalized).encode("utf-8", errors="backslashreplace")).hexdigest()
        clipped = saved_by_key[row["id"], row["kind"], row["leg"]]["lines"]
        computed.append({"id": row["id"], "kind": row["kind"], "leg": leg, "exact": digest == row["fingerprint"], "computedFullRawFingerprint": digest, "expectedFingerprint": row["fingerprint"], "fullNormalizedLineLengths": [len(line) for line in normalized], "savedEvidenceLineLengths": [len(line) for line in clipped], "savedEvidenceWasTruncated": clipped != normalized})

assert len(computed) == 16 and all(row["exact"] for row in computed)
truncated = [row for row in computed if row["savedEvidenceWasTruncated"]]
assert len(truncated) == 4
audit["schema"] = "same-r11-stage-a-whole-gate-independent-audit-v2"
audit["atUtc"] = datetime.now(timezone.utc).isoformat()
audit["checks"]["allEvidenceFingerprintsIndependentlyRecomputed"] = True
audit["independentAuditFindings"] = [name for name, value in audit["checks"].items() if not value]
assert not audit["independentAuditFindings"]
audit["independentAuditStatus"] = "CLEAR_LEDGER_EXACT"
audit["v1DiagnosticPreserved"] = {"path": str(original_path.relative_to(ROOT)).replace("\\", "/"), **original_pin, "status": "REVIEW_FINDINGS", "cause": "Audit helper v1 attempted to recompute all complete SHA fingerprints from failures.json display lines, which the existing runner intentionally clips to500characters.4of16rows contain clipped lines. This was an audit-input assumption, not a gate/ledger/source failure.", "unchanged": sha(original_path) == original_pin}
audit["rawFingerprintRecomputation"] = {"method": "Parse each actual failure/collection block from full pytest-A/B raw logs, apply the unchanged frozen runner's failure_lines normalization, then independently SHA256 the complete normalized lines joined with newline.", "normalizerPath": "scripts/linux_gate.py", "normalizerSha256": audit["all960AfterPins"]["scripts/linux_gate.py"], "all16Exact": True, "unclippedRows": 12, "truncatedDisplayRows": 4, "details": computed}
audit["sourceAuditEpoch"] = "The all960before/after source comparison and original six raw pins are preserved from v1's completed post-gate audit before any documentation edits. v2 corrects fingerprint extraction only, verifies six raw pins remain exact, and launches no tests or gate."
destination = CACHE / "full-gate-independent-audit-v2.json"
assert not destination.exists()
destination.write_text(json.dumps(audit, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")
print(json.dumps({"audit": str(destination.relative_to(ROOT)), "pin": sha(destination), "status": audit["independentAuditStatus"], "all960Exact": audit["checks"]["all960BeforeAfterHostTrackedBytesExact"], "rawFingerprint16Exact": True, "v1Unchanged": sha(original_path) == original_pin, "counts": {leg: data["outcomes"] for leg, data in audit["legs"].items()}, "nativeCases": audit["native26"]["caseCount"]}))
