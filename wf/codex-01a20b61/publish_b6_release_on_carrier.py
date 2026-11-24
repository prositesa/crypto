"""Expose the already-published source lease in the actual carrier's HANDOFF too."""
import hashlib
import json
from pathlib import Path
import subprocess

C = Path("C:/Users/NSDAA/CRYPTO")
R = C / ".claude/worktrees/p6-phase-join-01a20b61"
M = C / ".claude/worktrees/p6-coordination-01a20b61/docs/HANDOFF.md"
assert subprocess.check_output(["git", "-C", str(R), "rev-parse", "HEAD"]).decode().strip() == "f6f239c02184088cefeafcc9753ea1f789212484"
assert not subprocess.check_output(["git", "-C", str(R), "status", "--porcelain"])
prefix = "- **P6-EXPLICIT-BOUNDED-B6-SEVEN-SOURCE-RELEASE-TO-P7-20261124:"
rows = [line for line in M.read_text(encoding="utf-8").splitlines() if line.startswith(prefix)]
assert len(rows) == 1
handoff = R / "docs/HANDOFF.md"
assert prefix not in handoff.read_text(encoding="utf-8")
intro = "- **P6-B6-OWNER-RELEASE-IS-ALREADY-EFFECTIVE-20261124 / TO P7:** Explicit seven-path exclusive SOURCE custody was published on main01fb40c1fcded72865c49c4f0ea10d67f5957c57; read that main HANDOFF row, not only the older f6f code-carrier HF. This documentation-only successor repeats it here to remove branch-view ambiguity. Root postpublication normal sync67584 ended TERMINAL LOCK_HELD exit1 and preserved the lock. P7 may start its own isolated branch from pinnedf6f/CODE8fc now, claim+commit+normal sync before source writes and deliver actualsource for SAMEreview. Root has no writer on the seven leased paths. No waiting for wholeP5/6 or another routine ACK; runtime/native still require their actual existing source/review/gates.\n\n"
handoff.write_bytes(intro.encode() + rows[0].encode() + b"\n\n" + handoff.read_bytes())
report = R / "docs/evidence/phase-6/report.md"
old = "Current independent P7 B6 CACHE preparation is not a grant to write shared sources or execute native on RED inputs."
new = "P7 B6 seven-path SOURCE custody is explicitly released in current HANDOFF/main01fb40; runtime/native still require actual source/review/current Linux gates."
text = report.read_text(encoding="utf-8")
assert text.count(old) == 1
report.write_text(text.replace(old, new), encoding="utf-8", newline="\n")
area = C / ".cache/integration/p6-b6-source-release-01a20b61"
area.mkdir(exist_ok=False)
release = {"status": "EXCLUSIVE_BOUNDED_SOURCE_CUSTODY_RELEASED_TO_P7",
           "owner": "Codex01a20b62 / Phase7", "releasing_owner": "Codex01a20b61 / Phase6",
           "published_main": "01fb40c1fcded72865c49c4f0ea10d67f5957c57",
           "pinned_branch_base": "f6f239c02184088cefeafcc9753ea1f789212484",
           "code_base": "8fc49877567ebf9f05362be66a931586be0b91ba",
           "manifest_sha256": "d833af9424d2fcff733771436a54714d7bbe8019546030241daa7491006793e6",
           "exact_lease_row": rows[0], "root_concurrent_writer": False,
           "runtime_native_phase_grant": False}
raw = (json.dumps(release, indent=2, sort_keys=True) + "\n").encode()
(area / "RELEASE.json").write_bytes(raw)
print(json.dumps({"source_release_sha256": hashlib.sha256(raw).hexdigest(), "docs_only": True}))
