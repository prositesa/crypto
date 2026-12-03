"""UNRUN native control source for the SAME closed private Ollama case.

Requires actual original Root/InstallationRun/publication objects from the fixed
inherited worker lane, and the installed/server graph constructed by original
56b20c6 linux_cli_install_control::_ollama_worker. It is not a fixture factory:
Root v1/private-producer binding is absent in9db7, so these are NOT runnable unit
substitutes or evidence. Never synthesize _last, process facts or a READY bool.
Only the scheduling Clock below is DATA; native PID/UID/tree/listener readers run.
"""

from __future__ import annotations

import errno
import os
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pathlib import Path
from unittest.mock import patch

from deploy.router import brain_installation_ollama as publication_module
from deploy.router import brain_ollama_server as server_module
from deploy.router import supervisor as kernel


class ManualScheduleClock:
    """Pass this SAME instance at genuine Root/server birth; host clock never changes."""

    def __init__(self, original: kernel.Clock) -> None:
        self.original = original
        self.current: int | None = None

    def mono_ns(self) -> int:
        return self.original.mono_ns() if self.current is None else self.current

    def wall_ns(self) -> int:
        return self.original.wall_ns()

    def at(self, actual_boundary: int) -> None:
        self.current = actual_boundary


def native_completed_measurement_recheck(
    root: kernel.Supervisor,
    publication: publication_module.OllamaInstallation,
    run: kernel._InstallationRun,
    clock: ManualScheduleClock,
) -> None:
    """Call after real worker reap/EOF/IO with parent-copy server._last still absent."""
    assert root._ollama_installation is publication
    assert root._installation_run is run
    assert publication.server is not None
    assert publication.birth is not None
    server = publication.server
    assert server.clock is root.clock is clock
    assert server.last_observation is None  # Naturally absent in the parent fork copy.
    run.require_retired()
    data = publication.birth.read_owned_bytes()
    body = publication_module._object(data)
    local = body["local_server"]
    assert isinstance(local, dict)
    expires = publication_module._integer(local["expires_mono_ns"], 1)
    worker_deadline = run.deadline
    assert worker_deadline < expires
    clock.at(worker_deadline)
    publication.accept(run, clock.mono_ns())
    publication.check_accepted(clock.mono_ns())
    assert publication.accepted == data
    assert run.deadline == worker_deadline
    assert publication.birth.read_owned_bytes() == data
    clock.at(expires)
    try:
        publication.check_accepted(clock.mono_ns())
    except (kernel.InstallationPendingError, server_module.ServerHeldError):
        pass
    else:
        raise AssertionError("expired measurement accepted")
    clock.at(worker_deadline)
    original = OSError(errno.EIO, "actual current-listener reader fault")
    found_error: OSError | None = None
    with patch.object(server_module, "_socket_inode", side_effect=original):
        try:
            publication.check_accepted(clock.mono_ns())
        except OSError as found:
            found_error = found
    assert found_error is original


def native_old_owner_after_actual_replacement(
    publication: publication_module.OllamaInstallation,
    clock: ManualScheduleClock,
    before_expiry: int,
) -> None:
    """Original RoleChildren must have actually retired old server before replacement.

    No Child/PID/_last field is changed here; the old held pidfd/birth must refuse
    regardless of an actual new server at the same loopback endpoint.
    """
    clock.at(before_expiry)
    try:
        publication.check_accepted(clock.mono_ns())
    except (kernel.InstallationPendingError, server_module.ServerHeldError):
        return
    raise AssertionError("physically replaced original server owner accepted")


def native_failed_binding_custody(
    root: kernel.Supervisor,
    owner: kernel.InstallationOwner,
    release: Path,
) -> None:
    """Real approved/native fixture only; no Root/Policy/descriptor constructor mocks."""
    publication = publication_module.OllamaInstallation(root, owner, release)
    failure = OSError(errno.EIO, "post-descriptor original binding read failed")
    found_error: OSError | None = None
    with patch.object(publication, "_parent", side_effect=failure):
        try:
            root.bind_ollama_installation(publication)
        except OSError as found:
            found_error = found
    assert found_error is failure
    assert root._ollama_installation is publication
    assert publication.binding_error is failure
    installed = publication._installed_custody
    assert installed is not None
    descriptors = tuple(installed._owned)
    before = [(fd, os.fstat(fd).st_dev, os.fstat(fd).st_ino) for fd in descriptors]
    root.close()
    assert publication.binding_error is failure
    assert root._ollama_installation is publication
    assert publication._closed
    for fd, _device, _inode in before:
        closed_error: OSError | None = None
        try:
            os.fstat(fd)
        except OSError as found:
            closed_error = found
        assert closed_error is not None
        assert closed_error.errno == errno.EBADF


def native_failed_observation_retry(
    root: kernel.Supervisor,
    publication: publication_module.OllamaInstallation,
    clock: ManualScheduleClock,
) -> None:
    """Use an actual failed VERSION/observation child retained by original reaper."""
    run = root._installation_run
    assert run is not None
    assert run.publication is publication
    assert run.wait_status is not None
    assert run.wait_status != 0 or run.cancelled_at is not None
    assert not run.descendants
    assert run.eof
    now = clock.mono_ns()
    root._installation_finish_ollama(run, now)
    retry_at = root._installation_retry_at
    assert now < retry_at
    assert publication.accepted is None
    clock.at(retry_at - 1)
    root._installation_tick(clock.mono_ns())
    assert root._installation_run is None
    assert not root._installation_due(clock.mono_ns())
    _native_retry_one_eligible_fork(root, clock, retry_at)


def _native_retry_one_eligible_fork(
    root: kernel.Supervisor,
    clock: ManualScheduleClock,
    retry_at: int,
) -> None:
    clock.at(retry_at)
    assert not root._installation_legacy_due(clock.mono_ns())
    root._installation_tick(clock.mono_ns())
    next_run = root._installation_run
    assert next_run is not None
    assert next_run.child is not None
    root._installation_tick(clock.mono_ns())
    assert root._installation_run is next_run
