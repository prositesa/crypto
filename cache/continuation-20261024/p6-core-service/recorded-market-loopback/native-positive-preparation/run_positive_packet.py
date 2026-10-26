"""ROOT-only one fresh actual UID0 SAME-helper recorded-market positive packet.

Use only after method review. No Docker/native action at preparation, no
ordinary1000 replay, image build/pull, credentials, login, paid call or router.
"""

from __future__ import annotations
import argparse
import hashlib
import importlib.util
import json
import re
import sys
import zipfile
from pathlib import Path, PurePosixPath
from decimal import Decimal

HERE = Path(__file__).resolve().parent
CACHE = HERE.parents[2]
COMMON = CACHE / "p6-grok-s09-owned-fault/root-route-v2/run_uid_route.py"
COMMON_SHA = "4820e7754f17d94c82358debd37f1b655877caa7573cfac1bc7b2512a095e32c"
GATE_SHA = "447923da0a2fc5f306e0e4cd4f0c234fde0e2388acdd77b4f23d36e9e9695f4e"
COMMAND = (
    "/opt/venv/bin/python",
    "-I",
    "-B",
    "/positive-fixture/positive_fixture.py",
    "/positive-fixture/plan.json",
)


class Infra(RuntimeError):
    pass


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(path, value):
    path.write_text(json.dumps(value, sort_keys=True, indent=2) + "\n", encoding="utf-8")


def common():
    if sha(COMMON) != COMMON_SHA:
        raise Infra("existing reviewed common helper pin differs")
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location("_l8_peer_frozen_common", COMMON)
    if spec is None or spec.loader is None:
        raise Infra("common loader absent")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def verify_archive(archive, plan, commons, *, check_zip):
    archive = archive.resolve(strict=True)
    if not archive.is_relative_to(CACHE / "linux-archives"):
        raise Infra("canonical archive required")
    source = (archive / "source").resolve(strict=True)
    if source.parent != archive:
        raise Infra("direct archive source required")
    manifest = json.loads((archive / "manifest.json").read_text(encoding="utf-8"))
    if manifest["head"] != plan["head"] or len(manifest["files"]) != 1453:
        raise Infra("source head/count differ")
    if manifest["files"] != plan["manifest_files"]:
        raise Infra("all1453 manifest pins differ")
    if sha(archive / "manifest.json") != plan["manifest_sha256"]:
        raise Infra("manifest bytes differ")
    if (
        sha(archive / "source.zip") != plan["zip_sha256"]
        or manifest["archive_sha256"] != plan["zip_sha256"]
    ):
        raise Infra("source ZIP pin differs")
    for name, pin in manifest["files"].items():
        posix = PurePosixPath(name)
        if (
            posix.is_absolute()
            or ".." in posix.parts
            or posix.as_posix() != name
            or re.fullmatch("[0-9a-f]{64}", pin) is None
        ):
            raise Infra("invalid manifest path/pin")
    if commons.inventory(source) != manifest["files"]:
        raise Infra("full actual source inventory differs")
    if manifest["files"].get("scripts/linux_gate.py") != GATE_SHA:
        raise Infra("unchanged gate pin differs")
    if check_zip:
        with zipfile.ZipFile(archive / "source.zip") as bundle:
            files = [x for x in bundle.infolist() if not x.is_dir()]
            if len(files) != 1453 or len({x.filename for x in files}) != 1453:
                raise Infra("ZIP member count/duplicates differ")
            if {x.filename for x in files} != set(manifest["files"]):
                raise Infra("ZIP paths differ")
            for item in files:
                if (
                    hashlib.sha256(bundle.read(item)).hexdigest()
                    != manifest["files"][item.filename]
                ):
                    raise Infra("ZIP member pin differs")
    return source, manifest


def witness(log, plan, native):
    rows = []
    for line in log.splitlines():
        if line.startswith("{"):
            try:
                value = json.loads(line)
            except json.JSONDecodeError:
                continue
            if value.get("status") == "L8_RECORDED_UID0_POSITIVE_PASS":
                rows.append(value)
    if len(rows) != 1:
        raise Infra("one positive0 terminal required")
    value = rows[0]
    if value != json.loads((native / "witness.json").read_text(encoding="utf-8")):
        raise Infra("raw terminal/witness file differ")
    if (
        value["positive_count"] != 1
        or value["native_uid_before"] != 0
        or value["native_uid_after"] != 0
    ):
        raise Infra("actual before/after UID0 one-helper proof missing")
    if value["fixture_sha256"] != plan["fixture_sha256"] or value["exit"] != 0:
        raise Infra("runtime fixture/exit differs")
    control = value["control"]
    if control["helper_calls"] != 1 or control["uid_before"] != 0 or control["uid_after"] != 0:
        raise Infra("helper replay/UID drift")
    if (
        control["extra_pending_tasks"]
        or control["extra_owned_fds"]
        or control["loop_errors"]
        or control["observer_errors"]
    ):
        raise Infra("runtime task/FD/observer/loop failure")
    if control["socket_absent"] is not True or control["passive_profile_installed"] is not True:
        raise Infra("runtime socket/observer proof absent")
    if value["outer_extra_owned_fds"] or value["error_logs"]:
        raise Infra("outer FD/error log proof differs")
    observed = value["native_observations"]
    expected = plan["expected_observations"]
    if len(observed) != len(expected):
        raise Infra("body oracle count differs")
    for actual, wanted in zip(observed, expected, strict=True):
        if set(actual) != set(wanted):
            raise Infra("body oracle field set differs")
        for key, wanted_value in wanted.items():
            if key in {"bid", "ask", "bid_qty", "ask_qty"}:
                if not isinstance(actual[key], str) or Decimal(actual[key]) != Decimal(
                    wanted_value
                ):
                    raise Infra("actual native Decimal value differs")
            elif actual[key] != wanted_value:
                raise Infra("actual snapshot/stream oracle differs")
    if {k: v for k, v in observed[1].items() if k != "phase"} != {
        k: v for k, v in observed[3].items() if k != "phase"
    }:
        raise Infra("first snapshot changed after subscribed update")
    if value["helper_log"] != {
        "actual_uid": 0,
        "unix_positive_proven": True,
        "captured_frames_sent_over_tcp": 2,
        "timestamps_unchanged": [1791619656426, 1791619661438],
    }:
        raise Infra("actual SAME-helper log differs")
    if (
        value["recording_file_sha256_before"] != plan["recording_sha256"]
        or value["recording_file_sha256_after"] != plan["recording_sha256"]
    ):
        raise Infra("original capture bytes changed")
    if value["recording_semantic_sha256_before"] != value["recording_semantic_sha256_after"]:
        raise Infra("original cached recording mutated")
    if (
        value["ordinary1000_replayed"] is not False
        or value["actual_Core1001_or_L8_P6_router_accepted"] is not False
    ):
        raise Infra("scope overclaim")
    for key, path in [
        ("helper", "tests/integration/service/test_market_loopback.py"),
        ("recording", "tests/integration/marketdata/recording.py"),
        ("server", "src/trader/sys/service/server.py"),
        ("wiring", "src/trader/admin/ctl/market_real_wiring.py"),
        ("session", "src/trader/marketdata/session.py"),
    ]:
        if value["origins"][key] != {"path": "/work/" + path, "sha256": plan["source_files"][path]}:
            raise Infra("runtime module origin differs")
    before = json.loads((native / "private-before.json").read_text(encoding="utf-8"))
    after = json.loads((native / "private-after.json").read_text(encoding="utf-8"))
    state = json.loads((native / "private-inventory-result.json").read_text(encoding="utf-8"))
    if before != after or state["unchanged"] is not True:
        raise Infra("private full inventory changed")
    if any(before.get(name) != pin for name, pin in plan["manifest_files"].items()):
        raise Infra("private source does not bind1453archive")
    return value


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("label")
    parser.add_argument("--reviewed-ready", required=True)
    args = parser.parse_args()
    ready_path = HERE / "source-ready.json"
    plan_path = HERE / "plan.json"
    fixture = HERE / "positive_fixture.py"
    if sha(ready_path) != args.reviewed_ready:
        raise Infra("ROOT reviewed-ready pin required")
    ready = json.loads(ready_path.read_text(encoding="utf-8"))
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    if (
        ready["fixture_sha256"] != sha(fixture)
        or ready["launcher_sha256"] != sha(Path(__file__))
        or ready["plan_sha256"] != sha(plan_path)
    ):
        raise Infra("reviewed script/plan changed")
    if plan["schema"] != "L8-recorded-positive0-exact-plan-v1" or plan["fixture_sha256"] != sha(
        fixture
    ):
        raise Infra("exact method plan differs")
    if (
        plan["uid"] != 0
        or plan["positive_count"] != 1
        or plan["tmpfs_bytes"] != 8388608
        or tuple(plan["command"]) != COMMAND
    ):
        raise Infra("identity/resource/command shape differs")
    if not re.fullmatch(r"[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*", args.label):
        raise Infra("fresh bounded label required")
    commons = common()
    source, manifest = verify_archive(args.archive, plan, commons, check_zip=True)
    out = args.archive / args.label
    out.mkdir(exist_ok=False)
    native = out / "native-output"
    native.mkdir()
    write(out / "source-before.json", manifest["files"])
    write(out / "plan.json", plan)
    bindings = {
        key: sha(path)
        for key, path in [
            ("ready", ready_path),
            ("plan", plan_path),
            ("fixture", fixture),
            ("launcher", Path(__file__)),
            ("common", COMMON),
            ("manifest", args.archive / "manifest.json"),
            ("ZIP", args.archive / "source.zip"),
        ]
    }
    result = {
        "status": "INFRA",
        "head": manifest["head"],
        "source_files": 1453,
        "bindings": bindings,
        "positive_count": 0,
        "official_full_gate": False,
        "autoretry": False,
        "ordinary1000_replayed": False,
        "Core1001_crosscontainer_L8_P6_router_accepted": False,
    }
    exitcode = 3
    gate = None
    image = None
    try:
        gate = commons.load_gate(source)
        if gate.SLOT_COUNT != 6 or gate.MEMORY_LIMIT != "4g":
            raise Infra("unchanged4g/6slot profile differs")
        tag, key = gate.runner_tag("amd64")
        image = gate._image_id(tag)
        if not re.fullmatch("sha256:[0-9a-f]{64}", image):
            raise Infra("existing official image missing; no build/pull")
        command = gate.inner_command("run", rest=COMMAND)
        spec = gate.ContainerSpec(
            image=image,
            command=command,
            user="0:0",
            network=False,
            mounts=(
                gate.source_mount(source),
                gate.Mount(target=gate.SCRATCH),
                gate.Mount(
                    target="/positive-fixture/positive_fixture.py",
                    source=str(fixture),
                    kind="bind",
                    readonly=True,
                ),
                gate.Mount(
                    target="/positive-fixture/plan.json",
                    source=str(plan_path),
                    kind="bind",
                    readonly=True,
                ),
                gate.Mount(target="/positive-output", source=str(native), kind="bind"),
                commons.PrivateTmpfs(plan["tmpfs_bytes"]),
            ),
            labels=gate._labels(args.label, "l8-recorded-positive0-supplement"),
        )
        write(
            out / "selection.json",
            {
                "head": manifest["head"],
                "helper": plan["helper_entry"],
                "helper_sha256": plan["helper_sha256"],
                "collection": "one direct SAME helper positiveUID0; no ordinary1000 pytest replay",
                "actual_immutable_image_id": image,
                "image_tag": tag,
                "image_key": key,
                "base_digest": gate.BASE_DIGESTS["amd64"],
                "Dockerfile_sha256": manifest["files"]["scripts/linux-runner.Dockerfile"],
                "locks": plan["lock_pins"],
                "gate_sha256": GATE_SHA,
                "container_user": "0:0",
                "network": "none",
                "memory": gate.MEMORY_LIMIT,
                "slots": gate.SLOT_COUNT,
                "CPU_limit_added": False,
                "timeout_s": gate.PYTEST_TIMEOUT_S,
                "command": command,
                "create_args": gate.create_args(spec, "SLOT_BY_UNCHANGED_GATE"),
                "environment": gate.TOOLS_ENVIRONMENT,
                "inner_snapshot_install": gate.INSTALL_COMMAND,
                "no_home_ssh_vault_provider_or_private_host_mounts": True,
            },
        )
        outcome = gate.run_container(spec, out / "run.log", gate.PYTEST_TIMEOUT_S, echo=True)
        result.update(
            {
                "container": outcome.name,
                "container_exit": outcome.exit_code,
                "timeout": outcome.timed_out,
                "inner": outcome.result,
                "actual_immutable_image_id": image,
                "image_id_before": image,
                "image_key": key,
                "image_tag": tag,
            }
        )
        problems = gate._infra_problems({"recorded-positive0": outcome})
        steps = (outcome.result or {}).get("steps", {})
        if problems:
            result["infra_findings"] = problems
        elif set(steps) != {"snapshot", "install", "run"} or any(
            steps[s].get("exit") != 0 for s in ("snapshot", "install")
        ):
            raise Infra("snapshot/install not0")
        elif outcome.exit_code != 0 or steps["run"].get("exit") != 0:
            result["status"] = "ACTUAL_FIRST_FAILURE_RETAINED"
            exitcode = 1 if steps["run"].get("exit") == 1 else 3
        else:
            positive = witness((out / "run.log").read_text(encoding="utf-8"), plan, native)
            write(out / "native-witness.json", positive)
            result["status"] = "L8_RECORDED_UID0_POSITIVE_PASS"
            result["positive_count"] = 1
            exitcode = 0
    except Exception as error:
        result["status"] = "INFRA"
        result["error_class"] = type(error).__name__
        result["error"] = str(error) if isinstance(error, Infra) else "launcher failure; retain raw"
        exitcode = 3
    finally:
        if image is not None and gate is not None:
            try:
                image_after = gate._image_id(image)
                result["image_id_after"] = image_after
                result["immutable_image_prepost_exact"] = image_after == image
                if image_after != image:
                    raise Infra("immutable official image identity differs")
            except Exception:
                result["status"] = "INFRA_IMAGE_AUTHORITY"
                result["immutable_image_prepost_exact"] = False
                result["positive_count"] = 0
                exitcode = 3
        try:
            final, _ = verify_archive(args.archive, plan, commons, check_zip=False)
            write(out / "source-after.json", commons.inventory(final))
            stable = all(
                sha(path) == bindings[key]
                for key, path in [
                    ("ready", ready_path),
                    ("plan", plan_path),
                    ("fixture", fixture),
                    ("launcher", Path(__file__)),
                    ("common", COMMON),
                ]
            )
            result["full_source_manifest_ZIP_unchanged"] = True
            result["source_authority_unchanged"] = stable
        except Exception:
            result["full_source_manifest_ZIP_unchanged"] = False
            result["source_authority_unchanged"] = False
            stable = False
        if not stable:
            result["status"] = "INFRA_SOURCE_AUTHORITY"
            result["positive_count"] = 0
            exitcode = 3
        result["raw_sha256"] = {
            str(p.relative_to(out)): sha(p)
            for p in out.rglob("*")
            if p.is_file() and p.name != "result.json"
        }
        result["exit"] = exitcode
        write(out / "result.json", result)
        print(json.dumps(result, sort_keys=True))
    return exitcode


if __name__ == "__main__":
    raise SystemExit(main())
