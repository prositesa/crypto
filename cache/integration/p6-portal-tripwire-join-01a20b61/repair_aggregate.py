"""Repair the single measured remaining raw aggregate count and preserve its receipt."""

import hashlib
import json
import os
from pathlib import Path
import subprocess
import zipfile

CANON = Path("C:/Users/NSDAA/CRYPTO")
REPO = CANON / ".claude/worktrees/p6-portal-01a20b61"
ROOT = CANON / ".cache/integration/p6-portal-tripwire-join-01a20b61"
OUT = ROOT / "aggregate-repair"
OUT.mkdir(exist_ok=False)
environment = dict(os.environ)
environment["GIT_OPTIONAL_LOCKS"] = "0"
result = json.loads((CANON / ".cache/integration/qualifications/PRE-P6PORTAL-5284-B/result.json").read_text(encoding="utf-8"))
archive = Path(result["archive"])
if result["head"] != "5284c8f038ff469b2bb88ed15a385cbc4ca0495d" or result["identity"] != "PROVEN_CLEAN_AND_UNCHANGED" or not result["worktree_removed"] or hashlib.sha256(archive.read_bytes()).hexdigest() != result["archive_sha256"]:
    raise RuntimeError("Original terminal failure/cleanup evidence unavailable")
with zipfile.ZipFile(archive) as saved:
    if saved.testzip() is not None:
        raise RuntimeError("Original archive CRC failed")
    summary = json.loads(saved.read("linux-gate/run-0001/summary.json"))
    (OUT / "original-summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
target = REPO / "tests/architecture/test_tripwires.py"
before = target.read_bytes()
if hashlib.sha256(before).hexdigest() != "adb2dbeaa843bf4e8c6e7ce78a696c7f116a18ee4d30d3c100bca6645ee3f547":
    raise RuntimeError("Preserve moved source")
old = b"    assert len(findings) == 14\n"
new = b"    assert len(findings) == 15\n"
if before.count(old) != 1:
    raise RuntimeError("Expected the single actual old aggregate count")
after = before.replace(old, new, 1)
if after.replace(new, old, 1) != before:
    raise RuntimeError("One-assertion inverse failed")
target.write_bytes(after)
(OUT / "before.py").write_bytes(before)
(OUT / "after.py").write_bytes(after)
raw = subprocess.run(["git", "-C", str(REPO), "diff", "--name-only", "5284c8f038ff469b2bb88ed15a385cbc4ca0495d", "--", "src", "tests/hardening", "tests/unit/dash/test_server.py"], env=environment, capture_output=True, check=True).stdout
if raw:
    raise RuntimeError("Source or unchanged Green test inputs moved")
proof = {"status": "SINGLE_TEST_EXPECTATION_REPAIRED_NEW_GATES_UNRUN", "original_head": result["head"], "original_archive_sha256": result["archive_sha256"], "before_sha256": hashlib.sha256(before).hexdigest(), "after_sha256": hashlib.sha256(after).hexdigest(), "inverse_exact": True, "source_and_other_2903_green_test_inputs_byte_held": True, "change": "Aggregate App/Core/Security scope findings14 -> actual15; every individual context/grant/assertion held", "old_passed": 2903, "old_failed": 1, "old_seconds": 2090.30, "a_obligation": "Still required against16732 on tripwires/H3/server; B delta against5284 may reuse unchanged broad Green evidence"}
(OUT / "proof.json").write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8")
handoff = REPO / "docs/HANDOFF.md"
before_hf = handoff.read_bytes()
newline = b"\r\n" if b"\r\n" in before_hf else b"\n"
lines = before_hf.splitlines(keepends=True)
matched = [index for index, line in enumerate(lines) if line.startswith(b"- **P6-PORTAL MEASURED REPAIR01a20b61-20261124:")]
if len(matched) != 1:
    raise RuntimeError("Expected one owned result row")
lines[matched[0]] = b"- **P6-PORTAL MEASURED REPAIR01a20b61-20261124:** Source5284 independent review CLOSED0 (artifact independent-review-5284.json SHA9a8dc23e); official full affected B5284 TERMINAL2903PASS/1FAIL in2090.30s, clean unchanged identity, archive19e7377a and owned frozen removed. Original53 findings/four groups resolved; sole remaining aggregate App/Core/Security raw count still14 while actual fifth Core UDS makes15. Change only that owned expected literal14->15; all source, hardening and server-test bytes held, every context/grant/oracle preserved. New strict delta B against5284 and required unrun file-I/O A against16732 follow; no replay/upgrade of unrelated source Green. Original RED archives1ef3bcf5/19e7377a remain. Proof canonical p6-portal-tripwire-join-01a20b61/aggregate-repair. SourceTLS/FD/peer/read bounds unchanged; P5 inherited presence/absence differences still require final ordinary union. Native0/Portalmax1Docker, no default/full Hub/phase acceptance. CSS cache proposal waits until this boundary is recorded." + newline
ledger = REPO / "docs/spec/mistakes-ledger.md"
ledger_before = ledger.read_bytes()
entry = b"\n### Phase6 aggregate scope-count companion remained stale (2026-11-24)\n\nFull affected B5284 passed2903 tests and failed only the healthy aggregate Portal disable scope guard:15 actual findings versus old14. The per-Core mutation count had already moved6->7 for the fifth public read-only socket, while the App/Core/Security total retained14. Keep all raw-context, grant ownership and consumption assertions; update only the one measured aggregate literal to15. All production sources/hardening/server-test bytes remain unchanged, so preserve their measured2903 Green outcomes rather than repeat the34.8-minute bulk without an input change; the repaired test and importers still need tool-selected B, and the original UTF8 source change still needs its three-path A subset. Existing healthy aggregate guard is the automated biting control and caught this companion omission; run the exact healthy Portal context after such a repair before broadening again. Rule: when a scoped surface gains a callsite, search its individual and aggregate guard assertions together in that same owned file; keep both as independent literal oracles. Original clean archive19e7377a/frozen cleanup and earlier1ef3bcf5 remain, no synthetic whole Green is inferred.\n"
if b"### Phase6 aggregate scope-count companion remained stale (2026-11-24)" in ledger_before:
    raise RuntimeError("Preserve existing lesson")
handoff.write_bytes(b"".join(lines))
ledger.write_bytes(ledger_before + (entry.replace(b"\n", b"\r\n") if b"\r\n" in ledger_before else entry))
print(json.dumps(proof))
