"""Container-only cached control. It delegates every test/setup action to the held official gate."""
import base64
import json
import os
from pathlib import Path
import sys
import traceback

sys.dont_write_bytecode = True


def load(name, path):
    from types import ModuleType
    module = ModuleType(name)
    module.__file__ = str(path)
    sys.modules[name] = module
    exec(compile(Path(path).read_bytes(), str(path), "exec"), module.__dict__)
    return module


def main():
    common = load("arm_control_common", "/arm-control/common.py")
    request = json.loads(Path("/arm-input/request.json").read_text(encoding="utf-8"))
    common.verify_tree(Path("/arm-control"), request["control_pins"], exact=True)
    manifest = common.read_pinned("/arm-input/manifest.json", request["manifest_sha256"])
    selection = common.read_pinned("/arm-input/selectors.json", request["selectors_sha256"])
    common.verify_tree("/src", manifest["files"], exact=True, ignore_root_cache=True)
    if common.sha("/src/scripts/linux_gate.py") != common.GATE_SHA:
        raise ValueError("official gate pin differs")
    gate = load("arm_held_gate", "/src/scripts/linux_gate.py")
    if ".cache" not in gate.PRUNED_DIRECTORIES:
        raise ValueError("official snapshot cache pruning changed")
    chosen = common.selectors(selection, gate, manifest["files"], manifest["head"])
    run = gate._InnerRun(Path(gate.SOURCE_MOUNT))
    run.steps["source-before"] = {"exit": 0, **common.verify_tree("/src", manifest["files"], exact=True, ignore_root_cache=True)}
    good = os.uname().machine == "aarch64" and sys.version.split()[0] == "3.14.8"
    run.steps["arm-identity"] = {"exit": 0 if good else 1, "machine": os.uname().machine, "python": sys.version.split()[0]}
    try:
        if good and run.prepare():
            counts = run.steps["snapshot"]
            if counts.get("files") != len(manifest["files"]) or counts.get("skipped") != 0:
                raise ValueError("official snapshot did not copy every pinned file")
            run.steps["work-before"] = {"exit": 0, **common.verify_tree(gate.WORK, manifest["files"])}
            environment = gate.child_environment(gate.TOOLS_ENVIRONMENT)
            run.step("pip-check", (gate.VENV_PYTHON, "-m", "pip", "check"), environment)
            vp08 = (gate.VENV_PYTHON, "-I", "scripts/vp08_import_check.py")
            run.step("vp08-runtime", vp08, environment)
            run.step("vp08-dev", (*vp08, "--dev"), environment)
            run.step("ruff-src", ("ruff", "check", "--no-cache", "src"), environment)
            xml = Path(gate.SCRATCH) / "expanded-arm.xml"
            run.pytest("B", [*chosen, "--junitxml=" + str(xml)], step=gate.SPOT_STEP)
            xml_bytes = xml.read_bytes()
            run.steps["selection-coverage"] = {"exit": 1, "junit_xml_base64": base64.b64encode(xml_bytes).decode("ascii")}
            result = common.coverage(xml_bytes, chosen)
            report = run.steps[gate.SPOT_STEP].get("report")
            if not isinstance(report, dict) or result["testcases"] != report.get("outcomes", {}).get("passed") or report.get("deselected") != 0:
                raise ValueError("JUnit/official report count or deselection mismatch")
            run.steps["selection-coverage"] = {"exit": 0, **result, "junit_xml_base64": base64.b64encode(xml_bytes).decode("ascii")}
    except Exception:
        run.steps["control-error"] = {"exit": 1, "tail": traceback.format_exc()}
    finally:
        for name, tree, exact in [("source-after", "/src", True), ("work-after", gate.WORK, False)]:
            try:
                run.steps[name] = {"exit": 0, **common.verify_tree(tree, manifest["files"], exact=exact, ignore_root_cache=exact)}
            except Exception:
                run.steps[name] = {"exit": 1, "tail": traceback.format_exc()}
        try:
            common.verify_tree("/arm-control", request["control_pins"], exact=True)
            common.read_pinned("/arm-input/manifest.json", request["manifest_sha256"])
            common.read_pinned("/arm-input/selectors.json", request["selectors_sha256"])
            run.steps["control-pins-after"] = {"exit": 0}
        except Exception:
            run.steps["control-pins-after"] = {"exit": 1, "tail": traceback.format_exc()}
    return run.finish()


if __name__ == "__main__":
    raise SystemExit(main())
