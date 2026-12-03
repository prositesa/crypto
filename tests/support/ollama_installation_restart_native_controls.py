"""UNBOUND native causal controls requiring the actual original Root producer.

No Root/descriptor/policy/_last shim is constructed. These functions must be
bound by an authorized original native case to real process/wait/group/IO state.
They have not run; absent public Ollama v1/H5 remains HOLD.
"""

from __future__ import annotations

import errno
import os
import re
from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    from deploy.router import brain_installation_ollama as installation
    from deploy.router import brain_ollama_server as server
    from deploy.router import supervisor as kernel


def _closed(descriptors: tuple[int, ...]) -> None:
    for descriptor in descriptors:
        with pytest.raises(OSError, match=re.escape(os.strerror(errno.EBADF))) as raised:
            os.fstat(descriptor)
        assert raised.value.errno == errno.EBADF


def retired_cycle_keeps_original_installed(
    root: kernel.Supervisor,
    manager: installation.OllamaInstallation,
    previous: server.OwnedOllamaServer,
) -> None:
    assert root._ollama_installation is manager
    native = manager.retired_group
    assert native is not None
    assert native.child is previous.child
    assert native.wait_status is not None
    assert not native.descendants
    assert not native.retiring_pidfds
    assert native.cleanup_error is None
    row = root.services["ollama"]
    assert row.child is None
    assert row.retiring_io is None
    assert not row.cleanup_unconfirmed
    assert previous._retirement_attempted
    assert not previous._owned
    assert previous._cleanup_error is None
    assert manager.server is None
    assert not manager._closed
    assert not manager.installed_close_attempted
    assert previous.installed is manager.installed
    manager.installed.check()


def restart_when_original_policy_is_due(
    root: kernel.Supervisor,
    manager: installation.OllamaInstallation,
    previous: server.OwnedOllamaServer,
) -> None:
    retired_cycle_keeps_original_installed(root, manager, previous)
    assert root._ollama_installation is manager
    installed = manager.installed
    row = root.services["ollama"]
    now = root.clock.mono_ns()
    assert now >= row.retry_at
    root.tick()  # SAME original reactor/restart policy; no clock edit or guessed wait.
    current = manager.server
    assert current is not None
    assert current is not previous
    assert current.child is row.child
    assert current.child is not previous.child
    assert current.installed is installed
    assert current.clock is root.clock
    current._process()  # Actual fresh PID/pidfd/birth/UID/exe/cgroup, never fabricated _last.
    installed.check()
    assert not manager._closed


def final_root_close_after_completed_worker_disposes_installed(
    root: kernel.Supervisor, manager: installation.OllamaInstallation
) -> None:
    assert root._ollama_installation is manager
    assert manager.run is not None
    assert manager.completed is not None
    manager.run.require_retired()
    assert manager.retired_group is not None
    assert manager.server is None
    installed = manager.installed
    installed.check()
    descriptors = tuple(installed._owned)
    assert descriptors
    manager.close_retired_root()
    _closed(descriptors)
    assert manager._closed
    assert manager.installed_close_attempted
    assert manager.installed_close_error is None


def failed_constructor_keeps_exact_error_while_final_root_closes_installed(
    root: kernel.Supervisor,
    manager: installation.OllamaInstallation,
) -> None:
    assert root._ollama_installation is manager
    original = manager.attach_error
    assert original is not None
    assert manager.server is None
    installed = manager.installed
    descriptors = tuple(installed._owned)
    assert descriptors
    with pytest.raises(type(original), match=re.escape(str(original))) as raised:
        manager.close_retired_root()
    assert raised.value is original
    assert manager.cleanup_error is raised.value
    assert manager.attach_error is original
    assert manager.installed_close_attempted
    assert manager.installed_close_error is None
    assert not manager._closed
    _closed(descriptors)
