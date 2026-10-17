"""Scratch helper: make every '# --- title ---...' separator comment of the named files 99 wide."""

import pathlib
import re
import sys

for name in sys.argv[1:]:
    path = pathlib.Path(name)
    text = path.read_text(encoding="utf-8")
    out = []
    for line in text.split("\n"):
        match = re.match(r"^(\s*)# --- (.+?) -+$", line)
        if match:
            head = f"{match.group(1)}# --- {match.group(2)} "
            line = head + "-" * (99 - len(head))
        out.append(line)
    path.write_text("\n".join(out), encoding="utf-8", newline="\n")
