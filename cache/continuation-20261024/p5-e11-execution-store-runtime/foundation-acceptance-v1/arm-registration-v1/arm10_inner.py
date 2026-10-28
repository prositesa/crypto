"""Only the approved ARM selector subset differs from frozen original arm64_main."""
import hashlib,importlib.util,json,sys
from pathlib import Path
CONTROL=Path("/registration-control")
plan=json.loads((CONTROL/"native-spec.json").read_text(encoding="utf-8"))
pins=json.loads((CONTROL/"native-control-pins.json").read_text(encoding="utf-8"))
for name,pin in pins.items():
 assert hashlib.sha256((CONTROL/name).read_bytes()).hexdigest()==pin,name
path=Path("/src/scripts/linux_gate.py")
assert hashlib.sha256(path.read_bytes()).hexdigest()==plan["gate_sha256"]
spec=importlib.util.spec_from_file_location("official_arm10_frozen",path)
gate=importlib.util.module_from_spec(spec);sys.modules[spec.name]=gate;spec.loader.exec_module(gate)
assert len(gate.ARM64_SPOT_TESTS)==56 and tuple(gate.ARM64_SPOT_TESTS[-10:])==tuple(plan["arm_selectors"])
assert len(plan["arm_selectors"])==10 and len(set(plan["arm_selectors"]))==10
run=gate._InnerRun(Path(gate.SOURCE_MOUNT))
if not run.prepare():raise SystemExit(run.finish())
environment=gate.child_environment(gate.TOOLS_ENVIRONMENT)
run.step("pip-check",(gate.VENV_PYTHON,"-m","pip","check"),environment)
vp08=(gate.VENV_PYTHON,"-I","scripts/vp08_import_check.py")
run.step("vp08-runtime",vp08,environment)
run.step("vp08-dev",(*vp08,"--dev"),environment)
run.step("ruff-src",("ruff","check","--no-cache","src"),environment)
run.pytest("B",plan["arm_selectors"],step=gate.SPOT_STEP)
raise SystemExit(run.finish())
