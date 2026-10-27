"""ROOT-only one original OP2/dev100 cProfile diagnostic; never acceptance."""

import argparse
import hashlib
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
BUNDLE_SHA = "d978ed724d00ad8fa0683fd221f66265702d31f158ba8cdeb87808509ead476d"


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read(path):
    return json.loads(Path(path).read_bytes())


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


def image_state(image):
    fmt = '{{.Id}}\n{{.Architecture}}\n{{.Os}}\n{{index .Config.Labels "trader.linux-gate.key"}}'
    done = subprocess.run(
        ["docker", "image", "inspect", "--format", fmt, image],
        capture_output=True,
        text=True,
        check=False,
        timeout=30,
    )
    lines = done.stdout.strip().splitlines()
    if done.returncode != 0 or len(lines) != 4:
        raise ValueError("Pinned existing local image inspect refused; no build/pull")
    return dict(zip(("id", "architecture", "os", "gate_key"), lines))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root-release", type=Path, required=True)
    parser.add_argument("--root-release-sha256", required=True)
    parser.add_argument("--host-sha256", required=True)
    args = parser.parse_args()
    if sha(__file__) != args.host_sha256 or sha(HERE / "bundle.json") != BUNDLE_SHA:
        raise ValueError("Reviewed host/bundle changed")
    bundle = read(HERE / "bundle.json")
    for name, pin in bundle["native_harness_sha256"].items():
        if Path(name).name != name or sha(HERE / name) != pin:
            raise ValueError("Native harness changed")
    archive = Path(bundle["archive"]).resolve()
    source = archive / "source"
    releasepath = args.root_release.resolve()
    if releasepath.parent != HERE or sha(releasepath) != args.root_release_sha256:
        raise ValueError("Exact local ROOT authority receipt required")
    release = read(releasepath)
    expected = {
        "schema": "e2-op2-profile-release-v1",
        "owner": "ROOT",
        "native_execution_authorized": True,
        "diagnostic_only": True,
        "source_head": bundle["source_head"],
        "manifest_sha256": bundle["manifest_sha256"],
        "ZIP_sha256": bundle["ZIP_sha256"],
        "bundle_sha256": BUNDLE_SHA,
        "host_sha256": args.host_sha256,
        "image_id": bundle["image_id"],
        "single_op2_child": True,
        "other_selectors_authorized": False,
        "selector": bundle["selector"],
        "profile": "dev",
        "max_examples": 100,
        "acceptance": False,
    }
    if any(release.get(k) != v for k, v in expected.items()):
        raise ValueError("ROOT release does not match this OP2 runtime diagnostic packet")
    if (
        sha(archive / "manifest.json") != bundle["manifest_sha256"]
        or sha(archive / "source.zip") != bundle["ZIP_sha256"]
    ):
        raise ValueError("Immutable archive differs")
    if sha(source / "scripts/linux_gate.py") != bundle["gate_sha256"]:
        raise ValueError("Official gate changed")
    spec = importlib.util.spec_from_file_location(
        "op2_profile_official_gate", source / "scripts/linux_gate.py"
    )
    gate = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = gate
    spec.loader.exec_module(gate)
    if gate.SLOT_COUNT != 6 or gate.MEMORY_LIMIT != "4g" or gate.PYTEST_TIMEOUT_S != 7200:
        raise ValueError("Official resource policy changed")
    manifest = read(archive / "manifest.json")
    before = inventory(source, gate.PRUNED_DIRECTORIES)
    if before != manifest["files"] or len(before) != 1567:
        raise ValueError("Actual full source namespace differs")
    native = HERE / "native-once"
    native.mkdir(exist_ok=False)
    save(
        native / "native-once.json",
        {
            "status": "RESERVED_ONCE_NO_AUTORETRY",
            "source_head": bundle["source_head"],
            "root_release_sha256": args.root_release_sha256,
        },
    )
    expected_image = {
        "id": bundle["image_id"],
        "architecture": "amd64",
        "os": "linux",
        "gate_key": bundle["image_key"],
    }
    image_before = image_state(bundle["image_id"])
    if image_before != expected_image:
        raise ValueError("Actual official image identity/key differs")
    save(
        native / "host-before.json",
        {
            "source_files": before,
            "manifest_sha256": sha(archive / "manifest.json"),
            "ZIP_sha256": sha(archive / "source.zip"),
            "image": image_before,
            "host_sha256": sha(__file__),
            "bundle_sha256": BUNDLE_SHA,
            "release_sha256": args.root_release_sha256,
        },
    )
    env = {
        **gate.LEG_ENVIRONMENTS["B"],
        "LC_ALL": "C",
        "PYTHONHASHSEED": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
        "HYPOTHESIS_PROFILE": "dev",
    }
    container = gate.ContainerSpec(
        image=bundle["image_id"],
        network=False,
        command=(gate.VENV_PYTHON, "-I", "-B", "/harness/inner.py", "--bundle-sha256", BUNDLE_SHA),
        mounts=(
            gate.source_mount(source),
            gate.Mount(target="/harness", source=str(HERE), kind="bind", readonly=True),
            gate.Mount(target="/evidence", source=str(native), kind="bind"),
            gate.Mount(target=gate.SCRATCH),
        ),
        env=tuple(sorted(env.items())),
        labels=(
            (gate.LABEL_KEY, "1"),
            (gate.LABEL_KEY + ".label", "P5-E2-OP2-RUNTIME-DIAGNOSTIC-017C8A1D-V1"),
            (gate.LABEL_KEY + ".step", "op2-runtime-diagnostic"),
        ),
    )
    if container.user != "1000:1000":
        raise ValueError("Wrong official user")
    save(
        native / "launch-spec.json",
        {
            "command": container.command,
            "mounts": [x.option() for x in container.mounts],
            "environment": env,
            "user": container.user,
            "memory": gate.MEMORY_LIMIT,
            "slots": gate.SLOT_COUNT,
            "network": "none",
            "pull": "never",
            "CPU_flags_added": [],
            "native_subprocess_expected": 1,
            "one_selected_original_OP2_only": bundle["selector"],
            "acceptance": False,
        },
    )
    outcome = None
    error = None
    try:
        outcome = gate.run_container(
            container, native / "container.log", gate.PYTEST_TIMEOUT_S, echo=True
        )
    except BaseException as exc:
        error = {"class": type(exc).__name__, "message": str(exc)}
    after = {}
    try:
        after = inventory(source, gate.PRUNED_DIRECTORIES)
    except BaseException as exc:
        error = error or {"class": type(exc).__name__, "message": "post-source inventory failed"}
    image_after = None
    try:
        image_after = image_state(bundle["image_id"])
    except BaseException as exc:
        error = error or {"class": type(exc).__name__, "message": str(exc)}
    native_record = None
    native_pin = None
    if (native / "native-result.json").is_file():
        native_record = read(native / "native-result.json")
        native_pin = sha(native / "native-result.json")
    result = {
        "schema": "e2-op2-profile-host-result-v1",
        "status": "OP2_RUNTIME_DIAGNOSTIC_COMPLETE_NO_ACCEPTANCE",
        "source_head": bundle["source_head"],
        "manifest_sha256": sha(archive / "manifest.json"),
        "ZIP_sha256": sha(archive / "source.zip"),
        "source_files_after": after,
        "source_unchanged": before == after,
        "image_before": image_before,
        "image_after": image_after,
        "image_unchanged": image_before == image_after,
        "harness_unchanged": all(
            sha(HERE / k) == v for k, v in bundle["native_harness_sha256"].items()
        ),
        "bundle_unchanged": sha(HERE / "bundle.json") == BUNDLE_SHA,
        "host_release_unchanged": sha(__file__) == args.host_sha256
        and sha(releasepath) == args.root_release_sha256,
        "error": error,
        "acceptance": False,
        "one_original_OP2_diagnostic_only": True,
        "other_properties_run": False,
        "timing_gate_replayed": False,
        "no_warmup_or_retry": True,
    }
    if outcome is not None:
        result.update(
            container=outcome.name,
            exit=outcome.exit_code,
            timed_out=outcome.timed_out,
            native_marker=outcome.result,
            native_result_sha256=native_pin,
            native=native_record,
        )
    marker = outcome.result if outcome is not None and isinstance(outcome.result, dict) else {}
    native_bound = (
        isinstance(native_record, dict)
        and marker.get("native_result_sha256") == native_pin
        and native_record.get("status")
        == marker.get("status")
        == "OP2_RUNTIME_DIAGNOSTIC_COMPLETE_NO_ACCEPTANCE"
        and native_record.get("source_head") == marker.get("source_head") == bundle["source_head"]
        and native_record.get("native_subprocess_launches")
        == marker.get("native_subprocess_launches")
        == 1
        and native_record.get("selector") == marker.get("selector") == bundle["selector"]
    )
    if (
        outcome is None
        or error
        or outcome.exit_code != 0
        or outcome.timed_out
        or not native_bound
        or before != after
        or image_after != image_before
        or result["ZIP_sha256"] != bundle["ZIP_sha256"]
        or result["manifest_sha256"] != bundle["manifest_sha256"]
        or not result["harness_unchanged"]
        or not result["bundle_unchanged"]
        or not result["host_release_unchanged"]
    ):
        result["status"] = "DIAGNOSTIC_REFUSED"
    save(native / "host-result.json", result)
    print(
        json.dumps(
            {
                "status": result["status"],
                "source_head": bundle["source_head"],
                "evidence": str(native),
                "acceptance": False,
            }
        )
    )
    return 0 if result["status"] == "OP2_RUNTIME_DIAGNOSTIC_COMPLETE_NO_ACCEPTANCE" else 3


if __name__ == "__main__":
    raise SystemExit(main())
