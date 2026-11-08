import importlib.util
import os
import pathlib
import sys

root = pathlib.Path(r"C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-paper-issuer")
os.chdir(root)
sys.path[:0] = [str(root / "src"), str(root)]
for name in ("trader", "trader_domain"):
    spec = importlib.util.find_spec(name)
    assert spec is not None
    paths = ([] if spec.origin is None else [pathlib.Path(spec.origin)]) + [
        pathlib.Path(path) for path in spec.submodule_search_locations or ()
    ]
    assert paths and all(path.resolve().is_relative_to((root / "src").resolve()) for path in paths)
    print(name, [str(path) for path in paths], flush=True)
from importlinter.cli import lint_imports

passed = lint_imports(
    config_filename=str(root / "pyproject.toml"),
    cache_dir=str(pathlib.Path(__file__).resolve().parent / "import-cache"),
)
raise SystemExit(passed)
