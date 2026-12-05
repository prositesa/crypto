# ruff: noqa: INP001
"""Direct DATA/lifecycle controls; these do not prove a production Root sender."""

from __future__ import annotations

import os
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
from deploy.router import brain_installation_ollama as publication
from deploy.router import supervisor as kernel

if TYPE_CHECKING:
    from collections.abc import Iterator


@pytest.fixture
def native_child() -> Iterator[kernel.Child]:
    reader, writer = os.pipe2(os.O_CLOEXEC)
    parent_fd = os.pidfd_open(os.getpid(), 0)
    try:
        yield kernel.Child(os.getpid(), reader, None, parent_fd)
    finally:
        for descriptor in (reader, writer, parent_fd):
            os.close(descriptor)


def _run(child: kernel.Child | None) -> kernel._InstallationRun:
    # HelperGeneration is DATA here. Nothing in this test asks IMAGE to accept it.
    generation_child = child if child is not None else kernel.Child(1, -1, None, None)
    generation = kernel.HelperGeneration(generation_child, -1, (), 1)
    return kernel._InstallationRun(child, generation, None, 1, 100)


def test_parent_pidfd_or_child_absence_never_proves_worker_retirement(
    native_child: kernel.Child,
) -> None:
    for run in (_run(None), _run(native_child)):
        with pytest.raises(kernel.InstallationPendingError):
            run.require_retired()


@pytest.mark.parametrize("missing", ["birth", "status", "descendant", "eof", "io", "debt"])
def test_independent_original_barrier_is_required_even_with_other_completed_data(
    native_child: kernel.Child,
    missing: str,
) -> None:
    run = _run(native_child)
    run.birth_attempted = True
    run.wait_status = 0
    run.eof = run.io_retired = True
    if missing == "birth":
        run.birth_attempted = False
    elif missing == "status":
        run.wait_status = None
    elif missing == "descendant":
        run.descendants[123] = native_child.pid_fd or -1
    elif missing == "eof":
        run.eof = False
    elif missing == "io":
        run.io_retired = False
    else:
        run.cleanup_error = OSError("actual retained close debt")
    with pytest.raises(kernel.InstallationPendingError):
        run.require_retired()


def test_original_waitstatus_is_retained_as_data_and_not_relabelled_success(
    native_child: kernel.Child,
) -> None:
    run = _run(native_child)
    run.birth_attempted = run.eof = run.io_retired = True
    run.wait_status = 7 << 8
    assert run.require_retired() is native_child
    assert run.wait_status == 7 << 8


def test_fork_failure_never_disappears_as_a_clean_empty_child_slot() -> None:
    run = _run(None)
    failure = OSError("fork failed")
    run.birth_attempted = run.birth_failed = True
    run.cleanup_error = failure
    with pytest.raises(kernel.InstallationPendingError):
        run.owned_child()
    assert run.cleanup_error is failure


@pytest.mark.parametrize("value", [True, False, 1.0, None, "1", -1, 2**63])
def test_raw_numeric_aliases_never_supply_native_metadata(value: object) -> None:
    with pytest.raises(kernel.InstallationPendingError, match="integer refused"):
        publication._integer(value)


@pytest.mark.parametrize(
    "data",
    [b"", b"[]", b'{"a":1,"a":2}', b'{"a": 1}', b"{" * 1100, b"x" * (65536 + 1)],
)
def test_bounded_canonical_publication_decoder_rejects_partial_or_ambiguous_input(
    data: bytes,
) -> None:
    with pytest.raises(kernel.InstallationPendingError):
        publication._object(data)


def test_legacy_static_terminator_abi_has_no_inherited_worker_execution_selector() -> None:
    row = kernel.Runtime(kernel.ServiceSpec("sshd", ("/usr/sbin/sshd",), Path("/")))
    kernel.Supervisor._terminate(row, 1)
    assert row.child is None
    assert row.kill_at is None


def test_failed_birth_retains_original_child_error_but_revokes_numeric_authority(
    native_child: kernel.Child,
) -> None:
    run = _run(native_child)
    run.birth_attempted = True
    run.spawn_pid = native_child.pid
    original = OSError("post-fork cleanup failed")
    run.retain_birth_failure(original)
    assert run.child is None
    assert run.failed_child is native_child
    assert run.spawn_pid == native_child.pid
    assert run.cleanup_error is original
    with pytest.raises(kernel.InstallationPendingError):
        run.owned_child()
    with pytest.raises(kernel.InstallationPendingError):
        run.require_retired()
