"""UNBOUND new native Root clock runner; ROOT alone may execute bound copy."""

from __future__ import annotations
import re
import stat
from typing import cast
import argparse
import base64
import hashlib
import importlib.util
import json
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
STEP = "native-root-clock-daemon-relay"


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
        ((mount["type"], mount["rw"]) == expected[mount["destination"]] for mount in row["mounts"])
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
        assert not path.is_symlink() and (not path.is_junction())
        if path.is_file():
            relative = path.relative_to(HERE).as_posix()
            assert relative in expected
            result[relative] = sha(path)
        else:
            assert path.is_dir()
    assert set(result) == expected
    return result


def main():
    assert type(BINDING) is dict and BINDING["format"] == "p6.clock.root-daemon-relay.bound.v1"
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--label", required=True)
    args = parser.parse_args()
    assert re.fullmatch("P6-CLOCK-ROOT-[A-Za-z0-9_.-]{1,48}", args.label)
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
        frozen / "source/scripts/linux_gate.py", "p6_clock_frozen_gate", requirements["gate_sha256"]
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
        spec.platform == "linux/amd64"
        and spec.user == "0:0"
        and (not spec.env)
        and (not spec.network)
    )
    assert all((flag not in argv for flag in ("--privileged", "--cap-add", "--security-opt")))
    assert argv[argv.index("--memory") + 1] == "4g" and argv[argv.index("--network") + 1] == "none"
    receipt = {
        "state": "RUNNING",
        "qualified": False,
        "phase_ready": False,
        "binding": BINDING,
        "label": args.label,
        "image_before": image_before,
        "resource_inspector_sha256": requirements["inspector_sha256"],
        "native_controls": 1,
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
    native = completed.result or {}
    snapshot = native.get("steps", {}).get("snapshot", {})
    resources = bool(
        not completed.timed_out
        and ownership
        and ownership["cleanup_completed"]
        and ownership["removed"]
        and ownership["created"]
        and ownership["started_immediately"]
        and (ownership["foreign_touches"] == 0)
        and (ownership["immediate_inspect"]["state"] == "exited")
        and (not ownership["immediate_inspect"]["oom"])
        and (ownership["immediate_inspect"]["exit_code"] == completed.exit_code)
        and ("after_owned_kill_inspect" not in ownership)
        and ("timeout_observation" not in ownership)
        and receipt["source_zip_manifest_before_after_held"]
        and receipt["instrumentation_before_after_held"]
        and (receipt["image_after"] == image_before)
        and (snapshot.get("files") == BINDING["file_count"])
        and (snapshot.get("skipped") == 0)
        and (native.get("python") == "3.14.8")
        and (native.get("machine") == "x86_64")
    )
    if resources:
        strict_mounts(ownership["immediate_inspect"])
    driver = bool(
        len(pre) == len(final) == 1
        and pre[0]["root"]["uid"] == pre[0]["root"]["gid"] == [0, 0, 0]
        and (pre[0]["root"]["cap_eff"] == pre[0]["root"]["cap_bnd"] == "00000000a80425fb")
        and pre[0]["source_readonly"]
        and (pre[0]["requested_controls"] == final[0]["controls_requested"] == 1)
        and (final[0]["original_failure_reraised"] is (completed.exit_code != 0))
        and final[0]["native_cleanup_complete"]
        and (final[0]["checks"]["children_after"] == [])
        and final[0]["checks"]["root_staged_source_removed"]
        and final[0]["checks"]["source_identity_held"]
        and final[0]["checks"]["work_identity_held"]
        and final[0]["checks"]["root_identity_held"]
        and final[0]["checks"]["fd_identity_held"]
        and final[0]["checks"]["process_identity_held"]
        and final[0]["checks"]["run_mount_identity_held"]
        and final[0]["checks"]["fixed_parent_mount_identity_held"]
        and final[0]["fixture_owns_staging"]
        and (final[0]["full_installed_factory_or_P0"] is False)
        and (final[0]["phase_ready"] is False)
    )
    names = set(requirements["native_functions"].values())
    authored = judge_authored(objects, requirements["control_kind"], requirements["stage_hashes"])
    proof_ok = outer_authored_proof(
        objects, workers, final, requirements, names, completed.exit_code
    )
    passed = bool(
        resources
        and driver
        and proof_ok
        and (completed.exit_code == 0)
        and (native.get("steps", {}).get("run", {}).get("exit") == 0)
    )
    receipt.update(
        state="BOUNDED_CLOCK_ENGINE_OR_SAFETY_CONTROL_PASS_ONLY"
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
        root_proofs=[row for row in objects if type(row) is dict and "event" in row],
        log_sha256=sha(raw_path),
        provider_or_signature_acceptance=False,
        target_or_P0_acceptance=False,
        full_installed_factory_acceptance=False,
        relay_or_causal_control_executed=True,
        causal_evidence_held=bool(
            resources
            and driver
            and proof_ok
            and authored["causal_violation"]
            and (completed.exit_code != 0)
        ),
    )
    result_path.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(
        json.dumps({name: receipt[name] for name in ("state", "qualified", "exit", "log_sha256")}),
        flush=True,
    )
    return 0 if passed else 1


def _j_need(condition: bool) -> None:
    if not condition:
        raise ValueError("NATIVE_RECEIPT_REFUSED")


def _j_dict(value: object, keys: set[str]) -> dict[str, object]:
    _j_need(type(value) is dict and set(cast("dict[str, object]", value)) == keys)
    return cast("dict[str, object]", value)


def _j_int(value: object, *, positive: bool = False) -> int:
    _j_need(type(value) is int and value >= (1 if positive else 0))
    return cast("int", value)


def _j_bool(value: object, expected: bool) -> None:
    _j_need(type(value) is bool and value is expected)


def _j_stamp(value: object) -> list[int]:
    _j_need(type(value) is list and len(cast("list[object]", value)) == 9)
    row = cast("list[int]", value)
    for item in row:
        _j_int(item)
    _j_need(row[1] > 0)
    return row


def _j_peer(value: object, uid: int) -> dict[str, object]:
    row = _j_dict(value, {"pid", "uids", "gids", "start_ticks", "caps", "groups", "nnp"})
    _j_int(row["pid"], positive=True)
    _j_int(row["start_ticks"], positive=True)
    for key in ("uids", "gids"):
        _j_need(type(row[key]) is list and len(cast("list[object]", row[key])) == 4)
        _j_need(all((type(n) is int and n == uid for n in cast("list[object]", row[key]))))
    caps = _j_dict(row["caps"], {"CapInh", "CapPrm", "CapEff", "CapBnd", "CapAmb"})
    for cap in caps.values():
        _j_int(cap)
    _j_need(type(row["groups"]) is list)
    for group in cast("list[object]", row["groups"]):
        _j_int(group)
    _j_need(type(row["nnp"]) is int and row["nnp"] in (0, 1))
    if uid == 1120:
        _j_need(row["groups"] == [1110] and row["nnp"] == 1)
        _j_need(all((cap == 0 for cap in caps.values())))
    else:
        _j_need(caps["CapEff"] == caps["CapBnd"] == int("a80425fb", 16))
    return row


def _j_stage(value: object, expected: dict[str, str], root_device: int) -> None:
    row = _j_dict(
        value,
        {
            "event",
            "files",
            "directories",
            "fixed_paths_absent",
            "complete",
            "fixture_evidence_only",
        },
    )
    _j_need(row["event"] == "OWNED_FIXTURE_STAGE_AUDIT")
    _j_bool(row["complete"], True)
    _j_bool(row["fixture_evidence_only"], True)
    absent = _j_dict(row["fixed_paths_absent"], {"/usr/local/lib/trader-vps", "/run/brain"})
    for answer in absent.values():
        _j_bool(answer, True)
    _j_need(type(row["files"]) is list and len(cast("list[object]", row["files"])) == 6)
    seen: set[str] = set()
    for value_file in cast("list[object]", row["files"]):
        file = _j_dict(
            value_file,
            {
                "path",
                "sha256",
                "mode",
                "uid",
                "gid",
                "nlink",
                "before_full_stamp",
                "path_before_unlink_full_stamp",
                "fd_after_unlink_full_stamp",
                "post_unlink_sha256",
                "removed",
                "fd_closed",
            },
        )
        path = file["path"]
        _j_need(type(path) is str and path in expected and (path not in seen))
        path = cast("str", path)
        seen.add(path)
        _j_need(file["sha256"] == file["post_unlink_sha256"] == expected[path])
        mode = (
            292
            if path == "/run/brain/runtime-policy.json"
            else 420
            if path.endswith("/brain_startup_coordinator.py")
            else 365
        )
        before = _j_stamp(file["before_full_stamp"])
        named = _j_stamp(file["path_before_unlink_full_stamp"])
        after = _j_stamp(file["fd_after_unlink_full_stamp"])
        _j_need(before == named and before[2] == stat.S_IFREG | mode and (before[0] == root_device))
        _j_need(before[3:6] == [0, 0, 1] and 0 < before[6] <= 1024 * 1024)
        _j_need(after[:5] == before[:5] and after[5] == 0 and (after[6:8] == before[6:8]))
        for key, expected_value in (("mode", mode), ("uid", 0), ("gid", 0), ("nlink", 1)):
            _j_need(type(file[key]) is int and file[key] == expected_value)
        _j_bool(file["removed"], True)
        _j_bool(file["fd_closed"], True)
    _j_need(seen == set(expected))
    _j_need(type(row["directories"]) is list and len(cast("list[object]", row["directories"])) == 7)
    dirs: dict[str, int] = {}
    private: set[str] = set()
    for value_dir in cast("list[object]", row["directories"]):
        directory = _j_dict(
            value_dir,
            {"path", "before_full_stamp", "fd_after_rmdir_full_stamp", "removed", "fd_closed"},
        )
        path = directory["path"]
        _j_need(type(path) is str and path not in dirs)
        path = cast("str", path)
        if re.fullmatch("/run/p6-clock-relay-[0-9a-f]{24}(?:/(?:run|logs|state))?", path):
            private.add(path.split("/")[2])
            mode = 448
        else:
            _j_need(path in {"/usr/local/lib/trader-vps", "/run/brain", "/run/brain/calls"})
            mode = 493 if path == "/usr/local/lib/trader-vps" else 457
        dirs[path] = mode
        before = _j_stamp(directory["before_full_stamp"])
        after = _j_stamp(directory["fd_after_rmdir_full_stamp"])
        _j_need(
            before[2] == stat.S_IFDIR | mode
            and before[3:5] == [0, 0]
            and (before[0] == root_device)
        )
        _j_need(before[:5] == after[:5] and after[5] == 0)
        _j_bool(directory["removed"], True)
        _j_bool(directory["fd_closed"], True)
    _j_need(len(private) == 1)
    root = "/run/" + next(iter(private))
    _j_need(
        set(dirs)
        == {
            "/usr/local/lib/trader-vps",
            "/run/brain",
            "/run/brain/calls",
            root,
            root + "/run",
            root + "/logs",
            root + "/state",
        }
    )


def _j_positive(value: object) -> None:
    row = _j_dict(
        value,
        {
            "event",
            "actual_peer",
            "actual_public_reply",
            "observer_audit",
            "original_peer_alive",
            "engine_factory_DATA",
            "production_from_paths_qualified",
            "P0_or_phase_acceptance",
        },
    )
    _j_need(row["event"] == "NATIVE_CLOCK_DAEMON_RELAY_RESULT")
    peer = _j_peer(row["actual_peer"], 1120)
    for key in ("original_peer_alive", "engine_factory_DATA"):
        _j_bool(row[key], True)
    for key in ("production_from_paths_qualified", "P0_or_phase_acceptance"):
        _j_bool(row[key], False)
    public = _j_dict(
        row["actual_public_reply"],
        {
            "helper_reply",
            "helper_version",
            "nonce",
            "peer_pid",
            "peer_uid",
            "peer_start_ticks",
            "boot_id",
            "time_namespace",
            "measured_mono_ns",
            "peer_proc_dev",
            "peer_proc_ino",
            "peer_ns_dev",
            "peer_ns_ino",
        },
    )
    _j_need(public["helper_reply"] == "CLOCK")
    _j_need(type(public["helper_version"]) is int and public["helper_version"] == 2)
    _j_need(public["peer_pid"] == peer["pid"] and public["peer_start_ticks"] == peer["start_ticks"])
    _j_need(type(public["peer_uid"]) is int and public["peer_uid"] == 1120)
    for key in ("peer_pid", "peer_start_ticks", "measured_mono_ns", "peer_proc_ino", "peer_ns_ino"):
        _j_int(public[key], positive=True)
    for key in ("peer_proc_dev", "peer_ns_dev"):
        _j_need(_j_int(public[key]) <= 2**64 - 1)
    _j_need(cast("int", public["peer_pid"]) <= 2**31 - 1)
    _j_need(cast("int", public["measured_mono_ns"]) <= 2**63 - 1)
    for key in ("peer_proc_ino", "peer_ns_ino"):
        _j_need(cast("int", public[key]) <= 2**64 - 1)
    for key, pattern in (
        ("nonce", "[0-9a-f]{64}"),
        ("boot_id", "[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}"),
        ("time_namespace", "time:\\[[1-9][0-9]{0,19}\\]|kernel-global"),
    ):
        _j_need(
            type(public[key]) is str and re.fullmatch(pattern, cast("str", public[key])) is not None
        )
    audit = _j_dict(
        row["observer_audit"],
        {
            "event",
            "observer",
            "daemon",
            "raw_wait_status",
            "actual_EOF",
            "native_ECHILD",
            "product_closed",
            "duplicate_only_audit",
        },
    )
    _j_need(audit["event"] == "DATA_OBSERVER_TERMINAL")
    _j_int(audit["observer"], positive=True)
    _j_int(audit["daemon"], positive=True)
    _j_need(len({audit["observer"], audit["daemon"], peer["pid"]}) == 3)
    _j_need(type(audit["raw_wait_status"]) is int and audit["raw_wait_status"] == 0)
    for key in ("actual_EOF", "native_ECHILD", "product_closed", "duplicate_only_audit"):
        _j_bool(audit[key], True)


def _j_negative(value: object) -> bool:
    row = _j_dict(
        value,
        {
            "event",
            "actual_worker",
            "actual_peer",
            "traced_after_real_setpgid_before_prctl",
            "worker_alive",
            "actual_adoption",
            "helper_group_released",
            "new_helper_admission",
            "original_peer_alive",
            "violation",
            "observed_before_outer_cleanup",
            "P0_or_phase_acceptance",
        },
    )
    _j_need(row["event"] == "NATIVE_CLOCK_WORKER_BIRTH_RESULT")
    worker, peer = (_j_peer(row["actual_worker"], 0), _j_peer(row["actual_peer"], 1120))
    _j_need(worker["pid"] != peer["pid"])
    for key in (
        "traced_after_real_setpgid_before_prctl",
        "original_peer_alive",
        "observed_before_outer_cleanup",
    ):
        _j_bool(row[key], True)
    _j_bool(row["P0_or_phase_acceptance"], False)
    for key in (
        "worker_alive",
        "actual_adoption",
        "helper_group_released",
        "new_helper_admission",
        "violation",
    ):
        _j_need(type(row[key]) is bool)
    _j_need(row["violation"] == (row["worker_alive"] and row["helper_group_released"]))
    if row["worker_alive"]:
        _j_bool(row["actual_adoption"], True)
    if not row["helper_group_released"]:
        _j_bool(row["new_helper_admission"], False)
    return cast("bool", row["violation"])


def judge_authored(
    objects: list[object], kind: str, expected_files: dict[str, str]
) -> dict[str, bool]:
    """Every missing, malformed, duplicate or contradictory fact is refused."""
    try:
        _j_need(kind in {"positive", "negative"})
        rows = [
            cast("dict[str, object]", row)
            for row in objects
            if type(row) is dict and "event" in cast("dict[str, object]", row)
        ]
        event = (
            "NATIVE_CLOCK_DAEMON_RELAY_RESULT"
            if kind == "positive"
            else "NATIVE_CLOCK_WORKER_BIRTH_RESULT"
        )
        _j_need(
            [row["event"] for row in rows]
            == [event, "OWNED_FIXTURE_STAGE_AUDIT", "OWNED_OUTER_FIXTURE_CLEANUP"]
        )
        if kind == "positive":
            _j_positive(rows[0])
            violation = False
        else:
            violation = _j_negative(rows[0])
        pres = [
            cast("dict[str, object]", value)
            for value in objects
            if type(value) is dict
            and cast("dict[str, object]", value).get("status") == "CLOCK_DRIVER_PRECONDITIONS"
        ]
        _j_need(len(pres) == 1)
        run_mount = cast("dict[str, object]", pres[0]["run_mount"])
        parent_mount = cast("dict[str, object]", pres[0]["fixed_parent_mount"])
        device = _j_int(run_mount["root_st_dev"])
        _j_need(type(parent_mount["root_st_dev"]) is int and parent_mount["root_st_dev"] == device)
        _j_stage(rows[1], expected_files, device)
        cleanup = _j_dict(rows[2], {"event", "complete", "product_cleanup_authority"})
        _j_bool(cleanup["complete"], True)
        _j_bool(cleanup["product_cleanup_authority"], False)
    except (ValueError, TypeError, KeyError, IndexError, AttributeError):
        return {"held": False, "causal_violation": False}
    else:
        return {"held": True, "causal_violation": violation}


def outer_authored_proof(objects, workers, final, requirements, names, exit_code):
    judged = judge_authored(objects, requirements["control_kind"], requirements["stage_hashes"])
    if not judged["held"] or len(workers) != 1 or len(final) != 1:
        return False
    worker = workers[0]
    if set(worker) != {
        "status",
        "function",
        "pid",
        "session",
        "raw_function_returned",
        "error_class",
        "cleanup_error_class",
        "fd_before",
        "fd_after",
        "children_after",
        "root",
        "loaded_sources",
        "cleanup_complete",
        "wrapper_untraced",
    }:
        return False
    if (
        {worker["function"]} != names
        or type(worker["pid"]) is not int
        or worker["pid"] <= 0
        or (worker["pid"] != worker["session"])
    ):
        return False
    if type(worker["session"]) is not int:
        return False
    if set(worker["root"]) != {"pid", "uid", "gid", "cap_eff", "cap_bnd"}:
        return False
    if worker["root"]["pid"] != worker["pid"] or type(worker["root"]["pid"]) is not int:
        return False
    if any((type(n) is not int for key in ("uid", "gid") for n in worker["root"][key])):
        return False
    if worker["root"]["uid"] != [0, 0, 0] or worker["root"]["gid"] != [0, 0, 0]:
        return False
    if not worker["root"]["cap_eff"] == worker["root"]["cap_bnd"] == "00000000a80425fb":
        return False
    if (
        worker["cleanup_complete"] is not True
        or worker["wrapper_untraced"] is not True
        or worker["children_after"] != []
        or (worker["fd_before"] != worker["fd_after"])
        or (worker["cleanup_error_class"] is not None)
    ):
        return False
    failed = judged["causal_violation"]
    if worker["raw_function_returned"] is not (not failed):
        return False
    if worker["error_class"] != ("AssertionError" if failed else None):
        return False
    returned = final[0]["returned"]
    if len(returned) != 1 or {returned[0]["function"]} != names:
        return False
    row = returned[0]
    if set(row) != {
        "function",
        "worker_pid",
        "native_wait_status",
        "eof",
        "pidfd_owned_and_closed",
        "reaped",
    }:
        return False
    if type(row["native_wait_status"]) is not int or row["native_wait_status"] != (
        256 if failed else 0
    ):
        return False
    if (
        type(row["worker_pid"]) is not int
        or row["worker_pid"] != worker["pid"]
        or any((row[key] is not True for key in ("eof", "pidfd_owned_and_closed", "reaped")))
    ):
        return False
    if set(final[0]) != {
        "status",
        "original_failure_reraised",
        "controls_requested",
        "returned",
        "native_cleanup_complete",
        "checks",
        "fixture_owns_staging",
        "full_installed_factory_or_P0",
        "phase_ready",
    }:
        return False
    if type(final[0]["controls_requested"]) is not int or final[0]["controls_requested"] != 1:
        return False
    return exit_code != 0 if failed else exit_code == 0


if __name__ == "__main__":
    raise SystemExit(main())
