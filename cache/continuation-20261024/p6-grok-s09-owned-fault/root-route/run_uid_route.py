"""Supplemental genuine-UID route on one immutable archive, using unchanged gate APIs.

Future ROOT invocation: python -I run_uid_route.py ARCH LABEL
No Docker/build/pull/native action occurs merely by importing or preparing this file.
"""

from __future__ import annotations
import hashlib
import importlib.util
import json
import re
import sys
from pathlib import Path, PurePosixPath

HERE = Path(__file__).resolve().parent
CACHE = HERE.parents[1]
FIXTURE = HERE / "uid_fixture.py"
GATE_SHA = "447923da0a2fc5f306e0e4cd4f0c234fde0e2388acdd77b4f23d36e9e9695f4e"
SOURCE_READY = "8af810d4b45ed1a42e62f404f61044a0a09dc989f10da531344e8765d12002bc"
CONTROL_IDS = ["TRACKED_GROK_S09_UID1120_1134_ROUTE"]
S09_READY = "ee397e597bfb7bd1fd862e505a40a3face1f6b5f0faf22330e3c73c2b6e32f5f"
CORPUS_FIXTURE = "tests/fixtures/brain/grok_cli/s09-documented-tool-event.json"

REQUIRED_SOURCE = (
    "src/trader_safebox/attestd/tool_watch.py",
    "src/trader_safebox/attestd/call_fault_execution.py",
    "src/trader_safebox/attestd/protocol.py",
    "src/trader_safebox/attestd/server.py",
    "src/trader_safebox/attestd/slots.py",
    "src/trader_safebox/attestd/spawn_profile.py",
    "src/trader_safebox/attestd/data/deciders.toml",
    "src/trader_safebox/wire.py",
    "src/trader_harness/supervisor/attest_client.py",
    "src/trader_harness/supervisor/runner.py",
    "src/trader_harness/supervisor/env.py",
    "src/trader_domain/brain_cli.py",
    "src/trader_domain/brain_specs.py",
    "src/trader_domain/brain_catalog.py",
    "src/trader_domain/brain_ids.py",
    "src/trader_domain/brain_wire.py",
    "src/trader_domain/clock.py",
    "tests/unit/brain/cli_fixtures.py",
    "tests/unit/brain/owned_fault_fixture.py",
    "tests/unit/brain/test_fixture_conformance.py",
    "tests/fixtures/brain/grok_cli/s09-documented-tool-event.json",
    "tests/fixtures/brain/README.md",
)
ROOT_COMMAND = (
    "PINNED_PYTHON",
    "-I",
    "-X",
    "utf8",
    "/uid-fixture/uid_fixture.py",
    "root",
    "/uid-fixture/uid-route-plan.json",
)


class Infra(RuntimeError):
    pass


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(path, value):
    path.write_text(
        json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )


def inventory(source):
    result = {}
    for path in sorted(source.rglob("*")):
        relative = path.relative_to(source)
        if relative.parts[0] == ".cache":
            continue
        if path.is_symlink() or path.is_junction():
            raise Infra("source symlink/junction is unsupported")
        if path.is_file():
            result[relative.as_posix()] = sha(path)
    return result


def load_gate(source):
    sys.dont_write_bytecode = True
    name = "_pinned_uid_route_gate"
    spec = importlib.util.spec_from_file_location(
        name, source / "scripts/linux_gate.py"
    )
    if spec is None or spec.loader is None:
        raise Infra("pinned gate loader unavailable")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    if module.ROOT.resolve() != source:
        raise Infra("gate ROOT differs")
    return module


def load_plan(archive, manifest, selected_plan):
    path = selected_plan.resolve(strict=True)
    if (
        path.parent != archive
        or not re.fullmatch(
            r"uid-route-plan(?:-[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*)?\.json", path.name
        )
        or selected_plan.is_symlink()
        or selected_plan.is_junction()
    ):
        raise Infra("plan must be an explicit direct sibling in the frozen archive")
    plan = json.loads(path.read_text(encoding="utf-8"))
    fields = {
        "schema",
        "head",
        "gate_sha256",
        "source_files",
        "lock_pins",
        "fixture_sha256",
        "source_ready_sha256",
        "expected_control_ids",
        "command_shape",
        "fixture_timeout_ms",
        "tmpfs_bytes",
        "child_log_cap_bytes",
        "watch_limits",
        "s09_source_ready_sha256",
        "corpus_fixture_path",
        "corpus_fixture_sha256",
        "corpus_stdout_sha256",
    }
    if (
        type(plan) is not dict
        or set(plan) != fields
        or plan["schema"] != "p6-tracked-s09-uid-route-plan-v1"
    ):
        raise Infra("exact ROOT reviewed plan missing/malformed")
    if plan["head"] != manifest["head"] or plan["gate_sha256"] != GATE_SHA:
        raise Infra("plan archive/gate binding differs")
    if plan["source_ready_sha256"] != SOURCE_READY or plan["fixture_sha256"] != sha(
        FIXTURE
    ):
        raise Infra("plan source authority or fixture bytes differ")
    if plan["expected_control_ids"] != CONTROL_IDS or plan["command_shape"] != list(
        ROOT_COMMAND
    ):
        raise Infra("control IDs or command differ")
    if (
        plan["s09_source_ready_sha256"] != S09_READY
        or plan["corpus_fixture_path"] != CORPUS_FIXTURE
        or manifest["files"].get(CORPUS_FIXTURE) != plan["corpus_fixture_sha256"]
        or not re.fullmatch(r"[0-9a-f]{64}", plan["corpus_stdout_sha256"])
    ):
        raise Infra("exact new tracked S09 binding differs")
    files = plan["source_files"]
    if type(files) is not dict or set(files) != set(REQUIRED_SOURCE):
        raise Infra("source path set differs")
    if any(manifest["files"].get(p) != h for p, h in files.items()):
        raise Infra("source pins differ")
    if set(plan["lock_pins"]) != {"requirements.lock", "requirements-dev.lock"} or any(
        manifest["files"].get(p) != h for p, h in plan["lock_pins"].items()
    ):
        raise Infra("lock pins differ")
    for field in ("fixture_timeout_ms", "tmpfs_bytes", "child_log_cap_bytes"):
        if type(plan[field]) is not int or plan[field] <= 0:
            raise Infra("explicit bounded fixture settings required")
    if plan["child_log_cap_bytes"] >= plan["tmpfs_bytes"]:
        raise Infra("log bound must fit private tmpfs")
    if type(plan["watch_limits"]) is not dict or set(plan["watch_limits"]) != {
        "max_stdout_bytes",
        "max_frame_bytes",
        "max_json_depth",
        "read_chunk_bytes",
    }:
        raise Infra("explicit watch fixture limits missing")
    if any(type(v) is not int or v <= 0 for v in plan["watch_limits"].values()):
        raise Infra("invalid watch fixture limits")
    return plan, path


class PrivateTmpfs:
    """One explicitly reviewed supplemental mount, no default gate mutation."""

    def __init__(self, size):
        self.size = size

    def option(self):
        return f"type=tmpfs,target=/run/brain,tmpfs-size={self.size},tmpfs-mode=0700"


def witness(log, fixture_sha, plan):
    values = []
    for line in log.splitlines():
        if not line.startswith("{"):
            continue
        try:
            value = json.loads(line)
        except json.JSONDecodeError:
            continue
        if value.get("status") == "SUPPLEMENTAL_UID_ROUTE_PASS":
            values.append(value)
    if len(values) != 1:
        raise Infra("missing/duplicate genuine-UID terminal witness")
    value = values[0]
    if (
        value.get("controls") != CONTROL_IDS
        or value.get("production_backend_or_SF1_or_S09_accepted") is not False
    ):
        raise Infra("control list or acceptance boundary differs")
    if (
        value.get("fixture_code_sha256") != fixture_sha
        or len(value.get("cases", [])) != 1
    ):
        raise Infra("witness code/case binding differs")
    if value.get("private_inventory_unchanged") is not True:
        raise Infra("private full post-install source inventory changed/missing")
    if [row.get("case") for row in value["cases"]] != ["positive"]:
        raise Infra("actual case order/identities differ")
    for row in value["cases"]:
        if row.get("server_exit") != 0 or row.get("client_exit") != 0:
            raise Infra("child nonzero exit")
        logs = row.get("raw_logs", [])
        if len(logs) != 4 or any(
            log.get("truncated") is not False
            or log.get("captured_bytes") != log.get("size")
            for log in logs
        ):
            raise Infra("incomplete/truncated native child logs")
    if any(
        value.get(key) != plan[key]
        for key in (
            "corpus_fixture_path",
            "corpus_fixture_sha256",
            "corpus_stdout_sha256",
        )
    ):
        raise Infra(
            "witness does not bind the exact tracked S09 fixture and writer payload"
        )
    return value


def main():
    if len(sys.argv) != 5 or sys.argv[3] != "--plan-file":
        raise Infra(
            "usage: run_uid_route.py ARCH LABEL --plan-file ARCH/uid-route-plan-FRESH.json"
        )
    archive = Path(sys.argv[1]).resolve(strict=True)
    label = sys.argv[2]
    selected_plan = Path(sys.argv[4])
    if not archive.is_relative_to(CACHE / "linux-archives"):
        raise Infra("archive outside canonical linux-archives")
    if not re.fullmatch(r"[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*", label) or len(label) > 100:
        raise Infra("invalid fresh label")
    source = (archive / "source").resolve(strict=True)
    if source.parent != archive:
        raise Infra("source must belong directly to archive")
    manifest_path = archive / "manifest.json"
    zip_path = archive / "source.zip"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    pins = manifest["files"]
    if (
        not re.fullmatch(r"[0-9a-f]{40}", manifest["head"])
        or type(pins) is not dict
        or not pins
    ):
        raise Infra("invalid archive manifest")
    for p, h in pins.items():
        if (
            PurePosixPath(p).is_absolute()
            or ".." in PurePosixPath(p).parts
            or PurePosixPath(p).as_posix() != p
            or not re.fullmatch(r"[0-9a-f]{64}", h)
        ):
            raise Infra("invalid manifest row")
    if sha(zip_path) != manifest.get("archive_sha256"):
        raise Infra("source ZIP differs from manifest")
    if pins.get("scripts/linux_gate.py") != GATE_SHA:
        raise Infra("unchanged gate digest differs")
    plan, plan_path = load_plan(archive, manifest, selected_plan)
    initial = inventory(source)
    if initial != pins:
        raise Infra("source inventory differs before runtime")
    out = archive / label
    out.mkdir(exist_ok=False)
    native = out / "native-output"
    native.mkdir()
    write(out / "source-before.json", initial)
    (out / "plan.json").write_bytes(plan_path.read_bytes())
    bindings = {
        "manifest": sha(manifest_path),
        "zip": sha(zip_path),
        "plan": sha(plan_path),
        "fixture": sha(FIXTURE),
    }
    result = {
        "kind": "SUPPLEMENTAL_TRACKED_S09_UID_ROUTE_COMPONENT",
        "head": manifest["head"],
        "pins": len(pins),
        "bindings": bindings,
        "status": "INFRA",
        "official_gate": False,
        "native_controls": 0,
        "full_P6_S09_SF1_IMAGE_accepted": False,
        "autoretry": False,
        "harness_sha256": sha(Path(__file__)),
    }
    exitcode = 3
    try:
        gate = load_gate(source)
        if gate.SLOT_COUNT != 6 or gate.MEMORY_LIMIT != "4g":
            raise Infra("reviewed resource/slot profile differs")
        if plan["fixture_timeout_ms"] > gate.PYTEST_TIMEOUT_S * 1000:
            raise Infra("fixture wait exceeds unchanged gate timeout")
        tag, key = gate.runner_tag("amd64")
        image = gate._image_id(tag)
        if not re.fullmatch(r"sha256:[0-9a-f]{64}", image):
            raise Infra("existing immutable locked image unavailable; no build/pull")
        command = gate.inner_command("run", rest=(gate.VENV_PYTHON, *ROOT_COMMAND[1:]))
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
                    source=str(FIXTURE),
                    kind="bind",
                    readonly=True,
                ),
                gate.Mount(
                    target="/uid-fixture/uid-route-plan.json",
                    source=str(plan_path),
                    kind="bind",
                    readonly=True,
                ),
                gate.Mount(target="/uid-output", source=str(native), kind="bind"),
                PrivateTmpfs(plan["tmpfs_bytes"]),
            ),
            labels=gate._labels(label, "genuine-uid-route-supplement"),
        )
        args = gate.create_args(spec, "SLOT_ASSIGNED_BY_UNCHANGED_GATE")
        if any(v in args for v in ("--privileged", "--cap-add", "--pid", "--userns")):
            raise Infra("unexpected privilege/namespace alteration")
        write(
            out / "selection.json",
            {
                "head": manifest["head"],
                "image_tag": tag,
                "image_key": key,
                "image_id": image,
                "gate_sha256": GATE_SHA,
                "base_digest": gate.BASE_DIGESTS["amd64"],
                "memory": gate.MEMORY_LIMIT,
                "slots": gate.SLOT_COUNT,
                "timeout_s": gate.PYTEST_TIMEOUT_S,
                "network": "none",
                "root_user": "0:0",
                "command": command,
                "create_args": args,
                "inner_snapshot_offline_install": gate.INSTALL_COMMAND,
                "environment": gate.TOOLS_ENVIRONMENT,
                "source_files": plan["source_files"],
                "expected_controls": CONTROL_IDS,
                "private_tmpfs_bytes": plan["tmpfs_bytes"],
                "ordinary_UID1000_gate_unchanged": True,
                "no_build_pull_system_install_router_accounts_or_provider_calls": True,
            },
        )
        print(
            json.dumps(
                {
                    "started": label,
                    "head": manifest["head"],
                    "image_id": image,
                    "output": str(out),
                }
            ),
            flush=True,
        )
        outcome = gate.run_container(
            spec, out / "run.log", gate.PYTEST_TIMEOUT_S, echo=True
        )
        result.update(
            {
                "container_name": outcome.name,
                "container_exit": outcome.exit_code,
                "timed_out": outcome.timed_out,
                "inner_result": outcome.result,
                "image_id": image,
                "image_key": key,
            }
        )
        issues = gate._infra_problems({"genuine-uid-route": outcome})
        inner = outcome.result or {}
        steps = inner.get("steps", {})
        if issues:
            result["infra_findings"] = issues
        elif set(steps) != {"snapshot", "install", "run"} or any(
            steps[s].get("exit") != 0 for s in ("snapshot", "install")
        ):
            raise Infra("snapshot/offline installation evidence differs")
        elif outcome.exit_code != 0 or steps["run"].get("exit") != 0:
            result["status"] = "RED_OR_INFRA_UID_ROUTE"
            exitcode = 1 if outcome.exit_code == 1 else 3
        else:
            observed = witness(
                (out / "run.log").read_text(encoding="utf-8"), bindings["fixture"], plan
            )
            write(out / "native-witness.json", observed)
            result["status"] = "SUPPLEMENTAL_UID_ROUTE_PASS"
            result["native_controls"] = len(CONTROL_IDS)
            exitcode = 0
    except Exception as error:
        result["status"] = "INFRA"
        result["exception_type"] = type(error).__name__
        result["infra_findings"] = (
            [str(error)]
            if isinstance(error, Infra)
            else ["launcher prerequisite/operation failed; retain raw logs"]
        )
        exitcode = 3
    finally:
        try:
            final = inventory(source)
            write(out / "source-after.json", final)
            same = (
                final == initial == pins
                and sha(manifest_path) == bindings["manifest"]
                and sha(zip_path) == bindings["zip"]
            )
            authority = (
                sha(plan_path) == bindings["plan"]
                and sha(FIXTURE) == bindings["fixture"]
            )
        except Exception:
            same = False
            authority = False
        result["all_source_files_unchanged"] = same
        result["plan_fixture_unchanged"] = authority
        result["raw_artifacts"] = {
            str(p.relative_to(out)): sha(p)
            for p in sorted(out.rglob("*"))
            if p.is_file() and p.name != "result.json"
        }
        if not same or not authority:
            result["status"] = "INFRA_SOURCE_OR_AUTHORITY_CHANGED"
            result["native_controls"] = 0
            exitcode = 3
        result["exit"] = exitcode
        write(out / "result.json", result)
        print(json.dumps(result, sort_keys=True), flush=True)
    return exitcode


if __name__ == "__main__":
    raise SystemExit(main())
