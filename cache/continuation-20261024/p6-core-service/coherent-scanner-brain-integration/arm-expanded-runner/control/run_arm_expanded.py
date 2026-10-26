"""Prepared affected-ARM component runner. ROOT must review and explicitly launch it once."""
import argparse
import base64
import json
from pathlib import Path
import shutil
import stat
import sys
import traceback
import zipfile

sys.dont_write_bytecode = True


def load(name, path):
    from types import ModuleType
    module = ModuleType(name)
    module.__file__ = str(path)
    sys.modules[name] = module
    exec(compile(Path(path).read_bytes(), str(path), "exec"), module.__dict__)
    return module


def image_info(gate, image_id):
    done = gate._docker(["docker", "image", "inspect", image_id])
    if done.returncode != 0:
        raise ValueError("existing pinned image unavailable; no build or pull permitted")
    rows = json.loads(done.stdout)
    if len(rows) != 1 or rows[0].get("Id") != image_id or rows[0].get("Os") != "linux" or rows[0].get("Architecture") != "arm64":
        raise ValueError("pinned image is not linux/arm64")
    return {key: rows[0].get(key) for key in ("Id", "Os", "Architecture", "RepoTags", "RepoDigests")}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", required=True, type=Path)
    parser.add_argument("--manifest-sha256", required=True)
    parser.add_argument("--selectors", required=True, type=Path)
    parser.add_argument("--selectors-sha256", required=True)
    parser.add_argument("--control-manifest-sha256", required=True)
    parser.add_argument("--image-id", required=True)
    parser.add_argument("--label", required=True)
    args = parser.parse_args()
    here = Path(__file__).resolve().parent
    common = load("arm_control_common", here / "common.py")
    pins = common.read_pinned(here.parent / "control-manifest.json", args.control_manifest_sha256)
    common.verify_tree(here, pins, exact=True)
    archive = args.archive.resolve(strict=True)
    manifest = common.read_pinned(archive / "manifest.json", args.manifest_sha256)
    if set(manifest) != {"head", "files", "archive_sha256"} or len(manifest["head"]) != 40:
        raise ValueError("archive manifest shape differs")
    if common.sha(archive / "source.zip") != manifest["archive_sha256"]:
        raise ValueError("archive ZIP pin differs")
    with zipfile.ZipFile(archive / "source.zip") as zipped:
        rows = zipped.infolist()
        members = [r for r in rows if not r.is_dir()]
        if len({r.filename for r in rows}) != len(rows) or {r.filename for r in members} != set(manifest["files"]):
            raise ValueError("ZIP file membership differs")
        import hashlib
        for row in rows:
            if stat.S_ISLNK(row.external_attr >> 16):
                raise ValueError("ZIP symlink refused")
            if row.is_dir():
                if not common.valid_rel(row.filename.rstrip("/")) or not any(n.startswith(row.filename) for n in manifest["files"]):
                    raise ValueError("ZIP directory is not a manifest ancestor")
            elif not common.valid_rel(row.filename) or hashlib.sha256(zipped.read(row)).hexdigest() != manifest["files"][row.filename]:
                raise ValueError("ZIP member pin differs")
    source = archive / "source"
    common.verify_tree(source, manifest["files"], exact=True, ignore_root_cache=True)
    if common.sha(source / "scripts/linux_gate.py") != common.GATE_SHA:
        raise ValueError("held official gate differs")
    gate = load("arm_held_gate", source / "scripts/linux_gate.py")
    if ".cache" not in gate.PRUNED_DIRECTORIES:
        raise ValueError("official snapshot cache pruning changed")
    gate.validate_label(args.label)
    if (here.parent / "runs" / args.label).exists():
        raise ValueError("fresh label required; no repeat or overwrite")
    selected = common.read_pinned(args.selectors, args.selectors_sha256)
    chosen = common.selectors(selected, gate, manifest["files"], manifest["head"])
    run_dir = gate.new_run_directory(args.label, here.parent / "runs")
    final = {"status": "UNQUALIFIED", "findings": [], "head": manifest["head"], "archive_sha256": manifest["archive_sha256"], "manifest_sha256": args.manifest_sha256, "label": args.label, "official_cli_arm64_verdict": False, "component_only": True}
    try:
        tag, key = gate.runner_tag("arm64", source)
        if not args.image_id.startswith("sha256:") or len(args.image_id) != 71 or gate._image_id(tag) != args.image_id:
            raise ValueError("explicit image ID differs from the held official arm64 tag")
        common.write(run_dir / "image-before.json", image_info(gate, args.image_id))
        input_dir = run_dir / "input"
        input_dir.mkdir()
        shutil.copyfile(archive / "manifest.json", input_dir / "manifest.json")
        shutil.copyfile(args.selectors, input_dir / "selectors.json")
        request = {"control_pins": pins, "manifest_sha256": args.manifest_sha256, "selectors_sha256": args.selectors_sha256}
        common.write(input_dir / "request.json", request)
        request_pin = common.sha(input_dir / "request.json")
        spec = gate.ContainerSpec(image=args.image_id, command=(gate.VENV_PYTHON, "-I", "/arm-control/inner.py"), platform="linux/arm64", mounts=(gate.source_mount(source), gate.Mount(target=gate.SCRATCH), gate.Mount(target="/arm-control", source=str(here), kind="bind", readonly=True), gate.Mount(target="/arm-input", source=str(input_dir), kind="bind", readonly=True)), labels=gate._labels(args.label, "arm-expanded-component"))
        common.write(run_dir / "launch.json", {"tag": tag, "key": key, "image_id": args.image_id, "platform": spec.platform, "network": spec.network, "user": spec.user, "env": spec.env, "command": spec.command, "mounts": [m.option() for m in spec.mounts], "test_files": chosen, "mandatory_steps": common.MANDATORY, "source_files": len(manifest["files"]), "no_monkeypatches_or_build": True})
        outcome = gate.run_container(spec, run_dir / "container.log", gate.ARM64_TIMEOUT_S, echo=True)
        common.write(run_dir / "official-container-outcome.json", {"name": outcome.name, "exit_code": outcome.exit_code, "timed_out": outcome.timed_out, "result": outcome.result})
        findings = gate._infra_problems({"arm-expanded": outcome})
        if outcome.exit_code != 0:
            findings.append("container exit was not zero: " + str(outcome.exit_code))
        if outcome.result is not None:
            result = outcome.result
            steps = result.get("steps")
            if not isinstance(steps, dict):
                raise ValueError("missing official steps mapping")
            findings += gate.single_findings(steps)
            if result.get("machine") != "aarch64" or result.get("python") != "3.14.8":
                findings.append("actual architecture or Python is unqualified")
            required = {*common.MANDATORY, "source-before", "source-after", "work-before", "work-after", "arm-identity", "selection-coverage", "control-pins-after"}
            if not required <= steps.keys() or any(type(steps[n].get("exit")) is not int or steps[n]["exit"] != 0 for n in required if n in steps):
                findings.append("mandatory or qualification steps missing/failed")
            report = steps.get(gate.SPOT_STEP, {}).get("report")
            if not isinstance(report, dict) or report.get("deselected") != 0 or any(report.get("outcomes", {}).get(k, 0) for k in ("failed", "error", "collect", "skipped", "xfailed", "xpassed")):
                findings.append("nonpassing, skipped, deselected or incomplete official report")
            evidence = steps.get("selection-coverage", {})
            xml_bytes = base64.b64decode(evidence.get("junit_xml_base64", ""), validate=True)
            (run_dir / "pytest.xml").write_bytes(xml_bytes)
            verified = common.coverage(xml_bytes, chosen)
            if verified["testcases"] != report.get("outcomes", {}).get("passed"):
                findings.append("host coverage differs from official report")
            common.write(run_dir / "coverage.json", verified)
            common.write(run_dir / "official-result.json", result)
            final["machine"] = result.get("machine")
            final["python"] = result.get("python")
        final["findings"] = findings
        common.read_pinned(input_dir / "request.json", request_pin)
        common.read_pinned(input_dir / "manifest.json", args.manifest_sha256)
        common.read_pinned(input_dir / "selectors.json", args.selectors_sha256)
        common.write(run_dir / "image-after.json", image_info(gate, args.image_id))
        if gate._image_id(tag) != args.image_id:
            raise ValueError("official arm64 tag changed during the run")
        if not findings:
            final["status"] = "QUALIFIED_AFFECTED_ARM_COMPONENT_GREEN"
    except BaseException:
        final["findings"].append(traceback.format_exc())
    finally:
        try:
            common.read_pinned(archive / "manifest.json", args.manifest_sha256)
            if common.sha(archive / "source.zip") != manifest["archive_sha256"]:
                raise ValueError("archive ZIP changed during the run")
            final["source_after"] = common.verify_tree(source, manifest["files"], exact=True, ignore_root_cache=True)
            common.verify_tree(here, pins, exact=True)
            common.read_pinned(here.parent / "control-manifest.json", args.control_manifest_sha256)
        except BaseException:
            final["findings"].append(traceback.format_exc())
        if final["findings"]:
            final["status"] = "UNQUALIFIED"
        final["raw_log_sha256"] = common.sha(run_dir / "container.log") if (run_dir / "container.log").is_file() else None
        common.write(run_dir / "final.json", final)
    print(json.dumps(final, ensure_ascii=False), flush=True)
    return 0 if final["status"] == "QUALIFIED_AFFECTED_ARM_COMPONENT_GREEN" else 3


if __name__ == "__main__":
    try:
        code = main()
    except BaseException:
        print(json.dumps({"status": "UNQUALIFIED_INPUT_OR_CONTROL_REFUSAL", "traceback": traceback.format_exc()}), flush=True)
        code = 3
    raise SystemExit(code)
