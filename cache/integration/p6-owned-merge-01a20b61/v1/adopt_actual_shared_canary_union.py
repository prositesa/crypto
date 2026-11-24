"""Resolve only the three explicitly amended shared paths and preserve both docs sides."""

import hashlib
import json
from pathlib import Path
import re
import subprocess


CANON = Path("C:/Users/NSDAA/CRYPTO")
REPO = CANON / ".claude/worktrees/p6-phase-join-01a20b61"
P5 = Path("C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO")
ROOT = CANON / ".cache/integration/p6-phase-join-01a20b61/v1/canary"
PROPOSAL = ROOT / "shared-boundary/proposal-v2-format"
path = PROPOSAL / "PROPOSAL.json"
if hashlib.sha256(path.read_bytes()).hexdigest() != "53819bb061190a3794147bff19add12737cd01fd967a14881befff3af56bf23c":
    raise RuntimeError("Root-approved formatting successor changed")
proposal = json.loads(path.read_text(encoding="utf-8"))
ACK_P5 = "adddf797be1b2bf61068be92aa4ebbc73fc69c63"


def git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, timeout=60).stdout


if git(REPO, "rev-parse", "HEAD").decode().strip() != proposal["before"] or git(REPO, "rev-parse", "MERGE_HEAD").decode().strip() != proposal["incoming"]:
    raise RuntimeError("Current pending ordinary merge changed")
paths = list(proposal["rows"])
if git(P5, "status", "--porcelain", "--", *paths):
    raise RuntimeError("Preserve fresh P5 working edits")
p5_rows = {}
for name, row in proposal["rows"].items():
    current = git(P5, "rev-parse", "HEAD:" + name).decode().strip()
    acknowledged = git(P5, "rev-parse", ACK_P5 + ":" + name).decode().strip()
    if current != acknowledged:
        raise RuntimeError("Protected P5 source input changed after actual scoped review")
    p5_rows[name] = {"current_blob": current, "ack_blob": acknowledged, "held": True}
    actual = {}
    for line in git(REPO, "ls-files", "--unmerged", "--", name).decode().splitlines():
        metadata, path = line.split("\t", 1)
        _mode, blob, number = metadata.split()
        if path != name:
            raise RuntimeError("Unexpected stage path")
        actual[number] = blob
    if actual != {number: data["blob"] for number, data in row["stage_inputs"].items()}:
        raise RuntimeError("Actual merge stages changed")
    content = (PROPOSAL / "candidate" / name).read_bytes()
    if hashlib.sha256(content).hexdigest() != row["candidate_sha256"]:
        raise RuntimeError("Exact source proposal bytes changed")
for name in paths:
    (REPO / name).write_bytes((PROPOSAL / "candidate" / name).read_bytes())
git(REPO, "add", "--", *paths)

docs_record = {}
for name in ("docs/HANDOFF.md", "docs/spec/mistakes-ledger.md"):
    target = REPO / name
    before = target.read_bytes()
    text = before.decode()
    blocks = list(re.finditer(r"^<<<<<<< HEAD\n(.*?)^=======\n(.*?)^>>>>>>> [^\n]*\n", text, re.M | re.S))
    if not blocks:
        raise RuntimeError("Expected actual docs conflict evidence")
    preserved = []
    for block in reversed(blocks):
        ours, theirs = block[1], block[2]
        both = ours if ours == theirs else ours.rstrip("\n") + "\n\n" + theirs
        preserved.append({"ours_sha256": hashlib.sha256(ours.encode()).hexdigest(), "theirs_sha256": hashlib.sha256(theirs.encode()).hexdigest(), "both_retained": ours in both and theirs in both})
        if not preserved[-1]["both_retained"]:
            # End separators are formatting only; each exact nonempty branch body must survive.
            preserved[-1]["both_retained"] = ours.rstrip("\n") in both and theirs.rstrip("\n") in both
        if not preserved[-1]["both_retained"]:
            raise RuntimeError("A source branch docs conflict body would be lost")
        text = text[:block.start()] + both + text[block.end():]
    if re.search(r"^(<<<<<<<|=======|>>>>>>>)", text, re.M):
        raise RuntimeError("Unresolved docs marker remains")
    if name == "docs/HANDOFF.md":
        title = "# HANDOFF: current work\n\n"
        if text.count(title) != 1:
            raise RuntimeError("Unexpected current HANDOFF title")
        evidence = "- **P6-PHASE-JOIN-CANARY-20261124:** actual ordinary merge source producerf130/claim332881 + CANARYb7f996 on isolated codex/p6-phase-join-01a20b61, not the accepted final P5/6 train. Root amended scope e1aacfa93e/normal sync precedes shared resolution; exact cache80a9 with AST-identical format successor53819bb0 now resolves current metadata boundary: runtime whole9f40 held, app8f442b02 retains full producer run_service AST under only original CANARY Primary contexts, all other current P5 app nodes held; all P5 test/fixture bodies held and4 exact real metadata controls appended. AdminLifetime/bootstrap/schema-read index blobs unchanged, no old inline startup restored. CoreServer/public/peer source-member bytes held;20 incoming private BrainServer STATUS lines intentionally add real owner/V2/postHELLO behavior, not pending Trade public2. All other protected financial blobs held. Cache strictMypy3 GREEN and runtime/test style GREEN;3 app line wrapping refusals preserved and same-AST format corrected. Actual joined checks/remaining VERSION81dd/PORTAL586/page budget, current public2/default/E2E/native/whole gates/review/mutations/final train/release/deploy remain OPEN. No Docker/native run here, no EAB boundary or original wholeB replay. Current dedicated capacity3/one per P5test3/P6test/P7test2; historical imported coordination below retains its original time/scope and is not a current resource lease.\n\n"
        text = text.replace(title, title + evidence, 1)
    else:
        text += "\n\n### Actual Phase6 component merge must retain the current P5 lifetime (Root,2026-11-24)\n\nThe first ordinary producerf130/CANARYb7 merge exposed app/runtime/test_app shared conflicts rather than the earlier four-owned-file cache shape; the actual base is d9e4644, with all stages captured17bfa687. Runtime already has both sides' identical market methods, so retaining the actual current P5 file is byte-exact rather than stale whole-side replacement. CANARY's only new app owner is _ServicePrimary; transplant its exact class and two primary-error contexts around the complete current P5 startup/shutdown body, never its older inline startup. Removing those contexts recovers the full current run_service AST, all other producer app classes/functions stay held, and every current P5 fixture/test body remains exact while4 genuine metadata controls append. Root amended the existing metadata scope before tracked writes. A first style check caught3 lines lengthened by indentation; the formatting successor has an identical complete module AST and passes style without waiver. Actual _AdminLifetime/bootstrap/reader blobs and all financial blobs remain held; the20-line incoming private STATUS binding is classified separately from the still-held public Trade r3. Preserve actual stages/current-input checks and both docs sides before each ordinary merge; an earlier pairwise virtual-base cache is reusable only at identical current operands. No runtime/phase acceptance from this source merge.\n"
    if target.read_bytes() != before:
        raise RuntimeError("Concurrent docs write")
    target.write_bytes(text.encode())
    docs_record[name] = {"conflict_count": len(blocks), "bodies": preserved}
git(REPO, "add", "--", "docs/HANDOFF.md", "docs/spec/mistakes-ledger.md")
remaining = git(REPO, "ls-files", "--unmerged").decode().splitlines()
if remaining:
    raise RuntimeError("Additional unmerged paths remain; preserve them")
record = {"status": "ACTUAL_CANARY_MERGE_RESOLVED_UNCOMMITTED_NO_RUNTIME", "root_amended_claim": "e1aacfa93e226334ce7728cee8508d0455a2e2a4", "head_before": proposal["before"], "incoming": proposal["incoming"], "proposal_sha256": hashlib.sha256((PROPOSAL / "PROPOSAL.json").read_bytes()).hexdigest(), "source_rows": {name: row["candidate_sha256"] for name, row in proposal["rows"].items()}, "fresh_p5_current_head": git(P5, "rev-parse", "HEAD").decode().strip(), "fresh_p5_protected_rows": p5_rows, "docs_preserved": docs_record, "current_status": git(REPO, "status", "--porcelain").decode().splitlines(), "source_jobs": 0}
target = ROOT / "resolved-before-commit.json"
if target.exists():
    raise RuntimeError("Preserve existing merge-resolution evidence")
target.write_bytes((json.dumps(record, indent=2) + "\n").encode())
print(json.dumps({"status": record["status"], "proof_sha256": hashlib.sha256(target.read_bytes()).hexdigest(), "p5_head": record["fresh_p5_current_head"], "staged_paths": len(git(REPO, "diff", "--cached", "--name-only").decode().splitlines())}))
