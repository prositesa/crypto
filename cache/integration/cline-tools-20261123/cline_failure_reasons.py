"""Group the failures of a linux_gate pytest log by their final raised code (log parsing only, no product code)."""

import collections
import re
import sys
from pathlib import Path

HEADER = re.compile(r"^_{3,} (\S.*?) _{3,}$")
CODE = re.compile(r"\b([A-Z][A-Z0-9]+(?:_[A-Z0-9]+){2,})\b")


def sections(lines):
    name, body = None, []
    for line in lines:
        m = HEADER.match(line)
        if m:
            if name:
                yield name, body
            name, body = m.group(1), []
        elif name:
            body.append(line)
    if name:
        yield name, body


def reason(body):
    raised = [l for l in body if l.startswith("E ") or "raise " in l or l.startswith(("src/", "tests/"))]
    for line in reversed(raised):
        if "not this current source" in line:
            return "CONFIG_NOT_CURRENT_SOURCE"
        m = CODE.search(line)
        if m and not m.group(1).startswith(("FUNCTIONAL_", "LINUX_GATE")):
            return m.group(1)
    for line in reversed(body):
        if line.startswith("E "):
            return line[1:].strip()[:90]
    return "(unknown)"


def main():
    src = Path(sys.argv[1])
    if src.name == "summary.json":
        import json

        report = json.loads(src.read_text(encoding="utf-8"))["steps"]
        report = next(v for k, v in report.items() if k.startswith("pytest"))["report"]
        rows = [(f["id"], reason(f["lines"])) for f in report["failures"]]
    else:
        log = src.read_text(encoding="utf-8", errors="replace").splitlines()
        rows = [(name, reason(body)) for name, body in sections(log) if "test" in name and "summary" not in name]
    out = Path(sys.argv[2])
    out.write_text("\n".join(f"{r}\t{n}" for n, r in rows) + "\n", encoding="utf-8")
    for code, count in collections.Counter(r for _, r in rows).most_common():
        print(f"{count:4d}  {code}")
    print("sections:", len(rows))


main()
