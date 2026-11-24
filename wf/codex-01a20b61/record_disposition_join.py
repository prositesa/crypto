"""Record the measured outer-orchestration failure and actual reviewed source union."""

import hashlib
import json
from pathlib import Path

C = Path("C:/Users/NSDAA/CRYPTO")
W = C / ".claude/worktrees/p6-phase-join-01a20b61"
O = C / ".cache/integration/p6-cli-disposition-adoption-01a20b61/actual-join-d9e9-v1"
REVIEW = C / ".cache/integration/p6-cli-disposition-adoption-01a20b61/v1/actual-joined-d9e9-independent-review.json"
if hashlib.sha256(REVIEW.read_bytes()).hexdigest() != "25823faa6e40932bc801549362eec1030b856af520701d3c78dbf7669d22e270":
    raise RuntimeError("Require the saved exact joined-source review")
observation = {
    "format": "p6.actual-disposition-join-correction.v1",
    "actual_head": "d9e9a9a04cc279dba4cfe2236d7296b07044f8e4",
    "observed_failed_assertion": "RuntimeError: Actual disposition merge changed scripts/linux_gate.py",
    "failure_quote_source": "observed tool output; this sidecar is not the original raw log",
    "outer_failure": "Dependent checked_commit call was made despite the earlier failed proof; commit and push occurred.",
    "actual_source_result": "Exact incoming three gate hunks applied to prior carrier; all prior bytes held; other three files exact incoming.",
    "source_proof_sha256": "b65d20064be80fd5596aad6a5e721b9c4f5ec50acb65f67fedd121456ead4724",
    "independent_actual_review_sha256": "25823faa6e40932bc801549362eec1030b856af520701d3c78dbf7669d22e270",
    "prior_static_process_exit": 0,
    "prior_static_start_head": "1b840f3e65ce0aea406ccbe8e527936cc9a8e796",
    "prior_static_fence_report_head": "d9e9a9a04c",
    "prior_static_disposition": "SOURCE_CHANGED_DURING_STATIC_READ; not accepted as an exact-source GREEN pre-gate",
    "guard": "checked_commit requires expected-head and executes optional preflight inside its checked dependency chain; failed preflight blocks add/commit/push. Workflow self-test four barriers GREEN, no product imports.",
    "next": "Official detached qualifier freezes a clean exact source before full pre-gate and affected Linux B/requiredA.",
    "root_ssh_ack_retire_or_deploy_performed": False,
    "phase_acceptance": "OPEN",
}
data = (json.dumps(observation, indent=2, sort_keys=True) + "\n").encode()
dest = O / "orchestration-correction.json"
if dest.exists():
    if dest.read_bytes() != data:
        raise RuntimeError("Preserve original correction evidence")
else:
    dest.write_bytes(data)
line = "- **P6-ACTUAL-DISPOSITION-JOIN-D9E9-20261124:** actual merge d9e9a9a04cc279dba4cfe2236d7296b07044f8e4 is a proven contextual union: sourceproofb65d2006 applies exactly incomingbf5 three gate hunks to current1b84; prior SHORT_TRACEBACK/boot grammar bytes held and other3 files exactbf5. Same independent reviewer CLOSED0 actualjoined25823faa; source quarantine resolved without source repair. Root outer orchestration wrongly committed/pushed after a failed whole-file-equality proof; correction sidecar at actual-join-d9e9-v1 records it, no runtime/SSH/ACK/retire/deploy occurred. checked_commit now binds exact HEAD and external proof inside one fail-fast pipeline, tool-only four-barrier self-check GREEN. Earlier nonfrozen static0 is SOURCE_CHANGED_DURING_READ (start1b84/fence d9e9), not accepted exact-head pre-gate. Root claims official detached disposition-only B/requiredA vs1b84; no duplicate P7 job. P7 retains actual census/retire after review+Linux GREEN and Root's fresh evidence ACK. Test2 held; P6test independent; phase exits/release/deploy OPEN.\n\n"
hf = W / "docs/HANDOFF.md"
text = hf.read_text(encoding="utf-8")
if "P6-ACTUAL-DISPOSITION-JOIN-D9E9-20261124" in text:
    raise RuntimeError("Preserve existing evidence row")
hf.write_text(text.replace("# HANDOFF: current work\n\n", "# HANDOFF: current work\n\n" + line, 1), encoding="utf-8", newline="\n")
ledger = W / "docs/spec/mistakes-ledger.md"
with ledger.open("a", encoding="utf-8", newline="\n") as f:
    f.write("\n\n### Outer tool sequencing bypassed a failed source proof (Codex01a20b61, 2026-11-24)\n\nRoot's contextual disposition merge was followed by an invalid whole-file-equality assertion against the older incoming carrier. The assertion failed on inherited short tracebacks and native boot DATA parsing. Root then incorrectly called checked_commit in a separate unchecked outer step, so d9e9 was committed/pushed despite that refusal. Actual Git-object proof b65d2006 and the same independent source review25823faa establish the exact incoming three-hunk delta on 1b84 with all inherited bytes held and other3 disposition files exactbf5; no source repair is needed. The original failure and all histories remain preserved; no SSH, ACK, retire or deployment occurred. A parallel nonfrozen static run started at1b84 and its fence guard read d9e9: its exit0 is explicitly not an exact-source GREEN receipt.\n\nRule/automated guard: a proof and its dependent commit run inside the same checked pipeline, with expected HEAD; do not launch the dependent tool after a failed or still-running prior exec. The owned checked_commit.py now executes --preflight before any add/commit/push and requires --expected-head; its workflow-only negative control proves failed external proof blocks every mutation (four barriers GREEN, no product imports). The old static launcher now refuses a changed end identity; qualifying runs use the shared detached freeze workflow. Evidence: .cache/integration/p6-cli-disposition-adoption-01a20b61/actual-join-d9e9-v1/orchestration-correction.json. Phase/qualifying/native acceptance remains OPEN.\n")
print(json.dumps({"artifact": str(dest), "sha256": hashlib.sha256(data).hexdigest(), "docs_written": True}))
