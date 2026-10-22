"""Pin minimal actual L0 closure; no project import or provider execution."""
from pathlib import Path
import ast
import hashlib
import json
import shutil

here = Path(__file__).resolve().parent
project = here.parents[2]
scope = here / "provider-dispatch-root-scope-01a16039.json"
assert hashlib.sha256(scope.read_bytes()).hexdigest() == "31564211b5c2fe9c5e86674370e2807d82d03c139d6372bad703915d8f1b1b09"
new = here / "provider-dispatch-v1"
new.mkdir()
source = new / "source"
source.mkdir()
pending = ["trader_domain.brain_catalog", "trader_domain.brain_ensemble", "trader_domain.brain_wire"]
chosen = set()
while pending:
    module = pending.pop()
    relative = Path("src") / Path(*module.split("."))
    relative = relative.with_suffix(".py") if (project / relative.with_suffix(".py")).is_file() else relative / "__init__.py"
    if relative in chosen:
        continue
    assert (project / relative).is_file(), relative
    chosen.add(relative)
    tree = ast.parse((project / relative).read_bytes())
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module and node.module.startswith("trader_domain"):
            pending.append(node.module)
            for alias in node.names:
                child = node.module + "." + alias.name
                if (project / "src" / Path(*child.split(".")).with_suffix(".py")).is_file():
                    pending.append(child)
        elif isinstance(node, ast.Import):
            pending.extend(a.name for a in node.names if a.name.startswith("trader_domain"))
for text in ["pyproject.toml", "src/trader_domain/__init__.py", "src/trader_domain/py.typed", "src/trader_harness/__init__.py", "src/trader_harness/providers/__init__.py", "tests/__init__.py"]:
    chosen.add(Path(text))
pins = {}
for relative in sorted(chosen):
    target = source / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(project / relative, target)
    pins[relative.as_posix()] = hashlib.sha256(target.read_bytes()).hexdigest()
(new / "closure-pins.json").write_bytes((json.dumps(pins, indent=2) + "\n").encode())
(new / "pytest.ini").write_bytes(b'[pytest]\naddopts = --strict-markers --strict-config\nfilterwarnings = error\n')
print(new, len(pins))
