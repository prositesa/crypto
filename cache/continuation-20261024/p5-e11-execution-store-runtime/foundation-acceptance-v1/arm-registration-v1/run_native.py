"""Released focused E11 legs through the unchanged frozen official gate."""
import ast
import concurrent.futures
import hashlib
import importlib.util
import json
import os
import stat
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ARCHIVE = Path(r"C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/linux-archives/P5-E11-FOUNDATION-ARM-REGISTRATION-SOURCE-20261028")
SOURCE = ARCHIVE / "source"

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def require(value, why):
    if not value:
        raise ValueError(why)

def write(path, value):
    path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")

def inventory(root, pruned):
    found = {}
    for current, directories, names in os.walk(root, followlinks=False):
        directories[:] = sorted(set(directories) - set(pruned))
        for name in directories:
            require(not (Path(current) / name).is_symlink(), "source directory symlink")
        for name in sorted(names):
            path = Path(current) / name
            require(stat.S_ISREG(path.lstat().st_mode) and not path.is_symlink(), "source special file")
            found[path.relative_to(root).as_posix()] = sha(path)
    return found

def main():
    controls = json.loads((HERE / "native-control-pins.json").read_text(encoding="utf-8"))
    require(all(sha(HERE / name) == pin for name, pin in controls.items()), "control identity before")
    plan = json.loads((HERE / "native-spec.json").read_text(encoding="utf-8"))
    require(sha(ARCHIVE / "manifest.json") == plan["source_manifest_sha256"], "manifest drift")
    manifest = json.loads((ARCHIVE / "manifest.json").read_text(encoding="utf-8"))
    require(manifest["head"] == plan["source_head"] and len(manifest["files"]) == plan["source_count"], "source binding")
    gate_path = SOURCE / "scripts/linux_gate.py"
    require(sha(gate_path) == plan["gate_sha256"] == manifest["files"]["scripts/linux_gate.py"], "gate pin before import")
    module_spec = importlib.util.spec_from_file_location("e11_frozen_gate", gate_path)
    gate = importlib.util.module_from_spec(module_spec)
    sys.modules[module_spec.name] = gate
    module_spec.loader.exec_module(gate)
    def identity():
        require(sha(ARCHIVE / "manifest.json") == plan["source_manifest_sha256"], "manifest drift")
        require(sha(ARCHIVE / "source.zip") == plan["source_zip_sha256"], "ZIP drift")
        require(inventory(SOURCE, gate.PRUNED_DIRECTORIES) == manifest["files"], "all source pins/inventory/type drift")
        with zipfile.ZipFile(ARCHIVE / "source.zip") as package:
            entries = [e for e in package.infolist() if not e.is_dir()]
            require(len(entries) == len(manifest["files"]) and {e.filename for e in entries} == set(manifest["files"]), "ZIP inventory")
            require(all(hashlib.sha256(package.read(e)).hexdigest() == manifest["files"][e.filename] for e in entries), "ZIP member pins")
    identity()
    for leg in ("A", "B"):
        for selector in plan["selectors_" + leg]:
            rel, qualified = selector.split("::")
            name, bracket, suffix = qualified.partition("[")
            tree = ast.parse((SOURCE / rel).read_text(encoding="utf-8"))
            matches = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == name]
            require(len(matches) == 1, "literal selector")
            if bracket:
                require(suffix.endswith("]"), "literal parameter suffix")
                variants = []
                for deco in matches[0].decorator_list:
                    if isinstance(deco, ast.Call) and isinstance(deco.func, ast.Attribute) and deco.func.attr == "parametrize":
                        require(len(deco.args) >= 2 and isinstance(deco.args[1], (ast.List, ast.Tuple)), "literal parameter values")
                        variants.extend(ast.literal_eval(item) for item in deco.args[1].elts)
                require(suffix[:-1] in variants, "literal selected parameter value")
            for n in ast.walk(tree):
                if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "parametrize":
                    names = ast.literal_eval(n.args[0])
                    require("request" not in ([x.strip() for x in names.split(",")] if isinstance(names, str) else names), "reserved request")
    tag, key = gate.runner_tag("amd64", SOURCE)
    require(gate._image_exists(tag) and gate._image_id(tag) == plan["expected_image"], "exact existing offline image required")
    arm_tag, arm_key = gate.runner_tag("arm64", SOURCE)
    require(gate._image_exists(arm_tag) and gate._image_id(arm_tag) == plan["arm_image"], "exact offline ARM image")
    report = {"source_head": plan["source_head"], "source_manifest_sha256": plan["source_manifest_sha256"], "source_zip_sha256": plan["source_zip_sha256"], "files": plan["source_count"], "image_id": plan["expected_image"], "image_tag": tag, "image_key": key, "status": "RUNNING", "legs": {}}
    write(HERE / "native-result.json", report)
    def run_leg(leg):
        label = "P5-E11-ARM-REGISTRATION-" + leg + "-20261028"
        spec = gate.leg_spec(plan["expected_image"], label, leg, plan["selectors_" + leg])
        outcome = gate.run_container(spec, HERE / ("native-" + leg + ".log"), gate.PYTEST_TIMEOUT_S, echo=False)
        return leg, {"exit": outcome.exit_code, "timed_out": outcome.timed_out, "summary": outcome.result, "log_sha256": sha(HERE / ("native-" + leg + ".log"))}
    try:
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            for leg, value in pool.map(run_leg, ("A", "B")):
                report["legs"][leg] = value
                write(HERE / "native-result.json", report)
        issues = []
        for leg in ("A", "B"):
            value = report["legs"][leg]
            result = value["summary"]
            if value["exit"] != 0 or value["timed_out"] or result is None:
                issues.append(leg + " failed/infra")
                continue
            if result["python"] != plan["expected_python"] or result["machine"] != plan["expected_machine"]:
                issues.append(leg + " runtime identity")
            steps = result["steps"]
            if set(steps) != {"snapshot", "install", "pytest-" + leg} or any(s["exit"] != 0 for s in steps.values()):
                issues.append(leg + " step failure")
            if steps["snapshot"].get("files") != plan["source_count"] or steps["snapshot"].get("skipped") != 0:
                issues.append(leg + " snapshot inventory")
            observed = steps["pytest-" + leg].get("report") or {}
            if observed.get("outcomes") != {"passed": plan["expected_counts"][leg]} or observed.get("deselected") != 0 or observed.get("failures") or observed.get("skips"):
                issues.append(leg + " functional count/outcome")
        require(not issues, "affected A2/B2 registration guard refused; ARM not launched")
        arm_spec = gate.uid_fixture_spec(
            gate.ContainerSpec(
                image=plan["arm_image"],
                command=(gate.VENV_PYTHON, "-I", "-B", "/registration-control/arm10_inner.py"),
                platform="linux/arm64",
                mounts=(gate.source_mount(SOURCE), gate.Mount(target=gate.SCRATCH),
                        gate.Mount(target="/registration-control", source=str(HERE), kind="bind", readonly=True)),
                labels=gate._labels("P5-E11-FOUNDATION-NEW10-20261028", "arm64"),
            ), gate.ARM64_TIMEOUT_S,
        )
        require(not arm_spec.network and arm_spec.platform == "linux/arm64" and arm_spec.user == "0:0" and not arm_spec.env, "original ARM spec defaults")
        outcome = gate.run_container(arm_spec, HERE / "native-ARM10.log", gate.ARM64_TIMEOUT_S, echo=False)
        summary = outcome.result
        report["ARM10"] = {"exit": outcome.exit_code, "timed_out": outcome.timed_out, "summary": summary,
                           "image_id": plan["arm_image"], "image_tag": arm_tag, "image_key": arm_key,
                           "log_sha256": sha(HERE / "native-ARM10.log")}
        if outcome.exit_code != 0 or outcome.timed_out or summary is None:
            issues.append("ARM10 failed/infra")
        else:
            if summary["machine"] != plan["expected_arm_machine"] or summary["python"] != plan["expected_python"]:
                issues.append("ARM10 runtime identity")
            steps = summary["steps"]
            if set(steps) != {"snapshot", "install", "pip-check", "vp08-runtime", "vp08-dev", "ruff-src", gate.SPOT_STEP}:
                issues.append("ARM10 original step inventory")
            issues += gate.single_findings(steps)
            if steps.get("snapshot", {}).get("files") != plan["source_count"] or steps.get("snapshot", {}).get("skipped") != 0:
                issues.append("ARM10 snapshot identity")
            observed = steps.get(gate.SPOT_STEP, {}).get("report") or {}
            if observed.get("deselected") != 0 or set(observed.get("outcomes", {})) != {"passed"}:
                issues.append("ARM10 non-pass/deselection")
        report["issues"] = issues
        report["status"] = "BOUNDED_LINUX_FOUNDATION_ARM10_REGISTRATION_GREEN" if not issues else "RED_OR_UNQUALIFIED"
    except BaseException as exc:
        report["status"] = "RED_OR_UNQUALIFIED"
        report["failure_type"] = type(exc).__name__
        report["failure"] = str(exc)
    finally:
        try:
            identity()
            require(all(sha(HERE / name) == pin for name, pin in controls.items()), "control identity after")
            require(gate._image_id(tag) == plan["expected_image"], "image tag drift")
            require(gate._image_id(arm_tag) == plan["arm_image"], "ARM image tag drift")
            report["all_source_ZIP_manifest_image_before_after_exact"] = True
        except BaseException as exc:
            report["status"] = "RED_OR_UNQUALIFIED"
            report["identity_failure"] = str(exc)
        write(HERE / "native-result.json", report)
    print(json.dumps({"status": report["status"], "source_head": plan["source_head"], "issues": report.get("issues"), "identity_held": report.get("all_source_ZIP_manifest_image_before_after_exact")}))
    return 0 if report["status"] == "BOUNDED_LINUX_FOUNDATION_ARM10_REGISTRATION_GREEN" else 1

if __name__ == "__main__":
    raise SystemExit(main())
