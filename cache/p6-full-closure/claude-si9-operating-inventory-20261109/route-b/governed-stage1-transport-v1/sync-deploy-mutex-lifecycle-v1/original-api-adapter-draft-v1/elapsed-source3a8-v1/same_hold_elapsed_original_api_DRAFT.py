"""DRAFT ONLY. Root source review and a NEW one-attempt ACK precede any operation.

No CLI entry point is enabled. Importing this WF performs no file/process/network IO.
run_once is solely the future Root-reviewed operational entry. The author's proof
extracts only pure/core AST with stdlib stubs; it never loads the project CLI.
"""
from __future__ import annotations

import contextlib
import hashlib
import json
import math
from pathlib import Path
import sys
from types import ModuleType

R = Path("C:/Users/NSDAA/CRYPTO")
U = R / ".cache/p6-full-closure/claude-si9-operating-inventory-20261109/route-b/governed-stage1-transport-v1"
DRAFT = U / "sync-deploy-mutex-lifecycle-v1/original-api-adapter-draft-v1/elapsed-source3a8-v1"
CLI = R / ".claude/worktrees/run-p6-lock3a8-affected-a/scripts/sync_state.py"
SELECTED = ".cache/sync-router/si9b-stage1-9d92eeda.json"
CLI_HEAD = "3a8771be7fa963469f81c6db77ff1698cd00fc8e"
PINS = {
    CLI: "c44407389db93327916a6e7ccef3b42aa13f8dbc0c624372ee80b35a05d31247",
    R / SELECTED: "f04d3e6120721af1585f26e400e6c796c810954255062d7520d6c4226602f019",
    R / ".cache/sync-router/manifest.json": "31f9a1d26ad9aeceaab1f04351b2f213017d6e0ccbde8626328946f531bf8f9c",
    U / "pre_transfer_readonly_DRAFT.py": "dcd917417194dc94dcb97363c05bea72e173a1affd26b111197f63d925cffe83",
    U / "ROOT_ACTUAL_DIRECTORY_BOOTSTRAP.json": "9c9c67aab9fa8bfa39d365158bb7c0227e8981f85c8603f9a70b2d4dde9fa2d2",
    U / "ASSET_INPUTS.json": "bc80a663b35b4401555ff4c92e97bb5d17b06b29dea42fbe7245cb872b935835",
    U / "local_asset_check.py": "19dfbb084056365eb7fc7efd4883a6156c87be76ffe2df211cd796d1ac688c1f",
    U / "after_tar_readonly.py": "41557ce0ee65fbb7597ace55bf800bb4e134a805a6ad635ad1beb6fe263af4b1",
    U / "after_rsc_readonly.py": "1d7019519837a1d4bf1d6ba29a2a7f37e453338b546e630351d8fc7407c2f302",
}
ORIGINAL_IDS = {
    "data": [66304, 22549396, 1000, 1000, 0o750],
    "xfer": [66304, 27399923, 1000, 1000, 0o755],
    "kit": [66304, 27399924, 1000, 1000, 0o755],
}
ACK_FORMAT = "root.si9b.same-hold-original-api-deploy.v1"
SCOPE = "ONE_ORIGINAL_API_TWO_PUBLIC_FIXTURE_FILES_NO_ROLES"
_ATTEMPTED = False


def _io(path: Path) -> Path:
    # Fixed public inputs and own evidence/ACK only; never a source-tree scan.
    return Path("\\\\?\\" + str(path)) if sys.platform == "win32" else path


def _pinned_inputs() -> dict[Path, bytes]:
    captured = {}
    for path, expected in PINS.items():
        raw = _io(path).read_bytes()
        if hashlib.sha256(raw).hexdigest() != expected:
            raise RuntimeError("FIXED_PUBLIC_INPUT_CHANGED_HOLD")
        captured[path] = raw
    return captured


def _validate_ack(document: object, expected_adapter_sha256: str, wait_s: float) -> None:
    if type(wait_s) not in (int, float) or not math.isfinite(wait_s) or wait_s <= 0:
        raise ValueError("EXPLICIT_FINITE_OPERATOR_WAIT_REQUIRED")
    expected = {
        "format": ACK_FORMAT,
        "scope": SCOPE,
        "adapter_sha256": expected_adapter_sha256,
        "cli_head": CLI_HEAD,
        "cli_sha256": PINS[CLI],
        "candidate_sha256": PINS[R / SELECTED],
        "default_manifest_sha256": PINS[R / ".cache/sync-router/manifest.json"],
        "noop_sha256": PINS[U / "pre_transfer_readonly_DRAFT.py"],
        "bootstrap_receipt_sha256": PINS[U / "ROOT_ACTUAL_DIRECTORY_BOOTSTRAP.json"],
        "original_directory_ids": ORIGINAL_IDS,
        "target": "trader@172.31.0.3:22",
        "single_attempt": True,
        "lock_wait_s": wait_s,
    }
    # The actual Root must issue and independently bind the new ACK hash. These
    # DATA comparisons do not create operator authority or prove a quiet window.
    if type(document) is not dict or set(document) != set(expected):
        raise ValueError("NEW_EXACT_ROOT_ACK_REQUIRED")
    if any(document[key] != value for key, value in expected.items()):
        raise ValueError("NEW_EXACT_ROOT_ACK_REQUIRED")
    if document["single_attempt"] is not True or type(document["lock_wait_s"]) not in (int, float):
        raise ValueError("NEW_EXACT_ROOT_ACK_REQUIRED")


def _validate_noop(done: object) -> dict:
    if type(done.code) is not int or type(done.out) is not bytes or type(done.err) is not bytes:
        raise RuntimeError("FRESH_ORIGINAL_NOOP_HOLD")
    if not done.ok or done.err or len(done.out) > 4096:
        raise RuntimeError("FRESH_ORIGINAL_NOOP_HOLD")
    try:
        observed = json.loads(done.out.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as error:
        raise RuntimeError("FRESH_ORIGINAL_NOOP_HOLD") from error
    expected = {
        "format": "si9b.trader-pre-transfer-observation.v1",
        "status": "FRESH_ABSENCE_OBSERVED_DATA_ONLY",
        "data_before": ORIGINAL_IDS["data"],
        "data_after": ORIGINAL_IDS["data"],
        "observed": ORIGINAL_IDS,
    }
    if type(observed) is not dict or observed != expected:
        raise RuntimeError("FRESH_ORIGINAL_NOOP_HOLD")
    return observed


def _fresh_noop(cli: ModuleType, ctx: object) -> tuple[object, dict]:
    manifest = cli.load_manifest(ctx, SELECTED)
    if manifest is None or manifest.host != "trader@172.31.0.3" or manifest.port != 22:
        raise RuntimeError("EXACT_SELECTED_TARGET_REQUIRED")
    compact = json.dumps(ORIGINAL_IDS, separators=(",", ":"), sort_keys=True)
    command = cli.quote_argv(["python3", "-I", "-", compact])
    argv = cli.ssh_argv(manifest, ctx.home, command, cli.openssh_tool(ctx, "ssh"))
    raw = _io(U / "pre_transfer_readonly_DRAFT.py").read_bytes()
    if hashlib.sha256(raw).hexdigest() != PINS[U / "pre_transfer_readonly_DRAFT.py"]:
        raise RuntimeError("FIXED_NOOP_SOURCE_CHANGED_HOLD")
    done = ctx.runner(argv, env=ctx.env, stdin=raw, timeout=120.0)
    # Retain this owned native Done in the returned evidence on success. On
    # refusal attach it to the original new failure for Root's raw archival.
    try:
        return done, _validate_noop(done)
    except BaseException as failure:
        failure.add_note("Owned NoOp completed before original deploy; hold and archive its raw result.")
        failure.noop_done = done
        raise


def _within_original_hold(cli: ModuleType, ctx: object, args: object, host: object, wait_s: float):
    with cli.held_lock(ctx, wait_s, break_lock=False):
        _pinned_inputs()  # Requalify after possibly long waiting, BEFORE network.
        observed = _fresh_noop(cli, ctx)
        result = cli.locked_command(ctx, args, host)  # Exactly ONE original deploy.
        return result, observed


@contextlib.contextmanager
def _original_cli(raw: bytes):
    name = "_root_frozen_sync_state_3a8_single_adapter"
    if name in sys.modules:
        raise RuntimeError("ORIGINAL_CLI_ALREADY_LOADED_HOLD")
    module = ModuleType(name)
    module.__file__ = str(CLI)
    sys.modules[name] = module
    try:
        exec(compile(raw, str(CLI), "exec"), module.__dict__)
        yield module
    finally:
        if sys.modules.get(name) is module:
            del sys.modules[name]


def run_once(ack_path: Path, expected_ack_sha256: str, *, wait_s: float):
    """Future Root-only one-attempt entry, NOT exercised by the author.

    Root must first review this exact adapter and issue a NEW actual one-shot ACK,
    ensure its current exclusive ordinary-.3 window, and bind the ACK hash here.
    An old ACK (including both failed attempts) is rejected by the exact schema.
    Current original acquisition uses elapsed wait_s plus at most one final 5s probe and local IO/scheduling; no hard deadline or FIFO.
    """
    global _ATTEMPTED
    if _ATTEMPTED:
        raise RuntimeError("ONE_ATTEMPT_ALREADY_CONSUMED_HOLD")
    if not ack_path.is_absolute() or not ack_path.is_relative_to(DRAFT) or ".." in ack_path.parts:
        raise ValueError("NEW_ACK_IN_OWN_DRAFT_DIRECTORY_REQUIRED")
    if type(expected_ack_sha256) is not str or len(expected_ack_sha256) != 64 or any(c not in "0123456789abcdef" for c in expected_ack_sha256):
        raise ValueError("ROOT_BOUND_ACK_HASH_REQUIRED")
    raw_ack = _io(ack_path).read_bytes()
    if hashlib.sha256(raw_ack).hexdigest() != expected_ack_sha256:
        raise ValueError("ROOT_BOUND_ACK_HASH_REQUIRED")
    adapter_sha = hashlib.sha256(_io(Path(__file__)).read_bytes()).hexdigest()
    _validate_ack(json.loads(raw_ack.decode("utf-8")), adapter_sha, wait_s)
    captured = _pinned_inputs()
    _ATTEMPTED = True  # Failure/lock refusal also consumes this process's attempt.
    with _original_cli(captured[CLI]) as cli:
        args = cli.build_parser().parse_args(["deploy", "--repo", str(R), "--yes", "--manifest", SELECTED])
        host = cli.Host()
        ctx = cli.make_context(args.repo, runner=host.runner, environ=host.environ,
                               home=host.home, system=host.system, create=True,
                               allow_deletions=False)
        if ctx.repo != R or ctx.common != R / ".git" or ctx.git_dir != R / ".git":
            raise RuntimeError("ORIGINAL_CANONICAL_COMMON_GIT_REQUIRED")
        return _within_original_hold(cli, ctx, args, host, wait_s)


if __name__ == "__main__":
    raise SystemExit("DRAFT_ONLY: no operational CLI; Root review and NEW actual ACK required")
