from pathlib import Path
import importlib
import json
import os
import sys
tree = Path(sys.argv[1]).resolve()
proof = Path(sys.argv[2]).resolve()
targets = json.loads(sys.argv[3])
sys.dont_write_bytecode = True
sys.path[:0] = [str(tree / "src"), str(tree)]
os.chdir(tree)
modules = {}
for relative in targets:
    module = importlib.import_module(relative.removeprefix("src/").removesuffix(".py").replace("/", "."))
    actual = Path(module.__file__).resolve()
    if actual != (tree / relative).resolve():
        raise RuntimeError("Canonical/installed import escaped harness: " + str(actual))
    modules[relative] = str(actual)
proof.write_text(json.dumps({"python": sys.version, "executable": sys.executable, "modules": modules}, indent=2) + "\n", encoding="utf-8")
import pytest
raise SystemExit(pytest.main(sys.argv[4:]))
