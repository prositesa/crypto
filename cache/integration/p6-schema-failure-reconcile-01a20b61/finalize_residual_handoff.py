"""Record the completed static and sync facts in this helper's own handoff row."""
from pathlib import Path

path = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-service-observers-01a20b61/docs/HANDOFF.md")
text = path.read_text(encoding="utf-8")
changes = (
    ("current tracked static3 at actual-residual-static.", "current tracked static3 GREEN at actual-residual-static."),
    ("Own extra sync57206 remains running and is preserved, not used as another source authorization gate.",
     "Own extra normal sync57206 later completed exit0/up3990/down0/conflicts0 with127205 deletion refusals and drift5 preserved; no force/deletion override or complete-mirror claim. Custody of the finite helper scope RETURNS to Root with this clean source delivery; no helper source writer remains."),
)
for old, new in changes:
    assert text.count(old) == 1
    text = text.replace(old, new, 1)
path.write_text(text, encoding="utf-8", newline="\n")
