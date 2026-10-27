"""Snapshot immutable source and launch exactly one OP2 diagnostic child."""

import argparse
import hashlib
import importlib.util
import json
import os
import platform
import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def save(path, value):
    with Path(path).open("x", encoding="utf-8") as handle:
        json.dump(value, handle, indent=2, sort_keys=True)
        handle.write("\n")


def inventory(root, pruned):
    return {
        p.relative_to(root).as_posix(): sha(p)
        for p in sorted(root.rglob("*"))
        if p.is_file() and not any(x in pruned for x in p.relative_to(root).parts)
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--bundle-sha256", required=True)
    args = parser.parse_args()
    here, evidence, source, work = Path("/harness"), Path("/evidence"), Path("/src"), Path("/work")
    raw = (here / "bundle.json").read_bytes()
    if hashlib.sha256(raw).hexdigest() != args.bundle_sha256:
        raise ValueError("Native bundle pin differs")
    bundle = json.loads(raw)
    for name, pin in bundle["native_harness_sha256"].items():
        if Path(name).name != name or sha(here / name) != pin:
            raise ValueError("Native harness pin differs")
    manifest = json.loads((here / "source-manifest.json").read_bytes())
    if sha(source / "scripts/linux_gate.py") != bundle["gate_sha256"]:
        raise ValueError("Native official gate changed")
    spec = importlib.util.spec_from_file_location(
        "op2_profile_native_gate", source / "scripts/linux_gate.py"
    )
    gate = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = gate
    spec.loader.exec_module(gate)
    if gate.SLOT_COUNT != 6 or gate.MEMORY_LIMIT != "4g" or gate.PYTEST_TIMEOUT_S != 7200:
        raise ValueError("Official resources changed")
    if platform.python_version() != "3.14.8" or os.geteuid() != 1000:
        raise ValueError("Wrong native owner/runtime")
    before = inventory(source, gate.PRUNED_DIRECTORIES)
    if before != manifest["files"]:
        raise ValueError("Mounted source namespace differs")
    counts = gate.snapshot(source, work)
    if inventory(work, gate.PRUNED_DIRECTORIES) != before:
        raise ValueError("Private snapshot differs")
    locks = {}
    for name in gate.IMAGE_LOCKS:
        if sha(work / name) != before[name] or sha(Path("/opt/locks") / name) != before[name]:
            raise ValueError("Native image/source lock differs")
        locks[name] = before[name]
    env = gate.child_environment(
        {
            **gate.LEG_ENVIRONMENTS["B"],
            "LC_ALL": "C",
            "PYTHONHASHSEED": "1",
            "PYTHONDONTWRITEBYTECODE": "1",
            "HYPOTHESIS_PROFILE": "dev",
        }
    )
    child_request = {
        "source_files": before,
        "source_head": manifest["head"],
        "child_sha256": bundle["native_harness_sha256"]["child.py"],
        "Pfile": bundle["Pfile"],
        "Pfile_sha256": bundle["Pfile_sha256"],
        "module": bundle["module"],
        "property_function_names": bundle["property_function_names"],
        "property_name": bundle["property_name"],
        "selector": bundle["selector"],
        "expected_profile": bundle["expected_profile"],
        "expected_versions": bundle["expected_versions"],
        "pruned_directories": sorted(gate.PRUNED_DIRECTORIES),
    }
    save(evidence / "child-request.json", child_request)
    argv = [
        gate.VENV_PYTHON,
        "-B",
        "-X",
        "utf8",
        str(here / "child.py"),
        str(evidence / "child-request.json"),
    ]
    save(
        evidence / "child-command.json",
        {
            "argv": argv,
            "environment": env,
            "subprocess_count_expected": 1,
            "pytest_entry": True,
            "offline_install": False,
            "sys_path_is_exact_local_source_not_editable_metadata": True,
        },
    )
    error = None
    child_exit = None
    # This is the only subprocess launched by the native inner driver. No pip/setup subprocess, other test selectors,
    # warmup, thorough profile or acceptance timing is present.
    with (
        (evidence / "child.stdout.log").open("xb") as stdout,
        (evidence / "child.stderr.log").open("xb") as stderr,
    ):
        try:
            child = subprocess.run(
                argv, cwd=work, env=env, stdout=stdout, stderr=stderr, timeout=300, check=False
            )
            child_exit = child.returncode
        except subprocess.TimeoutExpired as exc:
            error = {"class": "TimeoutExpired", "seconds": exc.timeout}
    after = inventory(source, gate.PRUNED_DIRECTORIES)
    private_after = inventory(work, gate.PRUNED_DIRECTORIES)
    child_result = (
        json.loads((evidence / "child-result.json").read_bytes())
        if (evidence / "child-result.json").is_file()
        else None
    )
    result = {
        "schema": "e2-op2-profile-native-v1",
        "status": "OP2_RUNTIME_DIAGNOSTIC_COMPLETE_NO_ACCEPTANCE",
        "source_head": manifest["head"],
        "selector": bundle["selector"],
        "source_pin_count": len(before),
        "locks": locks,
        "snapshot": counts,
        "source_before": before,
        "source_after": after,
        "source_unchanged": before == after,
        "private_source_after": private_after,
        "private_source_unchanged": private_after == before,
        "native_subprocess_launches": 1,
        "child_exit": child_exit,
        "error": error,
        "child": child_result,
        "raw_logs": {
            "stdout": sha(evidence / "child.stdout.log"),
            "stderr": sha(evidence / "child.stderr.log"),
        },
        "native_runtime": {
            "python": platform.python_version(),
            "platform": sys.platform,
            "machine": platform.machine(),
            "uid": os.geteuid(),
        },
        "acceptance": False,
        "timing_gate_replayed": False,
        "no_warmup_or_retry": True,
    }
    if (
        error
        or child_exit != 0
        or before != after
        or private_after != before
        or not isinstance(child_result, dict)
        or child_result.get("status") != "OP2_RUNTIME_DIAGNOSTIC_COMPLETE_NO_ACCEPTANCE"
    ):
        result["status"] = "DIAGNOSTIC_REFUSED"
    save(evidence / "native-result.json", result)
    marker = {
        key: result[key]
        for key in (
            "schema",
            "status",
            "source_head",
            "selector",
            "source_unchanged",
            "private_source_unchanged",
            "native_subprocess_launches",
            "child_exit",
            "error",
        )
    }
    marker["native_result_sha256"] = sha(evidence / "native-result.json")
    print("LINUX-GATE-RESULT " + json.dumps(marker), flush=True)
    return 0 if result["status"] == "OP2_RUNTIME_DIAGNOSTIC_COMPLETE_NO_ACCEPTANCE" else 3


if __name__ == "__main__":
    raise SystemExit(main())
