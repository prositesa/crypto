from pathlib import Path
import sys, importlib.util
root = Path(r"C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-reconciliation-runtime")
sys.path[:0] = [str(root / "src"), str(root)]
for name in ("trader", "trader_domain", "trader_harness", "trader_shim", "trader_ctl", "trader_dash", "trader_lab", "trader_safebox", "tests"):
    spec = importlib.util.find_spec(name)
    assert spec is not None and spec.origin is not None
    assert Path(spec.origin).resolve().is_relative_to(root.resolve()), (name, spec.origin)
    print("ACTUAL_TASK_SOURCE", name, spec.origin, flush=True)
from importlinter.cli import lint_imports
sys.argv = ["lint-imports", "--no-cache"]
lint_imports()
