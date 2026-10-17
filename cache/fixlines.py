import re, sys
for p in sys.argv[1:]:
    s = open(p, encoding="utf-8", newline="").read().replace("\r\n", "\n")
    out = []
    for line in s.split("\n"):
        m = re.match(r"^(# --- .*? )-{6,}$", line)
        if m and len(line) > 100:
            head = m.group(1)
            line = head + "-" * max(6, 99 - len(head))
        out.append(line)
    open(p, "w", encoding="utf-8", newline="\n").write("\n".join(out))
