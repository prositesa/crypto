import os
import sys

root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(root, "src"), root]
os.chdir(root)
from importlinter.cli import lint_imports  # noqa: E402

raise SystemExit(lint_imports(cache_dir=os.path.join(root, ".tmp-e11", "il-cache")))
