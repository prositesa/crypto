"""Append a scratch snippet to a worktree file: append.py SNIPPET TARGET."""

import sys
from pathlib import Path

snippet = Path(sys.argv[1]).read_text(encoding="utf-8")
target = Path(sys.argv[2])
text = target.read_text(encoding="utf-8")
target.write_text(text.rstrip("\n") + "\n" + snippet, encoding="utf-8", newline="\n")
print("appended", len(snippet))
