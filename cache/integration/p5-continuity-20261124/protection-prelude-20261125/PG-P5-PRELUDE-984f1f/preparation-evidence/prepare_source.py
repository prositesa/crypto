"""Guarded byte-exact observer adoption after the normal claim sync is terminal."""
import ast
import hashlib
import json
from pathlib import Path
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[2]
if ROOT != Path.cwd().resolve():
    raise RuntimeError("Source helper cwd differs")
TASK = Path(__file__).resolve().parent
OLD = ROOT.parent / "plan-return-verify-20261125/.cache/protection-prelude-ca81"
EXPECTED = "ca2aaa0ea64240644c64dd40ac854f3e92e2700b39f419e56cf779035a7368a7"
CLAIM = "9763e49bf93198226943050f035589eeeede1780"
source = OLD / "candidate_test.py"
body = source.read_bytes()
if hashlib.sha256(body).hexdigest() != EXPECTED:
    raise RuntimeError("Approved candidate bytes changed")
if subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip() != CLAIM:
    raise RuntimeError("Claim head moved")
if subprocess.check_output(["git", "status", "--porcelain"], cwd=ROOT, text=True).strip():
    raise RuntimeError("Preserve dirty source")
sync = json.loads((TASK / "start-sync/result.json").read_text())
if "finished" not in sync:
    raise RuntimeError("Normal claim sync is not terminal")
proposal = TASK / "proposal"
shutil.copytree(OLD, proposal, ignore=shutil.ignore_patterns("new_worker.py"))
target = ROOT / "tests/unit/service/test_native_paper_fill_protection.py"
if hashlib.sha256(target.read_bytes()).hexdigest() != "3f493fa9daa82d576838814a5107947704e5a273982ff91a0c85b558c2b968bd":
    raise RuntimeError("Current Root test differs from approved base")
target.write_bytes(body)
handoff = ROOT / "docs/HANDOFF.md"
text = handoff.read_text(encoding="utf-8")
marker = "# HANDOFF: current work\n"
row = ("\n- **P5-PROTECTION-PRELUDE-SOURCE-20261125:** Core adopted exact approved observerca2aaa0e/patchf00f8ae1 from Root047596 after authorclaim9763e49+normal sync terminal (original refusal/result retained). ONLY fill_protection test changes: earliest genuine TRADE reception, observed commit, original origin/checkpoint Writer.run and call work,32 deferred per-job decode records; same four Runtime slots/four direct operations and existing30s watchdog/max3 held retirement Tasks. All17 old outside-observer ASTs/assertions and all product/e9/functional-budget bytes held. AsyncCPU/purequeue/pre-reception/entrynow/overflow remain UNKNOWN; nested inclusive/nonadditive/overheadNOT_ISOLATED. Direct static/fullPG pending; no author runtime/native. Root owns changed diagnostic/load/current review and integration; all18/5s6s/final acceptance held OPEN. Evidence .cache/integration/p5-continuity-20261124/protection-prelude-20261125.\n")
if text.count(marker) != 1:
    raise RuntimeError("Expected current board")
handoff.write_text(text.replace(marker, marker + row, 1), encoding="utf-8", newline="\n")
ledger = ROOT / "docs/spec/mistakes-ledger.md"
with ledger.open("a", encoding="utf-8", newline="\n") as stream:
    stream.write("\n\n### 2026-11-25 — Protection prelude uses actual read operations, not the later guard body\n\nNativeca81 reached committed TRADE then expired at the first physical checkpoint read before Guard; earlier initialSYSTEM or later PROTECT_STOP spans cannot be assigned to that prelude. Read the consumed operation before measuring: origin/checkpoint use WriterThread.run; observed publication uses call. The bounded test observer now scopes that same TRADE and real resources, retains exact immutable decoder bytes for after-horizon grouping, and observes only already-held retirement Tasks after the existing functional watchdog. Keep pre-reception/uncaptured entry clock/overflow and pure queue UNKNOWN, nested costs nonadditive, no extra query, control Clock, task or deadline change. Original native archivecfb89c68/x86INFRA4ed8ff67 remain immutable; this instrumentation provides no product performance repair or phase credit.\n")
proof = {
    "root_base": "04759646e33bc9a295fd161429615ec1bff716a3", "author_claim": CLAIM,
    "normal_sync_terminal": sync,
    "source_sha256": hashlib.sha256(target.read_bytes()).hexdigest(),
    "approved_sha256": EXPECTED,
    "ast": "PASS" if ast.parse(body) else "UNKNOWN",
    "source_files": [str(target)], "runtime": "UNRUN_BY_AUTHOR",
}
(TASK / "adoption-proof.json").write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8")
print(json.dumps(proof, indent=2))
