"""Byte-exact TEST-FIRST adoption after published claim and terminal normal sync."""
import ast
import hashlib
import json
from pathlib import Path
import shutil
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
if ROOT != Path.cwd().resolve():
    raise RuntimeError("Test-first adoption cwd differs")
BASE = "d9589a886ed72ed608646f548b5ecccdcfbe53ac"
CLAIM = "f567af9792d7dd0d373ddedec8d649905e0bce93"
PATH = "tests/unit/service/test_native_paper_protection.py"
OLD = ROOT.parent / "protection-prelude-20261125/.cache/runtime-retirement-20261125"
def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)
if git("rev-parse", "HEAD").decode().strip() != CLAIM or git("status", "--porcelain").strip():
    raise RuntimeError("Preserve moved/dirty test claim")
sync = json.loads((HERE / "start-sync/result.json").read_text())
if "finished" not in sync:
    raise RuntimeError("Normal claim sync not terminal")
current = (ROOT / PATH).read_bytes()
if current != git("show", BASE + ":" + PATH):
    raise RuntimeError("Root test changed before exact adoption")
candidate = (OLD / "test_native_paper_protection.py").read_bytes()
if hashlib.sha256(candidate).hexdigest() != "d9db86dd3de176f5da125b999b9bd9e45b8b14eb8cd686ad835de4db8d54aec9":
    raise RuntimeError("Approved regression bytes changed")
shutil.copytree(OLD, HERE / "proposal")
(ROOT / PATH).write_bytes(candidate)
handoff = ROOT / "docs/HANDOFF.md"
text = handoff.read_text(encoding="utf-8")
marker = "# HANDOFF: current work\n"
if text.count(marker) != 1:
    raise RuntimeError("Expected current board")
row = ("\n- **P5-RUNTIME-RETIREMENT-TEST-FIRST-SOURCE-20261125:** Core adopted ONLY exact testd9db86dd/patch0dae1c62 after authorclaimf567af97+normal sync terminal (original GitHub50086273093 and successful exact push retry preserved). Actual Runtime/Protection/RetainedJob/Store/product and observer984f remain BYTE-HELD: proposed Runtime69eceb85 still CACHE ONLY. New real-producer control injects one original Writer error, observes full Protection.close entry, holds actual finally/barrier behind a gate, requires physical publisher join before original error reaches child and external full close waits borrowed resources. Only failed control permits exact-borrower child cancellation after gate release; unexpected siblings/debt preserved and test RED never converted. Functional audited setup/HTTP waits30s are test-only, funding age3s and unchanged genuine5s6s consumer/source stay held. Current direct static/full frozenPG pending; Root alone runs ONE bounded old-product causal RED, then decides later product ACK. No author runtime/native/Store edit/phase credit; all18 OPEN.\n")
handoff.write_text(text.replace(marker, marker + row, 1), encoding="utf-8", newline="\n")
with (ROOT / "docs/spec/mistakes-ledger.md").open("a", encoding="utf-8", newline="\n") as stream:
    stream.write("\n\n### 2026-11-25 — Prove a pending-child retirement cycle before changing the join\n\nThe984f x86 watchdog retained Runtime._retire→Protection.close and a pending protection child while the native publisher was absent; capped stacks alone do not prove every hidden wait. This TEST-FIRST control uses the real producer/Runtime/Writer, original error object and actual cleanup barrier: the child must receive its error after physical reap while full lifetime remains held. Old-product actual RED is still required before Runtime69eceb85. Failure cleanup must release test gates and select only children whose borrower is this exact caller; preserve unexpected siblings/debt and the original failure, never set retired flags or cancel to pass. Setup transport/gate/DB waits are explicit functional constructors, while all production limits/freshness remain unchanged.\n")
proof = {"base": BASE, "claim": CLAIM, "sync_terminal": sync, "test_sha256": hashlib.sha256(candidate).hexdigest(), "source_mode": "TEST_ONLY_OLD_PRODUCT", "ast": "PASS" if ast.parse(candidate) else "UNKNOWN", "runtime": "UNRUN_BY_AUTHOR"}
(HERE / "adoption-proof.json").write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8")
print(json.dumps(proof))
