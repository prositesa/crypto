# Standalone private native witness, not an IMAGE admission or model provider.
# ruff: noqa: INP001
"""Bind the original private CPU case's real Run/descriptor/process/source owners.

No Root/policy shim is constructed. No public installation lease, H5 value,
provider table, activation, model, default or LIVE grant is produced here.
The original governed entry and retirement engine remain the sole workflow.
"""

from __future__ import annotations

import dataclasses
import hashlib
import os
from pathlib import Path
from typing import TYPE_CHECKING

from deploy.router import brain_cli_install as install
from deploy.router import brain_installation_ollama as source_binding
from deploy.router import brain_ollama_server as server
from deploy.router import brain_runtime_policy as runtime_policy
from deploy.router import supervisor as kernel
from scripts import linux_cli_install_control as original
from scripts import linux_p6_capabilities as capabilities

if TYPE_CHECKING:
    import ctypes
    from types import ModuleType

_NSFS_MAGIC = 0x6E736673
_NAMESPACE_ANCHORS = 2


class PrivateWitnessHeldError(RuntimeError):
    """Closed private-witness lifetime failure, never public readiness evidence."""


def _require(condition: object, reason: str) -> None:
    if not condition:
        raise PrivateWitnessHeldError(reason)


class PrivateCpuWitness:
    """Actual original resources retained before any fallible namespace/install/fork."""

    def __init__(
        self,
        state: install._Run,
        clock: kernel.Clock,
        policy: runtime_policy.RuntimePolicy,
    ) -> None:
        self.state, self.clock, self.policy = state, clock, policy
        self.pid, self.ppid = os.getpid(), os.getppid()
        self.root_start: int | None = None
        self.namespace_fds: list[int] = []
        self.before_namespace: tuple[int, int] | None = None
        self.after_namespace: tuple[int, int] | None = None
        self.mounts: list[bytes] = []
        self.verified: install.VerifiedBundle | None = None
        self.descriptor: install._PrivateOllamaDescriptor | None = None
        self.spec: kernel.ServiceSpec | None = None
        self.child: kernel.Child | None = None
        self.owner: server.OwnedOllamaServer | None = None
        self.version_run = original._CliVersionRun()  # noqa: SLF001 -- SAME original retained VERSION Child/result owner.
        self.manager: PrivateWitnessManager | None = None
        self.completed: dict[str, object] = {}
        self.error: BaseException | None = None
        self.namespace_close_attempted = False
        self.namespace_close_error: BaseException | None = None
        self.prepare_attempted = False

    def _root(self, *, deadline_ns: int | None = None) -> None:
        server._budget(self.clock, deadline_ns)  # noqa: SLF001 -- SAME current-purpose deadline, when rechecking.
        _require(os.getresuid() == (0, 0, 0), "PRIVATE_WITNESS_ROOT_REQUIRED")
        _require(
            (os.getpid(), os.getppid()) == (self.pid, self.ppid),
            "PRIVATE_WITNESS_ORIGINAL_PROCESS_REQUIRED",
        )
        if self.root_start is not None:
            actual = server._birth(  # noqa: SLF001 -- Original bounded native birth reader.
                server._read(  # noqa: SLF001 -- Bounded original native metadata reader.
                    Path("/proc") / str(self.pid) / "stat",
                    clock=self.clock,
                    deadline_ns=deadline_ns,
                ),
                self.pid,
                self.ppid,
            )
            _require(actual == self.root_start, "PRIVATE_WITNESS_ROOT_CHANGED")
        if self.error is not None:
            raise self.error
        server._budget(self.clock, deadline_ns)  # noqa: SLF001 -- The deadline never resets during a recheck.

    def _hold_namespace(self) -> tuple[int, int]:
        descriptor = os.open("/proc/self/ns/mnt", os.O_RDONLY | os.O_CLOEXEC)
        self.namespace_fds.append(descriptor)
        server._filesystem(descriptor, _NSFS_MAGIC)  # noqa: SLF001 -- Actual held kernel namespace, not report DATA.
        info = os.fstat(descriptor)
        return info.st_dev, info.st_ino

    def _require_current_namespace(self, *, deadline_ns: int | None = None) -> None:
        self._root(deadline_ns=deadline_ns)
        _require(
            self.before_namespace is not None and self.after_namespace is not None,
            "PRIVATE_WITNESS_NAMESPACE_UNAVAILABLE",
        )
        _require(
            len(self.namespace_fds) == _NAMESPACE_ANCHORS,
            "PRIVATE_WITNESS_NAMESPACE_CUSTODY_REQUIRED",
        )
        before = os.fstat(self.namespace_fds[0])
        after = os.fstat(self.namespace_fds[1])
        current = Path("/proc/self/ns/mnt").stat()
        _require(
            (before.st_dev, before.st_ino) == self.before_namespace
            and (after.st_dev, after.st_ino) == self.after_namespace
            and self.before_namespace != self.after_namespace
            and (current.st_dev, current.st_ino) == self.after_namespace,
            "PRIVATE_WITNESS_NAMESPACE_CHANGED",
        )
        server._budget(self.clock, deadline_ns)  # noqa: SLF001 -- Keep namespace metadata inside the SAME check allowance.

    def _private_data(self, library: ctypes.CDLL) -> None:
        self.completed["mount_namespace"] = original._ollama_namespace(  # noqa: SLF001 -- SAME original unshare and recursive-private producer.
            library, capabilities
        )
        self.after_namespace = self._hold_namespace()
        self._require_current_namespace()
        original._ollama_private_data(library, capabilities, self.mounts)  # noqa: SLF001 -- SAME fixed worker-private tmpfs path/flags/UIDs.

    def _publish(self, custody: ModuleType, base: Path, library: ctypes.CDLL) -> None:
        payload = os.open(
            base / "payload", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
        )
        try:
            data = custody._role_file_bytes(  # noqa: SLF001 -- Original bounded fixed public sidecar reader.
                payload, original.OLLAMA_SERVER_BUNDLE_NAME, original.OLLAMA_SERVER_BUNDLE_BYTES
            )
        finally:
            os.close(payload)
        _require(len(data) == original.OLLAMA_SERVER_BUNDLE_BYTES, "PRIVATE_WITNESS_BUNDLE_SIZE")
        _require(
            hashlib.sha256(data).hexdigest() == original.OLLAMA_SERVER_BUNDLE_SHA256,
            "PRIVATE_WITNESS_BUNDLE_DIGEST",
        )
        self.verified = install._private_ollama_bundle(data)  # noqa: SLF001 -- SAME original fixed CPU verifier; no public approval mutation.
        _status, measured = install._private_ollama_publish(self.verified, self.state)  # noqa: SLF001 -- SAME Run, original publish/measure/fsync.
        _require(measured == original.OLLAMA_SERVER_TREE_SHA256, "PRIVATE_WITNESS_TREE_DIGEST")
        self.completed["private_tree_sha256"] = measured
        original._ollama_readonly_cpu(library, capabilities, self.mounts)  # noqa: SLF001 -- SAME original fixed executable read-only CPU bind.
        self.descriptor = install._private_ollama_descriptor(self.state, self.verified)  # noqa: SLF001 -- SAME original Run/stage inode/VerifiedBundle owner.

    def _start(self) -> None:
        descriptor = self.descriptor
        if descriptor is None:
            raise PrivateWitnessHeldError("PRIVATE_WITNESS_DESCRIPTOR_REQUIRED")
        self.spec = kernel.ServiceSpec("ollama", descriptor.command(), Path("/"))
        self.child = kernel._fork_exec(  # noqa: SLF001 -- SAME fixed Root command/drop/Child/pidfd constructor.
            self.spec.command(), self.spec.cwd, self.spec.environment(), None, track_pidfd=True
        )
        # These are the original VERSION-only fixture values, not H5 or inference defaults.
        limits = original._VersionWitnessLimits(1, 1, 1, 60, 1)  # noqa: SLF001 -- SAME original VERSION-only fixture; never H5.
        self.owner = server.OwnedOllamaServer(
            self.child,
            descriptor,
            limits,
            self.clock,
            observation_max_age_ms=self.policy.observation_max_age_ms,
            version_timeout_ms=self.policy.version_timeout_ms,
            cleanup_timeout_ms=self.policy.helper_cleanup_timeout_ms,
        )

    def prepare(
        self,
        custody: ModuleType,
        base: Path,
        timer: int,
        library: ctypes.CDLL,
    ) -> PrivateWitnessManager:
        _require(not self.prepare_attempted, "PRIVATE_WITNESS_SINGLE_PREPARATION")
        self.prepare_attempted = True
        try:
            self._root()
            custody._role_active(timer)  # noqa: SLF001 -- Original immutable role lifetime.
            self.root_start = server._birth(  # noqa: SLF001 -- Native parent birth retained before first fallible namespace action.
                server._read(Path("/proc") / str(self.pid) / "stat"),  # noqa: SLF001 -- SAME bounded native birth metadata reader.
                self.pid,
                self.ppid,
            )
            self.before_namespace = self._hold_namespace()
            self._private_data(library)
            self._publish(custody, base, library)
            self._require_current_namespace()
            self._start()
            self.manager = PrivateWitnessManager(self)
        except BaseException as primary:
            self.error = primary  # Includes original constructor rollback/group/debt.
            raise
        return self.manager

    def close_namespace_anchors(self) -> list[BaseException]:
        """Owned duplicate anchors only, inside original containment allowance."""
        if self.namespace_close_attempted:
            return [] if self.namespace_close_error is None else [self.namespace_close_error]
        self.namespace_close_attempted = True
        try:
            server._close_fds(self.namespace_fds)  # noqa: SLF001 -- Original attempt-all close/debt owner; no raw-FD retry.
        except BaseException as failure:  # noqa: BLE001 -- Original caller aggregates cleanup independently.
            self.namespace_close_error = failure
            return [failure]
        return []


class PrivateWitnessManager:
    """Actual private source binding, deliberately not an InstallationLease factory."""

    def __init__(self, factory: PrivateCpuWitness) -> None:
        self.factory = factory
        self.observation: server.ServerObservation | None = None
        self.expires_ns: int | None = None

    def _graph(
        self,
    ) -> tuple[
        server.OwnedOllamaServer, install._PrivateOllamaDescriptor, kernel.Child, kernel.ServiceSpec
    ]:
        f = self.factory
        owner, descriptor, child, spec = f.owner, f.descriptor, f.child, f.spec
        if owner is None or descriptor is None or child is None or spec is None:
            raise PrivateWitnessHeldError("PRIVATE_WITNESS_ORIGINAL_GRAPH_REQUIRED")
        _require(
            owner.child is child
            and owner.installed is descriptor
            and owner.clock is f.clock
            and f.state.ollama_descriptor is descriptor,
            "PRIVATE_WITNESS_SAME_GRAPH_REQUIRED",
        )
        return owner, descriptor, child, spec

    def measure(self, custody: ModuleType, timer: int) -> dict[str, object]:
        owner, descriptor, child, spec = self._graph()
        f = self.factory
        f._require_current_namespace()  # noqa: SLF001 -- Original physical namespace remains the actual source owner.
        observation = original._ollama_wait_observation(  # noqa: SLF001 -- SAME actual listener/process/HTTP version producer.
            custody, server, owner, child, f.clock, timer, f.policy.version_frame_timeout_ms
        )
        if not isinstance(observation, server.ServerObservation):
            raise PrivateWitnessHeldError("PRIVATE_WITNESS_SERVER_RESULT_REQUIRED")
        self.observation = observation
        f.completed["observation"] = dataclasses.asdict(observation)
        _require(
            dataclasses.asdict(owner.check()) == f.completed["observation"],
            "PRIVATE_WITNESS_SOURCE_CHANGED",
        )
        try:
            version = original._ollama_cli_version(  # noqa: SLF001 -- SAME original VERSION Child/HOST0/pidfd/waitstatus/deadline owner.
                custody,
                kernel,
                server,
                spec,
                descriptor,
                owner,
                clock=f.clock,
                timer=timer,
                run=f.version_run,
            )
        except BaseException:
            if f.version_run.observation is not None:
                f.completed["cli_version_observation"] = f.version_run.observation
            raise
        f.completed["cli_version_observation"] = version
        self.expires_ns = observation.measured_mono_ns + f.policy.observation_max_age_ms * 1_000_000
        self.recheck()
        return f.completed

    def recheck(self) -> None:
        if self.observation is None or self.expires_ns is None:
            raise PrivateWitnessHeldError("PRIVATE_WITNESS_MEASUREMENT_REQUIRED")
        owner, _descriptor, _child, _spec = self._graph()
        deadline = source_binding._check_current_server(  # noqa: SLF001 -- SAME production native reader, no fabricated _last/READY.
            owner, dataclasses.asdict(self.observation), self.expires_ns
        )
        self.factory._require_current_namespace(deadline_ns=deadline)  # noqa: SLF001 -- Actual namespace under SAME final budget.
        server._budget(self.factory.clock, deadline)  # noqa: SLF001 -- SAME existing current-purpose budget and expiry.
