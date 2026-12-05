# Standalone IMAGE source, loaded only by the original protected IMAGE loader.
# ruff: noqa: INP001
"""Private original-installation lifecycle; observation DATA never grants a profile.

This offer does not extend the original coordinator's provider/UID tables. Until
that producer can supply its real Ollama v1 lease, server startup remains HELD.
There is one fixed inherited worker and the original Kernel remains sole reaper.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import stat
import sys
from dataclasses import asdict
from pathlib import Path
from typing import TYPE_CHECKING, Final, Protocol, cast

if TYPE_CHECKING:
    from deploy.router import supervisor as kernel_types


def _load_fixed_modules() -> None:
    for name in (
        "brain_spawn_helper",
        "brain_root_policy",
        "brain_ollama_server",
        "brain_startup",
        "brain_runtime_policy",
        "brain_startup_coordinator",
    ):
        if name in sys.modules:
            continue
        path = Path(__file__).absolute().with_name(name + ".py")
        for ancestor in reversed(path.parents):
            info = ancestor.lstat()
            if not stat.S_ISDIR(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o022:
                raise RuntimeError("unprotected IMAGE installation ancestor")
        info = path.lstat()
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_uid != 0
            or info.st_mode & 0o022
            or info.st_nlink != 1
        ):
            raise RuntimeError("unprotected IMAGE installation source")
        spec = importlib.util.spec_from_file_location(name, path)
        if spec is None or spec.loader is None:
            raise RuntimeError("IMAGE installation loader unavailable")
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)


class _KernelErrors(Protocol):
    InstallationPendingError: type[kernel_types.InstallationPendingError]


if TYPE_CHECKING or __package__ == "deploy.router":
    from deploy.router import brain_ollama_server as server_module
    from deploy.router import brain_root_policy as policy
    from deploy.router import brain_runtime_policy as runtime_policy
    from deploy.router import brain_startup as startup
    from deploy.router import brain_startup_coordinator as coordinator
    from deploy.router import supervisor as kernel

    _errors: _KernelErrors = kernel
else:
    _load_fixed_modules()
    server_module = sys.modules["brain_ollama_server"]
    policy = sys.modules["brain_root_policy"]
    runtime_policy = sys.modules["brain_runtime_policy"]
    startup = sys.modules["brain_startup"]
    coordinator = sys.modules["brain_startup_coordinator"]
    _errors = cast("_KernelErrors", sys.modules["_trader_frozen_supervisor"])

_CAP: Final = 64 * 1024
_NS_MS: Final = 1_000_000
_RECEIPT: Final = b"brain-ollama-v2 "
_STABLE: Final = (
    "pid",
    "start_ticks",
    "uid",
    "binary_identity",
    "tree_sha256",
    "expected_installed_version",
    "observed_server_version",
    "listener_inode",
    "cgroup_membership",
    "cgroup_identity",
)
_LOCAL_FIELDS: Final = frozenset(
    {
        "format",
        "root_pid",
        "root_start_ticks",
        "boot_id",
        "time_namespace",
        "observed_cli_version",
        "server",
        "local_limits",
        "expires_mono_ns",
    }
)
_SERVER_FIELDS: Final = frozenset(
    {
        "pid",
        "start_ticks",
        "uid",
        "binary_identity",
        "tree_sha256",
        "expected_installed_version",
        "observed_server_version",
        "listener_inode",
        "connection_inode",
        "cgroup_membership",
        "cgroup_identity",
        "measured_mono_ns",
    }
)


def _held(reason: str) -> kernel_types.InstallationPendingError:
    return _errors.InstallationPendingError(reason)


def _object(data: bytes) -> dict[str, object]:
    def pairs(items: list[tuple[str, object]]) -> dict[str, object]:
        value: dict[str, object] = {}
        for key, item in items:
            if key in value:
                raise _held("installation duplicate field refused")
            value[key] = item
        return value

    if type(data) is not bytes or not 0 < len(data) <= _CAP:
        raise _held("installation publication bound refused")
    try:
        value = json.loads(data, object_pairs_hook=pairs)
    except (ValueError, UnicodeError, RecursionError):
        raise _held("installation publication JSON refused") from None
    try:
        canonical = startup._canonical(value)  # noqa: SLF001 -- Same original private owner graph.
    except (TypeError, ValueError, RecursionError):
        raise _held("installation publication canonical body refused") from None
    if type(value) is not dict or canonical != data:
        raise _held("installation publication canonical body required")
    return cast("dict[str, object]", value)


def _integer(value: object, lower: int = 0) -> int:
    if type(value) is not int or not lower <= value <= 2**63 - 1:
        raise _held("installation publication integer refused")
    return value


def _check_current_server(
    server: server_module.OwnedOllamaServer,
    fact: dict[str, object],
    expires_ns: int,
) -> int:
    """Fresh native checks within the EXISTING purpose budget and stored expiry.

    A retired worker deadline never becomes the validity of its completed DATA.
    The original parent has no child-copy _last and none is synthesized here.
    """
    expires = _integer(expires_ns, 1)
    started = server.clock.mono_ns()
    deadline = min(expires, started + server.version_timeout_ms * _NS_MS)
    server_module._budget(server.clock, deadline)  # noqa: SLF001 -- Existing bounded native reader purpose.
    server.installed.check()
    server_module._budget(server.clock, deadline)  # noqa: SLF001 -- The immutable current-check deadline never resets.
    server._process(deadline_ns=deadline)  # noqa: SLF001 -- Same original PID/start/UID/exe/cgroup/root-pidfd owner.
    listener = server_module._socket_inode(  # noqa: SLF001 -- Original actual LISTEN/owner reader, not a caller READY field.
        server.child.pid,
        server.installed.uid,
        server_module._address(server_module._HOST, server_module._PORT),  # noqa: SLF001 -- The original fixed loopback endpoint.
        "00000000:0000",
        b"0A",
        clock=server.clock,
        deadline_ns=deadline,
    )
    if listener != _integer(fact["listener_inode"], 1):
        raise _held("installation current listener changed")
    server.installed.check()
    server_module._budget(server.clock, deadline)  # noqa: SLF001 -- Recheck expiry and purpose budget after all native I/O.
    return deadline


def _retirement_has_error(current: BaseException, error: BaseException) -> bool:
    if current is error:
        return True
    return isinstance(current, BaseExceptionGroup) and any(
        _retirement_has_error(child, error) for child in current.exceptions
    )


def _append_retirement_error(errors: list[BaseException], error: BaseException | None) -> None:
    if error is not None and not any(_retirement_has_error(old, error) for old in errors):
        errors.append(error)


class OllamaInstallation:
    """The SAME original Root/Clock/installed/server graph, retained across one fork."""

    def __init__(
        self,
        root: kernel_types.Supervisor,
        owner: kernel_types.InstallationOwner,
        release: Path,
    ) -> None:
        # Pure prebirth state: no descriptor/native/clock/domain read can happen
        # until Kernel has retained this SAME object in its original owner slot.
        if root._installation_owner is not owner:  # noqa: SLF001 -- Original retained owner, never caller authority.
            raise _held("installation original Root owner required")
        if "ollama" not in root.services:
            raise _held("installation original server declaration required")
        self.root, self.owner, self.clock, self.release = root, owner, root.clock, release
        self.root_pid, self.root_ppid = os.getpid(), os.getppid()
        self.root_start: int
        self.domain: tuple[str, str]
        self.settings: runtime_policy.RuntimePolicy
        self.limits: runtime_policy.OllamaLocalLimits
        self.installed: server_module.InstalledOllamaDescriptor
        self._installed_custody: server_module.InstalledOllamaDescriptor | None = None
        self.server: server_module.OwnedOllamaServer | None = None
        self.birth: startup._OllamaPublicationBirth | None = None
        self.run: kernel_types._InstallationRun | None = None
        self.accepted: bytes | None = None
        self.completed: bytes | None = None
        self.cleanup_error: BaseException | None = None
        self.abort_error: BaseException | None = None
        self.binding_error: BaseException | None = None
        self.server_attach_attempted = False
        self.attach_error: BaseException | None = None
        self.attaching_child: kernel_types.Child | None = None
        self._initialized = False
        self._bound = False
        self._closed = False
        self.retired_group: kernel_types._RuntimeGroup | None = None
        self.installed_close_attempted = False
        self.installed_close_error: BaseException | None = None

    def bind(self, root: kernel_types.Supervisor) -> None:
        if (
            self._bound
            or self._initialized
            or self.binding_error is not None
            or self.root is not root
            or root.clock is not self.clock
            or root._ollama_installation is not self  # noqa: SLF001 -- Kernel retains custody BEFORE entering this method.
        ):
            raise _held("installation original clock binding refused")
        try:
            self._bind_resources()
            self._initialized = True
            self._parent()
            self._bound = True
        except BaseException as primary:
            self.retain_binding_failure(primary)
            raise

    def _bind_resources(self) -> None:
        if os.getresuid() != (0, 0, 0):
            raise _held("installation original Root owner required")
        self.root_start = server_module._birth(  # noqa: SLF001 -- Original native birth reader.
            server_module._read(Path("/proc") / str(self.root_pid) / "stat"),  # noqa: SLF001 -- Original bounded proc source.
            self.root_pid,
            self.root_ppid,
        )
        self.domain = coordinator._boot_id(), coordinator._time_namespace()  # noqa: SLF001 -- Original native clock-domain producer.
        self.settings = runtime_policy.load()
        limits = self.settings.ollama_local_limits
        if limits is None:
            raise _held("installation explicit local settings required")
        self.limits = limits
        self._installed_custody = server_module.InstalledOllamaDescriptor.open(
            policy.RootPolicy.from_paths(self.release)
        )
        self.installed = self._installed_custody

    def retain_binding_failure(self, primary: BaseException) -> None:
        if self.binding_error is None:
            self.binding_error = primary

    def _close_unshared_binding(self) -> None:
        # Only failure before any server/Birth/Run handoff; never infer retirement.
        if (
            self.server_attach_attempted
            or self.server is not None
            or self.run is not None
            or self.birth is not None
        ):
            if self.attach_error is not None:
                raise self.attach_error
            raise _held("installation shared binding graph retained")
        if self.cleanup_error is not None:
            raise self.cleanup_error
        installed = self._installed_custody
        if installed is None:
            # A failed original descriptor constructor owns its rollback/debt.
            # Keep the actual error graph; do not retry uncertain raw FD numbers.
            if self.binding_error is not None:
                raise self.binding_error
            raise _held("installation descriptor binding unavailable")
        try:
            self._close_installed_root()
        except BaseException as failure:
            self.cleanup_error = failure
            raise
        self._closed = True

    def _parent(self) -> None:
        if self.binding_error is not None:
            raise self.binding_error
        if not self._initialized:
            raise _held("installation native binding incomplete")
        if self.abort_error is not None:
            raise self.abort_error
        if (
            os.getpid() != self.root_pid
            or os.getppid() != self.root_ppid
            or os.getresuid() != (0, 0, 0)
            or self.root._installation_owner is not self.owner  # noqa: SLF001 -- Same original private owner graph.
            or self.root.clock is not self.clock
            or server_module._birth(  # noqa: SLF001 -- Same original private owner graph.
                server_module._read(Path("/proc") / str(self.root_pid) / "stat"),  # noqa: SLF001 -- Same original private owner graph.
                self.root_pid,
                self.root_ppid,
            )
            != self.root_start
            or (coordinator._boot_id(), coordinator._time_namespace()) != self.domain  # noqa: SLF001 -- Same original private owner graph.
        ):
            raise _held("installation original Root lifetime changed")
        row = self.root.services.get("ollama")
        if row is not None and row.installation_group is not None:
            error = row.installation_group.cleanup_error
            if error is not None:
                raise error
        if self.cleanup_error is not None:
            raise self.cleanup_error
        if self._closed:
            raise _held("installation owner already retired")

    @property
    def server_attached(self) -> bool:
        return self.server is not None

    def needs_observation(self, now: int) -> bool:
        if self.accepted is None:
            return True
        local = cast("dict[str, object]", _object(self.accepted)["local_server"])
        lead = min(self.owner.version_timeout_ms, self.owner.observation_max_age_ms // 2)
        return now >= _integer(local["expires_mono_ns"], 1) - lead * _NS_MS

    def prepare_server_birth(self, row: kernel_types.Runtime) -> None:
        self._parent()
        if self.root.services.get("ollama") is not row or row.child is not None:
            raise _held("installation original pre-service runtime required")
        if self.attach_error is not None:
            raise self.attach_error
        if (
            self.server is not None
            or self.server_attach_attempted
            or self.attaching_child is not None
        ):
            raise _held("installation previous server graph retained")
        self.installed.check()

    def attach(self, row: kernel_types.Runtime) -> None:
        self._parent()
        native = row.installation_group
        if (
            not self._bound
            or self.root._ollama_installation is not self  # noqa: SLF001 -- Same original private owner graph.
            or self.root.services.get("ollama") is not row
            or row.child is None
            or native is None
            or native.child is not row.child
            or native.wait_status is not None
            or self.server is not None
        ):
            raise _held("installation original server child required")
        # This is a missing ORIGINAL producer contract, never a table extension.
        if "ollama" not in coordinator._SUPPORTED:  # noqa: SLF001 -- Same original private owner graph.
            raise _held("installation original Ollama v1 producer required")
        os.waitid(os.P_PID, row.child.pid, os.WEXITED | os.WNOHANG | os.WNOWAIT)
        self.server_attach_attempted = True
        self.attaching_child = row.child
        self.retired_group = None
        try:
            self.server = server_module.OwnedOllamaServer(
                row.child,
                self.installed,
                self.limits,
                self.clock,
                observation_max_age_ms=self.owner.observation_max_age_ms,
                version_timeout_ms=self.owner.version_timeout_ms,
                cleanup_timeout_ms=self.owner.version_cleanup_timeout_ms,
            )
        except BaseException as primary:
            # Original constructor rollback/debt remains the SAME exception graph.
            # attempted/server=None never creates FD-close or retirement authority.
            self.attach_error = primary
            raise

    def _require_run(self, run: kernel_types._InstallationRun) -> None:
        if (
            not self._bound
            or self.run is not run
            or run.root is not self.root
            or run.clock is not self.clock
            or run.publication is not self
            or self.root._ollama_installation is not self  # noqa: SLF001 -- Same original private owner graph.
        ):
            raise _held("installation SAME original run required")

    def prepare(self, run: kernel_types._InstallationRun) -> None:
        self._parent()
        if self.root._installation_run is not run or run.child is not None:  # noqa: SLF001 -- Same original private owner graph.
            raise _held("installation retained prebirth run required")
        if self.run is not None:
            self.run.require_retired()
            self._withdraw(self.run)
        server = self.server
        row = self.root.services["ollama"]
        if (
            server is None
            or row.child is not server.child
            or row.installation_group is None
            or row.installation_group.wait_status is not None
            or self.clock.mono_ns() >= run.deadline
        ):
            raise _held("installation live SAME server graph required")
        self.installed.check()
        # Retain the run BEFORE the parent-born O_EXCL/dirfd constructor may fail.
        self.run = run
        run.publication = self
        self.birth = startup._OllamaPublicationBirth(server, self.installed)  # noqa: SLF001 -- Same original private owner graph.

    def inherited_fds(self, run: kernel_types._InstallationRun) -> tuple[int, ...]:
        self._parent()
        self._require_run(run)
        if self.birth is None or self.server is None or run.birth_attempted:
            raise _held("installation parent birth required")
        return self.birth.inherited_fds()

    def worker_entry(self, run: kernel_types._InstallationRun) -> None:
        self._require_run(run)
        server, birth = self.server, self.birth
        if (
            server is None
            or birth is None
            or os.getpid() == self.root_pid
            or os.getppid() != self.root_pid
            or self.clock.mono_ns() >= run.deadline
        ):
            raise _held("installation fixed inherited child required")
        before = server.observe(deadline_ns=run.deadline)
        remaining = (run.deadline - self.clock.mono_ns()) // _NS_MS
        if remaining <= 0:
            raise _held("installation absolute deadline expired")
        value = startup._observe_value(  # noqa: SLF001 -- Same original private owner graph.
            self.release,
            "ollama",
            {},
            timeout_ms=min(self.owner.version_timeout_ms, remaining),
            frame_timeout_ms=min(self.owner.version_frame_timeout_ms, remaining),
            cleanup_timeout_ms=min(self.owner.version_cleanup_timeout_ms, remaining),
        )
        after = server.observe(deadline_ns=run.deadline)
        if any(getattr(before, key) != getattr(after, key) for key in _STABLE):
            raise _held("installation server changed during version observation")
        measured = _integer(value.get("measured_mono_ns"))
        age = min(self.owner.observation_max_age_ms, server.observation_max_age_ms) * _NS_MS
        expiry = min(measured, after.measured_mono_ns) + age
        if (
            value.get("provider_id") != "ollama"
            or value.get("cli_version") != after.expected_installed_version
            or value.get("tree_sha256") != after.tree_sha256
            or value.get("tree_pin_sha256") != after.tree_sha256
            or value.get("cli_uid") != after.uid
            or not run.started <= measured < run.deadline
            or not self.clock.mono_ns() < min(run.deadline, expiry)
            or (coordinator._boot_id(), coordinator._time_namespace()) != self.domain  # noqa: SLF001 -- Same original private owner graph.
        ):
            raise _held("installation version/server input changed")
        value["format"] = "brain.startup.v2"
        value["local_server"] = {
            "format": "brain.ollama.server.v1",
            "root_pid": self.root_pid,
            "root_start_ticks": self.root_start,
            "boot_id": self.domain[0],
            "time_namespace": self.domain[1],
            "observed_cli_version": value["cli_version"],
            "server": asdict(after),
            "local_limits": list(server.limits),
            "expires_mono_ns": expiry,
        }
        digest, count = birth.write_once(value)
        receipt = _RECEIPT + digest.encode("ascii") + b" " + str(count).encode("ascii") + b"\n"
        startup._write_all(1, receipt)  # noqa: SLF001 -- Same original private owner graph.

    def _read_completed(self, run: kernel_types._InstallationRun, now: int) -> bytes:
        self._parent()
        self._require_run(run)
        run.require_retired()
        if self.birth is None or self.server is None:
            raise _held("installation retained publication graph required")
        data = self.birth.read_owned_bytes()
        digest = hashlib.sha256(data).hexdigest().encode("ascii")
        expected = _RECEIPT + digest + b" " + str(len(data)).encode("ascii") + b"\n"
        if bytes(run.pending) != expected or run.wait_status != 0 or run.cancelled_at is not None:
            raise _held("installation original terminal receipt refused")
        value = _object(data)
        if set(value) != coordinator._OBS_FIELDS | {"local_server"}:  # noqa: SLF001 -- Same original private owner graph.
            raise _held("installation v2 fields refused")
        local = value["local_server"]
        if type(local) is not dict or set(local) != _LOCAL_FIELDS:
            raise _held("installation local server fields refused")
        local = cast("dict[str, object]", local)
        fact = local["server"]
        if type(fact) is not dict or set(fact) != _SERVER_FIELDS:
            raise _held("installation native server fields refused")
        fact = cast("dict[str, object]", fact)
        server = self.server
        limits = local["local_limits"]
        binary = fact["binary_identity"]
        cgroup = fact["cgroup_identity"]
        if type(limits) is not list or type(binary) is not list or type(cgroup) is not list:
            raise _held("installation native sequence refused")
        limits = [_integer(item, 1) for item in limits]
        binary = [_integer(item) for item in binary]
        cgroup = [_integer(item) for item in cgroup]
        if (
            value["format"] != "brain.startup.v2"
            or value["provider_id"] != "ollama"
            or local["format"] != "brain.ollama.server.v1"
            or _integer(local["root_pid"], 1) != self.root_pid
            or _integer(local["root_start_ticks"], 1) != self.root_start
            or (local["boot_id"], local["time_namespace"]) != self.domain
            or limits != list(server.limits)
            or local["observed_cli_version"] != self.installed.version
            or value["cli_version"] != self.installed.version
            or value["tree_sha256"] != self.installed.tree_sha256
            or value["tree_pin_sha256"] != self.installed.tree_sha256
            or _integer(value["cli_uid"], 1) != self.installed.uid
            or _integer(value["runner_uid"], 1) != self.installed.uid + 30
            or _integer(fact["pid"], 1) != server.child.pid
            or _integer(fact["start_ticks"], 1) != server._start  # noqa: SLF001 -- Same original private owner graph.
            or _integer(fact["listener_inode"], 1) <= 0
            or _integer(fact["connection_inode"], 1) <= 0
            or cgroup != list(server._cgroup_identity)  # noqa: SLF001 -- Same original private owner graph.
            or fact["cgroup_membership"] != list(server._cgroup_parts)  # noqa: SLF001 -- Same original private owner graph.
            or fact["expected_installed_version"] != self.installed.version
            or fact["observed_server_version"] != self.installed.version
            or fact["tree_sha256"] != self.installed.tree_sha256
            or _integer(fact["uid"], 1) != self.installed.uid
            or binary != list(self.installed.binary_identity)
            or not run.started <= _integer(value["measured_mono_ns"]) < run.deadline
            or not run.started <= _integer(fact["measured_mono_ns"]) < run.deadline
            or not now < _integer(local["expires_mono_ns"], 1)
        ):
            raise _held("installation native publication mismatch")
        expires = _integer(local["expires_mono_ns"], 1)
        deadline = _check_current_server(server, fact, expires)
        self._parent()
        server_module._budget(self.clock, deadline)  # noqa: SLF001 -- Same current-purpose budget, never the retired worker deadline.
        return data

    def accept(self, run: kernel_types._InstallationRun, now: int) -> None:
        if self.root._installation_run is not run:  # noqa: SLF001 -- Same original private owner graph.
            raise _held("installation SAME active run required")
        # Resample the SAME immutable clock; ordinary movement is permitted.
        now = max(now, self.clock.mono_ns())
        data = self._read_completed(run, now)
        local = cast("dict[str, object]", _object(data)["local_server"])
        if self.clock.mono_ns() >= _integer(local["expires_mono_ns"], 1):
            raise _held("installation publication expired during final recheck")
        self.completed = data
        self.accepted = data

    def check_accepted(self, now: int) -> None:
        self._parent()
        if self.accepted is None or self.run is None or self.birth is None:
            raise _held("installation server observation required")
        if self._read_completed(self.run, now) != self.accepted:
            raise _held("installation accepted publication changed")

    def _withdraw(self, run: kernel_types._InstallationRun) -> None:
        self._parent()
        self._require_run(run)
        run.require_retired()
        if self.birth is not None:
            try:
                self.birth.withdraw_retired()
            except BaseException as primary:
                self.cleanup_error = primary
                raise
            self.birth = None
        self.accepted = None

    def retire_failed(self, run: kernel_types._InstallationRun) -> None:
        self._parent()
        self._require_run(run)
        run.require_retired()
        if self.birth is not None and self.birth.file is not None:
            info = os.fstat(self.birth.file)
            if info.st_size:
                self.completed = self.birth.read_owned_bytes()
        self._withdraw(run)

    def before_server_stop(self, now: int) -> None:
        self._parent()
        active = self.root._installation_run  # noqa: SLF001 -- Same original private owner graph.
        if active is not None and active.publication is self:
            if active.cancelled_at is None:
                self.root._installation_cancel(active, now)  # noqa: SLF001 -- Same original private owner graph.
            raise _held("installation worker retirement required before server stop")
        if self.run is not None:
            self._withdraw(self.run)

    def retain_abort_failure(self, failure: BaseException) -> None:
        """Pure invalidation/debt retention; never blocks the original emergency kill."""
        self.accepted = None
        if self.abort_error is None:
            self.abort_error = failure

    def before_root_stop(self, now: int) -> None:
        if self.binding_error is not None and not self._closed:
            self._close_unshared_binding()
            return
        if self._closed and self.cleanup_error is None:
            return  # Idempotent cleanup after actual reaping/group/IO/close barriers.
        self.before_server_stop(now)

    def _require_server_retired(
        self, row: kernel_types.Runtime, native: kernel_types._RuntimeGroup | None
    ) -> None:
        server = self.server
        if (
            self.root.services.get("ollama") is not row
            or native is None
            or (server is not None and native.child is not server.child)
            or (self.server_attach_attempted and native.child is not self.attaching_child)
            or native.wait_status is None
            or native.descendants
            or native.retiring_pidfds
            or native.cleanup_error is not None
            or row.child is not None
            or row.retiring_io is not None
            or row.cleanup_unconfirmed
        ):
            raise _held("installation server native retirement barriers required")

    def close_retired_server(self, row: kernel_types.Runtime) -> None:
        if self._closed and self.cleanup_error is None:
            return
        self._parent()
        native = row.installation_group
        self._require_server_retired(row, native)
        self.retired_group = native  # SAME actual group retained before withdrawal/FD IO.
        self.before_server_stop(self.clock.mono_ns())
        if self.attach_error is not None:
            self.cleanup_error = self.attach_error
            raise self.attach_error
        if self.server is not None:
            try:
                self.server.retire_process_graph()
            except BaseException as failure:
                self.cleanup_error = failure
                raise
        self.server = None
        self.server_attach_attempted = False
        self.attaching_child = None

    def _close_installed_root(self) -> None:
        """Exactly one final close attempt on the SAME original descriptor owner."""
        if self.installed_close_attempted:
            if self.installed_close_error is not None:
                raise self.installed_close_error
            return
        installed = self._installed_custody
        if installed is None:
            raise _held("installation descriptor binding unavailable")
        self.installed_close_attempted = True
        try:
            installed.close()
        except BaseException as failure:
            self.installed_close_error = failure
            raise

    def close_retired_root(self) -> None:
        """Final Root disposal after original process/run/IO barriers, even after reuse."""
        if self._closed and self.cleanup_error is None:
            return
        if (
            self.root._ollama_installation is not self  # noqa: SLF001 -- SAME retained original Root custody.
            or self.root._installation_run is not None  # noqa: SLF001 -- Original worker retirement barrier.
        ):
            raise _held("installation original Root retirement required")
        row = self.root.services.get("ollama")
        if (
            row is None
            or row.child is not None
            or row.retiring_io is not None
            or row.cleanup_unconfirmed
        ):
            raise _held("installation original runtime retirement required")
        native = row.installation_group or self.retired_group
        if native is None:
            self._close_unshared_binding()
            return
        self._require_server_retired(row, native)
        if self.run is not None:
            self.run.require_retired()
        self.retired_group = native
        errors: list[BaseException] = []
        _append_retirement_error(errors, self.cleanup_error)
        _append_retirement_error(errors, self.attach_error)
        try:
            self.before_server_stop(self.clock.mono_ns())
        except BaseException as failure:  # noqa: BLE001 -- Withdrawal debt cannot skip independent owned FD cleanup.
            _append_retirement_error(errors, failure)
        if self.server is not None:
            try:
                self.server.retire_process_graph()
            except BaseException as failure:  # noqa: BLE001 -- Keep the actual server/debt while finishing installed cleanup.
                _append_retirement_error(errors, failure)
        try:
            self._close_installed_root()
        except BaseException as failure:  # noqa: BLE001 -- Final original descriptor cleanup is an independent owner.
            _append_retirement_error(errors, failure)
        if errors:
            self.cleanup_error = (
                errors[0]
                if len(errors) == 1
                else BaseExceptionGroup("installation Root graph retirement", errors)
            )
            raise self.cleanup_error
        self.server = None
        self.server_attach_attempted = False
        self.attaching_child = None
        if row.installation_group is native:
            row.installation_group = None
        self._closed = True


class Module(Protocol):
    OllamaInstallation: type[OllamaInstallation]
