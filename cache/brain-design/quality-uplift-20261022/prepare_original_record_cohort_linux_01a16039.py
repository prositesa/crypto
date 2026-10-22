"""Pin minimal actual dependencies; no product import or actual source mutation."""
from pathlib import Path
import ast
import hashlib
import json
import shutil

here = Path(__file__).resolve().parent
project = here.parents[2]
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
assert sha(here / "original-record-cohort-root-cache-scope.json") == "bea6576380d528ffa107cbb39cba010deb7c021b1d67197015952749db756a48"
out = here / "original-record-cohort-v1"
out.mkdir()
source = out / "source"
source.mkdir()
pending = ["trader_domain.brain_records", "trader_domain.brain_scoring", "trader_domain.brain_pack", "trader_domain.brain_wire"]
chosen = set()
while pending:
    name = pending.pop()
    relative = Path("src") / Path(*name.split("."))
    relative = relative.with_suffix(".py") if (project / relative.with_suffix(".py")).is_file() else relative / "__init__.py"
    if relative in chosen:
        continue
    chosen.add(relative)
    tree = ast.parse((project / relative).read_bytes())
    for n in ast.walk(tree):
        if isinstance(n, ast.ImportFrom) and n.module and n.module.startswith("trader_domain"):
            pending.append(n.module)
        elif isinstance(n, ast.Import):
            pending.extend(a.name for a in n.names if a.name.startswith("trader_domain"))
for relative in ["pyproject.toml", "src/trader_domain/__init__.py", "src/trader_domain/py.typed", "tests/__init__.py", "tests/unit/__init__.py", "tests/unit/brain/__init__.py", "tests/unit/brain/pack_builders.py"]:
    chosen.add(Path(relative))
pins = {}
for relative in sorted(chosen):
    target = source / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(project / relative, target)
    pins[relative.as_posix()] = sha(target)
(out / "base-pins.json").write_bytes((json.dumps(pins, indent=2) + "\n").encode())
old = project / ".cache/ai-tools/provider-subscription-audit-20261021/grounded-transport-v1"
for name in ["run_inner.py", "run_linux.py", "pytest.ini", "format_new_01a16039.py"]:
    text = (old / name).read_bytes().decode()
    text = text.replace("src/trader_harness/providers/grounding.py", "src/trader_domain/brain_calibration_cohort.py")
    text = text.replace("trader_harness.providers.grounding", "trader_domain.brain_calibration_cohort")
    text = text.replace("tests/test_grounded_transport.py", "tests/unit/brain/test_calibration_cohort.py")
    text = text.replace("grounded-transport", "original-record-cohort")
    (out / name).write_bytes(text.encode())
print(out, len(pins))
