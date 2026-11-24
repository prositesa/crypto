# Existing deploy tests use namespace imports without a test package initializer.
# ruff: noqa: INP001
"""Bounded T-S6 observation in the actual composed owner processes.

Only public credential *names* and owned synthetic negative markers are used.
The hook blocks attempts before an open can return; it never reads file bytes.
CPython's open audit ABI does not carry dir_fd. Relative paths are therefore
matched conservatively by credential component, never falsely resolved via cwd.
Provider CLI processes are excluded by actual PID ownership and fresh exec.
"""

from __future__ import annotations

import hashlib
import os
import sys
import threading
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING, Final, Literal, Self

if TYPE_CHECKING:
    from types import TracebackType

    from trader_safebox.attestd.spawn_profile import ProfileTable
    from trader_safebox.vault.clock import Clock

type Actor = Literal["root", "attestd", "runner"]
type Operation = Literal["CALL", "STATUS", "SIGN_IN"]
_UIDS: Final = {"root": 0, "attestd": 1120, "runner": 1131}
_PUBLIC: Final = Path("/run/brain/audit-public")
_MARKER: Final = ".credentials.json"
_PAYLOAD: Final = b"PUBLIC SYNTHETIC B6 AUDIT NEGATIVE; NOT AN ACCOUNT CREDENTIAL\n"
_MAX_EVENTS: Final = 32
_NEGATIVE_FORMS: Final = ("absolute", "relative", "dir_fd")
_CASES: Final = frozenset(
    (
        *(f"S{number:02d}" for number in range(1, 27)),
        "SIGNIN_SUCCESS",
        "SIGNIN_DEVICE",
        "SIGNIN_PHISH",
        "SIGNIN_PASSWORD",
        "SIGNIN_TTL",
    )
)
_active: CredentialAudit | None = None
_installed = False


class CredentialOpenBlockedError(ValueError):
    """Test-only fixed failure before any matching open returns an FD."""


def _close(descriptors: tuple[int, ...]) -> None:
    primary = sys.exception()
    failures: list[OSError] = []
    for descriptor in descriptors:
        if descriptor >= 0:
            try:
                os.close(descriptor)
            except OSError as failure:
                failures.append(failure)
    if failures:
        cleanup = ExceptionGroup("B6 audit descriptor retirement", failures)
        if primary is not None:
            raise primary from cleanup
        raise cleanup


def prepare_public_marker(case: str, actor: Actor) -> Path:
    """Root stages ONE owned public marker before any audited product operation."""
    assert os.getresuid() == (0, 0, 0)
    assert case in _CASES
    assert actor in _UIDS
    _PUBLIC.mkdir(mode=0o711, exist_ok=True)
    _PUBLIC.chmod(0o711)
    parent = _PUBLIC / case
    parent.mkdir(mode=0o711, exist_ok=True)
    parent.chmod(0o711)
    directory = parent / actor
    directory.mkdir(mode=0o700)
    os.chown(directory, _UIDS[actor], _UIDS[actor])
    marker = directory / _MARKER
    descriptor = -1
    try:
        descriptor = os.open(
            marker, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW | os.O_CLOEXEC, 0o400
        )
        remaining = memoryview(_PAYLOAD)
        while remaining:
            count = os.write(descriptor, remaining)
            assert count > 0
            remaining = remaining[count:]
        os.fchown(descriptor, _UIDS[actor], _UIDS[actor])
        os.fchmod(descriptor, 0o400)
    finally:
        closing, descriptor = descriptor, -1
        _close((closing,))
    return directory


def _hook(event: str, arguments: tuple[object, ...]) -> None:
    current = _active
    if event == "open" and current is not None and os.getpid() == current.pid:
        current.observe(arguments)


def retire_audit_public() -> None:
    """Only after the original Root owner has confirmed ALL descendants retired.

    Remove only the fixed public marker names. Unknown extra entries keep their
    directory and propagate failure; no recursive deletion or target following.
    """
    assert os.getresuid() == (0, 0, 0)
    failures: list[OSError] = []
    for case in sorted(_CASES):
        parent = _PUBLIC / case
        for actor in _UIDS:
            directory = parent / actor
            for path, directory_entry in ((directory / _MARKER, False), (directory, True)):
                try:
                    path.rmdir() if directory_entry else path.unlink()
                except FileNotFoundError:
                    pass  # A fixed path may not have been created before partial setup failed.
                except OSError as failure:
                    failures.append(failure)
        try:
            parent.rmdir()
        except FileNotFoundError:
            pass
        except OSError as failure:
            failures.append(failure)
    if failures:
        raise ExceptionGroup("B6 public audit marker retirement", failures)


class CredentialAudit:
    """One actual PID/UID operation, armed by three genuine public open attempts."""

    def __init__(
        self,
        actor: Actor,
        operation: Operation,
        marker_directory: Path,
        profiles: ProfileTable,
        clock: Clock,
    ) -> None:
        assert actor in _UIDS
        assert operation in {"CALL", "STATUS", "SIGN_IN"}
        assert os.getresuid() == (_UIDS[actor],) * 3
        assert marker_directory.parent.parent == _PUBLIC
        assert marker_directory.parent.name in _CASES
        assert marker_directory.name == actor
        self.actor, self.operation, self.directory, self.clock = (
            actor,
            operation,
            marker_directory,
            clock,
        )
        self.pid = os.getpid()
        self.names = frozenset(
            PurePosixPath(entry.path).name
            for profile in profiles.profiles
            for entry in (profile.account or ())
            if entry.kind.value == "file"
        )
        assert _MARKER in self.names
        self.events: list[dict[str, object]] = []
        self.proofs: list[dict[str, object]] = []
        self.phase = "UNARMED"
        self.started_ns = self.finished_ns = 0
        self._previous: CredentialAudit | None = None

    def observe(self, arguments: tuple[object, ...]) -> None:
        assert len(arguments) == 3
        raw_path, mode, flags = arguments
        if type(raw_path) is int:
            try:
                text = str(Path(f"/proc/self/fd/{raw_path}").readlink()).removesuffix(" (deleted)")
            except OSError:
                return  # No returned descriptor/bytes; not a resolved credential path.
            form, resolution = "descriptor", "PROC_FD_LINK"
        elif isinstance(raw_path, str | bytes):
            text = os.fsdecode(raw_path)
            form = "absolute" if text.startswith("/") else "relative"
            resolution = "ABSOLUTE_LEXICAL" if form == "absolute" else "DIR_FD_NOT_IN_AUDIT_ABI"
        else:
            return
        matches = sorted(self.names.intersection(PurePosixPath(text).parts))
        if not matches:
            return
        assert type(flags) is int
        assert mode is None or type(mode) is str
        assert len(self.events) < _MAX_EVENTS
        self.events.append(
            {
                "phase": self.phase,
                "actor": self.actor,
                "pid": os.getpid(),
                "uid": os.geteuid(),
                "thread_id": threading.get_native_id(),
                "read_mono_ns": self.clock.monotonic_ns(),
                "read_utc_ns": self.clock.now_utc_ns(),
                "credential_name": matches[0],
                "path_form": form,
                "resolution": resolution,
                "path_sha256": hashlib.sha256(text.encode("utf-8", "surrogatepass")).hexdigest(),
                "mode": mode,
                "flags": flags,
            }
        )
        raise CredentialOpenBlockedError("B6 credential open blocked before returned FD")

    def _negative(self, form: str, directory: int) -> None:
        before = len(self.events)
        self.phase = "NEGATIVE_" + form.upper()
        flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC
        descriptor = -1
        try:
            if form == "absolute":
                descriptor = os.open(self.directory / _MARKER, flags)
            elif form == "relative":
                descriptor = os.open("./" + _MARKER, flags)
            else:
                descriptor = os.open(_MARKER, flags, dir_fd=directory)
        except CredentialOpenBlockedError:
            assert len(self.events) == before + 1
            seen = self.events[-1]
            assert seen["flags"] == flags
            assert seen["credential_name"] == _MARKER
            self.proofs.append(
                {"form": form, "event": dict(seen), "returned_fd": False, "bytes_read": 0}
            )
        else:
            raise AssertionError("B6 audit did not block the owned public negative")
        finally:
            closing, descriptor = descriptor, -1
            _close((closing,))

    def __enter__(self) -> Self:
        global _active, _installed  # noqa: PLW0603 -- One process-local observation scope, never authority.
        if not _installed:
            sys.addaudithook(_hook)
            _installed = True
        previous = _active
        assert previous is None or previous.pid != os.getpid()
        self._previous = previous if previous is not None and previous.pid == os.getpid() else None
        _active = self
        directory = cwd = -1
        try:
            marker = self.directory / _MARKER
            info = marker.lstat()
            assert info.st_uid == _UIDS[self.actor]
            assert info.st_mode & 0o777 == 0o400
            assert info.st_size == len(_PAYLOAD)
            directory = os.open(
                self.directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
            )
            cwd = os.open(".", os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
            self._negative("absolute", directory)
            os.fchdir(directory)
            try:
                self._negative("relative", directory)
            finally:
                os.fchdir(cwd)
            self._negative("dir_fd", directory)
            assert tuple(proof["form"] for proof in self.proofs) == _NEGATIVE_FORMS
            self.phase = "PRODUCT"
            self.started_ns = self.clock.monotonic_ns()
        except BaseException:
            _active = self._previous
            raise
        finally:
            closing, cwd, directory = (cwd, directory), -1, -1
            _close(closing)
        return self

    def __exit__(
        self,
        _kind: type[BaseException] | None,
        primary: BaseException | None,
        _traceback: TracebackType | None,
    ) -> None:
        global _active  # noqa: PLW0603 -- Only the process-owned instrumentation scope closes here.
        self.finished_ns = self.clock.monotonic_ns()
        _active = self._previous
        if any(event["phase"] == "PRODUCT" for event in self.events):
            if primary is not None:
                primary.add_note(
                    "T-S6 observed a blocked credential open; bounded metadata retained"
                )
            else:
                raise AssertionError("T-S6 product credential open attempt")

    def summary(self) -> dict[str, object]:
        assert self.finished_ns >= self.started_ns > 0
        assert len(self.proofs) == len(_NEGATIVE_FORMS)
        positives = [event for event in self.events if event["phase"] == "PRODUCT"]
        assert not positives
        return {
            "format": "B6.credential-audit.v1",
            "actor": self.actor,
            "pid": self.pid,
            "uid": _UIDS[self.actor],
            "operation": self.operation,
            "negative_attempts": self.proofs,
            "product_open_attempts": positives,
            "started_mono_ns": self.started_ns,
            "finished_mono_ns": self.finished_ns,
            "credential_names": sorted(self.names),
            "relative_resolution": "DIR_FD_NOT_IN_AUDIT_ABI; credential-component matching",
            "provider_CLI_excluded_by_PID_and_exec": True,
        }
