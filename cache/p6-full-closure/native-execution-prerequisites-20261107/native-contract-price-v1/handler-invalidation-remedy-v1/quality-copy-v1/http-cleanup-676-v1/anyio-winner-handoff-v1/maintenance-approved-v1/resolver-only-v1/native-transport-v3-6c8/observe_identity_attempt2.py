"""One Root-released read-only observation through the unchanged original sync API.

Preparation only. Import has no IO; main is deliberately non-operational.
No deploy, bootstrap, resolver, cleanup or configurable remote command exists here.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from types import ModuleType

R = Path("C:/Users/NSDAA/CRYPTO")
REL = (
    ".cache/p6-full-closure/native-execution-prerequisites-20261107/"
    "native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1/"
    "http-cleanup-676-v1/anyio-winner-handoff-v1/maintenance-approved-v1/"
    "resolver-only-v1/native-transport-v3-6c8"
)
BASE = R / REL
HEAD = "6c8fe9bc8b31f61f87768e94b0069b0bd38a5519"
HOST_SHA = "4fcdc3ad3b37beb88322e8bd476731307c6b2db0b44896c5529cd451e9c0a776"
NATIVE_SHA = "c0e49f4afe71c9fd934b94be3419581da9a35eaf38dec7ff767d7e6ea1909084"
AFTER_SHA = "0dbc954d13d7adcc9ff22530e01e67af3ab347b0ce66375a43be601b5cbdbd24"
CLI_SHA = "c44407389db93327916a6e7ccef3b42aa13f8dbc0c624372ee80b35a05d31247"
PROJECTION_SHA = "e40e38374bc32d7760bb309f1cdbeeeb6d27c823925e8d6d4cf09356e919abfc"
PG_SHA = "1dd7b75de9cbb63df22014b4ba99558a2276e68e913b2946400564501870bf8d"
AFFECTED_SHA = "8d85d343c914372d80b3c85464e816987835d905aa9f891b9fbbf71f006465d5"
DEFAULT_MANIFEST_SHA = "31f9a1d26ad9aeceaab1f04351b2f213017d6e0ccbde8626328946f531bf8f9c"
QUALIFICATION_SHA = "fcafe83cb6e14c9cb3caee65d87a10904b25ec7a4e0a0d1377b83fd5132ce4fc"
CONTROLS_SHA = "6ef799e059dc65d0a5658be68e69b722758ad77be2392349bde61dd5b0b0d249"
REVIEW_SHA = "dcb283acd88d8f86590d0e28222ab38fe8f27e9ecb08f815ebceecfde3adc31d"
ACTION = "OBSERVE_CURRENT_IDENTITY"
LIMIT = 8192
SHA256_LENGTH = 64
SSH_PORT = 22


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def require(*, ok: bool, word: str) -> None:
    if not ok:
        raise ValueError(word)


def original_adapter() -> ModuleType:
    # This exact original adapter supplies the original CLI loader/path/ACK validation.
    path = BASE / "transport_host_DRAFT.py"
    raw = Path("\\\\?\\" + str(path)).read_bytes()
    require(ok=digest(raw) == HOST_SHA, word="ORIGINAL_ADAPTER_CHANGED")
    module = ModuleType("_root_anyio_observe_original_adapter")
    module.__file__ = str(path)
    exec(compile(raw, str(path), "exec"), module.__dict__)
    return module


def inputs(host: ModuleType, binding_sha256: str) -> bytes:
    bound = json.loads(host.pinned(BASE / "ROOT_OBSERVE_BINDING_ATTEMPT2.json", binding_sha256))
    required = {"format", "source_head", "source_qualification_sha256", "local_controls_sha256"}
    require(
        ok=type(bound) is dict and set(bound) == required, word="EXACT_OBSERVE_BINDING_REQUIRED"
    )
    require(
        ok=bound["format"] == "root.anyio-observe-binding.v1" and bound["source_head"] == HEAD,
        word="CURRENT_OBSERVE_SOURCE_REQUIRED",
    )
    for name in ("source_qualification_sha256", "local_controls_sha256"):
        value = bound[name]
        require(
            ok=type(value) is str
            and len(value) == SHA256_LENGTH
            and all(c in "0123456789abcdef" for c in value)
            and int(value, 16) != 0,
            word="ACTUAL_ACCEPTED_RECEIPT_SHA_REQUIRED",
        )
    require(
        ok=bound["source_qualification_sha256"] == QUALIFICATION_SHA
        and bound["local_controls_sha256"] == CONTROLS_SHA,
        word="CURRENT_ROOT_ACCEPTANCE_REQUIRED",
    )
    host.pinned(BASE / "ROOT_INTEGRATED_SOURCE_REVIEW.json", REVIEW_SHA)
    q = json.loads(
        host.pinned(BASE / "ROOT_SOURCE_QUALIFICATION.json", bound["source_qualification_sha256"])
    )
    require(
        ok=q.get("format") == "root.anyio-source-qualification.v1"
        and q.get("source_head") == HEAD
        and q.get("status") == "QUALIFIED_FOR_NATIVE_RESOLUTION",
        word="ROOT_CURRENT_SOURCE_QUALIFICATION_REQUIRED",
    )
    require(
        ok=q.get("current_pg_sha256") == PG_SHA and q.get("affected_local_sha256") == AFFECTED_SHA,
        word="ORIGINAL_6C8_SOURCE_QUALIFICATION_REQUIRED",
    )
    require(ok=q.get("integrated_review_sha256") == REVIEW_SHA, word="CURRENT_ROOT_REVIEW_REQUIRED")
    review = q.get("integrated_review_sha256")
    require(
        ok=type(review) is str
        and len(review) == SHA256_LENGTH
        and all(c in "0123456789abcdef" for c in review)
        and int(review, 16) != 0,
        word="ACTUAL_INTEGRATED_REVIEW_REQUIRED",
    )
    controls = json.loads(
        host.pinned(BASE / "eof-repair-v1/LOCAL_CONTROLS.json", bound["local_controls_sha256"])
    )
    require(
        ok=controls.get("format") == "anyio.transport-local-controls.v1"
        and controls.get("status") == "PASS_PREPARATION_ONLY"
        and controls.get("native_sha256") == NATIVE_SHA
        and controls.get("after_sha256") == AFTER_SHA
        and controls.get("host_sha256") == HOST_SHA,
        word="CURRENT_ORIGINAL_MODEL_CONTROLS_REQUIRED",
    )
    projection = json.loads(host.pinned(BASE / "CURRENT_SOURCE_PROJECTION.json", PROJECTION_SHA))
    for name, row in projection["ten_assets"].items():
        raw = host.pinned(BASE / "inputs" / name, row["sha256"])
        require(ok=len(raw) == row["bytes"], word="ORIGINAL_PUBLIC_INPUT_SIZE_REQUIRED")
    host.pinned(R / ".cache/sync-router/manifest.json", DEFAULT_MANIFEST_SHA)
    host.pinned(BASE / "transport_host_DRAFT.py", HOST_SHA)
    host.pinned(BASE / "after_file_DRAFT.py", AFTER_SHA)
    host.pinned(host.CLI, CLI_SHA)
    return bytes(host.pinned(BASE / "native_maintenance_DRAFT.py", NATIVE_SHA))


def exclusive(host: ModuleType, name: str, raw: bytes) -> None:
    with host.io(BASE / name).open("xb") as output:
        output.write(raw)
        output.flush()
    require(ok=host.io(BASE / name).read_bytes() == raw, word="IMMUTABLE_CAPTURE_CHANGED")


def observe_once(ack_sha256: str, binding_sha256: str) -> object:
    """One fixed original-runner request; only Root may call after exact release."""
    host = original_adapter()
    self_path = BASE / "observe_identity_attempt2.py"
    require(ok=Path(__file__) == self_path, word="EXACT_OBSERVE_CALLER_PATH_REQUIRED")
    self_sha = digest(host.io(self_path).read_bytes())
    ack_path = BASE / "ROOT_OBSERVE_ACK_ATTEMPT2.json"
    ack = json.loads(host.pinned(ack_path, ack_sha256))
    host.validate_ack(ack, binding_sha256, ACTION, self_sha)
    native = inputs(host, binding_sha256)
    for name in (
        "ACTUAL_OBSERVE_INTENT_ATTEMPT2.json",
        "ACTUAL_OBSERVE_RESULT_ATTEMPT2.json",
        "CURRENT_NATIVE_IDENTITY_ATTEMPT2.json",
        "CURRENT_NATIVE_IDENTITY_ATTEMPT2.stdout.bin",
        "CURRENT_NATIVE_IDENTITY_ATTEMPT2.stderr.bin",
    ):
        require(ok=not host.io(BASE / name).exists(), word="OBSERVATION_ALREADY_ATTEMPTED_HOLD")
    intent = {
        "one_attempt": True,
        "source_head": HEAD,
        "action": ACTION,
        "caller_sha256": self_sha,
        "ack_sha256": ack_sha256,
        "binding_sha256": binding_sha256,
    }
    exclusive(
        host, "ACTUAL_OBSERVE_INTENT_ATTEMPT2.json", (json.dumps(intent, sort_keys=True) + "\n").encode()
    )
    state: dict[str, object] = {**intent, "status": "HOLD", "remote_requests": 0}
    try:
        with host.original_cli(host.pinned(host.CLI, CLI_SHA)) as cli:
            original = cli.Host()
            ctx = cli.make_context(
                R,
                runner=original.runner,
                environ=original.environ,
                home=original.home,
                system=original.system,
                create=False,
                allow_deletions=False,
            )
            require(
                ok=ctx.repo == R and ctx.common == R / ".git" and ctx.git_dir == R / ".git",
                word="ORIGINAL_CANONICAL_CONTEXT_REQUIRED",
            )
            with cli.held_lock(ctx, 3600.0, break_lock=False):
                require(ok=inputs(host, binding_sha256) == native, word="OBSERVE_INPUT_CHANGED")
                host.pinned(self_path, self_sha)
                host.pinned(ack_path, ack_sha256)
                manifest = cli.parse_manifest(
                    {
                        "format": 1,
                        "host": "trader@172.31.0.3",
                        "port": SSH_PORT,
                        "identity": "~/.ssh/trader_vps_ed25519",
                        "auto_deploy": False,
                        "inventory_roots": ["/data/anyio-416-6c8fe9bc8-20261112"],
                        "entries": [],
                    },
                    R,
                )
                require(
                    ok=manifest.host == "trader@172.31.0.3"
                    and manifest.port == SSH_PORT
                    and not manifest.entries
                    and not manifest.refused
                    and not manifest.auto_deploy,
                    word="READ_ONLY_TARGET_REQUIRED",
                )
                command = cli.quote_argv(["python3", "-I", "-B", "-", "observe-identity"])
                argv = cli.ssh_argv(manifest, ctx.home, command, cli.openssh_tool(ctx, "ssh"))
                state["remote_requests"] = 1
                done = ctx.runner(argv, env=ctx.env, stdin=native, timeout=120.0)
                require(
                    ok=type(done.code) is int
                    and type(done.out) is bytes
                    and type(done.err) is bytes,
                    word="ORIGINAL_DONE_REQUIRED",
                )
                state.update(
                    exit=done.code,
                    stdout_bytes=len(done.out),
                    stderr_bytes=len(done.err),
                    stdout_sha256=digest(done.out),
                    stderr_sha256=digest(done.err),
                )
                require(
                    ok=len(done.out) <= LIMIT and len(done.err) <= LIMIT,
                    word="OBSERVE_OUTPUT_OVERFLOW_HOLD",
                )
                exclusive(host, "CURRENT_NATIVE_IDENTITY_ATTEMPT2.stdout.bin", done.out)
                exclusive(host, "CURRENT_NATIVE_IDENTITY_ATTEMPT2.stderr.bin", done.err)
                require(
                    ok=inputs(host, binding_sha256) == native, word="OBSERVE_INPUT_CHANGED_AFTER"
                )
                host.pinned(self_path, self_sha)
                host.pinned(ack_path, ack_sha256)
                require(ok=done.code == 0 and not done.err, word="ORIGINAL_OBSERVATION_FAILED")
                observed = json.loads(done.out)
                require(
                    ok=observed.get("format") == "anyio.native-identity.v1"
                    and observed.get("source_head") == HEAD
                    and observed.get("status") == "CURRENT_EXISTING_IDENTITIES_OBSERVED",
                    word="ACTUAL_NATIVE_IDENTITY_REQUIRED",
                )
                # Exact original helper stdout, never a caller-constructed identity receipt.
                exclusive(host, "CURRENT_NATIVE_IDENTITY_ATTEMPT2.json", done.out)
                state["status"] = "ORIGINAL_READ_ONLY_IDENTITY_CAPTURED"
                return done
    except BaseException as failure:
        state["status"] = "HOLD"
        state["failure_type"] = type(failure).__name__
        raise
    finally:
        exclusive(
            host, "ACTUAL_OBSERVE_RESULT_ATTEMPT2.json", (json.dumps(state, sort_keys=True) + "\n").encode()
        )


if __name__ == "__main__":
    raise SystemExit("DRAFT_ONLY: Root exact read-only release and immutable bindings required")
