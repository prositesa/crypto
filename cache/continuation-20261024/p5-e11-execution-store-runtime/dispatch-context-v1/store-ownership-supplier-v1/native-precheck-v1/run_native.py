"""Released focused E11 legs through the unchanged frozen official gate."""

import ast

import hashlib

import importlib.util

import json

import os

import stat

import sys

import zipfile

from pathlib import Path



HERE = Path(__file__).resolve().parent

ARCHIVE = Path(r"C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/linux-archives/P5-E11-OWNERSHIP-SOURCE-20261029")

SOURCE = ARCHIVE / "source"



def sha(path):

    return hashlib.sha256(path.read_bytes()).hexdigest()



def require(value, why):

    if not value:

        raise ValueError(why)



def write(path, value):

    path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")



def inventory(root, pruned):

    require(stat.S_ISDIR(root.lstat().st_mode) and not root.is_symlink(), "source root must be a real directory")

    found = {}

    actual_dirs = {"."}

    for current, directories, names in os.walk(root, followlinks=False):

        directories[:] = sorted(set(directories) - set(pruned))

        for name in directories:

            directory = Path(current) / name

            require(stat.S_ISDIR(directory.lstat().st_mode) and not directory.is_symlink(), "source directory symlink/type")

            actual_dirs.add(directory.relative_to(root).as_posix())

        for name in sorted(names):

            path = Path(current) / name

            require(stat.S_ISREG(path.lstat().st_mode) and not path.is_symlink(), "source special file")

            found[path.relative_to(root).as_posix()] = sha(path)

    expected_dirs = {"."}

    for name in found:

        expected_dirs.update(str(p) for p in Path(name).parents if str(p) != ".")

    expected_dirs = {Path(name).as_posix() for name in expected_dirs}

    require(actual_dirs == expected_dirs, "source directory inventory drift")

    return found



def authorize():
    pins_path = HERE / "native-control-pins.json"
    ready_path = HERE / "prepared-for-review.json"
    release_path = HERE / "ROOT-native-release.json"
    controls = json.loads(pins_path.read_text(encoding="utf-8"))
    require(all(sha(HERE / name) == pin for name, pin in controls.items()), "controls exact")
    ready = json.loads(ready_path.read_text(encoding="utf-8"))
    require(ready.get("control_pins") == controls and ready.get("control_pins_sha256") == sha(pins_path), "prepared/controlpins binding")
    plan = json.loads((HERE / "native-spec.json").read_text(encoding="utf-8"))
    release = json.loads(release_path.read_text(encoding="utf-8"))
    require(release.get("status") == "RELEASED_ONE_STOCK_OWNERSHIP_A30_B20" and release.get("source_head") == plan["source_head"] and release.get("prepared_sha256") == sha(ready_path) and release.get("control_pins_sha256") == sha(pins_path), "exact Root ownership A30/B20 release")
    return controls, {"release": sha(release_path), "prepared": sha(ready_path), "control_pins": sha(pins_path)}


def main():

    controls, initial_authorization = authorize()
    plan = json.loads((HERE / "native-spec.json").read_text(encoding="utf-8"))
    require(not any((HERE / name).exists() for name in ("native-result.json", "native-A.log", "native-B.log")), "no prior invocation; no autoretry")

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

    report = {"source_head": plan["source_head"], "source_manifest_sha256": plan["source_manifest_sha256"], "source_zip_sha256": plan["source_zip_sha256"], "files": plan["source_count"], "image_id": plan["expected_image"], "image_tag": tag, "image_key": key, "status": "RUNNING", "legs": {}}

    write(HERE / "native-result.json", report)

    def run_leg(leg):

        label = plan["label_prefix"] + leg + plan["label_date_suffix"]

        spec = gate.leg_spec(plan["expected_image"], label, leg, plan["selectors_" + leg])

        outcome = gate.run_container(spec, HERE / ("native-" + leg + ".log"), gate.PYTEST_TIMEOUT_S, echo=False)

        return leg, {"exit": outcome.exit_code, "timed_out": outcome.timed_out, "summary": outcome.result, "log_sha256": sha(HERE / ("native-" + leg + ".log"))}

    try:

        issues = []

        for leg in ("A", "B"):

            current_controls, current_authorization = authorize()
            require(current_controls == controls and current_authorization == initial_authorization, "Root authorization before each leg")
            identity()
            require(gate._image_id(tag) == plan["expected_image"], "image before each leg")
            _, value = run_leg(leg)
            report["legs"][leg] = value
            write(HERE / "native-result.json", report)
            identity()
            current_controls, current_authorization = authorize()
            require(current_controls == controls and current_authorization == initial_authorization, "Root authorization after each leg")
            require(gate._image_id(tag) == plan["expected_image"], "image after each leg")

            result = value["summary"]

            if value["exit"] != 0 or value["timed_out"] or result is None:

                issues.append(leg + " failed/infra")

                break

            if result["python"] != plan["expected_python"] or result["machine"] != plan["expected_machine"]:

                issues.append(leg + " runtime identity")

            steps = result["steps"]

            if set(steps) != {"snapshot", "install", "pytest-" + leg} or any(s["exit"] != 0 for s in steps.values()):

                issues.append(leg + " step failure")

            if steps["snapshot"].get("files") != plan["source_count"] or steps["snapshot"].get("skipped") != 0:

                issues.append(leg + " snapshot inventory")

            issues.extend(gate.single_findings(steps))
            observed = steps["pytest-" + leg].get("report") or {}

            if observed.get("outcomes") != {"passed": plan["expected_counts"][leg]} or observed.get("deselected") != 0 or observed.get("failures") or observed.get("skips"):

                issues.append(leg + " functional count/outcome")

            if issues:
                break  # B is never launched after a RED/unqualified A.

        report["issues"] = issues

        report["status"] = "BOUNDED_LINUX_OWNERSHIP_A30_B20_GREEN" if not issues and set(report["legs"]) == {"A", "B"} else "RED_OR_UNQUALIFIED"

    except BaseException as exc:

        report["status"] = "RED_OR_UNQUALIFIED"

        report["failure_type"] = type(exc).__name__

        report["failure"] = str(exc)

    finally:

        try:

            final_controls, final_authorization = authorize()
            require(final_controls == controls and final_authorization == initial_authorization, "release/prepared/controlpins after exact")
            identity()

            require(all(sha(HERE / name) == pin for name, pin in controls.items()), "control identity after")

            require(gate._image_id(tag) == plan["expected_image"], "image tag drift")

            report["all_source_ZIP_manifest_image_before_after_exact"] = True

        except BaseException as exc:

            report["status"] = "RED_OR_UNQUALIFIED"

            report["identity_failure"] = str(exc)

        write(HERE / "native-result.json", report)

    print(json.dumps({"status": report["status"], "source_head": plan["source_head"], "issues": report.get("issues"), "identity_held": report.get("all_source_ZIP_manifest_image_before_after_exact")}))

    return 0 if report["status"] == "BOUNDED_LINUX_OWNERSHIP_A30_B20_GREEN" else 1



if __name__ == "__main__":

    raise SystemExit(main())

