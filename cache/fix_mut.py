import re
p = ".cache/mutate_ctl.py"
s = open(p, encoding="utf-8").read()
# join the broken multi-line string literals back into single-line literals with \n escapes
def repl(m):
    return m.group(0).replace("\n", "\n")
s = re.sub(r'"    if on:\n(?:[^"]*)"', repl, s)
s = re.sub(r'"    if restrictions\.enable_futures:\n(?:[^"]*)"', repl, s)
open(p, "w", encoding="utf-8").write(s)
