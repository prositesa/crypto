import re
import sys

for p in sys.argv[1:]:
    s = open(p, encoding="utf-8", newline="").read()
    out = []
    for line in s.split("\n"):
        if line.startswith("# --- ") and len(line) > 100:
            m = re.match(r"^(# --- .*?) -{3,}$", line)
            head = m.group(1) if m else line
            line = head + " " + "-" * max(3, 100 - len(head) - 1)
        out.append(line)
    open(p, "w", encoding="utf-8", newline="\n").write("\n".join(out))
