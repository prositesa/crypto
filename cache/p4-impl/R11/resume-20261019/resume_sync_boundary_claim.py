"""Resume the existing claim and SAME memory after the user's explicit resume."""
from datetime import datetime, timezone
from pathlib import Path
import hashlib
import json

ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent
SESSION = "01a15a21-a1e7-7a20-af71-fa75846e9445"
STAMP = datetime.now(timezone.utc).isoformat()
NOTE = f"""- ACTIVE SAME-TASK RESUME {STAMP}; win-naji/main/Codex {SESSION}.
  User explicitly said 'كمل', lifting the 2026-10-20 temporary pause. Successor
  continues the existing P4/R11 claim and existing shared Claude memory in place.
  Start sync completed at main1362b81c: no code/state conflicts; router drift5
  observed only. Native risk-source Windows291/Linux296 GREEN evidence reused.
  FIRST unfinished step is bounded sync continuity repair: OpenAI prefix ASCII
  left-token boundary, filter-cache invalidation and real positive/negative plus
  hermetic cache/SAME-memory tests. Own ONLY scripts/sync_state.py and existing
  tests/unit/scaffold/test_sync_state.py for this prerequisite; agents read-only.
  Claim commit and normal sync MUST precede those edits. Prior diagnosis4a8e9026
  proves6 selected cache blobs absent/10 benign filename/schema hits; SAME2 notes
  and pause code1362b81c already published. Do not execute old partial helpers.
  After focused/static/gate GREEN: normal sync, exact selective publication proof,
  then original-config/guard/full-source R11 integration. No new checkout, branch,
  memory, task lane, router deployment or LIVE authority. FullR11 remains incomplete.

"""
backup = HERE / ("sync-boundary-resume-before-" + STAMP.replace(":", "").replace(".", ""))
backup.mkdir()
records = []

def write_existing(path: Path, updated: bytes) -> None:
    original = path.read_bytes()
    target = backup / (path.name if path.parent.name != "memory" else "memory-" + path.name)
    target.write_bytes(original)
    path.write_bytes(updated)
    records.append({"path": str(path), "before": hashlib.sha256(original).hexdigest(),
                    "after": hashlib.sha256(updated).hexdigest()})

handoff = ROOT / "docs/HANDOFF.md"
raw = handoff.read_bytes()
assert SESSION.encode() not in raw, "claim already inserted"
marker = b"- USER-REQUESTED TEMPORARY PAUSE 2026-10-20T05:32:19.379563+00:00;"
assert raw.count(marker) == 1
raw = raw.replace(marker, NOTE.encode("utf-8") + marker, 1)
lines = raw.splitlines(keepends=True)
for index, line in enumerate(lines):
    if line.startswith(b"| three-way sync, handoff docs, merge check |"):
        lines[index] = (f"| three-way sync, handoff docs, merge check | laptop `win-naji`, Codex successor `{SESSION}` | ACTIVE SAME-task continuity prerequisite 2026-10-20: repair bounded OpenAI identifier false hit, invalidate filter stat cache, verify genuine-key blocking and exact cache/SAME-memory roundtrip; claim/sync before source edits. Earlier three-way work DONE. |\n").encode()
    elif line.startswith(b"| P4 chunk B (R8-R14,"):
        line = line.replace(b"successor session `01a15413-2b0a-7552-9ff4-1858db01f3cc`", f"successor session `{SESSION}`".encode(), 1)
        line = line.replace(b"| PAUSED by user 2026-10-20;", b"| ACTIVE explicit user resume 2026-10-20; continuity repair first;", 1)
        lines[index] = line
write_existing(handoff, b"".join(lines))
decisions = ROOT / "docs/spec/readme-answers.md"
decision = """

## 2026-10-20 — Resume the same paused work

User: "كمل". This explicitly resumes the SAME P4/R11 task after the temporary
pause. Continue in original CRYPTO/main with the existing claim and shared Claude
memory. Complete the pending bounded sync false-positive repair and exact evidence
publication first, then continue R11. Reuse unchanged successful checks. This does
not change any product limit, required gate, router deployment or LIVE authority.
"""
write_existing(decisions, decisions.read_bytes() + decision.encode("utf-8"))
memory = Path("C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory")
for name in ("MEMORY.md", "project_ai-trader-desktop.md"):
    path = memory / name
    raw = path.read_bytes()
    marker = b"CURRENT 2026-10-20T05:32:19.379563+00:00 USER-REQUESTED TEMPORARY PAUSE;"
    assert raw.count(marker) == 1
    current = f"CURRENT {STAMP} ACTIVE SAME user-resumed claim; bounded continuity repair first.\n".encode()
    write_existing(path, raw.replace(marker, current + NOTE.encode("utf-8") + marker, 1))
(HERE / "sync-boundary-resume-claim.json").write_text(json.dumps({"at": STAMP, "session": SESSION,
    "machine": "win-naji", "files": records}, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"claimed": True, "at": STAMP, "files": len(records)}))
