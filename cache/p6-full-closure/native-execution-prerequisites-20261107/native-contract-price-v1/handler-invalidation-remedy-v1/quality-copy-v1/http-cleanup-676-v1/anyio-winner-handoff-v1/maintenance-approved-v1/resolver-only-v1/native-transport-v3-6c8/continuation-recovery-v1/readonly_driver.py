"""Root-only dispatch of one new READ-ONLY observation; old deploy stays unknown.

No action on import. Root must inspect source, bind an explicit release and
confirm the original driver is stopped before invoking this prepared workflow.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
import sys
from types import ModuleType

R = Path("C:/Users/NSDAA/CRYPTO")
B = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1/http-cleanup-676-v1/anyio-winner-handoff-v1/maintenance-approved-v1/resolver-only-v1/native-transport-v3-6c8'
E = B / "continuation-recovery-v1"
HOST_SHA = "46b4c5d4c5829b26dda19d8b02f92f875624a378c5bfdbac14ecebaf9c653f63"
BINDING_SHA = "eba7e5f18df358b07cd6413f15c1dd5cd8aed9975a6d94c38a5a4a5bbcd2beee"
ORIGINAL_RELEASE_SHA = "f0afc27791104d57239dc226f0f0b310d8cfe4a4eab5e3d8168ced4f4c5f5f44"
ORIGINAL_INTENT_SHA = "a2f7901082071c0a3ca84967c27255fd7e42558bfaf9d8bf2d5c38b461a57524"
NATIVE_SHA = "bf9540ae12819e2b26c5c31fc93c139b920b9fe5644dab5504e513dd8b40116e"
HEAD = "6c8fe9bc8b31f61f87768e94b0069b0bd38a5519"
ORIGINAL_TERMINAL = (
    "ACTUAL_DEPLOY_RESULT_C186.json",
    "ACTUAL_DEPLOY_AFTER_C186.json",
    "ACTUAL_DEPLOY_PREFLIGHT_C186.stdout.bin",
    "ACTUAL_DEPLOY_PREFLIGHT_C186.stderr.bin",
    "JOINED_ENVELOPE_C186.json",
)


def require(ok: object, word: str) -> None:
    if not ok:
        raise ValueError(word)


def io(path: Path) -> Path:
    require(path.is_absolute() and path.is_relative_to(R) and ".." not in path.parts,
            "CANONICAL_PUBLIC_PATH_REQUIRED")
    return Path("\\\\?\\" + str(path)) if sys.platform == "win32" else path


def driver_file() -> Path:
    raw = str(Path(__file__))
    prefix = "\\\\?\\"
    if raw.startswith(prefix):
        raw = raw[len(prefix):]
    path = Path(raw)
    require(path == E / "readonly_driver.py", "EXACT_REVIEWED_DRIVER_PATH_REQUIRED")
    return path


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def pinned(path: Path, expected: str) -> bytes:
    raw = io(path).read_bytes()
    require(digest(raw) == expected, "PINNED_SOURCE_CHANGED")
    return raw


def put(name: str, raw: bytes) -> str:
    require(type(raw) is bytes and len(raw) <= 3 * 1048576,
            "BOUNDED_READONLY_CAPTURE_REQUIRED")
    require("/" not in name and "\\" not in name and name not in {".", ".."},
            "EXACT_LOCAL_CAPTURE_NAME_REQUIRED")
    with io(E / name).open("xb") as stream:
        stream.write(raw)
    require(io(E / name).read_bytes() == raw, "LOCAL_CAPTURE_READBACK_REQUIRED")
    return digest(raw)


def json_bytes(value: object) -> bytes:
    return (json.dumps(value, sort_keys=True, indent=2) + "\n").encode("utf-8")


def originals_absent() -> None:
    require(all(not io(B / name).exists() for name in ORIGINAL_TERMINAL),
            "ORIGINAL_TERMINAL_APPEARED_STOP_AND_RECONCILE")
    pinned(B / "ACTUAL_DEPLOY_INTENT_C186.json", ORIGINAL_INTENT_SHA)
    pinned(B / "ROOT_DEPLOY_RELEASE_C186.json", ORIGINAL_RELEASE_SHA)


def main() -> int:
    require(len(sys.argv) == 2 and re.fullmatch("[0-9a-f]{64}", sys.argv[1]),
            "EXACT_ROOT_RELEASE_DIGEST_REQUIRED")
    release = json.loads(pinned(E / "ROOT_READONLY_RECOVERY_RELEASE.json", sys.argv[1]))
    require(type(release) is dict and set(release) == {
        "format", "action", "status", "source_head", "host", "native_window",
        "one_attempt", "original_driver_confirmed_stopped", "original_operation_status",
        "driver_sha256", "native_sha256", "host_sha256", "binding_sha256",
        "original_release_sha256", "original_intent_sha256", "mutex_wait_s",
    }, "EXACT_READONLY_ROOT_RELEASE_SCHEMA_REQUIRED")
    require(release["format"] == "root.anyio-interrupted-deploy-readonly-release.v1"
            and release["action"] == "OBSERVE_ORIGINAL_EMPTY_TASK_AND_RUNNER_ONLY"
            and release["status"] == "RELEASED_READONLY_UNEXECUTED"
            and release["source_head"] == HEAD
            and release["host"] == "trader@172.31.0.3:22"
            and release["native_window"] == "ROOT_EXCLUSIVE_NO_SI9_OPERATION_OVERLAP"
            and release["one_attempt"] is True
            and release["original_driver_confirmed_stopped"] is True
            and release["original_operation_status"]
            == "UNKNOWN_INTERRUPTED_NO_TERMINAL_CAPTURE"
            and release["native_sha256"] == NATIVE_SHA
            and release["host_sha256"] == HOST_SHA
            and release["binding_sha256"] == BINDING_SHA
            and release["original_release_sha256"] == ORIGINAL_RELEASE_SHA
            and release["original_intent_sha256"] == ORIGINAL_INTENT_SHA
            and type(release["mutex_wait_s"]) in (int, float)
            and 0 < release["mutex_wait_s"] <= 3600,
            "NEW_ROOT_READONLY_RELEASE_REQUIRED")
    driver_path = driver_file()
    pinned(driver_path, release["driver_sha256"])
    native = pinned(E / "readonly_native.py", NATIVE_SHA)
    host_path = B / "transport_host_c186.py"
    host_raw = pinned(host_path, HOST_SHA)
    host = ModuleType("_root_original_c186_readonly_transport")
    host.__file__ = str(host_path)
    exec(compile(host_raw, str(host_path), "exec"), host.__dict__)
    binding = B / "BOUND_TRANSPORT_C186.json"
    before = host.bound_inputs(binding, BINDING_SHA)
    originals_absent()
    names = (
        "ACTUAL_READONLY_RECOVERY_INTENT.json", "ACTUAL_READONLY_RECOVERY_RESULT.json",
        "ACTUAL_READONLY_RECOVERY.stdout.bin", "ACTUAL_READONLY_RECOVERY.stderr.bin",
    )
    require(all(not io(E / name).exists() for name in names),
            "READONLY_ATTEMPT_ALREADY_CONSUMED")
    state = {
        "format": "root.anyio-interrupted-deploy-readonly-result.v1",
        "source_head": HEAD,
        "release_sha256": sys.argv[1],
        "original_operation_status": "UNKNOWN_INTERRUPTED_NO_TERMINAL_CAPTURE",
        "status": "HOLD",
        "native_requests_attempted": 0,
        "source_inputs_still_pinned": False,
    }
    failure = None
    done = None
    put(names[0], json_bytes({
        "one_attempt": True, "action": release["action"],
        "release_sha256": sys.argv[1], "binding_sha256": BINDING_SHA,
        "original_operation_status": state["original_operation_status"],
    }))
    print("ORIGINAL_READONLY_RECOVERY_WAITING_FOR_ORIGINAL_MUTEX", flush=True)
    try:
        with host.original_cli(host.pinned(host.CLI, host.CLI_SHA)) as cli:
            original_host = cli.Host()
            ctx = cli.make_context(
                R, runner=original_host.runner, environ=original_host.environ,
                home=original_host.home, system=original_host.system,
                create=False, allow_deletions=False,
            )
            require(ctx.repo == R and ctx.common == R / ".git" and ctx.git_dir == R / ".git",
                    "ORIGINAL_CANONICAL_CONTEXT_REQUIRED")
            with cli.held_lock(ctx, release["mutex_wait_s"], break_lock=False):
                require(host.bound_inputs(binding, BINDING_SHA) == before,
                        "ORIGINAL_BOUND_INPUT_CHANGED")
                originals_absent()
                manifest = cli.load_manifest(ctx, host.SELECTED)
                require(manifest is not None and manifest.host == "trader@172.31.0.3"
                        and manifest.port == 22 and not manifest.auto_deploy
                        and not manifest.refused and len(manifest.entries) == 10,
                        "EXACT_ORIGINAL_SELECTED_MANIFEST_REQUIRED")
                command = cli.quote_argv(["python3", "-I", "-B", "-",
                                          before[3].decode("utf-8")])
                argv = cli.ssh_argv(manifest, ctx.home, command, cli.openssh_tool(ctx, "ssh"))
                state["native_requests_attempted"] = 1
                # THE ONLY NATIVE CALL. No deploy/locked_command/resolution follows it.
                done = ctx.runner(argv, env=ctx.env, stdin=native, timeout=120.0)
                require(type(done.code) is int and type(done.out) is bytes
                        and type(done.err) is bytes and len(done.out) <= 8192
                        and len(done.err) <= 8192, "BOUNDED_NATIVE_OBSERVATION_REQUIRED")
                state["native_exit"] = done.code
                require(done.code == 0 and done.err == b"", "NATIVE_READONLY_OBSERVATION_HOLD")
                report = json.loads(done.out)
                require(report.get("format") == "root.anyio-interrupted-deploy-readonly.v1"
                        and report.get("status")
                        == "CURRENT_EMPTY_TASK_AND_ORIGINAL_RUNNER_OBSERVED"
                        and report.get("source_head") == HEAD
                        and report.get("original_operation_status")
                        == state["original_operation_status"]
                        and report.get("no_replay_or_adoption") is True,
                        "EXACT_CURRENT_READONLY_OBSERVATION_REQUIRED")
                require(host.bound_inputs(binding, BINDING_SHA) == before,
                        "ORIGINAL_BOUND_INPUT_CHANGED")
                originals_absent()
                state["status"] = "CURRENT_EMPTY_TASK_AND_ORIGINAL_RUNNER_OBSERVED_ONLY"
    except BaseException as error:
        failure = error
        state["failure_type"] = type(error).__name__
        state["status"] = "HOLD_PRESERVE_ORIGINAL_UNKNOWN_OPERATION"
    finally:
        if done is not None:
            try:
                state["stdout_sha256"] = put(names[2], done.out)
                state["stderr_sha256"] = put(names[3], done.err)
            except BaseException as error:
                state["capture_failure_type"] = type(error).__name__
                state["status"] = "HOLD_PRESERVE_ORIGINAL_UNKNOWN_OPERATION"
                if failure is None:
                    failure = error
        try:
            require(host.bound_inputs(binding, BINDING_SHA) == before,
                    "ORIGINAL_BOUND_INPUT_CHANGED")
            pinned(driver_path, release["driver_sha256"])
            pinned(E / "readonly_native.py", NATIVE_SHA)
            originals_absent()
            state["source_inputs_still_pinned"] = True
        except BaseException as error:
            state["source_pin_failure_type"] = type(error).__name__
            state["status"] = "HOLD_PRESERVE_ORIGINAL_UNKNOWN_OPERATION"
            if failure is None:
                failure = error
        state["result_sha256"] = put(names[1], json_bytes(state))
        print(json.dumps(state, sort_keys=True), flush=True)
    if failure is not None:
        raise failure
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
