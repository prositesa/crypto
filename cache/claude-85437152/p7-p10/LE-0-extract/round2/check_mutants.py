import importlib.util
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
WORKTREE = Path(sys.argv[1])
sys.argv = [str(HERE / "mutate_r2.py"), str(WORKTREE), str(HERE / "unused")]
spec = importlib.util.spec_from_file_location("m", HERE / "mutate_r2.py")
assert spec is not None and spec.loader is not None
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
items = module.mutants()
bad = 0
for ident, _category, _title, relative, edits in items:
    text = (WORKTREE / relative).read_text(encoding="utf-8")
    for old, _new in edits:
        count = text.count(old)
        if count != 1:
            bad += 1
            print(ident, relative, "x", count, repr(old[:90]))
print(len(items), "mutants;", bad, "invalid")
