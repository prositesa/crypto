"""Linux B6/R12 startup custody (brain AMENDMENT6 and SI4.7).

The runner never reads an account home, imports a vault/IMAGE/SAFE_BOX module or
spawns a CLI. Its process guard is the local B6 copy permitted by the brain plan;
the existing vault implementation is outside the harness import boundary.
"""

import argparse
import asyncio
import ctypes
import os
import resource
import secrets
import stat
import sys
from collections.abc import Sequence
from dataclasses import dataclass, replace
from enum import StrEnum
from pathlib import Path
from typing import Final, NoReturn, Protocol

from trader_domain.brain_catalog import UID_OF, ProviderId
from trader_domain.brain_ids import MAX_INT64
from trader_domain.brain_specs import ProviderSpec, spec_of
from trader_domain.brain_wire import RunnerHello
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.clock import NS_PER_MS, Clock, SystemClock
from trader_harness.providers.local.backend import OwnedLocalBackend
from trader_harness.providers.local.ollama import LocalLimits
from trader_harness.supervisor.control_worker import ControlWorker, ControlWorkerError
from trader_harness.supervisor.invocation import (
    InvocationSession,
    InvocationSessionError,
    InvocationTransport,
    RunnerInstallation,
)
from trader_harness.supervisor.link import LinkRefusedError

_PRIVATE_UMASK: Final = 0o077
_PR_GET_DUMPABLE: Final = 3
_PR_SET_DUMPABLE: Final = 4
_NONCE_BYTES: Final = 16
OBSERVATIONS: Final = Path("/run/brain/startup")
_OBSERVATION_CAP: Final = 4096
_MAX_COUNT_CHARS: Final = 19
_MAX_RELEASE_CHARS: Final = 128
_SHA256_CHARS: Final = 64
_PUBLIC_MODE: Final = 0o444
_OBSERVATION_FIELDS: Final = frozenset(
    {
        "format",
        "provider_id",
        "runner_uid",
        "cli_uid",
        "sv",
        "seq",
        "bundle_sha256",
        "table_sha256",
        "receipt_sha256",
        "tree_pin_sha256",
        "tree_sha256",
        "cli_version",
        "stdout_sha256",
        "stderr_sha256",
        "measured_mono_ns",
    }
)


class StartupCode(StrEnum):
    PLATFORM_UNAVAILABLE = "PLATFORM_UNAVAILABLE"
    PROCESS_GUARD_REFUSED = "PROCESS_GUARD_REFUSED"
    RUNNER_UID_REFUSED = "RUNNER_UID_REFUSED"
    CONFIGURATION_UNAVAILABLE = "CONFIGURATION_UNAVAILABLE"
    CLI_INSTALL_PIN_UNAVAILABLE = "CLI_INSTALL_PIN_UNAVAILABLE"
    CLI_OBSERVATION_UNAVAILABLE = "CLI_OBSERVATION_UNAVAILABLE"
    ACTIVE_ACCOUNT_UNAVAILABLE = "ACTIVE_ACCOUNT_UNAVAILABLE"
    CORE_LINK_UNAVAILABLE = "CORE_LINK_UNAVAILABLE"
    CONTROL_WORKER_UNAVAILABLE = "CONTROL_WORKER_UNAVAILABLE"
    SHUTDOWN_UNCONFIRMED = "SHUTDOWN_UNCONFIRMED"


class StartupHeldError(RuntimeError):
    """One fixed machine code, without a path, metadata, output or foreign detail."""

    def __init__(self, code: StartupCode) -> None:
        super().__init__(code.value)
        self.code = code


def guard_process() -> None:
    """Establish and verify the actual Linux protections before any startup input.

    Failure never restores a weaker state. No caller-supplied success flag or
    foreign error text can substitute for the kernel and resource observations.
    """
    if sys.platform != "linux":
        raise StartupHeldError(StartupCode.PLATFORM_UNAVAILABLE)
    ready = False
    library = call = None
    try:
        os.umask(_PRIVATE_UMASK)
        if os.umask(_PRIVATE_UMASK) == _PRIVATE_UMASK:
            resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
            if resource.getrlimit(resource.RLIMIT_CORE) == (0, 0):
                library = ctypes.CDLL(None, use_errno=True)
                call = library.prctl
                call.argtypes = [
                    ctypes.c_int,
                    ctypes.c_ulong,
                    ctypes.c_ulong,
                    ctypes.c_ulong,
                    ctypes.c_ulong,
                ]
                call.restype = ctypes.c_int
                ready = (
                    call(_PR_SET_DUMPABLE, 0, 0, 0, 0) == 0
                    and call(_PR_GET_DUMPABLE, 0, 0, 0, 0) == 0
                )
    except (OSError, RuntimeError, ValueError, TypeError, AttributeError, OverflowError):
        ready = False
    finally:
        del library, call
    if not ready:
        raise StartupHeldError(StartupCode.PROCESS_GUARD_REFUSED) from None


def require_runner_uid(provider: ProviderId) -> int:
    """Bind the provider selection to the real/effective kernel uid, never a flag."""
    if type(provider) is not ProviderId:
        raise StartupHeldError(StartupCode.RUNNER_UID_REFUSED)
    uid = UID_OF[provider] + 30
    if os.getuid() != uid or os.geteuid() != uid:
        raise StartupHeldError(StartupCode.RUNNER_UID_REFUSED)
    return uid


def start_nonce() -> str:
    """Fresh 128-bit native randomness for this one connection's HELLO."""
    return secrets.token_hex(_NONCE_BYTES)


@dataclass(frozen=True, slots=True)
class StartupSettings:
    provider: ProviderId
    transport: InvocationTransport
    observation_max_age_ms: int
    local_limits: LocalLimits | None = None

    def __post_init__(self) -> None:
        if type(self.provider) is not ProviderId or type(self.transport) is not InvocationTransport:
            raise StartupHeldError(StartupCode.CONFIGURATION_UNAVAILABLE)
        self.transport.__post_init__()
        if (
            type(self.observation_max_age_ms) is not int
            or not 0 < self.observation_max_age_ms <= MAX_INT64
        ):
            raise StartupHeldError(StartupCode.CONFIGURATION_UNAVAILABLE)
        if self.provider is ProviderId.OLLAMA:
            if type(self.local_limits) is not LocalLimits:
                raise StartupHeldError(StartupCode.CONFIGURATION_UNAVAILABLE)
            self.local_limits.__post_init__()
        elif self.local_limits is not None:
            raise StartupHeldError(StartupCode.CONFIGURATION_UNAVAILABLE)


@dataclass(frozen=True, slots=True)
class InstalledCliObservation:
    """Validated DATA; only installed_cli's real protected reader authenticates its source."""

    spec: ProviderSpec
    cli_version: str
    tree_sha256: str


class LocalBackendFactory(Protocol):
    """Composition supplies actual readiness/version and produced LocalLimits.

    No implementation or defaults exist here. A factory is not an observation,
    a profile or permission; the original installed reader and Core gates remain.
    """

    def create(
        self,
        observation: InstalledCliObservation,
        hello: RunnerHello,
        clock: Clock,
        limits: LocalLimits,
    ) -> OwnedLocalBackend: ...


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        del message
        raise StartupHeldError(StartupCode.CONFIGURATION_UNAVAILABLE)


def _positive(value: object) -> int:
    if (
        type(value) is not str
        or not value.isascii()
        or not value.isdecimal()
        or len(value) > _MAX_COUNT_CHARS
    ):
        raise StartupHeldError(StartupCode.CONFIGURATION_UNAVAILABLE)
    number = int(value)
    if not 0 < number <= MAX_INT64:
        raise StartupHeldError(StartupCode.CONFIGURATION_UNAVAILABLE)
    return number


def parse_settings(argv: Sequence[str] | None = None) -> StartupSettings:
    """Provider/link follow B6. Every finite runtime bound is explicitly supplied by IMAGE."""
    parser = _Parser(prog="trader-brain-runner")
    parser.add_argument("--provider", required=True)
    parser.add_argument("--link", default="/run/trader-brain/brain.sock")
    for name in (
        "core-frame-timeout-ms",
        "attest-exchange-timeout-ms",
        "cancel-timeout-ms",
        "control-queue-size",
        "observation-max-age-ms",
    ):
        parser.add_argument("--" + name, required=True)
    for name in ("num-thread", "num-ctx", "num-predict", "timeout-s", "max-response-bytes"):
        parser.add_argument("--local-" + name)
    args = parser.parse_args(argv)
    try:
        provider = ProviderId(args.provider)
        local_values = (
            args.local_num_thread,
            args.local_num_ctx,
            args.local_num_predict,
            args.local_timeout_s,
            args.local_max_response_bytes,
        )
        local_limits = None
        if any(value is not None for value in local_values):
            if provider is not ProviderId.OLLAMA or any(value is None for value in local_values):
                raise StartupHeldError(StartupCode.CONFIGURATION_UNAVAILABLE)
            local_limits = LocalLimits(*(_positive(value) for value in local_values))
        transport = InvocationTransport(
            Path(args.link),
            _positive(args.core_frame_timeout_ms),
            Path("/run/brain/attestd.sock"),
            _positive(args.attest_exchange_timeout_ms),
            Path("/run/brain/calls"),
            _positive(args.cancel_timeout_ms),
            _positive(args.control_queue_size),
        )
        return StartupSettings(
            provider, transport, _positive(args.observation_max_age_ms), local_limits
        )
    except (ValueError, TypeError, InvocationSessionError):
        raise StartupHeldError(StartupCode.CONFIGURATION_UNAVAILABLE) from None


def _checked_observation(
    data: bytes, spec: ProviderSpec, *, now_mono_ns: int, max_age_ms: int
) -> InstalledCliObservation:
    """Pure DATA validation. Production obtains bytes only from the protected reader below."""
    value = loads_strict(data)
    if (
        type(value) is not dict
        or set(value) != _OBSERVATION_FIELDS
        or canonical_bytes(value) != data
    ):
        raise ValueError("closed observation required")
    if (
        value["format"] != "brain.startup.v1"
        or value["provider_id"] != spec.provider.value
        or type(value["runner_uid"]) is not int
        or value["runner_uid"] != UID_OF[spec.provider] + 30
        or type(value["cli_uid"]) is not int
        or value["cli_uid"] != UID_OF[spec.provider]
        or type(value["seq"]) is not int
        or not 0 < value["seq"] <= MAX_INT64
        or type(value["sv"]) is not str
        or not value["sv"]
        or not value["sv"][0].isalnum()
        or len(value["sv"]) > _MAX_RELEASE_CHARS
        or any(
            char not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_.-"
            for char in value["sv"]
        )
        or value["cli_version"] != spec.version_pin
    ):
        raise ValueError("observation identity differs")
    for name in (
        "bundle_sha256",
        "table_sha256",
        "receipt_sha256",
        "tree_pin_sha256",
        "tree_sha256",
        "stdout_sha256",
        "stderr_sha256",
    ):
        digest = value[name]
        if (
            type(digest) is not str
            or len(digest) != _SHA256_CHARS
            or any(char not in "0123456789abcdef" for char in digest)
        ):
            raise ValueError("observation digest differs")
    if value["tree_pin_sha256"] != value["tree_sha256"] or (
        spec.tree_sha256 is not None and spec.tree_sha256 != value["tree_pin_sha256"]
    ):
        raise ValueError("observed tree differs from installed pin")
    measured = value["measured_mono_ns"]
    if (
        type(now_mono_ns) is not int
        or type(max_age_ms) is not int
        or not 0 < max_age_ms <= MAX_INT64
        or type(measured) is not int
        or not 0 <= measured <= now_mono_ns <= MAX_INT64
        or now_mono_ns - measured > max_age_ms * NS_PER_MS
    ):
        raise ValueError("observation is stale or future")
    version, tree = value["cli_version"], value["tree_sha256"]
    if type(version) is not str or type(tree) is not str:
        raise ValueError("native observations required")
    return InstalledCliObservation(replace(spec, tree_sha256=tree), version, tree)


def decode_observation(
    data: bytes, spec: ProviderSpec, *, now_mono_ns: int, max_age_ms: int
) -> InstalledCliObservation:
    """Pure DATA validation. Production obtains bytes only from the protected reader below."""
    if type(data) is not bytes or not 0 < len(data) <= _OBSERVATION_CAP:
        raise StartupHeldError(StartupCode.CLI_OBSERVATION_UNAVAILABLE)
    try:
        return _checked_observation(data, spec, now_mono_ns=now_mono_ns, max_age_ms=max_age_ms)
    except (ValueError, TypeError, KeyError):
        raise StartupHeldError(StartupCode.CLI_OBSERVATION_UNAVAILABLE) from None


def _protected_observation(provider: ProviderId) -> bytes:
    path = OBSERVATIONS / (provider.value + ".json")
    for parent in reversed(path.parents):
        info = parent.lstat()
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o022:
            raise StartupHeldError(StartupCode.CLI_OBSERVATION_UNAVAILABLE)
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
    try:
        before = os.fstat(descriptor)
        if (
            not stat.S_ISREG(before.st_mode)
            or before.st_uid != 0
            or before.st_nlink != 1
            or stat.S_IMODE(before.st_mode) != _PUBLIC_MODE
            or not 0 < before.st_size <= _OBSERVATION_CAP
            or _file_identity(before) != _file_identity(path.lstat())
        ):
            raise StartupHeldError(StartupCode.CLI_OBSERVATION_UNAVAILABLE)
        data = os.read(descriptor, _OBSERVATION_CAP + 1)
        if (
            len(data) != before.st_size
            or _file_identity(before) != _file_identity(os.fstat(descriptor))
            or _file_identity(before) != _file_identity(path.lstat())
        ):
            raise StartupHeldError(StartupCode.CLI_OBSERVATION_UNAVAILABLE)
        return data
    finally:
        os.close(descriptor)


def _file_identity(info: os.stat_result) -> tuple[int, ...]:
    """Reads may advance atime; every custody/size/nanosecond-write field still binds."""
    return (
        info.st_dev,
        info.st_ino,
        info.st_mode,
        info.st_uid,
        info.st_gid,
        info.st_nlink,
        info.st_size,
        info.st_mtime_ns,
        info.st_ctime_ns,
    )


def installed_cli(
    provider: ProviderId, *, now_mono_ns: int, max_age_ms: int
) -> InstalledCliObservation:
    """No desired pin or CLI flag becomes an observation; absent B10 producer stays HELD."""
    spec = spec_of(provider)
    try:
        data = _protected_observation(provider)
    except FileNotFoundError:
        code = (
            StartupCode.CLI_INSTALL_PIN_UNAVAILABLE
            if spec.tree_sha256 is None
            else StartupCode.CLI_OBSERVATION_UNAVAILABLE
        )
        raise StartupHeldError(code) from None
    except OSError:
        raise StartupHeldError(StartupCode.CLI_OBSERVATION_UNAVAILABLE) from None
    return decode_observation(data, spec, now_mono_ns=now_mono_ns, max_age_ms=max_age_ms)


async def _shield_shutdown(task: asyncio.Task[None]) -> None:
    """Repeated caller cancellation never cancels the owned shutdown task."""
    cancelled = False
    while not task.done():
        try:
            await asyncio.shield(task)
        except asyncio.CancelledError:
            cancelled = True
        except Exception:  # noqa: BLE001 - fixed startup boundary consumes task failure below.
            break
    if task.cancelled() or task.exception() is not None:
        raise StartupHeldError(StartupCode.SHUTDOWN_UNCONFIRMED) from None
    if cancelled:
        raise asyncio.CancelledError


async def _shutdown_connected(
    session: InvocationSession,
    controls: ControlWorker,
    tasks: tuple[asyncio.Task[None], asyncio.Task[None]],
    cancel_timeout_ms: int,
) -> None:
    """Control/R7 cleanup first, then the existing idempotent Core session close."""
    failed = False
    controls.request_stop()
    try:
        await controls.shutdown()
    except Exception:  # noqa: BLE001 - never turn an owned cleanup failure into normal exit.
        failed = True
    try:
        await session.aclose()
    except Exception:  # noqa: BLE001 - fixed failure, no native/foreign detail reaches stderr.
        failed = True
    for task in tasks:
        if not task.done():
            task.cancel()
    done, pending = await asyncio.wait(set(tasks), timeout=cancel_timeout_ms / 1000)
    for task in done:
        if not task.cancelled():
            task.exception()
    if failed or pending:
        raise StartupHeldError(StartupCode.SHUTDOWN_UNCONFIRMED)


async def _serve_connected(
    session: InvocationSession, controls: ControlWorker, *, cancel_timeout_ms: int
) -> None:
    """Exactly two owned service tasks; a child cannot silently stop the runner."""
    pump = asyncio.create_task(session.run())
    worker = asyncio.create_task(controls.run())
    tasks = (pump, worker)
    try:
        done, _pending = await asyncio.wait(set(tasks), return_when=asyncio.FIRST_COMPLETED)
        code = (
            StartupCode.CORE_LINK_UNAVAILABLE
            if pump in done
            else StartupCode.CONTROL_WORKER_UNAVAILABLE
        )
        # Cancelled, failed and unexpectedly successful children all stop the
        # composition. Retrieve every result during teardown, without an
        # ExceptionGroup or a foreign exception escaping the fixed main boundary.
        raise StartupHeldError(code)
    finally:
        closing = asyncio.create_task(
            _shutdown_connected(session, controls, tasks, cancel_timeout_ms)
        )
        await _shield_shutdown(closing)


async def bootstrap(
    settings: StartupSettings, *, local_factory: LocalBackendFactory | None = None
) -> None:
    """Real Linux composition, one SystemClock, one HELLO and one native session.

    This observes no account home and creates no account label. The existing Core
    admission supplies each requested account only after actual HELLO+guard.
    Official credential/HOME binding, STATUS and canary producers stay separate.
    """
    guard_process()
    settings.__post_init__()
    require_runner_uid(settings.provider)
    clock = SystemClock()
    observed = installed_cli(
        settings.provider,
        now_mono_ns=clock.monotonic_ns(),
        max_age_ms=settings.observation_max_age_ms,
    )
    spec = observed.spec
    hello = RunnerHello(
        provider_id=spec.provider,
        cli_version=observed.cli_version,
        tree_sha256=observed.tree_sha256,
        start_nonce=start_nonce(),
    )
    installation = RunnerInstallation(
        spec, Path("/home/ai") / spec.provider.value.removesuffix("_cli")
    )
    local_backend = None
    if settings.provider is ProviderId.OLLAMA:
        if local_factory is None or settings.local_limits is None:
            raise StartupHeldError(StartupCode.CONFIGURATION_UNAVAILABLE)
        local_backend = local_factory.create(observed, hello, clock, settings.local_limits)
        if type(local_backend) is not OwnedLocalBackend:
            raise StartupHeldError(StartupCode.CONFIGURATION_UNAVAILABLE)
    try:
        session = InvocationSession(
            installation, hello, clock, settings.transport, local_backend=local_backend
        )
    except BaseException as primary:
        if local_backend is not None:
            try:
                await _shield_shutdown(asyncio.create_task(local_backend.aclose()))
            except BaseException as cleanup:
                primary.add_note("LOCAL_BACKEND_RETIREMENT_UNCONFIRMED")
                raise primary from cleanup
        raise
    try:
        await session.connect()  # Actual uid1001 and exact HELLO echo before work.
        controls = ControlWorker(
            session,
            spec,
            frame_timeout_ms=settings.transport.core_frame_timeout_ms,
            cancel_timeout_ms=settings.transport.cancel_timeout_ms,
        )
        await _serve_connected(
            session, controls, cancel_timeout_ms=settings.transport.cancel_timeout_ms
        )
    except ControlWorkerError:
        raise StartupHeldError(StartupCode.CONTROL_WORKER_UNAVAILABLE) from None
    finally:
        await _shield_shutdown(asyncio.create_task(session.aclose()))


def main(argv: Sequence[str] | None = None) -> int:
    try:
        guard_process()
        settings = parse_settings(argv)
        asyncio.run(bootstrap(settings))
    except StartupHeldError as error:
        sys.stderr.write("HELD:" + error.code.value + "\n")
        return 2
    except (InvocationSessionError, LinkRefusedError, OSError, ValueError):
        sys.stderr.write("HELD:" + StartupCode.CORE_LINK_UNAVAILABLE.value + "\n")
        return 2
    except KeyboardInterrupt:
        return 0
    return 0
