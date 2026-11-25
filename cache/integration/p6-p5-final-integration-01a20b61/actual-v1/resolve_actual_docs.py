"""Adopt measured docs conflict unions and bind the precise source merge scope."""
import hashlib
import json
from pathlib import Path
import subprocess

AREA = Path(__file__).resolve().parent
DOC = AREA.parent / "doc-resolution-v1"
WT = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-p5-final-union-01a20b61")
proof = json.loads((DOC / "SOURCE-GUARD.json").read_text())
claim_hf = subprocess.check_output(["git", "-C", str(WT), "show", "754ba355f3de7146f61ce9d94e975c11874173bd:docs/HANDOFF.md"])
claim = claim_hf.split(b"\n\n", 1)[0] + b"\n\n"
assert b"P6-P5-COMMITTED-SOURCE-ORDINARY-ASSEMBLY-CLAIM-20261125" in claim
result = b'- **P6-P5-PUBLISHED-SOURCE-ACTUAL-ORDINARY-UNION-20261125 / p6_completion_driver:** Actual isolated assembly adopts published P5 a8363197b0413a85308f29fd3a2d3c550752affa onto Root dae78/claim754ba by ordinary history-preserving merge. Source equation verified against cache e09a6f40:32 exact committed P5 files +ONE exactP5 order-record fixture with only released enum2 assertions; current server76a44/adminb909/test_server33c137 exactRoot. Public CoreServer/R3 AST and all409 explicit Root privateBrain/Source17/Kernel/IMAGE/Runtime/P2/R10 paths held; latest P5 b2d3 paths exact. Initial raw auto merge had three identical duplicate protocol definitions (Ruff F811=3), removed only their second bodies (after0); currentRoot metadata-vs-financial observer remains on real orders.list. Docs preserve both HF/lesson/ledger streams and choose owner current P5 report; all raw stages are archived in canonical p6-p5-final-integration-01a20b61. Two shallow projections arrive already fixed by committed P5, not by new protected edits. Separate HYG/real-lifetime/Phase6-key owner11 proposal ba7519 remains UNADOPTED; no whole-file ownership transfer. SAME exact-context review and ONE original full normal static are PENDING on the clean resulting head. No runtime/B/native/default/real900s/PAPER/wholephase/main/train/release/deploy acceptance.\n\n'
lesson = b'\n\n## Clean Git auto merges can duplicate the same protocol methods (2026-11-25)\n\nWhen both branches add the same protocol methods at different class positions, Git can report a clean file while retaining both definitions. The actual P5/P6 merge produced two identical copies each of FakePublicHub.trade_universe, trade_detail and borrow_trade_detail. Existing Ruff measured three F811 findings. Remove only the second identical bodies, preserve one complete body from each branch and all surrounding tests, and run the existing full-file Ruff check on that auto-merged file. The corrected file is byte-exact to the current Root fixture and Ruff reports zero findings. This is merge-context evidence, not product runtime or phase acceptance; no new duplicate guard is needed because the existing lint guard detects it. Canonical evidence: .cache/integration/p6-p5-final-integration-01a20b61/v1/{SERVER-TEST-SEMANTIC-RESOLUTION.json,SEMANTIC-AUTO-MERGE-BEFORE-LINT.json,CACHE-TEXT-STATIC.json}.\n'
ledger = b'\n\n## 2026-11-25: ordinary P5/P6 auto-merge duplicate protocol methods\n\nMeasured boundary: raw ordinary merge of Root dae78 and published P5 a836 duplicated three identical FakePublicHub method bodies; existing Ruff F811=3. Contextual correction removes only the second identical copies, retains every method body and surrounding assertion, and produces exactRoot fixture33c137 with Ruff0. Existing full-file Ruff is the automated guard; no waiver, new authority fence or mirrored test was added. Server/admin conflicts retain currentRoot contracts, metadata reads remain separate from the genuine orders.list financial-integrity observer. Evidence .cache/integration/p6-p5-final-integration-01a20b61/v1; actual merge claim754ba follows terminal normal sync67236 LOCK_HELD without bypass. New HYG/keys/protected11 proposal stays UNADOPTED; review/full normal static/runtime/phase acceptance remain separately pending.\n'
rows = []
for path, spec in proof["documents"].items():
    data = (DOC / "source" / path).read_bytes()
    assert hashlib.sha256(data).hexdigest() == spec["sha256"]
    raw = (WT / path).read_bytes()
    snap = AREA / "raw-actual-docs" / path
    snap.parent.mkdir(parents=True, exist_ok=True)
    snap.write_bytes(raw)
    if path == "docs/HANDOFF.md":
        assert claim not in data
        data = result + claim + data
    elif path == "docs/spec/lessons.md":
        data += lesson
    elif path == "docs/spec/mistakes-ledger.md":
        data += ledger
    data.decode("utf-8", errors="strict")
    assert not any(line.startswith((b"<<<<<<< ", b"=======", b">>>>>>> ")) for line in data.splitlines())
    (WT / path).write_bytes(data)
    final = AREA / "resolved-docs" / path
    final.parent.mkdir(parents=True, exist_ok=True)
    final.write_bytes(data)
    rows.append({"path": path, "cache_union_sha256": spec["sha256"],
                 "actual_after_sha256": hashlib.sha256(data).hexdigest(),
                 "changes_beyond_measured_union": "current claim+result" if path == "docs/HANDOFF.md" else "measured lesson/ledger" if path != "docs/evidence/phase-5/report.md" else "NONE; owner P5 exact"})
(AREA / "ACTUAL-DOCS-RESOLUTION.json").write_text(json.dumps({"files": rows, "no_code_or_owner11_changed": True}, indent=2) + "\n", encoding="utf-8")
names = subprocess.check_output(["git", "-C", str(WT), "diff", "--name-only", "HEAD"]).decode().splitlines()
assert len(names) == len(set(names))
(AREA / "EXPLICIT-COMMIT-FILES.json").write_text(json.dumps(names, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"docs_resolved": len(rows), "explicit_files": len(names), "source_changed": False}))
