"""ROOT reviewed supplemental genuine-peer packet; pinned official image, native0 at authoring.

Run only after independent method review:
python -I run_peer_packet.py ARCH LABEL --reviewed-ready SHA256
No image build/pull, router, login, paid call, source edit or auto-retry.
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

HERE = Path(__file__).resolve().parent
CACHE = HERE.parents[1]
COMMON = CACHE / "p6-grok-s09-owned-fault/root-route-v2/run_uid_route.py"
COMMON_SHA = "4820e7754f17d94c82358debd37f1b655877caa7573cfac1bc7b2512a095e32c"
GATE_SHA = "447923da0a2fc5f306e0e4cd4f0c234fde0e2388acdd77b4f23d36e9e9695f4e"
UIDS = [0, 1002, 1003, 1000, 1001, 1134]
COMMAND = (
    "/opt/venv/bin/python",
    "-I",
    "-B",
    "/uid-fixture/peer_fixture.py",
    "root",
    "/uid-fixture/plan.json",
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
    if manifest["head"] != plan["head"] or len(manifest["files"]) != 1452:
        raise Infra("source head/count differ")
    if manifest["files"] != plan["manifest_files"]:
        raise Infra("all1452 manifest pins differ")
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
            if len(files) != 1452 or len({x.filename for x in files}) != 1452:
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


def parse_witness(log, plan, native):
    values = []
    for line in log.splitlines():
        if line.startswith("{"):
            try:
                value = json.loads(line)
            except json.JSONDecodeError:
                continue
            if value.get("status") == "L8_GENUINE_PEER_MATRIX_PASS":
                values.append(value)
    if len(values) != 1:
        raise Infra("one exact native terminal matrix required")
    value = values[0]
    if value["client_uids"] != UIDS or value["core_uid"] != 1001 or value["socket_gid"] != 1200:
        raise Infra("native matrix/control identity differs")
    if value["fixture_sha256"] != plan["fixture_sha256"] or value["forced_cleanup_signals"] != []:
        raise Infra("fixture pin/forced cleanup differs")
    if (
        value["same_pid_namespace_only"] is not True
        or value["actual_market_data_proven"] is not False
        or value["production_L8_phase6_or_router_accepted"] is not False
    ):
        raise Infra("fixture overclaims acceptance")
    if [row["uid"] for row in value["cases"]] != UIDS:
        raise Infra("missing/extra/reordered role")
    pids = []
    offered = set()
    for row in value["cases"]:
        uid = row["uid"]
        core = row["core"]
        client = row["client"]
        ci = core["identity"]
        ui = client["identity"]
        if ci["uid"] != 1001 or ui["uid"] != uid or ci["gid"] != 1001 or ui["gid"] != uid:
            raise Infra("actual role identities differ")
        if (
            ci["groups"] != [1200]
            or ui["groups"] != [1200]
            or ci["pidns"] != ui["pidns"]
            or ci["pidns"] != value["controller_pidns"]
        ):
            raise Infra("actual groups/sameNS differ")
        if core["peer"] != [ui["pid"], uid, uid] or client["server_peer"] != [
            ci["pid"],
            1001,
            1001,
        ]:
            raise Infra("kernel SO_PEERCRED does not bind both actual PIDs")
        if (
            ci["pid"] != ci["sid"]
            or ci["pid"] != ci["pgid"]
            or ui["pid"] != ui["sid"]
            or ui["pid"] != ui["pgid"]
        ):
            raise Infra("owned sessions differ")
        for own in (ci, ui):
            if own["uid"] and any(
                int(own["proc"][x], 16) != 0 for x in ("CapEff", "CapPrm", "CapInh", "CapAmb")
            ):
                raise Infra("unexpected nonroot capabilities")
        for source_name, source_path in [
            ("server", "src/trader/sys/service/server.py"),
            ("wire", "src/trader_domain/health_wire.py"),
            ("synthetic", "tests/unit/service/test_server.py"),
        ]:
            if core["origins"][source_name] != {
                "path": "/work/" + source_path,
                "sha256": plan["source_files"][source_path],
            }:
                raise Infra("actual product/test origin pin differs")
        if (
            core["active_clients_after_close"] != 0
            or core["socket_absent_after_close"] is not True
            or core["synthetic_public_hub_only"] is not True
        ):
            raise Infra("owned server cleanup/testdata bounds differ")
        if (
            row["exit_codes"] != {"core": 0, "client": 0}
            or row["cleanup_signals"] != []
            or row["owned_sessions_gone"] is not True
        ):
            raise Infra("nonzero child/forced/session cleanup")
        if row["scheduling_signals"] != ["SIGSTOP", "SIGCONT"] or not row[
            "core_stopped_before_send"
        ]["State"].startswith("T"):
            raise Infra("complete-frame barrier proof differs")
        if (
            core["profile_installed"] is not True
            or core["observer_source_sha256"] != plan["fixture_sha256"]
        ):
            raise Infra("passive observer not actually installed/pinned")
        if core["owned_fd_extras_after_close"] != {} or client["owned_fd_extras_after_close"] != {}:
            raise Infra("child descriptor leak")
        if (
            not client["connect_complete"]
            or not client["sendall_complete"]
            or client["offered_frame_bytes"] <= 4
        ):
            raise Infra("all roles must offer a complete valid native frame")
        offered.add(client["offered_frame_sha256"])
        pids.extend([ci["pid"], ui["pid"]])
        if uid in (0, 1002, 1003):
            if (
                not client["native_health_reply_decoded"]
                or client["response_bytes"] <= 4
                or client["denial"] is not None
            ):
                raise Infra("allowed native HealthReply missing")
            if (
                core["provider_calls"] != {"health_callback": 1, "hub_health": 1, "hub_view": 0}
                or core["body_read_call_events"]["readexactly"] < 2
            ):
                raise Infra("allowed producer/body behavior differs")
        else:
            if (
                client["native_health_reply_decoded"]
                or client["response_bytes"] != 0
                or client["denial"] not in {"EOF", "ECONNRESET"}
            ):
                raise Infra("denied response differs")
            if any(core["provider_calls"].values()) or any(core["body_read_call_events"].values()):
                raise Infra("denied role reached body/provider")
        for raw in row["raw"]:
            path = native / raw["name"]
            if (
                raw["truncated"]
                or raw["size"] != raw["captured_bytes"]
                or path.stat().st_size != raw["size"]
                or sha(path) != raw["sha256"]
            ):
                raise Infra("child raw absent/truncated/different")
    if len(set(pids)) != 12 or len(offered) != 1:
        raise Infra("fresh12PIDs/same6validframes not proved")
    if (
        value["controller_uid"] != 0
        or value["controller_owned_fd_extras"] != {}
        or not value["python"].startswith("3.14.8 ")
    ):
        raise Infra("actual controller/runtime/FD cleanup differs")
    if value["flags"]["isolated"] != 1 or value["flags"]["dont_write_bytecode"] is not True:
        raise Infra("isolated/no-bytecode execution absent")
    before = json.loads((native / "private-before.json").read_text(encoding="utf-8"))
    after = json.loads((native / "private-after.json").read_text(encoding="utf-8"))
    state = json.loads((native / "private-inventory-result.json").read_text(encoding="utf-8"))
    if before != after or state["unchanged"] is not True:
        raise Infra("full private source changed")
    for name, pin in plan["manifest_files"].items():
        if before.get(name) != pin:
            raise Infra("private archived source binding differs")
    return value


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("label")
    parser.add_argument("--reviewed-ready", required=True)
    args = parser.parse_args()
    ready_path = HERE / "source-ready.json"
    plan_path = HERE / "plan.json"
    fixture = HERE / "peer_fixture.py"
    if sha(ready_path) != args.reviewed_ready:
        raise Infra("ROOT reviewed-ready source binding required")
    ready = json.loads(ready_path.read_text(encoding="utf-8"))
    if (
        ready["launcher_sha256"] != sha(Path(__file__))
        or ready["fixture_sha256"] != sha(fixture)
        or ready["plan_sha256"] != sha(plan_path)
    ):
        raise Infra("reviewed source/plan changed")
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    if (
        plan["schema"] != "L8-genuine-peer-exact-plan-v1"
        or plan["client_uids"] != UIDS
        or plan["fixture_sha256"] != sha(fixture)
    ):
        raise Infra("exact reviewed plan differs")
    exact = [
        plan[name]
        for name in (
            "core_uid",
            "socket_gid",
            "client_timeout_s",
            "fixture_timeout_s",
            "child_log_cap_bytes",
            "tmpfs_bytes",
        )
    ]
    if exact != [1001, 1200, 10, 30, 65536, 8388608]:
        raise Infra("reviewed identity/resource bounds differ")
    if (
        tuple(plan["command"]) != COMMAND
        or plan["tmpfs_target"] != "/run/brain"
        or plan["network"] is not False
        or plan["container_user"] != "0:0"
    ):
        raise Infra("reviewed command/mount/offline root shape differs")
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
        "ready": sha(ready_path),
        "plan": sha(plan_path),
        "fixture": sha(fixture),
        "launcher": sha(Path(__file__)),
        "common": sha(COMMON),
        "manifest": sha(args.archive / "manifest.json"),
        "ZIP": sha(args.archive / "source.zip"),
    }
    result = {
        "status": "INFRA",
        "official_gate": False,
        "same_Docker_packet_only": True,
        "head": manifest["head"],
        "pins": 1452,
        "bindings": bindings,
        "native_control_count": 0,
        "autoretry": False,
        "actual_market_data_or_full_L8_P6_router_accepted": False,
    }
    exitcode = 3
    try:
        gate = commons.load_gate(source)
        if gate.SLOT_COUNT != 6 or gate.MEMORY_LIMIT != "4g":
            raise Infra("unchanged official resource profile differs")
        tag, key = gate.runner_tag("amd64")
        image = gate._image_id(tag)
        if not re.fullmatch("sha256:[0-9a-f]{64}", image):
            raise Infra("existing pinned image absent; no build/pull")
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
                    target="/uid-fixture/peer_fixture.py",
                    source=str(fixture),
                    kind="bind",
                    readonly=True,
                ),
                gate.Mount(
                    target="/uid-fixture/plan.json",
                    source=str(plan_path),
                    kind="bind",
                    readonly=True,
                ),
                gate.Mount(target="/uid-output", source=str(native), kind="bind"),
                commons.PrivateTmpfs(plan["tmpfs_bytes"]),
            ),
            labels=gate._labels(args.label, "l8-genuine-peer-supplement"),
        )
        write(
            out / "selection.json",
            {
                "head": manifest["head"],
                "selected_client_uids": UIDS,
                "core_uid": 1001,
                "fixture_group_gid": 1200,
                "collection": "native supplemental fixture; exact6roles, no pytest collection",
                "immutable_image_id": image,
                "image_tag": tag,
                "image_key": key,
                "base_digest": gate.BASE_DIGESTS["amd64"],
                "Dockerfile_sha256": manifest["files"]["scripts/linux-runner.Dockerfile"],
                "lock_pins": plan["lock_pins"],
                "gate_sha256": GATE_SHA,
                "container_user": "0:0",
                "network": "none",
                "memory": gate.MEMORY_LIMIT,
                "slots": gate.SLOT_COUNT,
                "timeout_s": gate.PYTEST_TIMEOUT_S,
                "command": command,
                "create_args": gate.create_args(spec, "SLOT_BY_UNCHANGED_GATE"),
                "environment": gate.TOOLS_ENVIRONMENT,
                "inner_snapshot_install": gate.INSTALL_COMMAND,
                "forced_cleanup_allowed_for_acceptance": False,
                "crossPIDns_claim": False,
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
                "image_tag": tag,
                "image_key": key,
            }
        )
        problems = gate._infra_problems({"l8-genuine-peer": outcome})
        steps = (outcome.result or {}).get("steps", {})
        if problems:
            result["infra_findings"] = problems
        elif set(steps) != {"snapshot", "install", "run"} or any(
            steps[x].get("exit") != 0 for x in ("snapshot", "install")
        ):
            raise Infra("official snapshot/install proof differs")
        elif outcome.exit_code != 0 or steps["run"].get("exit") != 0:
            result["status"] = "ACTUAL_RED_OR_INFRA"
            exitcode = 1 if steps["run"].get("exit") == 1 else 3
        else:
            value = parse_witness((out / "run.log").read_text(encoding="utf-8"), plan, native)
            write(out / "native-witness.json", value)
            result["status"] = "L8_GENUINE_PEER_MATRIX_PASS"
            result["native_control_count"] = 6
            exitcode = 0
    except Exception as error:
        result["error_class"] = type(error).__name__
        result["error"] = str(error) if isinstance(error, Infra) else "launcher failure; retain raw"
        result["status"] = "INFRA"
        exitcode = 3
    finally:
        try:
            final, final_manifest = verify_archive(args.archive, plan, commons, check_zip=False)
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
            write(out / "source-after.json", commons.inventory(final))
            result["full_source_manifest_ZIP_unchanged"] = True
            result["source_authority_unchanged"] = stable
        except Exception:
            result["full_source_manifest_ZIP_unchanged"] = False
            result["source_authority_unchanged"] = False
            stable = False
        if not stable:
            result["status"] = "INFRA_SOURCE_OR_AUTHORITY"
            result["native_control_count"] = 0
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
