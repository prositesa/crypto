"""Prepare/run only a ROOT-approved immutable B6 UID fixture plan; no auto-retry.

Uses byte-pinned already-reviewed UID wrapper helpers and unchanged linux_gate.
Author saves this code only. ROOT alone runs Docker/native and judges causal RED.
"""

from __future__ import annotations
import argparse
import hashlib
import importlib.util
import json
import re
import sys
from contextlib import suppress
from pathlib import Path

HERE = Path(__file__).resolve().parent
OWNER = HERE.parent
CACHE = HERE.parents[1]
COMMON = CACHE / "p6-grok-s09-owned-fault/root-route-v2/run_uid_route.py"
COMMON_SHA = "4820e7754f17d94c82358debd37f1b655877caa7573cfac1bc7b2512a095e32c"
GATE_SHA = "447923da0a2fc5f306e0e4cd4f0c234fde0e2388acdd77b4f23d36e9e9695f4e"
BASELINE_READY = "cd7ecaa8fd3ca54cd339b6b70ed9ca26e2d3d4dabaf3c81d24c2fb5ec2fa1d49"
BASELINE_PRODUCER = "690bbe70464b3d66a10d11903a1bfff6dc92c8690ee59d7d82ed6f1da8c35405"
CASES = [
    "EXACT_ECHO_APPLICATION_AND_CANCEL",
    "MISMATCHED_ECHO",
    "APPLICATION_BEFORE_ACK",
    "LATE_HELLO",
    "mixed_direction_rate",
]
COMMAND = [
    "/opt/venv/bin/python",
    "-I",
    "-X",
    "utf8",
    "/uid-fixture/uid_fixture.py",
    "root",
    "/uid-fixture/b6-link-uid-plan.json",
]
REQUIRED_SOURCE = (
    "src/trader_harness/supervisor/link.py",
    "src/trader_domain/brain_wire.py",
    "src/trader_domain/brain_catalog.py",
    "src/trader_domain/brain_ids.py",
    "src/trader_domain/clock.py",
    "tests/unit/brain/test_link_client.py",
    "tests/architecture/rules/scope_brain.py",
    "tests/unit/brain/test_prep_grok.py",
)


class Infra(RuntimeError):
    pass


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(path, value):
    path.write_text(
        json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )


def common():
    if sha(COMMON) != COMMON_SHA:
        raise Infra("reviewed common UID helper source differs")
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location("_frozen_b6_uid_common", COMMON)
    if spec is None or spec.loader is None:
        raise Infra("common source loader absent")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def archive_input(path, commons):
    archive = path.resolve(strict=True)
    if not archive.is_relative_to(CACHE / "linux-archives"):
        raise Infra("only canonical immutable archives")
    source = (archive / "source").resolve(strict=True)
    if source.parent != archive:
        raise Infra("archive source path differs")
    manifest = json.loads((archive / "manifest.json").read_text(encoding="utf-8"))
    if not re.fullmatch(r"[0-9a-f]{40}", manifest["head"]):
        raise Infra("archive head differs")
    if sha(archive / "source.zip") != manifest["archive_sha256"]:
        raise Infra("immutable ZIP differs")
    if commons.inventory(source) != manifest["files"]:
        raise Infra("full archive source inventory differs")
    if manifest["files"].get("scripts/linux_gate.py") != GATE_SHA:
        raise Infra("unchanged gate source differs")
    return archive, source, manifest


def authority(path, wanted, manifest):
    path = path.resolve(strict=True)
    if (
        not path.is_relative_to(OWNER)
        or not re.fullmatch(r"[0-9a-f]{64}", wanted)
        or sha(path) != wanted
    ):
        raise Infra("exact ROOT-approved own-source-ready file and SHA required")
    ready = json.loads(path.read_text(encoding="utf-8"))
    rows = ready["files"]
    if {r["path"] for r in rows} != {
        "src/trader_harness/supervisor/link.py",
        "tests/unit/brain/test_link_client.py",
    }:
        raise Infra("own2 source authority pathset differs")
    if any(manifest["files"].get(r["path"]) != r["sha256"] for r in rows):
        raise Infra("archive lacks exact own2")
    metadata = OWNER / "root-metadata/result.json"
    if sha(metadata) != ready["root_metadata_receipt_sha256"]:
        raise Infra("ROOT metadata authority changed")
    meta = json.loads(metadata.read_text())
    if any(manifest["files"].get(r) != h for r, h in meta["files"].items()):
        raise Infra("archive metadata3 differs")
    return path, ready, metadata


def plan_target(archive, path, *, fresh):
    if path.parent.resolve(strict=True) != archive or not re.fullmatch(
        r"b6-link-uid-plan-[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*\.json", path.name
    ):
        raise Infra("explicit direct sibling plan name required")
    if path.is_symlink() or path.is_junction() or (fresh and path.exists()):
        raise Infra("fresh regular plan required")
    return path


def prepare(args):
    commons = common()
    archive, source, manifest = archive_input(args.archive, commons)
    path, ready, metadata = authority(
        args.source_ready, args.source_ready_sha256, manifest
    )
    producer = manifest["files"]["src/trader_harness/supervisor/link.py"]
    if args.purpose == "rate-baseline":
        if producer != BASELINE_PRODUCER or args.source_ready_sha256 != BASELINE_READY:
            raise Infra("rate-baseline requires the exact known690b/cd7 source")
        selected = ["mixed_direction_rate"]
    else:
        if producer == BASELINE_PRODUCER:
            raise Infra("postfix-all cannot run known unfixed690b")
        selected = CASES
    plan = {
        "schema": "b6-core-link-uid-plan-v1",
        "head": manifest["head"],
        "purpose": args.purpose,
        "gate_sha256": GATE_SHA,
        "common_sha256": COMMON_SHA,
        "source_ready_path": str(path),
        "source_ready_sha256": args.source_ready_sha256,
        "metadata_sha256": sha(metadata),
        "source_files": {r: manifest["files"][r] for r in REQUIRED_SOURCE},
        "lock_pins": {
            r: manifest["files"][r]
            for r in ("requirements.lock", "requirements-dev.lock")
        },
        "fixture_sha256": sha(HERE / "uid_fixture.py"),
        "selected_controls": selected,
        "command_shape": COMMAND,
        "fixture_timeout_ms": 30000,
        "tmpfs_bytes": 8388608,
        "child_log_cap_bytes": 65536,
    }
    target = plan_target(archive, args.plan_file, fresh=True)
    with target.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(json.dumps(plan, indent=2, sort_keys=True) + "\n")
    print(
        json.dumps(
            {
                "prepared_only": True,
                "plan": str(target),
                "sha256": sha(target),
                "selected": selected,
                "native": 0,
            }
        )
    )
    return 0


def load_plan(archive, manifest, path):
    path = plan_target(archive, path, fresh=False)
    plan = json.loads(path.read_text(encoding="utf-8"))
    fields = {
        "schema",
        "head",
        "purpose",
        "gate_sha256",
        "common_sha256",
        "source_ready_path",
        "source_ready_sha256",
        "metadata_sha256",
        "source_files",
        "lock_pins",
        "fixture_sha256",
        "selected_controls",
        "command_shape",
        "fixture_timeout_ms",
        "tmpfs_bytes",
        "child_log_cap_bytes",
    }
    if set(plan) != fields or plan["schema"] != "b6-core-link-uid-plan-v1":
        raise Infra("exact reviewed plan schema differs")
    _path, _ready, metadata = authority(
        Path(plan["source_ready_path"]), plan["source_ready_sha256"], manifest
    )
    if sha(metadata) != plan["metadata_sha256"]:
        raise Infra("ROOT metadata receipt pin differs")
    if (
        plan["head"] != manifest["head"]
        or plan["gate_sha256"] != GATE_SHA
        or plan["common_sha256"] != COMMON_SHA
    ):
        raise Infra("plan source/gate/common binding differs")
    if set(plan["source_files"]) != set(REQUIRED_SOURCE) or any(
        manifest["files"].get(r) != h for r, h in plan["source_files"].items()
    ):
        raise Infra("runtime source path/pins differ")
    if (
        plan["fixture_sha256"] != sha(HERE / "uid_fixture.py")
        or plan["command_shape"] != COMMAND
    ):
        raise Infra("fixture/command differ")
    if plan["lock_pins"] != {
        r: manifest["files"][r] for r in ("requirements.lock", "requirements-dev.lock")
    }:
        raise Infra("locks differ")
    if [
        plan[k] for k in ("fixture_timeout_ms", "tmpfs_bytes", "child_log_cap_bytes")
    ] != [30000, 8388608, 65536]:
        raise Infra("unchanged fixture resource bounds differ")
    producer = manifest["files"]["src/trader_harness/supervisor/link.py"]
    if plan["purpose"] == "rate-baseline":
        if (
            plan["selected_controls"] != ["mixed_direction_rate"]
            or producer != BASELINE_PRODUCER
            or plan["source_ready_sha256"] != BASELINE_READY
        ):
            raise Infra("rate-baseline may run exactly one actual public mixed case")
    elif plan["purpose"] == "postfix-all":
        if plan["selected_controls"] != CASES or producer == BASELINE_PRODUCER:
            raise Infra("fixed source/all5 required")
    else:
        raise Infra("unknown exact run purpose")
    return plan, path


def witness(out, plan):
    values = []
    for line in (out / "run.log").read_text(encoding="utf-8").splitlines():
        if line.startswith("{"):
            with suppress(json.JSONDecodeError):
                value = json.loads(line)
                if value.get("status") == "B6_CORE_UID_ROUTE_PASS":
                    values.append(value)
    if len(values) != 1:
        raise Infra("exact one terminal witness required")
    value = values[0]
    if (
        value["controls"] != plan["selected_controls"]
        or value["fixture_sha256"] != plan["fixture_sha256"]
        or value["production_startup_core_B6_P6_Router_accepted"] is not False
    ):
        raise Infra("native witness binding differs")
    if [row["case"] for row in value["cases"]] != plan["selected_controls"]:
        raise Infra("actual case list differs")
    for row in value["cases"]:
        if (
            row["runner"]["identity"]["uid"] != 1134
            or row["core"]["identity"]["uid"] != 1001
        ):
            raise Infra("native UIDs differ")
        if not row["core"]["observed"]["actual_eof"]:
            raise Infra("actual EOF absent")
        if any(x["truncated"] or x["captured_bytes"] != x["size"] for x in row["raw"]):
            raise Infra("raw incomplete")
    native = out / "native-output"
    state = json.loads((native / "private-inventory-result.json").read_text())
    if state["unchanged"] is not True or json.loads(
        (native / "private-before.json").read_text()
    ) != json.loads((native / "private-after.json").read_text()):
        raise Infra("full private source inventory differs")
    return value


def run(args):
    commons = common()
    archive, source, manifest = archive_input(args.archive, commons)
    plan, path = load_plan(archive, manifest, args.plan_file)
    label = args.label
    if not re.fullmatch(r"[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*", label):
        raise Infra("fresh bounded label required")
    out = archive / label
    out.mkdir(exist_ok=False)
    native = out / "native-output"
    native.mkdir()
    write(out / "plan.json", plan)
    write(out / "source-before.json", manifest["files"])
    bindings = {
        "manifest": sha(archive / "manifest.json"),
        "zip": sha(archive / "source.zip"),
        "plan": sha(path),
        "fixture": sha(HERE / "uid_fixture.py"),
        "source_ready": sha(Path(plan["source_ready_path"])),
    }
    result = {
        "status": "INFRA",
        "purpose": plan["purpose"],
        "head": manifest["head"],
        "source_files": len(manifest["files"]),
        "bindings": bindings,
        "controls": 0,
        "native_expected_selected": plan["selected_controls"],
        "full_B6_P6_Router_accepted": False,
        "autoretry": False,
    }
    exitcode = 3
    try:
        gate = commons.load_gate(source)
        if gate.SLOT_COUNT != 6 or gate.MEMORY_LIMIT != "4g":
            raise Infra("unchanged6slot/4g resource profile differs")
        tag, key = gate.runner_tag("amd64")
        image = gate._image_id(tag)
        if not re.fullmatch(r"sha256:[0-9a-f]{64}", image):
            raise Infra("existing immutable image missing; no build/pull")
        command = gate.inner_command("run", rest=tuple(COMMAND))
        spec = gate.ContainerSpec(
            image=image,
            command=command,
            user="0:0",
            network=False,
            mounts=(
                gate.source_mount(source),
                gate.Mount(target=gate.SCRATCH),
                gate.Mount(
                    target="/uid-fixture/uid_fixture.py",
                    source=str(HERE / "uid_fixture.py"),
                    kind="bind",
                    readonly=True,
                ),
                gate.Mount(
                    target="/uid-fixture/b6-link-uid-plan.json",
                    source=str(path),
                    kind="bind",
                    readonly=True,
                ),
                gate.Mount(target="/uid-output", source=str(native), kind="bind"),
                commons.PrivateTmpfs(8388608),
            ),
            labels=gate._labels(label, "b6-core-uid-supplement"),
        )
        write(
            out / "selection.json",
            {
                "image_id": image,
                "image_key": key,
                "gate_sha256": GATE_SHA,
                "head": manifest["head"],
                "selected": plan["selected_controls"],
                "create_args": gate.create_args(spec, "SLOT_BY_UNCHANGED_GATE"),
                "memory": gate.MEMORY_LIMIT,
                "slots": gate.SLOT_COUNT,
                "timeout": gate.PYTEST_TIMEOUT_S,
                "locks": plan["lock_pins"],
            },
        )
        outcome = gate.run_container(
            spec, out / "run.log", gate.PYTEST_TIMEOUT_S, echo=True
        )
        result.update(
            {
                "container": outcome.name,
                "exit_actual": outcome.exit_code,
                "timeout": outcome.timed_out,
                "inner": outcome.result,
                "image_id": image,
                "image_key": key,
            }
        )
        problems = gate._infra_problems({"b6-uid": outcome})
        steps = (outcome.result or {}).get("steps", {})
        if problems:
            result["infra_findings"] = problems
        elif set(steps) != {"snapshot", "install", "run"} or any(
            steps[s].get("exit") != 0 for s in ("snapshot", "install")
        ):
            raise Infra("native setup proof differs")
        elif outcome.exit_code != 0 or steps["run"].get("exit") != 0:
            result["status"] = "ACTUAL_RED_OR_INFRA"
            exitcode = 1 if steps["run"].get("exit") == 1 else 3
        else:
            value = witness(out, plan)
            write(out / "native-witness.json", value)
            if plan["purpose"] == "rate-baseline":
                result["status"] = "BASELINE_UNEXPECTED_PASS_REVIEW_REQUIRED"
                exitcode = 1
            else:
                result["status"] = "B6_CORE_UID_ROUTE_PASS"
                result["controls"] = len(plan["selected_controls"])
                exitcode = 0
    except Exception as error:
        result["status"] = "INFRA"
        result["error_class"] = type(error).__name__
        result["error"] = (
            str(error)
            if isinstance(error, Infra)
            else "launcher operation failed; keep raw"
        )
        exitcode = 3
    finally:
        try:
            final = commons.inventory(source)
            write(out / "source-after.json", final)
            same = (
                final == manifest["files"]
                and sha(archive / "manifest.json") == bindings["manifest"]
                and sha(archive / "source.zip") == bindings["zip"]
            )
            stable = (
                sha(path) == bindings["plan"]
                and sha(HERE / "uid_fixture.py") == bindings["fixture"]
                and sha(Path(plan["source_ready_path"])) == bindings["source_ready"]
                and sha(COMMON) == COMMON_SHA
            )
        except Exception:
            same = False
            stable = False
        try:
            private = json.loads((native / "private-inventory-result.json").read_text())
            private_same = private["unchanged"] is True and json.loads(
                (native / "private-before.json").read_text()
            ) == json.loads((native / "private-after.json").read_text())
            raw_manifests = [
                json.loads(p.read_text()) for p in native.glob("*-raw-manifest.json")
            ]
            raw_complete = bool(raw_manifests) and all(
                not row["truncated"] and row["captured_bytes"] == row["size"]
                for rows in raw_manifests
                for row in rows
            )
        except Exception:
            private_same = False
            raw_complete = False
        result["full_source_unchanged"] = same
        result["authority_unchanged"] = stable
        result["full_private_source_unchanged"] = private_same
        result["child_raw_complete"] = raw_complete
        result["raw"] = {
            str(p.relative_to(out)): sha(p)
            for p in out.rglob("*")
            if p.is_file() and p.name != "result.json"
        }
        if not same or not stable or not private_same or not raw_complete:
            result["status"] = "INFRA_SOURCE_AUTHORITY_PRIVATE_OR_RAW_PROOF"
            result["controls"] = 0
            exitcode = 3
        result["exit"] = exitcode
        write(out / "result.json", result)
        print(json.dumps(result, sort_keys=True))
    return exitcode


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="mode", required=True)
    prepare_parser = sub.add_parser("prepare")
    prepare_parser.add_argument("archive", type=Path)
    prepare_parser.add_argument("--plan-file", type=Path, required=True)
    prepare_parser.add_argument("--source-ready", type=Path, required=True)
    prepare_parser.add_argument("--source-ready-sha256", required=True)
    prepare_parser.add_argument(
        "--purpose", choices=("rate-baseline", "postfix-all"), required=True
    )
    run_parser = sub.add_parser("run")
    run_parser.add_argument("archive", type=Path)
    run_parser.add_argument("label")
    run_parser.add_argument("--plan-file", type=Path, required=True)
    args = parser.parse_args()
    return prepare(args) if args.mode == "prepare" else run(args)


if __name__ == "__main__":
    raise SystemExit(main())
