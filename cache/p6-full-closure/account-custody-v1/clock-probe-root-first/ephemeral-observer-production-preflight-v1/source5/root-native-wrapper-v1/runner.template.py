"""UNBOUND new native Root clock runner; ROOT alone may execute bound copy."""

import argparse
import base64
import hashlib
import importlib.util
import json
import re
import subprocess
import sys
import zlib
from pathlib import Path

assert sys.flags.isolated == 1 and sys.dont_write_bytecode, (
    "HOST_MUST_INVOKE_I_B_BEFORE_SOURCE_IMPORT"
)

BINDING = None
CONTAINER_DRIVER = None
HERE = Path(__file__).resolve().parent
STEP = "native-root-clock-primitives"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(path, name, pin):
    assert sha(path) == pin
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def image_id(requirements):
    result = subprocess.run(
        ["docker", "image", "inspect", requirements["image_tag"], "--format", "{{.Id}}"],
        capture_output=True,
        check=False,
        timeout=30,
    )
    if result.returncode != 0:
        raise RuntimeError("CLOCK_IMAGE_UNAVAILABLE")
    value = result.stdout.decode("ascii").strip()
    assert value == requirements["image"]
    return value


def envelope():
    data = CONTAINER_DRIVER.encode("utf-8")
    packed = base64.b64encode(zlib.compress(data, 9)).decode("ascii")
    digest = hashlib.sha256(data).hexdigest()
    return f"import base64,zlib,hashlib;d=zlib.decompress(base64.b64decode({packed!r}));assert hashlib.sha256(d).hexdigest()=={digest!r};exec(compile(d,'<owned-clock-driver>','exec'),{{'__name__':'__main__'}})"


def strict_mounts(row):
    assert row["readonly_rootfs"] is False and row["tmpfs"] == {}
    assert set(row["configured_volumes"]) <= {"/scratch"}
    expected = {
        "/src": ("bind", False),
        "/scratch": ("volume", True),
        "/root-clock-frozen-manifest.json": ("bind", False),
    }
    assert len(row["mounts"]) == len(expected)
    assert {mount["destination"] for mount in row["mounts"]} == set(expected)
    assert all(
        (mount["type"], mount["rw"]) == expected[mount["destination"]] for mount in row["mounts"]
    )
    return True


def instrumentation_inventory(output):
    expected = {
        "runner.py",
        "container_driver.py",
        "frozen_inputs.py",
        "requirements.json",
        "frozen-proof.json",
        "module-AST-proof.json",
        "PREPARED.json",
    }
    result = {}
    for path in HERE.rglob("*"):
        if path.is_relative_to(output):
            continue
        assert not path.is_symlink() and not path.is_junction()
        if path.is_file():
            relative = path.relative_to(HERE).as_posix()
            assert relative in expected  # No PYC or other extra-file exception.
            result[relative] = sha(path)
        else:
            assert path.is_dir()
    assert set(result) == expected
    return result


def main():
    assert type(BINDING) is dict and BINDING["format"] == "p6.clock.root-primitives.bound.v1"
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--label", required=True)
    args = parser.parse_args()
    assert re.fullmatch(r"P6-CLOCK-ROOT-[A-Za-z0-9_.-]{1,48}", args.label)
    proof = json.loads((HERE / "frozen-proof.json").read_text(encoding="utf-8"))
    assert proof["binding"] == BINDING and proof["runner_sha256"] == sha(Path(__file__))
    assert proof["inner_sha256"] == hashlib.sha256(CONTAINER_DRIVER.encode("utf-8")).hexdigest()
    assert sha(HERE / "module-AST-proof.json") == proof["module_AST_proof_sha256"]
    common = load(HERE / "frozen_inputs.py", "p6_clock_inputs", proof["inputs_sha256"])
    requirements = json.loads((HERE / "requirements.json").read_text(encoding="utf-8"))
    assert sha(HERE / "requirements.json") == proof["requirements_sha256"]
    frozen = Path(BINDING["frozen"])
    manifest, critical, native_ast = common.validate(frozen, BINDING, requirements)
    assert critical == BINDING["critical_pins"] and native_ast == BINDING["native_ast"]
    manifest_raw = (frozen / "manifest.json").read_bytes()
    inspector_path = Path(requirements["inspector_path"])
    resource = load(inspector_path, "p6_clock_owned_resource", requirements["inspector_sha256"])
    # The only resource executor is the exact retained V5 implementation.
    assert resource.IMAGE == requirements["image"]
    instrumentation = {
        "runner.py": sha(Path(__file__)),
        "container_driver.py": sha(HERE / "container_driver.py"),
        "frozen_inputs.py": sha(HERE / "frozen_inputs.py"),
        "requirements.json": sha(HERE / "requirements.json"),
        "frozen-proof.json": sha(HERE / "frozen-proof.json"),
        "module-AST-proof.json": sha(HERE / "module-AST-proof.json"),
    }
    assert instrumentation["container_driver.py"] == proof["inner_sha256"]
    image_before = image_id(requirements)
    gate = load(
        frozen / "source/scripts/linux_gate.py",
        "p6_clock_frozen_gate",
        requirements["gate_sha256"],
    )
    assert (gate.SLOT_COUNT, gate.SLOT_PREFIX, gate.SLOT_WAIT_S, gate.SLOT_POLL_S) == (
        6,
        "trader-linux-slot-",
        7200,
        10,
    )
    assert gate.MEMORY_LIMIT == "4g"
    output = HERE / args.label
    instrumentation_tree = instrumentation_inventory(output)
    output.mkdir()
    bootstrap = envelope()
    assert len(subprocess.list2cmdline([bootstrap])) + 8000 < 30000
    command = gate.inner_command(
        "run",
        rest=(
            gate.VENV_PYTHON,
            "-I",
            "-B",
            "-c",
            bootstrap,
            BINDING["manifest_sha256"],
            BINDING["head"],
            BINDING["archive_sha256"],
            str(BINDING["file_count"]),
        ),
    )
    command = (command[0], "-B", *command[1:])
    spec = gate.ContainerSpec(
        image=requirements["image_tag"],
        command=command,
        user="0:0",
        network=False,
        mounts=(
            gate.source_mount(frozen / "source"),
            gate.Mount(target=gate.SCRATCH),
            gate.Mount(
                target=requirements["manifest_target"],
                source=str(frozen / "manifest.json"),
                kind="bind",
                readonly=True,
            ),
        ),
        labels=(
            (gate.LABEL_KEY, "1"),
            (gate.LABEL_KEY + ".label", args.label),
            (gate.LABEL_KEY + ".step", STEP),
            ("trader.root-audit.owner", args.label),
        ),
    )
    argv = gate.create_args(spec, "trader-linux-slot-0")
    assert (
        spec.platform == "linux/amd64" and spec.user == "0:0" and not spec.env and not spec.network
    )
    assert all(flag not in argv for flag in ("--privileged", "--cap-add", "--security-opt"))
    assert argv[argv.index("--memory") + 1] == "4g" and argv[argv.index("--network") + 1] == "none"
    receipt = {
        "state": "RUNNING",
        "qualified": False,
        "phase_ready": False,
        "binding": BINDING,
        "label": args.label,
        "image_before": image_before,
        "resource_inspector_sha256": requirements["inspector_sha256"],
        "native_controls": 2,
        "old_root12_or_root2_replayed": False,
    }
    result_path = output / "result.json"
    result_path.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8", newline="\n")
    completed = ownership = None
    try:
        completed, ownership = resource.run_owned_slot(
            spec,
            output / "raw.log",
            requirements["native_timeout_s"],
            gate,
            args.label,
            expected_step=STEP,
        )
    finally:
        owned = output / "owned-container.json"
        if owned.exists():
            receipt["owned_container"] = json.loads(owned.read_text(encoding="utf-8"))
        try:
            common.validate(frozen, BINDING, requirements)
            assert {name: sha(HERE / name) for name in instrumentation} == instrumentation
            assert sha(inspector_path) == requirements["inspector_sha256"]
            assert instrumentation_inventory(output) == instrumentation_tree
            receipt["instrumentation_before_after_held"] = True
            assert (frozen / "manifest.json").read_bytes() == manifest_raw
            receipt["source_zip_manifest_before_after_held"] = True
        except BaseException:
            receipt["source_zip_manifest_before_after_held"] = False
            receipt["instrumentation_before_after_held"] = False
        try:
            receipt["image_after"] = image_id(requirements)
        except BaseException:
            receipt["image_after"] = None
        if completed is None:
            receipt["state"] = "INTERRUPTED_OR_INFRA_UNQUALIFIED"
        result_path.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8", newline="\n")
    receipt["state"] = "NATIVE_ROOT_CLOCK_RED_OR_UNQUALIFIED"
    result_path.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8", newline="\n")
    raw_path = output / "raw.log"
    assert raw_path.stat().st_size <= 2 * 1024 * 1024
    raw = raw_path.read_text(encoding="utf-8", errors="strict")
    objects = []
    for line in raw.splitlines():
        if line.startswith("{"):
            objects.append(json.loads(line))
    pre = [
        value
        for value in objects
        if type(value) is dict and value.get("status") == "CLOCK_DRIVER_PRECONDITIONS"
    ]
    final = [
        value
        for value in objects
        if type(value) is dict and value.get("status") == "CLOCK_DRIVER_FINAL"
    ]
    workers = [
        value
        for value in objects
        if type(value) is dict and value.get("status") == "CLOCK_PRIMITIVE_WORKER_FINAL"
    ]
    observers = [
        value
        for value in objects
        if type(value) is dict and value.get("status") == "NATIVE_CLOCK_OBSERVER_PROOF"
    ]
    groups = [
        value
        for value in objects
        if type(value) is dict and value.get("status") == "NATIVE_CLOCK_GROUP_BIRTH_PROOF"
    ]
    native = completed.result or {}
    snapshot = native.get("steps", {}).get("snapshot", {})
    resources = bool(
        not completed.timed_out
        and ownership
        and ownership["cleanup_completed"]
        and ownership["removed"]
        and ownership["created"]
        and ownership["started_immediately"]
        and ownership["foreign_touches"] == 0
        and ownership["immediate_inspect"]["state"] == "exited"
        and not ownership["immediate_inspect"]["oom"]
        and ownership["immediate_inspect"]["exit_code"] == completed.exit_code
        and "after_owned_kill_inspect" not in ownership
        and "timeout_observation" not in ownership
        and receipt["source_zip_manifest_before_after_held"]
        and receipt["instrumentation_before_after_held"]
        and receipt["image_after"] == image_before
        and snapshot.get("files") == BINDING["file_count"]
        and snapshot.get("skipped") == 0
        and native.get("python") == "3.14.8"
        and native.get("machine") == "x86_64"
    )
    if resources:
        strict_mounts(ownership["immediate_inspect"])
    driver = bool(
        len(pre) == len(final) == 1
        and pre[0]["root"]["uid"] == pre[0]["root"]["gid"] == [0, 0, 0]
        and pre[0]["root"]["cap_eff"] == pre[0]["root"]["cap_bnd"] == "00000000a80425fb"
        and pre[0]["source_readonly"]
        and pre[0]["requested_controls"] == final[0]["controls_requested"] == 2
        and not final[0]["original_failure_reraised"]
        and final[0]["native_cleanup_complete"]
        and final[0]["checks"]["children_after"] == []
        and final[0]["checks"]["root_staged_source_removed"]
        and final[0]["checks"]["source_identity_held"]
        and final[0]["checks"]["work_identity_held"]
        and final[0]["checks"]["root_identity_held"]
        and final[0]["checks"]["fd_identity_held"]
        and final[0]["checks"]["process_identity_held"]
        and final[0]["checks"]["run_mount_identity_held"]
        and final[0]["checks"]["fixed_parent_mount_identity_held"]
        and final[0]["direct_probe_and_manual_group_only"]
        and final[0]["full_daemon_or_central_reaper_or_P0"] is False
        and final[0]["phase_ready"] is False
    )
    names = {"_native_observer_control", "_native_group_birth_control"}
    proof_ok = bool(
        len(pre) == len(final) == 1
        and len(workers) == 2
        and {row["function"] for row in workers} == names
        and all(
            row["pid"] == row["session"]
            and row["root"]["uid"] == row["root"]["gid"] == [0, 0, 0]
            and row["cleanup_complete"]
            and row["children_after"] == []
            and row["fd_before"] == row["fd_after"]
            for row in workers
        )
        and len({row["pid"] for row in workers}) == 2
        and len(observers) == len(groups) == 1
        and set(observers[0])
        == {
            "status",
            "root_uid",
            "peer_pid",
            "peer_uid",
            "observer_pid",
            "observer_native_exit_status",
            "original_peer_alive_after_observer_reap",
            "peer_start_ticks",
            "peer_proc_dev",
            "peer_proc_ino",
            "peer_ns_dev",
            "peer_ns_ino",
            "synthetic_exec_peer_DATA",
            "P0_or_phase_acceptance",
        }
        and set(groups[0])
        == {
            "status",
            "root_uid",
            "leader",
            "observer",
            "original_peer_alive",
            "group_members_reaped_before_leader",
            "observer_was_stopped_before_pdeath",
            "native_terminal_status",
            "synthetic_process_DATA",
            "P0_or_phase_acceptance",
        }
        and observers[0]["root_uid"] == groups[0]["root_uid"] == 0
        and all(
            type(observers[0][name]) is int and observers[0][name] > 0
            for name in (
                "peer_pid",
                "observer_pid",
                "peer_start_ticks",
                "peer_proc_ino",
                "peer_ns_ino",
            )
        )
        and all(
            type(observers[0][name]) is int and observers[0][name] >= 0
            for name in ("peer_proc_dev", "peer_ns_dev")
        )
        and type(groups[0]["leader"]) is int
        and groups[0]["leader"] > 0
        and type(groups[0]["observer"]) is int
        and groups[0]["observer"] > 0
        and observers[0]["peer_uid"] == 1120
        and observers[0]["observer_native_exit_status"] == 0
        and observers[0]["original_peer_alive_after_observer_reap"]
        and observers[0]["synthetic_exec_peer_DATA"]
        and groups[0]["original_peer_alive"]
        and groups[0]["group_members_reaped_before_leader"]
        and groups[0]["observer_was_stopped_before_pdeath"]
        and groups[0]["synthetic_process_DATA"]
        and groups[0]["native_terminal_status"] == 9
        and observers[0]["P0_or_phase_acceptance"] is False
        and groups[0]["P0_or_phase_acceptance"] is False
        and len(final[0]["returned"]) == 2
        and {row["function"] for row in final[0]["returned"]} == names
        and all(
            row["native_wait_status"] == 0
            and row["eof"]
            and row["reaped"]
            and row["pidfd_owned_and_closed"]
            for row in final[0]["returned"]
        )
    )
    passed = bool(
        resources
        and driver
        and proof_ok
        and completed.exit_code == 0
        and native.get("steps", {}).get("run", {}).get("exit") == 0
    )
    receipt.update(
        state="BOUNDED_NATIVE_ROOT_CLOCK2_PRIMITIVES_PASS_ONLY"
        if passed
        else "NATIVE_ROOT_CLOCK_RED_OR_UNQUALIFIED",
        qualified=passed,
        bounded_only=True,
        exit=completed.exit_code,
        timed_out=completed.timed_out,
        resources_held=resources,
        driver_held=driver,
        authored_proof_held=proof_ok,
        native=native,
        preconditions=pre,
        final_reports=final,
        root_proofs=observers + groups,
        log_sha256=sha(raw_path),
        provider_or_signature_acceptance=False,
        target_or_P0_acceptance=False,
        full_daemon_or_central_reaper_acceptance=False,
    )
    result_path.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(
        json.dumps({name: receipt[name] for name in ("state", "qualified", "exit", "log_sha256")}),
        flush=True,
    )
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
