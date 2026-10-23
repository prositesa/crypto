import sys, importlib.util
from pathlib import Path
spec = importlib.util.spec_from_file_location("r2", sys.argv[1]); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
tree = Path(sys.argv[2])
for ident, edits in m.rm.M:
    for f, b, a in edits:
        c = (tree / f).read_text(encoding="utf-8").count(b)
        if c != 1: print("BAD", ident, f, c)
print("checked", len(m.rm.M))
