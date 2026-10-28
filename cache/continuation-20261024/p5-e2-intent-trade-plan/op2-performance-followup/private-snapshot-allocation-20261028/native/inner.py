"""Affected correctness only; no fixture replay or timing acceptance."""
import importlib.util
import json
import platform
import subprocess
import sys
import traceback
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import BUNDLE, HEAD, MANIFEST_SHA, ZIP_SHA, inventory, load, normalize_recorders, qualify_green, require, sha, verify, write
CONTROL, OUT, ARCHIVE, SOURCE, WORK = map(Path, ("/allocation-control", "/allocation-evidence", "/allocation-archive", "/src", "/work"))
leg, controls_json = sys.argv[1:]
controls = json.loads(controls_json)
require(leg in {"A", "B"} and set(controls) == set(BUNDLE), "exact leg/control bundle required")
verify(CONTROL, controls)
require(sha((ARCHIVE / "manifest.json").read_bytes()) == MANIFEST_SHA and sha((ARCHIVE / "source.zip").read_bytes()) == ZIP_SHA, "archive input identity")
manifest = load(ARCHIVE / "manifest.json")
pins = manifest["files"]
require(manifest["head"] == HEAD and len(pins) == 1579, "source snapshot identity")
verify(SOURCE, pins)
spec = importlib.util.spec_from_file_location("allocation_frozen_gate", SOURCE / "scripts/linux_gate.py")
gate = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = gate
spec.loader.exec_module(gate)
selectors = load(CONTROL / "selectors.json")[leg]
require(len(selectors) == (13 if leg == "A" else 12), "affected selector count")
result = {"status": "RUNNING", "leg": leg, "source_head": HEAD, "python": sys.version.split()[0], "machine": platform.machine(), "timing_credit": 0, "selectors": selectors}
pristine = None
code = 1
try:
    require(sys.platform == "linux" and sys.version.split()[0] == "3.14.8" and platform.machine() == "x86_64", "qualified Linux runtime differs")
    require(inventory(SOURCE, gate.PRUNED_DIRECTORIES) == pins, "immutable full source inventory")
    verify(WORK, pins)
    pristine = inventory(WORK, gate.PRUNED_DIRECTORIES)
    command = gate.leg_command(str(OUT / "pytest-official.json"), ["-p", "observer", "--allocation-observation=" + str(OUT / "observation.json"), "--hypothesis-profile=" + ("thorough" if leg == "A" else "dev"), "--hypothesis-show-statistics", *selectors])
    command[1:1] = ["-B", "-X", "pycache_prefix=/scratch/allocation-pytest-" + leg]
    environment = gate.child_environment({**gate.LEG_ENVIRONMENTS[leg], "PYTHONPATH": str(CONTROL), "PYTHONDONTWRITEBYTECODE": "1"})
    with (OUT / "pytest.log").open("wb") as log:
        done = subprocess.run(command, cwd=WORK, env=environment, stdout=log, stderr=subprocess.STDOUT, timeout=gate.PYTEST_TIMEOUT_S, check=False)
    require(done.returncode == 0 and (OUT / "pytest-official.json").is_file() and (OUT / "observation.json").is_file(), "pytest/recorder failed")
    report, observation = normalize_recorders(load(OUT / "pytest-official.json"), load(OUT / "observation.json"), pristine)
    write(OUT / "canonical-official.json", report)
    write(OUT / "canonical-observation.json", observation)
    result["qualification"] = qualify_green(report, observation, selectors)
    result["status"] = "AFFECTED_CORRECTNESS_GREEN_ONLY"
    code = 0
except BaseException as exc:
    result.update(status="RED_OR_UNQUALIFIED", failure=str(exc))
    (OUT / "failure.log").write_text(traceback.format_exc(), encoding="utf-8")
finally:
    try:
        verify(CONTROL, controls)
        require(sha((ARCHIVE / "manifest.json").read_bytes()) == MANIFEST_SHA and sha((ARCHIVE / "source.zip").read_bytes()) == ZIP_SHA, "archive changed after run")
        require(inventory(SOURCE, gate.PRUNED_DIRECTORIES) == pins, "source changed after run")
        if pristine is not None:
            require(inventory(WORK, gate.PRUNED_DIRECTORIES) == pristine, "scratch changed after run")
        result["source_ZIP_controls_scratch_before_after_held"] = True
    except BaseException as exc:
        result.update(status="RED_OR_UNQUALIFIED", identity_failure=str(exc))
        code = 1
    result["acceptance_exit"] = code
    write(OUT / "native-result.json", result)
    print(json.dumps(result), flush=True)
raise SystemExit(code)
