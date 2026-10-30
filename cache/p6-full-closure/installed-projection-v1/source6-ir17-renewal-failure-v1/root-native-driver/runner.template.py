"""UNBOUND new native Root withdrawal runner; ROOT alone may execute bound copy."""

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

sys.dont_write_bytecode = True

BINDING = None
CONTAINER_DRIVER = None
HERE = Path(__file__).resolve().parent
STEP = "native-root-projection-withdrawal"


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
        raise RuntimeError("WITHDRAWAL_IMAGE_UNAVAILABLE")
    value = result.stdout.decode("ascii").strip()
    assert value == requirements["image"]
    return value


def envelope():
    data = CONTAINER_DRIVER.encode("utf-8")
    packed = base64.b64encode(zlib.compress(data, 9)).decode("ascii")
    digest = hashlib.sha256(data).hexdigest()
    return f"import base64,zlib,hashlib;d=zlib.decompress(base64.b64decode({packed!r}));assert hashlib.sha256(d).hexdigest()=={digest!r};exec(compile(d,'<owned-withdrawal-driver>','exec'),{{'__name__':'__main__'}})"


def strict_mounts(row):
    assert row["readonly_rootfs"] is False and row["tmpfs"] == {}
    assert set(row["configured_volumes"]) <= {"/scratch"}
    expected = {
        "/src": ("bind", False),
        "/scratch": ("volume", True),
        "/root-withdrawal-frozen-manifest.json": ("bind", False),
    }
    assert len(row["mounts"]) == len(expected)
    assert {mount["destination"] for mount in row["mounts"]} == set(expected)
    assert all(
        (mount["type"], mount["rw"]) == expected[mount["destination"]] for mount in row["mounts"]
    )
    return True


def main():
    assert type(BINDING) is dict and BINDING["format"] == "p6.ir17.root-withdrawal-bound.v1"
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--label", required=True)
    args = parser.parse_args()
    assert re.fullmatch(r"P6-IR17-ROOT-WITHDRAWAL-[A-Za-z0-9_.-]{1,48}", args.label)
    proof = json.loads((HERE / "frozen-proof.json").read_text(encoding="utf-8"))
    assert proof["binding"] == BINDING and proof["runner_sha256"] == sha(Path(__file__))
    assert proof["inner_sha256"] == hashlib.sha256(CONTAINER_DRIVER.encode("utf-8")).hexdigest()
    common = load(HERE / "frozen_inputs.py", "p6_withdrawal_inputs", proof["inputs_sha256"])
    requirements = json.loads((HERE / "requirements.json").read_text(encoding="utf-8"))
    assert sha(HERE / "requirements.json") == proof["requirements_sha256"]
    frozen = Path(BINDING["frozen"])
    manifest, critical, native_ast = common.validate(frozen, BINDING, requirements)
    assert critical == BINDING["critical_pins"] and native_ast == BINDING["native_ast"]
    manifest_raw = (frozen / "manifest.json").read_bytes()
    inspector_path = Path(requirements["inspector_path"])
    resource = load(
        inspector_path, "p6_withdrawal_owned_resource", requirements["inspector_sha256"]
    )
    # The only resource executor is the exact retained V5 implementation.
    assert resource.IMAGE == requirements["image"]
    image_before = image_id(requirements)
    gate = load(
        frozen / "source/scripts/linux_gate.py",
        "p6_withdrawal_frozen_gate",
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
        "native_controls": 12,
        "old_root2_replayed": False,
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
            assert (frozen / "manifest.json").read_bytes() == manifest_raw
            receipt["source_zip_manifest_before_after_held"] = True
        except BaseException:
            receipt["source_zip_manifest_before_after_held"] = False
        try:
            receipt["image_after"] = image_id(requirements)
        except BaseException:
            receipt["image_after"] = None
        if completed is None:
            receipt["state"] = "INTERRUPTED_OR_INFRA_UNQUALIFIED"
        result_path.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8", newline="\n")
    receipt["state"] = "NATIVE_ROOT_WITHDRAWAL_RED_OR_UNQUALIFIED"
    result_path.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8", newline="\n")
    raw_path = output / "raw.log"
    assert raw_path.stat().st_size <= 2 * 1024 * 1024
    raw = raw_path.read_text(encoding="utf-8", errors="strict")
    objects = []
    authored = []
    for line in raw.splitlines():
        if line.startswith("{"):
            objects.append(json.loads(line))
        if line.startswith("BRAIN_ROOT_WITHDRAWAL_PROOF "):
            authored.append(json.loads(line[len("BRAIN_ROOT_WITHDRAWAL_PROOF ") :]))
    pre = [
        value
        for value in objects
        if type(value) is dict and value.get("status") == "WITHDRAWAL_DRIVER_PRECONDITIONS"
    ]
    final = [
        value
        for value in objects
        if type(value) is dict and value.get("status") == "WITHDRAWAL_DRIVER_FINAL"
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
        and not pre[0]["fixture_preexisting"]
        and pre[0]["requested_controls"] == 12
        and final[0]["controls_requested"] == 12
        and final[0]["authored_returned"]
        and not final[0]["original_failure_reraised"]
        and final[0]["native_cleanup_complete"]
        and final[0]["checks"]["children_after"] == []
        and final[0]["checks"]["root_after"] == pre[0]["root"]
        and final[0]["checks"]["run_mount_after"] == pre[0]["run_mount"]
        and len(final[0]["checks"]["observed_fixtures"]) == 1
        and final[0]["checks"]["observed_fixtures"][0]["same_rootfs_device"]
        and final[0]["checks"]["fd_identity_held"]
        and final[0]["checks"]["source_identity_held"]
        and final[0]["checks"]["protected_source_held"]
        and final[0]["checks"]["fixture_removed"]
        and final[0]["provider_or_signature_acceptance"] is False
        and final[0]["target_or_P0_acceptance"] is False
        and final[0]["phase_ready"] is False
    )
    proof_ok = False
    if len(authored) == 1 and type(authored[0]) is dict:
        value = authored[0]
        proof_ok = (
            set(value)
            == {
                "status",
                "cases",
                "root_uid",
                "fixture_removed",
                "native_UID_stat_lock_io",
                "provider_or_signature_acceptance",
                "cross_container_or_router_acceptance",
            }
            and value["status"] == "NATIVE_ROOT_WITHDRAWAL_PASS"
            and value["cases"] == requirements["cases"]
            and value["root_uid"] == [0, 0, 0]
            and value["fixture_removed"] is True
            and value["native_UID_stat_lock_io"] is True
            and value["provider_or_signature_acceptance"] is False
            and value["cross_container_or_router_acceptance"] is False
        )
    passed = bool(
        resources
        and driver
        and proof_ok
        and completed.exit_code == 0
        and native.get("steps", {}).get("run", {}).get("exit") == 0
    )
    receipt.update(
        state="BOUNDED_NATIVE_ROOT_WITHDRAWAL12_PASS_ONLY"
        if passed
        else "NATIVE_ROOT_WITHDRAWAL_RED_OR_UNQUALIFIED",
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
        root_proofs=authored,
        log_sha256=sha(raw_path),
        provider_or_signature_acceptance=False,
        target_or_P0_acceptance=False,
    )
    result_path.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(
        json.dumps({name: receipt[name] for name in ("state", "qualified", "exit", "log_sha256")}),
        flush=True,
    )
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
