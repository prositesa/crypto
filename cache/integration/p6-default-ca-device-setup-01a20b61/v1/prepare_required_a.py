"""Commit terminal B/static facts, keeping explicit RETURN pending required A1."""

from pathlib import Path
import subprocess
import sys

C = Path("C:/Users/NSDAA/CRYPTO")
R = C / ".claude/worktrees/p6-default-ca-device-setup-01a20b61"
CODE = "6107d2b44b93f00ba6de5645ad563479ef91a545"
hf = R / "docs/HANDOFF.md"
raw = hf.read_bytes()
raw = raw.replace(b"P6 DEFAULTCA DEVICE SETUP EXPLICIT RETURN5", b"P6 DEFAULTCA DEVICE SETUP COMPONENT RESULTS; REQUIRED A1 PENDING")
raw = raw.replace(b"RETURN EXCLUSIVELY to RootP6 all five released paths in this clean docs-only successor", b"All five released paths remain writer-held while original required A1 runs from this clean docs-only successor")
raw = raw.replace(b"No child source writer or runtime remains.", b"Source5 is fixed; no native/SSH job exists. Original A1 remains pending before final source RETURN.", 1)
raw = raw.replace(b"and explicit custody returns to Root", b"and final custody return follows required A1")
hf.write_bytes(raw)
for name in ("docs/spec/lessons.md", "docs/spec/mistakes-ledger.md"):
    path = R / name
    raw = path.read_bytes()
    # The failed checked-commit correctly rejected only our new trailing blank;
    # retain all prior source/history and place the measured note in our own section.
    start = raw.index(b"Actual follow-through (2026-11-25): code6107")
    note = raw[start:].strip().replace(b"and explicit custody returns to Root", b"and final custody return follows required A1")
    old = raw[:start]
    if name.endswith("lessons.md"):
        anchor = old.index(b"- Initialize existing-state consumers before native application startup")
    else:
        anchor = old.index(b"## 2026-11-25 - Supply original device initialization")
    end = old.index(b"\n\n", anchor) + 2
    if name.endswith("mistakes-ledger.md"):
        end = old.index(b"\n\n", end) + 2
    final = old[:end] + note + b"\n\n" + old[end:]
    path.write_bytes(final.rstrip(b"\r\n") + b"\n")
subprocess.run([sys.executable, "-I", str(C / "_wf/codex-01a20b61/checked_commit.py"), "--repo", str(R), "--expected-head", CODE,
                "--message", "docs: retain actual native device lifecycle controls before required A1", "--push", "HEAD:codex/p6-default-ca-device-setup-01a20b61",
                "docs/HANDOFF.md", "docs/spec/lessons.md", "docs/spec/mistakes-ledger.md"], check=True)
print(subprocess.check_output(["git", "-C", str(R), "rev-parse", "HEAD"]).decode().strip())
