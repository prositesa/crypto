"""Use latest P5 owner status rows; preserve old versions in Git/cache history."""
import hashlib
import json
from pathlib import Path
import subprocess

A = Path(__file__).resolve().parent / "documentation-successor-89db"
W = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-p5-final-union-01a20b61")
A.mkdir(exist_ok=False)
def git(*args):
    return subprocess.check_output(["git", "-C", str(W), *args])
assert git("rev-parse", "HEAD").decode().strip() == "107031e1a08d3eeff818dd3d303dfe64fbfb73d9"
assert git("rev-parse", "MERGE_HEAD").decode().strip() == "89db91dcca8d1bb004867343bc2dfe3f562a5cf6"
raw = (W / "docs/HANDOFF.md").read_bytes()
(A / "raw-HANDOFF.md").write_bytes(raw)
lines = raw.splitlines(keepends=True)
output = []
state = "normal"
choices = []
ours = []
theirs = []
for line in lines:
    if line.startswith(b"<<<<<<< "):
        assert state == "normal"
        state, ours, theirs = "ours", [], []
    elif line.startswith(b"======="):
        assert state == "ours"
        state = "theirs"
    elif line.startswith(b">>>>>>> "):
        assert state == "theirs"
        assert all(x.startswith(b"| P5-") or x.startswith(b"| Phase5 full closure |") for x in ours + theirs)
        output.extend(theirs)
        choices.append({"choice": "latestP5ownerrows", "old_rows": [x.decode() for x in ours], "new_rows": [x.decode() for x in theirs]})
        state = "normal"
    elif state == "ours":
        ours.append(line)
    elif state == "theirs":
        theirs.append(line)
    else:
        output.append(line)
assert state == "normal" and len(choices) == 2
line = b'- **P6-P5-DOCUMENTATION-SUCCESSOR-89DB-20261125:** Ordinary merge of published P5 89db91dcca onto actual source-union107031; incoming delta is ONLY docs/HANDOFF.md and phase5/report. All non-doc objects remain exactly source-equation107031. Current P5 owner status rows/report now preserve actual NEW4 stale-market RED, x86 protection-horizon RED and native checkpoint-deadline RED with immutable archives; older differing table snapshots remain in both Git parents and canonical raw stages. No current P5 runtime/phase pass is inferred. Root P6 private/source ownership and separate UNADOPTED owner11 proposal unchanged. Next current-main5a45 public-source integration and exact-context review/full normal static; no B/native on known HYG/financial debt.\n\n'
resolved = line + b"".join(output)
(W / "docs/HANDOFF.md").write_bytes(resolved)
(A / "resolved-HANDOFF.md").write_bytes(resolved)
report = (W / "docs/evidence/phase-5/report.md").read_bytes()
assert report == git("show", "89db91dcca8d1bb004867343bc2dfe3f562a5cf6:docs/evidence/phase-5/report.md")
record = {"choices": choices, "report_exact_latestP5": True, "non_conflict_HF_bytes_held": True,
          "files": [{"path": "docs/HANDOFF.md", "sha256": hashlib.sha256(resolved).hexdigest()},
                    {"path": "docs/evidence/phase-5/report.md", "sha256": hashlib.sha256(report).hexdigest()}],
          "old_source_merge": "107031e1a08d3eeff818dd3d303dfe64fbfb73d9", "latestP5": "89db91dcca8d1bb004867343bc2dfe3f562a5cf6", "all_non_doc_unchanged": True}
(A / "RESOLUTION.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"docs_only": True, "owner_matrix_hunks": len(choices)}))
