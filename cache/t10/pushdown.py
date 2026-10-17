"""Scratch: wrap over-long PROSE lines (docstrings, comments) by pushing the overflow down."""

import re
import sys
from pathlib import Path

WIDTH = 100
BULLET = re.compile(r"^\s*(\*|-|\d+\.)\s+")


def indent_of(line: str) -> str:
    return line[: len(line) - len(line.lstrip())]


def fix(path: str) -> None:
    file = Path(path)
    lines = file.read_text(encoding="utf-8").split("\n")
    i = 0
    skipped = []
    while i < len(lines):
        line = lines[i]
        if len(line) <= WIDTH:
            i += 1
            continue
        stripped = line.strip()
        if stripped.endswith('"""') and (stripped.startswith('"""') or stripped.startswith(('r"""',))):
            skipped.append((i + 1, line))
            i += 1
            continue
        cut = line.rfind(" ", 0, WIDTH + 1)
        if cut <= len(indent_of(line)):
            skipped.append((i + 1, line))
            i += 1
            continue
        head, tail = line[:cut].rstrip(), line[cut + 1 :]
        comment = stripped.startswith("#")
        bullet = BULLET.match(line) is not None
        base = indent_of(line)
        cont = base + ("# " if comment and False else "") + ("  " if bullet else "")
        lines[i] = head
        nxt = lines[i + 1] if i + 1 < len(lines) else ""
        nstrip = nxt.strip()
        joinable = (
            nstrip
            and not BULLET.match(nxt)
            and not nstrip.startswith(('"""', "#"))
            and not nstrip.endswith('"""') is False
            and indent_of(nxt) == cont
        )
        if comment:
            prefix = base + "# "
            body = tail
            nxt_is_comment = nstrip.startswith("#")
            if nxt_is_comment:
                lines[i + 1] = prefix + body + " " + nstrip.lstrip("#").strip()
            else:
                lines.insert(i + 1, prefix + body)
        elif joinable or (nstrip and indent_of(nxt) == cont and not BULLET.match(nxt) and not nstrip.startswith('"""')):
            lines[i + 1] = cont + tail + " " + nstrip
        else:
            lines.insert(i + 1, cont + tail)
        i += 1
    file.write_text("\n".join(lines), encoding="utf-8", newline="\n")
    for number, text in skipped:
        print(f"SKIPPED {path}:{number}: {text.strip()[:90]}")


for name in sys.argv[1:]:
    fix(name)
