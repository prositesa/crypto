"""Core's protected account-operation projection, never credential or HOME authority.

Actual native composition supplies the same Clock and a qualified boot/time-domain
measurement owner. Pure records or unit seams do not prove that measurement.
The fixed Core-RW mount is separately provisioned; this owner creates no directories,
imports no IMAGE/SafeBox/runner code and reads no account HOME or credential file.
LOGIN permits last at most 300000ms. They do not claim an existing Core login
deadline, CLI execution duration, successful sign-in or official account identity.
"""

from __future__ import annotations

import ctypes
import fcntl
import hashlib
import json
import os
import re
import stat
from contextlib import ExitStack, suppress
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Final, Protocol, cast

from trader.agent.brain.accounts import AccountBook, signin_session_id_of
from trader.agent.brain.call_timing import CallTimingState, assess_owned_call_timing
from trader.agent.brain.completion import arming_plan_operation
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.runtime import (
    CurrentStatusIntent,
    RuntimeRefusedError,
    Session,
    StatusContextIOError,
    StatusIntent,
)
from trader_domain.brain_catalog import UID_OF, ProviderId
from trader_domain.brain_ids import CurrentStatusOperationData, current_status_operation_id_of
from trader_domain.brain_invocation import (
    InvocationPublication,
    OriginalCallWindowV1,
    call_export_bytes,
    read_call_export,
)
from trader_domain.brain_records import (
    GENESIS_HASH,
    AdminVerb,
    AiCallPlannedRecord,
    AiCallPlannedRecordV2,
    AiDispatchRecord,
    AiDispatchRecordV2,
    AiDispatchRecordV3,
    AiDispatchRecordV4,
    AiInvocationRecord,
    AiInvocationRecordV3,
    AiInvocationRecordV4,
    BrainAdminRecord,
    BrainAdminRecordV2,
    CandidateRecord,
    CheckpointRecord,
    CheckpointRecordV2,
    CycleStartedRecordV3,
    DayAnchorRecord,
    EpisodeOpenedRecord,
    ExchangeTimingV1,
    GateVerdict,
    JournalEntry,
    ManagementReviewRecord,
    ManagementReviewRecordV2,
    OriginalDeadlineV1,
    WorkDeclaredRecordV1,
    management_call_export,
    read_entry,
    work_call_export,
)
from trader_domain.brain_wire import (
    BrainCallRequest,
    BrainInvocationV1,
    BrainInvocationV2,
    InvocationMetadataV2,
    ManagementCallRequest,
    NativeBrainInvocation,
    RunnerHello,
    SignInStart,
    WorkCallRequestV2,
    WorkInvocationV2,
    native_invocation,
    request_sha256,
)
from trader_domain.brain_wire import raw_call_bytes as _raw_call_bytes
from trader_domain.brain_work import validate_dispatch_binding
from trader_domain.canonical_json import canonical_sha256
from trader_domain.clock import ClockBracketRead

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

    from trader.agent.brain.budget import SlotLifetime
    from trader_domain.brain_wire import AccountOperationRequestV1
    from trader_domain.clock import Clock
    from trader_domain.management_horizon import ManagementOperationHorizonV1

raw_call_bytes = _raw_call_bytes

_ROOT: Final = Path("/run/trader-brain-context")
_MOUNTINFO: Final = Path("/proc/self/mountinfo")
_CORE_UID: Final = 1001
_ROOT_UID: Final = 0
_DIR_MODE: Final = 0o755
_FILE_MODE: Final = 0o444
_TEMP_MODE: Final = 0o600
_TEMP_NONCE_BYTES: Final = 16
_RENAME_NOREPLACE: Final = 1
_CAP: Final = 8192
_MOUNT_CAP: Final = 1024 * 1024
_MOUNT_COLUMNS: Final = 10
_MOUNT_FIXED: Final = 6
_MAX: Final = 2**63 - 1
_LIFETIME_NS: Final = 300000 * 1_000_000
_OPEN_DIR: Final = os.O_PATH | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
_OPEN_FILE: Final = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC
_NEW: Final = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC
_BOOT: Final = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")
_DOMAIN: Final = re.compile(r"(?:time:\[[1-9][0-9]{0,19}\]|kernel-global)")
_SESSION: Final = re.compile(r"sgn_[0-9A-HJKMNP-TV-Z]{26}")
_SHA: Final = re.compile(r"[0-9a-f]{64}")
_ACCOUNT: Final = re.compile(r"acc_[0-9A-HJKMNP-TV-Z]{26}")
_NONCE: Final = re.compile(r"[0-9a-f]{32}")
_RECOVERY_PROVIDERS: Final = (
    ProviderId.CLAUDE_CLI,
    ProviderId.AGY_CLI,
    ProviderId.CODEX_CLI,
    ProviderId.GROK_CLI,
    ProviderId.COPILOT_CLI,
    ProviderId.KIMI_CLI,
)
_LOGIN_FIELDS: Final = frozenset(
    {
        "format",
        "provider_id",
        "runner_uid",
        "account_id",
        "core_signin_session_id",
        "account_add_record_hash",
        "signin_admin_record_hash",
        "boot_id",
        "time_namespace",
        "issued_mono_ns",
        "expires_mono_ns",
        "start_nonce",
    }
)
_STATUS_FIELDS: Final = _LOGIN_FIELDS | {"purpose", "operation_id"}


_CURRENT_STATUS_FIELDS: Final = frozenset(
    {
        "format",
        "purpose",
        "provider_id",
        "runner_uid",
        "account_id",
        "account_add_record_hash",
        "activation_record_hash",
        "context_generation",
        "start_nonce",
        "boot_id",
        "time_namespace",
        "issued_mono_ns",
        "expires_mono_ns",
        "stable_installation_sha256",
        "observed_installation_sha256",
        "operation_id",
    }
)


def _held() -> RuntimeRefusedError:
    return RuntimeRefusedError("ACCOUNT_CONTEXT_UNAVAILABLE")


def _require(*, condition: bool) -> None:
    if not condition:
        raise _held()


@dataclass(frozen=True, slots=True)
class ContextIdentity:
    """Measured identity DATA; only the actual qualified reader is a producer."""

    boot_id: str
    time_namespace: str

    def __post_init__(self) -> None:
        _require(
            condition=type(self.boot_id) is str
            and _BOOT.fullmatch(self.boot_id) is not None
            and type(self.time_namespace) is str
            and _DOMAIN.fullmatch(self.time_namespace) is not None
        )


class ContextIdentityReader(Protocol):
    """Composition supplies actual native boot plus qualified clock-domain reads."""

    def measure(self) -> ContextIdentity: ...


@dataclass(frozen=True, slots=True)
class PublishedContext:
    context_ref: str
    context_sha256: str


def _canonical(value: Mapping[str, object]) -> bytes:
    return json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode(
        "ascii"
    )


def _directory_identity(info: os.stat_result) -> tuple[int, ...]:
    return info.st_dev, info.st_ino, info.st_uid, info.st_gid, info.st_mode


def _file_identity(info: os.stat_result) -> tuple[int, ...]:
    return (
        *_directory_identity(info),
        info.st_nlink,
        info.st_size,
        info.st_mtime_ns,
        info.st_ctime_ns,
    )


def _directory(info: os.stat_result, owner: int, *, exact: bool) -> None:
    _require(
        condition=stat.S_ISDIR(info.st_mode)
        and (info.st_uid, info.st_gid) == (owner, owner)
        and not info.st_mode & (stat.S_IWGRP | stat.S_IWOTH)
        and (not exact or stat.S_IMODE(info.st_mode) == _DIR_MODE)
    )


def _regular(info: os.stat_result, *, size: int | None = None) -> None:
    _require(
        condition=stat.S_ISREG(info.st_mode)
        and (info.st_uid, info.st_gid) == (_CORE_UID, _CORE_UID)
        and stat.S_IMODE(info.st_mode) == _FILE_MODE
        and info.st_nlink == 1
        and 0 < info.st_size <= _CAP
        and (size is None or info.st_size == size)
    )


def _writable_mount(data: bytes) -> None:
    """Mountinfo DATA parser; the production reader supplies the actual proc file."""
    _require(condition=0 < len(data) <= _MOUNT_CAP)
    matches = []
    for line in data.decode("ascii").splitlines():
        parts = line.split()
        if len(parts) < _MOUNT_COLUMNS or "-" not in parts:
            raise _held()
        if parts[4] == _ROOT.as_posix():
            dash = parts.index("-")
            _require(condition=dash >= _MOUNT_FIXED and len(parts) == dash + 4)
            matches.append((parts[5].split(","), parts[-1].split(",")))
    _require(
        condition=len(matches) == 1
        and all("rw" in options and "ro" not in options for options in matches[0])
    )


class _Directories:
    """Held native directory descriptors; directory timestamps are not identity."""

    def __init__(self, category: str) -> None:
        _require(
            condition=os.getuid() == os.geteuid() == _CORE_UID
            and category in {"calls", "login", "status", "operations"}
        )
        self._stack = ExitStack()
        self._held: list[tuple[Path, int, tuple[int, ...]]] = []
        try:
            current = Path("/")
            descriptor = os.open(current, _OPEN_DIR)
            self._stack.callback(os.close, descriptor)
            self._hold(current, descriptor, _ROOT_UID, exact=False)
            for name in (*_ROOT.parts[1:], category):
                parent = descriptor
                current /= name
                descriptor = os.open(name, _OPEN_DIR, dir_fd=parent)
                self._stack.callback(os.close, descriptor)
                owner = _CORE_UID if current == _ROOT / category else _ROOT_UID
                self._hold(current, descriptor, owner, exact=current in {_ROOT, _ROOT / category})
            # fsync requires a readable directory FD, not O_PATH.
            self.fd = os.open(".", os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC, dir_fd=descriptor)
            self._stack.callback(os.close, self.fd)
            _require(condition=_directory_identity(os.fstat(self.fd)) == self._held[-1][2])
            self.check()
        except BaseException:
            self.close()
            raise

    def _hold(self, path: Path, descriptor: int, owner: int, *, exact: bool) -> None:
        info = os.fstat(descriptor)
        _directory(info, owner, exact=exact)
        stamp = _directory_identity(info)
        _require(condition=_directory_identity(path.lstat()) == stamp)
        self._held.append((path, descriptor, stamp))

    def check(self) -> None:
        for path, descriptor, stamp in self._held:
            _require(
                condition=_directory_identity(os.fstat(descriptor))
                == _directory_identity(path.lstat())
                == stamp
            )
        _require(condition=_directory_identity(os.fstat(self.fd)) == self._held[-1][2])
        _writable_mount(_MOUNTINFO.read_bytes())

    def read(self, name: str) -> tuple[bytes, tuple[int, ...]] | None:
        self.check()
        try:
            before = os.stat(name, dir_fd=self.fd, follow_symlinks=False)
        except FileNotFoundError:
            return None
        _regular(before)
        opened = os.open(name, _OPEN_FILE, dir_fd=self.fd)
        try:
            held = os.fstat(opened)
            _regular(held)
            _require(condition=_file_identity(before) == _file_identity(held))
            data = os.read(opened, _CAP + 1)
            after, current = os.fstat(opened), os.stat(name, dir_fd=self.fd, follow_symlinks=False)
            _regular(after, size=len(data))
            _require(
                condition=_file_identity(before) == _file_identity(after) == _file_identity(current)
            )
            self.check()
            return data, _file_identity(after)
        finally:
            os.close(opened)

    def close(self) -> None:
        self._stack.close()


def _write_all(descriptor: int, data: bytes) -> None:
    view = memoryview(data)
    while view:
        count = os.write(descriptor, view)
        _require(condition=0 < count <= len(view))
        view = view[count:]


@dataclass(frozen=True, slots=True)
class _RecoveryLogin:
    """An actual held permit inode; DATA alone cannot authorize its removal."""

    name: str
    data: bytes
    identity: tuple[int, ...]
    descriptor: int


def _recovery_candidate(
    directories: _Directories, name: str, stack: ExitStack
) -> _RecoveryLogin | None:
    current = directories.read(name)
    if current is None:
        return None
    data, identity = current
    descriptor = os.open(name, _OPEN_FILE, dir_fd=directories.fd)
    stack.callback(os.close, descriptor)
    info = os.fstat(descriptor)
    _regular(info, size=len(data))
    _require(condition=_file_identity(info) == identity)
    candidate = _RecoveryLogin(name, data, identity, descriptor)
    _check_recovery_candidate(directories, candidate)
    return candidate


def _check_recovery_candidate(directories: _Directories, candidate: _RecoveryLogin) -> None:
    directories.check()
    before = os.fstat(candidate.descriptor)
    _regular(before, size=len(candidate.data))
    _require(condition=_file_identity(before) == candidate.identity)
    _require(condition=os.pread(candidate.descriptor, _CAP + 1, 0) == candidate.data)
    _require(condition=directories.read(candidate.name) == (candidate.data, candidate.identity))
    _require(condition=_file_identity(os.fstat(candidate.descriptor)) == candidate.identity)
    directories.check()


def _recovery_entry(
    entries: tuple[JournalEntry, ...], record_hash: object
) -> tuple[int, JournalEntry]:
    matches = [
        (index, entry) for index, entry in enumerate(entries) if entry.record_hash == record_hash
    ]
    _require(condition=len(matches) == 1)
    return matches[0]


def _recovery_provenance(
    entries: tuple[JournalEntry, ...], provider: ProviderId, document: dict[str, object]
) -> None:
    """Prove historical ownership, never present launch eligibility or readiness."""
    _require(condition=document["provider_id"] == provider.value)
    account = cast("str", document["account_id"])
    end, signin = _recovery_entry(entries, document["signin_admin_record_hash"])
    start = signin.record
    if type(start) is not BrainAdminRecord:
        raise _held()
    _require(
        condition=start.verb is AdminVerb.SIGNIN_START
        and cast("object", start.actor) == "HUMAN"
        and start.provider_id is provider
        and start.account_id == account
    )
    added_at, addition = _recovery_entry(entries, document["account_add_record_hash"])
    add = addition.record
    if not isinstance(add, (BrainAdminRecord, BrainAdminRecordV2)) or type(add) not in {
        BrainAdminRecord,
        BrainAdminRecordV2,
    }:
        raise _held()
    _require(
        condition=added_at < end
        and add.verb is AdminVerb.ACCOUNT_ADD
        and cast("object", add.actor) == "HUMAN"
        and add.provider_id is provider
        and add.account_id == account
    )
    # Evaluate the actual prefix at SIGNIN_START. A later remove/cancel/admin is
    # compatible with revocation, but cannot repair invalid original lineage.
    row = AccountBook(entries[:end]).account(provider, account)
    _require(
        condition=row is not None
        and row.removed_utc_ns is None
        and row.added_hash == addition.record_hash
    )
    # The SID's mint tip is not a permit field. Recover it only from actual
    # prior journal prefixes, crossing exclusively journal-owned rollovers.
    index = end - 1
    matches = 0
    while index >= -1:
        tip = GENESIS_HASH if index == -1 else entries[index].record_hash
        if signin_session_id_of(provider, account, tip) == document["core_signin_session_id"]:
            matches += 1
        if index == -1 or type(entries[index].record) not in {
            DayAnchorRecord,
            CheckpointRecord,
            CheckpointRecordV2,
        }:
            break
        index -= 1
    _require(condition=matches == 1)


def _status_operation(document: Mapping[str, object]) -> str:
    return canonical_sha256(
        {
            "format": "brain.post-signin-status-id.v1",
            "provider_id": document["provider_id"],
            "account_id": document["account_id"],
            "core_signin_session_id": document["core_signin_session_id"],
            "signin_admin_record_hash": document["signin_admin_record_hash"],
            "start_nonce": document["start_nonce"],
        }
    )


def _status_document(data: bytes) -> dict[str, object]:
    value: object = json.loads(data)
    _require(condition=type(value) is dict)
    row = cast("dict[str, object]", value)
    _require(
        condition=set(row) == _STATUS_FIELDS
        and _canonical(row) + b"\n" == data
        and row["format"] == "brain.account-status-context.v1"
        and row["purpose"] == "POST_SIGNIN_STATUS"
    )
    # Reuse the exact existing lineage/type/window grammar, without treating
    # the old LOGIN window as a new execution permission.
    lineage = {name: row[name] for name in _LOGIN_FIELDS}
    lineage["format"] = "brain.account-login-context.v1"
    _login_document(_canonical(lineage) + b"\n")
    _require(condition=row["operation_id"] == _status_operation(row))
    return row


def _status_provenance(
    entries: tuple[JournalEntry, ...], provider: ProviderId, document: dict[str, object]
) -> None:
    _recovery_provenance(entries, provider, document)
    account = cast("str", document["account_id"])
    row = AccountBook(entries).account(provider, account)
    _require(
        condition=row is not None
        and row.removed_utc_ns is None
        and row.added_hash == document["account_add_record_hash"]
    )
    index, _entry = _recovery_entry(entries, document["signin_admin_record_hash"])
    for entry in entries[index + 1 :]:
        record = entry.record
        if type(record) not in {BrainAdminRecord, BrainAdminRecordV2}:
            continue
        if not isinstance(record, (BrainAdminRecord, BrainAdminRecordV2)):
            raise _held()
        if record.provider_id is not provider:
            continue
        _require(
            condition=record.verb
            not in {AdminVerb.SIGNIN_START, AdminVerb.ACCOUNT_ACTIVATE, AdminVerb.PROVIDER_DISABLE}
            and not (
                record.account_id == account
                and record.verb
                in {AdminVerb.SIGNIN_CANCEL, AdminVerb.ACCOUNT_SIGNOUT, AdminVerb.ACCOUNT_REMOVE}
            )
        )


def _remove_status(directories: _Directories, candidate: _RecoveryLogin) -> None:
    """Serialized Core owner, exact held inode; never an atomic conditional unlink claim."""
    _check_recovery_candidate(directories, candidate)
    before = os.fstat(candidate.descriptor)
    os.unlink(candidate.name, dir_fd=directories.fd)
    os.fsync(directories.fd)
    directories.check()
    after = os.fstat(candidate.descriptor)
    _require(
        condition=after.st_nlink == 0
        and _directory_identity(after) == _directory_identity(before)
        and (after.st_size, after.st_mtime_ns) == (before.st_size, before.st_mtime_ns)
        and os.pread(candidate.descriptor, _CAP + 1, 0) == candidate.data
        and _file_identity(os.fstat(candidate.descriptor)) == _file_identity(after)
        and directories.read(candidate.name) is None
    )


def _current_status_operation(row: Mapping[str, object]) -> CurrentStatusOperationData:
    _require(condition=type(row["provider_id"]) is str)
    operation = CurrentStatusOperationData(
        purpose=cast("str", row["purpose"]),
        provider=ProviderId(cast("str", row["provider_id"])),
        account_id=cast("str", row["account_id"]),
        account_add_record_hash=cast("str", row["account_add_record_hash"]),
        activation_record_hash=cast("str", row["activation_record_hash"]),
        context_generation=cast("int", row["context_generation"]),
        start_nonce=cast("str", row["start_nonce"]),
        boot_id=cast("str", row["boot_id"]),
        time_namespace=cast("str", row["time_namespace"]),
        stable_installation_sha256=cast("str", row["stable_installation_sha256"]),
    )
    current_status_operation_id_of(operation)
    return operation


def _current_status_document(data: bytes) -> dict[str, object]:
    value: object = json.loads(data)
    _require(condition=type(value) is dict)
    row = cast("dict[str, object]", value)
    _require(
        condition=set(row) == _CURRENT_STATUS_FIELDS
        and _canonical(row) + b"\n" == data
        and row["format"] == "brain.account-current-status-context.v1"
        and row["purpose"] in ("STARTUP", "VERIFIED_VERSION")
    )
    operation = _current_status_operation(row)
    issued, expires = row["issued_mono_ns"], row["expires_mono_ns"]
    _require(
        condition=type(row["runner_uid"]) is int
        and row["runner_uid"] == UID_OF[operation.provider] + 30
        and type(issued) is int
        and type(expires) is int
        and 0 <= issued < expires <= _MAX
        and expires - issued <= _LIFETIME_NS
        and row["operation_id"] == current_status_operation_id_of(operation)
        and type(row["observed_installation_sha256"]) is str
        and _SHA.fullmatch(row["observed_installation_sha256"]) is not None
    )
    return row


def _current_status_recovery_provenance(
    entries: tuple[JournalEntry, ...], provider: ProviderId, row: Mapping[str, object]
) -> None:
    operation = _current_status_operation(row)
    _require(condition=operation.provider is provider)
    book = AccountBook(entries)
    account = book.account(provider, operation.account_id)
    _require(
        condition=account is not None and account.added_hash == operation.account_add_record_hash
    )
    _require(
        condition=any(
            (activation.account_id, activation.record_hash, activation.generation)
            == (
                operation.account_id,
                operation.activation_record_hash,
                operation.context_generation,
            )
            for activation in book.activations(provider)
        )
    )


def _current_status_provenance(
    entries: tuple[JournalEntry, ...], operation: CurrentStatusOperationData, now: int
) -> None:
    current_status_operation_id_of(operation)
    _require(condition=type(now) is int and 0 <= now <= _MAX)
    book = AccountBook(entries)
    account = book.account(operation.provider, operation.account_id)
    active = book.current(operation.provider, now)
    _require(
        condition=account is not None
        and account.removed_utc_ns is None
        and account.added_hash == operation.account_add_record_hash
        and active is not None
        and (active.account_id, active.record_hash, active.generation)
        == (operation.account_id, operation.activation_record_hash, operation.context_generation)
    )


def _recovery_status_provenance(
    entries: tuple[JournalEntry, ...], provider: ProviderId, data: bytes
) -> None:
    marker: object = json.loads(data)
    if type(marker) is dict and marker.get("format") == "brain.account-current-status-context.v1":
        _current_status_recovery_provenance(entries, provider, _current_status_document(data))
    else:
        _recovery_provenance(entries, provider, _status_document(data))


class AccountContextPublisher:
    """Actual fixed-file publisher; journal lineage is checked before every effect."""

    def __init__(
        self, journal: BrainJournal, clock: Clock, identity: ContextIdentityReader
    ) -> None:
        _require(condition=type(journal) is BrainJournal and callable(identity.measure))
        self.journal, self.clock, self._identity = journal, clock, identity
        self._sequence = 0
        self._failed = False

    def _entries(self) -> tuple[JournalEntry, ...]:
        _require(condition=not self._failed)
        return tuple(read_entry(entry.line()) for entry in self.journal.replay())

    def recover_logins(self) -> None:
        """Revoke proven old permits before a fresh factory admits administration.

        The exclusive journal owner must already be open. This does not restore
        a sign-in, send a control, clean an old CLI or grant launch authority.
        Historical boot/expiry and later legitimate admin records are therefore
        not present-eligibility checks. Unknown filenames and private temporary
        files are never adopted or removed.
        """
        try:
            _require(condition=self._sequence == 0 and not self._failed)
            entries = self._entries()
            with ExitStack() as stack:
                directories = _Directories("login")
                stack.callback(directories.close)
                candidates: dict[str, _RecoveryLogin | None] = {}
                for provider in _RECOVERY_PROVIDERS:
                    name = f"{provider.value}.json"
                    candidate = _recovery_candidate(directories, name, stack)
                    if candidate is not None:
                        _recovery_provenance(entries, provider, _login_document(candidate.data))
                    candidates[name] = candidate
                # All fixed candidates must have valid native custody and real
                # journal provenance before the first unlink has any effect.
                for name, candidate in candidates.items():
                    if candidate is None:
                        _require(condition=directories.read(name) is None)
                    else:
                        _check_recovery_candidate(directories, candidate)
                _require(condition=self._entries() == entries)
                for candidate in candidates.values():
                    if candidate is None:
                        continue
                    _check_recovery_candidate(directories, candidate)
                    os.unlink(candidate.name, dir_fd=directories.fd)
                    os.fsync(directories.fd)
                    directories.check()
                    _require(condition=os.fstat(candidate.descriptor).st_nlink == 0)
                    _require(condition=directories.read(candidate.name) is None)
                _require(condition=self._entries() == entries)
                for name in candidates:
                    _require(condition=directories.read(name) is None)
                directories.check()
        except (OSError, ValueError, RuntimeError, TypeError, KeyError):
            self._failed = True
            raise _held() from None

    def _window(self, issued_utc_ns: int, deadline_utc_ns: int | None) -> tuple[int, int]:
        before = self.clock.monotonic_ns()
        now = self.clock.now_utc_ns()
        after = self.clock.monotonic_ns()
        _require(
            condition=all(
                type(value) is int and 0 <= value <= _MAX for value in (before, now, after)
            )
            and before <= after
            and type(issued_utc_ns) is int
            and 0 <= issued_utc_ns <= now
        )
        deadline = issued_utc_ns + _LIFETIME_NS
        if deadline_utc_ns is not None:
            _require(condition=type(deadline_utc_ns) is int and 0 <= deadline_utc_ns <= _MAX)
            deadline = min(deadline, deadline_utc_ns)
        expires = before + deadline - now
        _require(condition=after < expires <= _MAX)
        return after, expires

    def _measured(self) -> ContextIdentity:
        identity = self._identity.measure()
        _require(condition=type(identity) is ContextIdentity)
        identity.__post_init__()
        return identity

    def publish_post_signin_status(
        self, runner: Session, core_signin_session_id: str, *, deadline_utc_ns: int | None = None
    ) -> StatusIntent:
        """Current Runtime VERIFYING owns this call; no transport or completion follows here."""
        try:
            _require(condition=type(runner) is Session)
            entries = self._entries()
            with ExitStack() as stack:
                login = _Directories("login")
                stack.callback(login.close)
                candidate = _recovery_candidate(login, f"{runner.provider_id.value}.json", stack)
                _require(condition=candidate is not None)
                if candidate is None:
                    raise _held()
                document = _login_document(candidate.data)
                _require(
                    condition=document["core_signin_session_id"] == core_signin_session_id
                    and document["provider_id"] == runner.provider_id.value
                    and runner.peer_uid == UID_OF[runner.provider_id] + 30
                    and runner.hello.provider_id is runner.provider_id
                    and document["start_nonce"] == runner.hello.start_nonce
                )
                _status_provenance(entries, runner.provider_id, document)
                measured = self._measured()
                _require(
                    condition=(document["boot_id"], document["time_namespace"])
                    == (measured.boot_id, measured.time_namespace)
                )
                # Fresh VERIFYING time, not SIGNIN_START's old staging deadline.
                issued, expires = self._window(self.clock.now_utc_ns(), deadline_utc_ns)
                document.update(
                    format="brain.account-status-context.v1",
                    purpose="POST_SIGNIN_STATUS",
                    issued_mono_ns=issued,
                    expires_mono_ns=expires,
                )
                document["operation_id"] = _status_operation(document)
                raw = _canonical(document) + b"\n"
                _status_document(raw)
                intent = StatusIntent(
                    runner.provider_id,
                    cast("str", document["account_id"]),
                    core_signin_session_id,
                    cast("str", document["operation_id"]),
                    f"status/{runner.provider_id.value}.json",
                    hashlib.sha256(raw).hexdigest(),
                    runner.hello.start_nonce,
                    issued,
                    expires,
                )
                _check_recovery_candidate(login, candidate)
                _require(condition=self._entries() == entries)
                result = self._publish("status", f"{runner.provider_id.value}.json", document)
                _require(
                    condition=(result.context_ref, result.context_sha256)
                    == (intent.context_ref, intent.context_sha256)
                )
                # Runtime retains this exact returned binding before its final
                # current-session/installation/check_status fence and compensation.
                return intent
        except (OSError, ValueError, RuntimeError):
            if self._failed:
                raise StatusContextIOError from None
            raise _held() from None

    def check_status(self, intent: StatusIntent) -> None:
        """Read actual protected bytes and current lineage; cached DATA is insufficient."""
        try:
            _require(condition=type(intent) is StatusIntent)
            intent.__post_init__()
            before = self._measured()
            with ExitStack() as stack:
                status = _Directories("status")
                stack.callback(status.close)
                candidate = _recovery_candidate(status, f"{intent.provider_id.value}.json", stack)
                _require(condition=candidate is not None)
                if candidate is None:
                    raise _held()
                row = _status_document(candidate.data)
                _require(
                    condition=hashlib.sha256(candidate.data).hexdigest() == intent.context_sha256
                    and row["provider_id"] == intent.provider_id.value
                    and row["account_id"] == intent.account_id
                    and row["core_signin_session_id"] == intent.session_id
                    and row["operation_id"] == intent.operation_id
                    and row["start_nonce"] == intent.start_nonce
                    and (row["issued_mono_ns"], row["expires_mono_ns"])
                    == (intent.issued_mono_ns, intent.expires_mono_ns)
                    and (row["boot_id"], row["time_namespace"])
                    == (before.boot_id, before.time_namespace)
                    and intent.issued_mono_ns <= self.clock.monotonic_ns() < intent.expires_mono_ns
                )
                _status_provenance(self._entries(), intent.provider_id, row)
                login = _Directories("login")
                stack.callback(login.close)
                previous = _recovery_candidate(login, f"{intent.provider_id.value}.json", stack)
                _require(condition=previous is not None)
                if previous is None:
                    raise _held()
                old = _login_document(previous.data)
                _require(
                    condition=all(
                        old[name] == row[name]
                        for name in _LOGIN_FIELDS - {"format", "issued_mono_ns", "expires_mono_ns"}
                    )
                )
                _check_recovery_candidate(login, previous)
                _check_recovery_candidate(status, candidate)
                _require(condition=self._measured() == before)
                _require(condition=self.clock.monotonic_ns() < intent.expires_mono_ns)
        except (OSError, ValueError, RuntimeError, KeyError, TypeError):
            raise _held() from None

    def retire_status(
        self, provider: ProviderId, session_id: str, operation_id: str, context_sha256: str
    ) -> None:
        """Exact cleanup is available even when a failed publication latched this owner."""
        try:
            _require(condition=type(provider) is ProviderId)
            for value, pattern in (
                (session_id, _SESSION),
                (operation_id, _SHA),
                (context_sha256, _SHA),
            ):
                _require(condition=type(value) is str and pattern.fullmatch(value) is not None)
            with ExitStack() as stack:
                directories = _Directories("status")
                stack.callback(directories.close)
                candidate = _recovery_candidate(directories, f"{provider.value}.json", stack)
                if candidate is None:
                    return
                document = _status_document(candidate.data)
                _require(
                    condition=document["provider_id"] == provider.value
                    and document["core_signin_session_id"] == session_id
                    and document["operation_id"] == operation_id
                    and hashlib.sha256(candidate.data).hexdigest() == context_sha256
                )
                _remove_status(directories, candidate)
        except (OSError, ValueError, RuntimeError, KeyError, TypeError):
            self._failed = True
            raise StatusContextIOError from None

    def recover_statuses(self) -> None:
        """Fresh exclusive Journal owner revokes proven old permits, never resumes them."""
        try:
            _require(condition=self._sequence == 0 and not self._failed)
            entries = self._entries()
            with ExitStack() as stack:
                directories = _Directories("status")
                stack.callback(directories.close)
                candidates: dict[str, _RecoveryLogin | None] = {}
                for provider in _RECOVERY_PROVIDERS:
                    name = f"{provider.value}.json"
                    candidate = _recovery_candidate(directories, name, stack)
                    if candidate is not None:
                        _recovery_status_provenance(entries, provider, candidate.data)
                    candidates[name] = candidate
                for name, candidate in candidates.items():
                    if candidate is None:
                        _require(condition=directories.read(name) is None)
                    else:
                        _check_recovery_candidate(directories, candidate)
                _require(condition=self._entries() == entries)
                for candidate in candidates.values():
                    if candidate is not None:
                        _remove_status(directories, candidate)
                _require(condition=self._entries() == entries)
                for provider in _RECOVERY_PROVIDERS:
                    _require(condition=directories.read(f"{provider.value}.json") is None)
                directories.check()
        except (OSError, ValueError, RuntimeError, KeyError, TypeError):
            self._failed = True
            raise StatusContextIOError from None

    def _publication_clock(self, value: dict[str, object], previous: int | None) -> int | None:
        current = self.clock.monotonic_ns()
        _require(
            condition=current < cast("int", value["expires_mono_ns"])
            and (previous is None or current >= previous)
        )
        return None if previous is None else current

    def _publish(self, category: str, name: str, value: dict[str, object]) -> PublishedContext:
        body = call_export_bytes(value) if category == "calls" else _canonical(value) + b"\n"
        _require(condition=0 < len(body) <= _CAP and not self._failed)
        identity = self._measured()
        previous = cast("int", value["issued_mono_ns"]) if category == "operations" else None
        _require(
            condition=(identity.boot_id, identity.time_namespace)
            == (value["boot_id"], value["time_namespace"])
        )
        directories = _Directories(category)
        opened: int | None = None
        temporary: str | None = None
        owned: tuple[int, int] | None = None
        try:
            _require(condition=directories.read(name) is None)
            self._sequence += 1
            temporary = (
                f".account.{os.getpid()}.{self._sequence}.{os.urandom(_TEMP_NONCE_BYTES).hex()}"
            )
            opened = os.open(temporary, _NEW, _TEMP_MODE, dir_fd=directories.fd)
            info = os.fstat(opened)
            owned = info.st_dev, info.st_ino
            _require(
                condition=stat.S_ISREG(info.st_mode)
                and info.st_nlink == 1
                and (info.st_uid, info.st_gid) == (_CORE_UID, _CORE_UID)
            )
            _write_all(opened, body)
            os.fchmod(opened, _FILE_MODE)
            os.fsync(opened)
            directories.check()
            _require(condition=self._measured() == identity)
            previous = self._publication_clock(value, previous)
            _rename_new(directories.fd, temporary, name)
            temporary = None
            os.fsync(directories.fd)
            _require(condition=directories.read(name) == (body, _file_identity(os.fstat(opened))))
            _require(condition=self._measured() == identity)
            previous = self._publication_clock(value, previous)
            return PublishedContext(f"{category}/{name}", hashlib.sha256(body).hexdigest())
        except (OSError, ValueError, RuntimeError):
            self._failed = True
            raise _held() from None
        finally:
            if opened is not None:
                os.close(opened)
            if temporary is not None and owned is not None:
                try:
                    info = os.stat(temporary, dir_fd=directories.fd, follow_symlinks=False)
                    if (info.st_dev, info.st_ino) == owned:
                        os.unlink(temporary, dir_fd=directories.fd)
                except FileNotFoundError:
                    pass
            directories.close()

    def publish_account_operation_context(self, value: dict[str, object]) -> PublishedContext:
        """Actual journal-owned operation context; category must already be provisioned."""
        from trader_domain.brain_records import AccountOperationRecordV1  # noqa: PLC0415
        from trader_domain.brain_wire import AccountOperationContextV1  # noqa: PLC0415

        AccountOperationContextV1.model_validate_json(_canonical(value))
        entries = self._entries()
        intent = next(
            (entry for entry in entries if entry.record_hash == value.get("intent_record_hash")),
            None,
        )
        _require(condition=intent is not None and type(intent.record) is AccountOperationRecordV1)
        if intent is None or not isinstance(intent.record, AccountOperationRecordV1):
            raise _held()
        record = intent.record
        _require(
            condition=record.stage == "INTENT"
            and all(
                value.get(name) == getattr(record, name)
                for name in (
                    "provider_id",
                    "account_id",
                    "request_id",
                    "purpose",
                    "operation_id",
                    "admin_record_hash",
                    "account_add_record_hash",
                )
            )
        )
        name = f"context.{record.provider_id.value}.{record.operation_id}.json"
        return self._publish("operations", name, value)

    def check_operation_context(self, value: dict[str, object], digest: str) -> None:
        directories = _Directories("operations")
        try:
            name = f"context.{value['provider_id']}.{value['operation_id']}.json"
            found = directories.read(name)
            raw = _canonical(value) + b"\n"
            _require(
                condition=found is not None
                and found[0] == raw
                and hashlib.sha256(raw).hexdigest() == digest
            )
        finally:
            directories.close()

    def read_operation_current(self, provider: ProviderId, account: str) -> bytes | None:
        """Retained protected bytes only, never a caller-supplied ready flag."""
        from trader_domain.brain_wire import SignOut  # noqa: PLC0415

        _require(condition=type(provider) is ProviderId)
        SignOut.model_validate({"account_id": account}, strict=True)
        directories = _Directories("operations")
        try:
            found = directories.read(f"current.{provider.value}.{account}.json")
            return None if found is None else found[0]
        finally:
            directories.close()

    def retire_operation(
        self, request: AccountOperationRequestV1, *, expected: bytes | None
    ) -> None:
        """Remove only this journal-owned operation's native permits, even after IO failure.

        Revocation is not a claimed journal stage. Context removal precedes current removal;
        every completed unlink is directory-fsynced and tied to a held guarded inode.
        """
        from trader_domain.brain_records import AccountOperationRecordV1  # noqa: PLC0415
        from trader_domain.brain_wire import AccountOperationRequestV1  # noqa: PLC0415

        _require(condition=type(request) is AccountOperationRequestV1)
        request = AccountOperationRequestV1.model_validate_json(request.model_dump_json())
        _require(condition=type(self.journal) is BrainJournal)
        entries = tuple(read_entry(entry.line()) for entry in self.journal.replay())
        publication = next(
            (entry for entry in entries if entry.record_hash == request.publication_record_hash),
            None,
        )
        _require(
            condition=publication is not None
            and type(publication.record) is AccountOperationRecordV1
            and publication.record.stage == "PUBLISHED"
            and publication.record.operation_id == request.operation_id
            and publication.record.context_sha256 == request.context_sha256
            and publication.record.previous_operation_record_hash == request.intent_record_hash
        )
        if publication is None or not isinstance(publication.record, AccountOperationRecordV1):
            raise _held()
        _require(
            condition=all(
                getattr(publication.record, key) == getattr(request, key)
                for key in (
                    "provider_id",
                    "account_id",
                    "purpose",
                    "request_id",
                    "operation_id",
                    "admin_record_hash",
                    "start_nonce",
                )
            )
        )
        with ExitStack() as stack:
            directories = _Directories("operations")
            stack.callback(directories.close)
            fcntl.flock(directories.fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            context_name = f"context.{request.provider_id.value}.{request.operation_id}.json"
            context = _recovery_candidate(directories, context_name, stack)
            if context is not None:
                _require(
                    condition=hashlib.sha256(context.data).hexdigest() == request.context_sha256
                )
                # Generic held-inode unlink mechanics; no STATUS purpose or permit is used.
                _remove_status(directories, context)
            current_name = f"current.{request.provider_id.value}.{request.account_id}.json"
            current = _recovery_candidate(directories, current_name, stack)
            if current is not None:
                value = cast("dict[str, object]", json.loads(current.data))
                _require(condition=_canonical(value) + b"\n" == current.data)
                actual = AccountOperationRequestV1.model_validate_json(
                    _canonical(cast("dict[str, object]", value["request"]))
                )
                if actual == request:
                    _require(condition=expected is not None and current.data == expected)
                    _remove_status(directories, current)
                # A different current operation is never overwritten or removed.
            os.fsync(directories.fd)
            _require(condition=directories.read(context_name) is None)

    def check_operation_retired(self, request: AccountOperationRequestV1) -> None:
        """Native absence proof only; never authorizes a RUN or an effect."""
        from trader_domain.brain_wire import AccountOperationRequestV1  # noqa: PLC0415

        _require(condition=type(request) is AccountOperationRequestV1)
        directories = _Directories("operations")
        try:
            fcntl.flock(directories.fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            _require(
                condition=directories.read(
                    f"context.{request.provider_id.value}.{request.operation_id}.json"
                )
                is None
            )
            current = directories.read(
                f"current.{request.provider_id.value}.{request.account_id}.json"
            )
            if current is not None:
                value = cast("dict[str, object]", json.loads(current[0]))
                _require(condition=_canonical(value) + b"\n" == current[0])
                actual = AccountOperationRequestV1.model_validate_json(
                    _canonical(cast("dict[str, object]", value["request"]))
                )
                _require(condition=actual != request or value.get("stage") == "TERMINAL")
            os.fsync(directories.fd)
            directories.check()
        finally:
            directories.close()

    def publish_operation_current(  # noqa: PLR0912, PLR0915 -- Full journal/context/native publication and unconditional FD cleanup.
        self, value: dict[str, object], *, expected: bytes | None
    ) -> bytes:
        """Durable journal stage FIRST, guarded atomic witness replacement SECOND."""
        from trader_domain.brain_records import AccountOperationRecordV1  # noqa: PLC0415

        entries = self._entries()
        _require(
            condition=set(value)
            == {
                "format",
                "request",
                "account_add_record_hash",
                "context_sha256",
                "publication_record_hash",
                "core_dispatch_claim_sha256",
                "stage",
                "boot_id",
                "time_namespace",
                "issued_mono_ns",
                "expires_mono_ns",
                "budget_policy_sha256",
                "installation_sha256",
            }
            and value["format"] == "brain.account-operation.current-witness.v1"
        )
        request = value["request"]
        _require(condition=type(request) is dict)
        from trader_domain.brain_wire import AccountOperationRequestV1  # noqa: PLC0415

        native_request = AccountOperationRequestV1.model_validate_json(
            _canonical(cast("dict[str, object]", request))
        )
        provider, account = native_request.provider_id, native_request.account_id
        publication = next(
            (
                entry
                for entry in entries
                if entry.record_hash == native_request.publication_record_hash
            ),
            None,
        )
        intent = next(
            (entry for entry in entries if entry.record_hash == native_request.intent_record_hash),
            None,
        )
        _require(condition=publication is not None and intent is not None)
        if publication is None or intent is None:
            raise _held()
        _require(
            condition=type(publication.record) is AccountOperationRecordV1
            and type(intent.record) is AccountOperationRecordV1
        )
        if not isinstance(publication.record, AccountOperationRecordV1) or not isinstance(
            intent.record, AccountOperationRecordV1
        ):
            raise _held()
        _require(
            condition=publication.record.stage == "PUBLISHED"
            and intent.record.stage == "INTENT"
            and publication.record.previous_operation_record_hash == intent.record_hash
            and entries.index(intent) < entries.index(publication)
            and publication.record.context_sha256 == native_request.context_sha256
            and publication.record.start_nonce == native_request.start_nonce
            and publication.record.budget_policy_sha256 == value["budget_policy_sha256"]
            and publication.record.installation_sha256 == value["installation_sha256"]
        )
        for record in (intent.record, publication.record):
            _require(
                condition=all(
                    getattr(record, key) == getattr(native_request, key)
                    for key in (
                        "provider_id",
                        "account_id",
                        "request_id",
                        "purpose",
                        "operation_id",
                        "admin_record_hash",
                    )
                )
            )
        stage_hash = value["core_dispatch_claim_sha256"] or value["publication_record_hash"]
        stage = next((entry for entry in entries if entry.record_hash == stage_hash), None)
        _require(condition=stage is not None and type(stage.record) is AccountOperationRecordV1)
        if stage is None or not isinstance(stage.record, AccountOperationRecordV1):
            raise _held()
        _require(condition=stage.record.operation_id == native_request.operation_id)
        if value["core_dispatch_claim_sha256"] is not None:
            _require(
                condition=stage.record.stage == "DISPATCH_CLAIMED"
                and stage.record.request == native_request
                and entries.index(publication) < entries.index(stage)
            )
        # Retirement witnesses are backed by the newest durable operation record,
        # not an old claim's ACTIVE stage.
        related = [
            entry
            for entry in entries
            if isinstance(entry.record, AccountOperationRecordV1)
            and entry.record.operation_id == stage.record.operation_id
        ]
        _require(
            condition=bool(related)
            and cast("AccountOperationRecordV1", related[-1].record).stage == value["stage"]
        )
        raw = _canonical(value) + b"\n"
        _require(condition=0 < len(raw) <= _CAP)
        name = f"current.{provider.value}.{account}.json"
        directories = _Directories("operations")
        temporary: str | None = None
        opened: int | None = None
        owned: tuple[int, int] | None = None
        try:
            fcntl.flock(directories.fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            found_context = directories.read(
                f"context.{provider.value}.{native_request.operation_id}.json"
            )
            _require(condition=found_context is not None)
            if found_context is None:
                raise _held()
            context_raw = found_context[0]
            context = cast("dict[str, object]", json.loads(context_raw))
            _require(
                condition=_canonical(context) + b"\n" == context_raw
                and hashlib.sha256(context_raw).hexdigest() == native_request.context_sha256
            )
            _require(
                condition=all(
                    value[key] == context[key]
                    for key in (
                        "account_add_record_hash",
                        "boot_id",
                        "time_namespace",
                        "issued_mono_ns",
                        "expires_mono_ns",
                        "budget_policy_sha256",
                        "installation_sha256",
                    )
                )
            )
            _require(
                condition=all(
                    getattr(native_request, key) == context[key]
                    for key in (
                        "provider_id",
                        "account_id",
                        "request_id",
                        "purpose",
                        "operation_id",
                        "admin_record_hash",
                        "intent_record_hash",
                        "start_nonce",
                        "boot_id",
                        "time_namespace",
                        "issued_mono_ns",
                        "expires_mono_ns",
                    )
                )
            )
            previous = directories.read(name)
            _require(condition=(None if previous is None else previous[0]) == expected)
            temporary = f".operation.{os.getpid()}.{os.urandom(_TEMP_NONCE_BYTES).hex()}"
            opened = os.open(temporary, _NEW, _TEMP_MODE, dir_fd=directories.fd)
            info = os.fstat(opened)
            owned = info.st_dev, info.st_ino
            _require(
                condition=stat.S_ISREG(info.st_mode)
                and info.st_nlink == 1
                and (info.st_uid, info.st_gid) == (_CORE_UID, _CORE_UID)
            )
            _write_all(opened, raw)
            os.fchmod(opened, _FILE_MODE)
            os.fsync(opened)
            directories.check()
            _require(condition=directories.read(name) == previous)
            os.replace(temporary, name, src_dir_fd=directories.fd, dst_dir_fd=directories.fd)
            temporary = None
            os.fsync(directories.fd)
            _require(condition=directories.read(name) == (raw, _file_identity(os.fstat(opened))))
        except (OSError, ValueError, RuntimeError):
            self._failed = True
            raise _held() from None
        else:
            return raw
        finally:
            try:
                if opened is not None:
                    os.close(opened)
            finally:
                try:
                    if temporary is not None and owned is not None:
                        with suppress(FileNotFoundError):
                            current = os.stat(
                                temporary, dir_fd=directories.fd, follow_symlinks=False
                            )
                            if (current.st_dev, current.st_ino) == owned:
                                os.unlink(temporary, dir_fd=directories.fd)
                finally:
                    directories.close()

    def publish_invocation(  # noqa: C901, PLR0912 -- Same original publisher with one closed ARMING export; custody/window checks remain distinct.
        self, frame: NativeBrainInvocation, dispatch: JournalEntry, invocation: JournalEntry
    ) -> InvocationPublication:
        """Called only after actual AiInvocationRecord append/fsync, before transport."""
        try:
            frame = native_invocation(frame)
            body = raw_call_bytes(frame)
            entries = self._entries()
            _require(condition=type(dispatch) is JournalEntry and type(invocation) is JournalEntry)
            _require(condition=dispatch in entries and invocation in entries)
            debit, record = dispatch.record, invocation.record
            if (
                type(debit) is not AiDispatchRecord
                and type(debit) is not AiDispatchRecordV2
                and type(debit) is not AiDispatchRecordV3
                and type(debit) is not AiDispatchRecordV4
            ) or not isinstance(
                record, (AiInvocationRecord, AiInvocationRecordV3, AiInvocationRecordV4)
            ):
                raise _held()
            _require(
                condition=(type(frame), type(record))
                in (
                    (BrainInvocationV1, AiInvocationRecord),
                    (BrainInvocationV2, AiInvocationRecordV3),
                    (WorkInvocationV2, AiInvocationRecordV4),
                )
            )
            if isinstance(record, AiInvocationRecordV3 | AiInvocationRecordV4):
                _require(condition=record.context.expected_charter_sha256 == debit.charter_sha256)
            context, native = frame.context, frame.request
            _require(
                condition=entries.index(dispatch) < entries.index(invocation)
                and record.context == context
                and record.request_id == debit.request_id == native.request_id
                and context.dispatch_record_hash == dispatch.record_hash
                and context.request_sha256 == request_sha256(native)
                and (debit.provider_id, debit.account_id, debit.model_id, debit.role, debit.purpose)
                == (
                    context.provider_id,
                    native.account_id,
                    native.model_id,
                    native.role,
                    native.purpose,
                )
                and (
                    debit.cycle_id,
                    debit.episode_id,
                    debit.output_schema_id,
                    debit.pack_sha256,
                    debit.pack_ref,
                    debit.deadline_utc_ns,
                    debit.prompt_sha256,
                )
                == (
                    native.cycle_id,
                    context.episode_id,
                    native.output_schema_id,
                    native.pack_sha256,
                    native.pack_ref,
                    native.deadline_utc_ns,
                    canonical_sha256((native.system_text, native.user_text)),
                )
            )
            _require(
                condition=(debit.scope if isinstance(debit, AiDispatchRecordV2) else None)
                == (native.scope if isinstance(native, ManagementCallRequest) else None)
            )
            horizon = None
            if isinstance(native, ManagementCallRequest):
                originals = [
                    entry for entry in entries if entry.record_hash == context.scope_record_hash
                ]
                _require(condition=len(originals) == 1)
                original = originals[0].record
                if not isinstance(original, ManagementReviewRecord):
                    raise _held()
                _require(
                    condition=entries.index(originals[0]) < entries.index(dispatch)
                    and original.scope == native.scope
                    and original.request_id == native.request_id
                    and original.request_sha256 == context.request_sha256
                )
                if isinstance(original, ManagementReviewRecordV2):
                    horizon = original.operation_horizon
            work_fields: dict[str, object] = {}
            coordinator_fields: dict[str, object] = {}
            arming_fields: dict[str, object] = {}
            if isinstance(frame, WorkInvocationV2):
                issued, expires, identity, work_fields = self._work_export_context(
                    frame, dispatch, invocation, entries
                )
            elif (
                isinstance(frame, BrainInvocationV2)
                and frame.context.coordinator_declared_record_hash is not None
            ):
                issued, expires, identity, coordinator_fields = self._coordinator_export_context(
                    frame, dispatch, invocation, entries
                )
            elif isinstance(debit, AiDispatchRecordV3):
                issued, expires, identity = self._ordinary_export_context(
                    frame, dispatch, invocation, entries
                )
            elif horizon is None:
                issued, expires = self._window(context.issued_utc_ns, context.deadline_utc_ns)
                identity = self._measured()
            else:
                issued, expires, identity = self._management_window(horizon)
            if (
                isinstance(frame, BrainInvocationV2)
                and frame.context.arming_operation_record_hash is not None
            ):
                if not isinstance(debit, AiDispatchRecordV3):
                    raise _held()
                arming_fields = {
                    "arming_operation_record_hash": frame.context.arming_operation_record_hash,
                    "planned_record_hash": debit.planned_record_hash,
                    "request_id": native.request_id,
                }
            digest = hashlib.sha256(body).hexdigest()
            if horizon is not None or isinstance(native, WorkCallRequestV2):
                _require(
                    condition=isinstance(record, AiInvocationRecordV3 | AiInvocationRecordV4)
                    and record.call_payload_sha256 == digest
                )
            published = self._publish(
                "calls",
                f"{context.call_id}.{digest}.json",
                {
                    "format": "brain.account-arming-call-context.v1"
                    if arming_fields
                    else "brain.account-work-call-context.v1"
                    if work_fields
                    else "brain.account-coordinator-call-context.v1"
                    if coordinator_fields
                    else "brain.account-call-context.v1",
                    **work_fields,
                    **coordinator_fields,
                    **arming_fields,
                    "call_id": context.call_id,
                    "call_payload_sha256": digest,
                    "provider_id": context.provider_id.value,
                    "runner_uid": context.runner_uid,
                    "account_id": native.account_id,
                    "kind": context.kind.value,
                    "model": native.model_id,
                    "episode_id": context.episode_id,
                    "boot_id": identity.boot_id,
                    "time_namespace": identity.time_namespace,
                    "issued_mono_ns": issued,
                    "expires_mono_ns": expires,
                    "start_nonce": context.start_nonce,
                    "request_sha256": context.request_sha256,
                    "dispatch_record_hash": dispatch.record_hash,
                    "invocation_record_hash": invocation.record_hash,
                },
            )
            return InvocationPublication(
                context_ref=published.context_ref,
                context_sha256=published.context_sha256,
                call_payload_sha256=digest,
                dispatch_record_hash=dispatch.record_hash,
                invocation_record_hash=invocation.record_hash,
                issued_mono_ns=issued,
                expires_mono_ns=expires,
                boot_id=identity.boot_id,
                time_namespace=identity.time_namespace,
            )
        except (OSError, ValueError, RuntimeError):
            raise _held() from None

    def _ordinary_export_context(
        self,
        frame: NativeBrainInvocation,
        dispatch: JournalEntry,
        invocation: JournalEntry,
        entries: tuple[JournalEntry, ...],
    ) -> tuple[int, int, ContextIdentity]:
        """Limit the unchanged protected export to its actual original role cap."""
        debit, record = dispatch.record, invocation.record
        if (
            not isinstance(frame, BrainInvocationV2)
            or not isinstance(frame.request, BrainCallRequest)
            or not isinstance(debit, AiDispatchRecordV3)
            or not isinstance(record, AiInvocationRecordV3)
        ):
            raise _held()
        plans = [e for e in entries if e.record_hash == debit.planned_record_hash]
        if len(plans) != 1 or not isinstance(plans[0].record, AiCallPlannedRecord):
            raise _held()
        plan = plans[0].record
        _require(
            condition=plan.coordinator_work is None
            and plan.request == frame.request
            and (plan.provider_id, plan.episode_id, plan.symbol, plan.round_no, plan.attempt)
            == (debit.provider_id, debit.episode_id, debit.symbol, debit.round_no, debit.attempt)
            and entries.index(plans[0]) < entries.index(dispatch) < entries.index(invocation)
        )
        window = self._ordinary_scope_window(frame, plan, plans[0], entries)
        timing = assess_owned_call_timing(
            plan.original_deadline, debit.dispatched, original_window=window
        )
        origin = plan.original_deadline.origin.observation
        captured = self.capture_completion_clock()
        if (
            timing.state is not CallTimingState.IN_WINDOW
            or timing.deadline_mono_ns is None
            or origin is None
            or debit.dispatched.observation is None
            or captured is None
        ):
            raise _held()
        bracket, boot, namespace = captured
        identity = self._measured()
        cap = timing.deadline_mono_ns
        issued = bracket.monotonic_after_ns
        expires = min(cap, bracket.monotonic_before_ns + _LIFETIME_NS)
        _require(
            condition=(window.boot_id, window.time_namespace)
            == (boot, namespace)
            == (identity.boot_id, identity.time_namespace)
            and window.issued_mono_ns == origin.monotonic_ns
            and window.issued_mono_ns
            <= debit.dispatched.observation.monotonic_ns
            <= bracket.monotonic_before_ns
            <= issued
            < expires
            <= cap
            <= window.expires_mono_ns
        )
        return issued, expires, identity

    @staticmethod
    def _ordinary_scope_window(
        frame: BrainInvocationV2,
        plan: AiCallPlannedRecord,
        planned: JournalEntry,
        entries: tuple[JournalEntry, ...],
    ) -> OriginalCallWindowV1:
        """Read the same physically preceding START/opening already named by the plan."""
        if plan.arming is not None:
            operation = arming_plan_operation(entries, plan)
            opened = [e for e in entries if e.record_hash == plan.started_record_hash]
            _require(
                condition=operation is not None
                and len(opened) == 1
                and entries.index(opened[0]) < entries.index(planned)
                and frame.context.arming_operation_record_hash == plan.started_record_hash
                and frame.context.scope_record_hash == plan.started_record_hash
            )
            if operation is None:
                raise _held()
            return operation.original_call_window
        starts = [e for e in entries if e.record_hash == plan.started_record_hash]
        if len(starts) != 1 or not isinstance(starts[0].record, CycleStartedRecordV3):
            raise _held()
        start = starts[0].record
        parent = start.original_call_window
        if parent is None:
            raise _held()
        _require(
            condition=entries.index(starts[0]) < entries.index(planned)
            and (start.cycle_id, start.pack_sha256, start.pack_ref)
            == (plan.request.cycle_id, plan.request.pack_sha256, plan.request.pack_ref)
        )
        if plan.episode_id is None:
            _require(
                condition=frame.context.scope_record_hash == starts[0].record_hash
                and plan.provider_id in start.providers
                and plan.original_deadline == start.forecast_deadline
            )
            return parent
        openings = [e for e in entries if e.record_hash == plan.episode_opened_record_hash]
        if len(openings) != 1 or not isinstance(openings[0].record, EpisodeOpenedRecord):
            raise _held()
        opening = openings[0].record
        candidates = [e for e in entries if e.record_hash == opening.candidate_record_hash]
        if len(candidates) != 1 or not isinstance(candidates[0].record, CandidateRecord):
            raise _held()
        candidate = candidates[0].record
        window = opening.original_call_window
        if window is None:
            raise _held()
        _require(
            condition=entries.index(starts[0])
            < entries.index(candidates[0])
            < entries.index(openings[0])
            < entries.index(planned)
            and opening.started_record_hash == starts[0].record_hash
            and frame.context.scope_record_hash == candidates[0].record_hash
            and candidate.verdict is GateVerdict.CANDIDATE
            and (opening.cycle_id, opening.episode_id, opening.symbol, opening.pack_sha256)
            == (plan.request.cycle_id, plan.episode_id, plan.symbol, plan.request.pack_sha256)
            and (candidate.cycle_id, candidate.episode_id, candidate.symbol, candidate.pack_ref)
            == (plan.request.cycle_id, plan.episode_id, plan.symbol, plan.request.pack_ref)
            and plan.original_deadline.origin
            == opening.deadline.origin
            == start.forecast_deadline.origin
            and plan.original_deadline.deadline_exch_ms <= opening.deadline.deadline_exch_ms
            and plan.original_deadline.deadline_utc_ns <= opening.deadline.deadline_utc_ns
            and plan.provider_id
            in opening.original_routing.to_routing().chains.get(plan.request.role, ())
            and window.issued_mono_ns == parent.issued_mono_ns
            and (window.boot_id, window.time_namespace) == (parent.boot_id, parent.time_namespace)
            and window.expires_mono_ns <= parent.expires_mono_ns
        )
        return window

    def _work_export_context(
        self,
        frame: WorkInvocationV2,
        dispatch: JournalEntry,
        invocation: JournalEntry,
        entries: tuple[JournalEntry, ...],
    ) -> tuple[int, int, ContextIdentity, dict[str, object]]:
        debit, record = dispatch.record, invocation.record
        context, native = frame.context, frame.request
        if (
            not isinstance(debit, AiDispatchRecordV4)
            or not isinstance(record, AiInvocationRecordV4)
            or not isinstance(context, InvocationMetadataV2)
        ):
            raise _held()
        originals = [e for e in entries if e.record_hash == native.declaration_record_hash]
        plans = [e for e in entries if e.record_hash == debit.planned_record_hash]
        if (
            len(originals) != 1
            or not isinstance(originals[0].record, WorkDeclaredRecordV1)
            or len(plans) != 1
            or not isinstance(plans[0].record, AiCallPlannedRecordV2)
        ):
            raise _held()
        original, plan = originals[0].record, plans[0].record
        validate_dispatch_binding(original.graph, native.binding)
        window, operation = debit.call_window, original.operation_window
        identity = self._measured()
        _require(
            condition=entries.index(originals[0])
            < entries.index(plans[0])
            < entries.index(dispatch)
            and plan.request == native
            and debit.binding == native.binding
            and record.declaration_record_hash == originals[0].record_hash
            and record.planned_record_hash == plans[0].record_hash
            and record.call_window == window
            and context.work_declared_record_hash == originals[0].record_hash
            and (window.boot_id, window.time_namespace)
            == (operation.boot_id, operation.time_namespace)
            == (identity.boot_id, identity.time_namespace)
            and operation.issued_mono_ns
            <= window.issued_mono_ns
            < window.expires_mono_ns
            <= operation.expires_mono_ns
            and window.issued_mono_ns <= self.clock.monotonic_ns() < window.expires_mono_ns
        )
        issued, expires = window.issued_mono_ns, window.expires_mono_ns
        work_fields: dict[str, object] = {
            "request_id": native.request_id,
            "work_declared_record_hash": originals[0].record_hash,
            "work_id": native.binding.definition.work.work_id,
            "dispatch_binding_sha256": canonical_sha256(native.binding.model_dump(mode="python")),
            "planned_record_hash": plans[0].record_hash,
        }
        return issued, expires, identity, work_fields

    def _coordinator_export_context(
        self,
        frame: BrainInvocationV2,
        dispatch: JournalEntry,
        invocation: JournalEntry,
        entries: tuple[JournalEntry, ...],
    ) -> tuple[int, int, ContextIdentity, dict[str, object]]:
        debit, record = dispatch.record, invocation.record
        context, native = frame.context, frame.request
        if not isinstance(native, BrainCallRequest):
            raise _held()
        if not isinstance(debit, AiDispatchRecordV3) or not isinstance(
            record, AiInvocationRecordV3
        ):
            raise _held()
        plans = [e for e in entries if e.record_hash == debit.planned_record_hash]
        originals = [
            e for e in entries if e.record_hash == context.coordinator_declared_record_hash
        ]
        if (
            len(plans) != 1
            or not isinstance(plans[0].record, AiCallPlannedRecord)
            or len(originals) != 1
            or not isinstance(originals[0].record, WorkDeclaredRecordV1)
            or debit.coordinator_call_window is None
        ):
            raise _held()
        coordinator_plan, original = plans[0].record, originals[0].record
        evidence = coordinator_plan.coordinator_work
        if evidence is None:
            raise _held()
        root = next(
            i for i in original.graph.items if i.work_id == original.graph.coordinator_work_id
        )
        scope = root.definition.scope
        window, operation = debit.coordinator_call_window, original.operation_window
        identity = self._measured()
        _require(
            condition=entries.index(originals[0])
            < entries.index(plans[0])
            < entries.index(dispatch)
            and coordinator_plan.request == native
            and evidence.declaration_record_hash == originals[0].record_hash
            and evidence.coordinator_work_id == root.work_id
            and (
                debit.provider_id,
                debit.account_id,
                debit.role,
                debit.cycle_id,
                debit.episode_id,
                debit.symbol,
                debit.pack_sha256,
                debit.pack_ref,
                debit.deadline_utc_ns,
                debit.context_ref,
                debit.context_generation,
                debit.context_sha256,
            )
            == (
                scope.provider_id,
                scope.account_id,
                root.definition.role,
                scope.cycle_id,
                scope.episode_id,
                scope.symbol,
                scope.pack_sha256,
                scope.pack_ref,
                scope.deadline_utc_ns,
                scope.context_ref,
                scope.context_generation,
                scope.context_sha256,
            )
            and record.coordinator_call_window == window
            and (window.boot_id, window.time_namespace)
            == (operation.boot_id, operation.time_namespace)
            == (identity.boot_id, identity.time_namespace)
            and operation.issued_mono_ns
            <= window.issued_mono_ns
            < window.expires_mono_ns
            <= operation.expires_mono_ns
            and window.issued_mono_ns <= self.clock.monotonic_ns() < window.expires_mono_ns
        )
        issued, expires = window.issued_mono_ns, window.expires_mono_ns
        coordinator_fields: dict[str, object] = {
            "request_id": native.request_id,
            "work_declared_record_hash": originals[0].record_hash,
            "coordinator_work_id": root.work_id,
            "coordinator_material_sha256": evidence.material_sha256,
            "planned_record_hash": plans[0].record_hash,
        }
        return issued, expires, identity, coordinator_fields

    def publish_login(
        self,
        start: SignInStart,
        runner: Session,
        account_add: JournalEntry,
        signin_admin: JournalEntry,
        *,
        mint_tip: str,
        deadline_utc_ns: int | None = None,
    ) -> PublishedContext:
        """Actual journaled admin effect before signin_start queues its frame.

        mint_tip is the actual Core tip captured before its admin precheck/append,
        not an additional wire field. Only journal-owned rollover records may lie
        between that exact verified prefix and the actual sign-in admin record.
        """
        try:
            _require(condition=type(start) is SignInStart and type(runner) is Session)
            start = SignInStart.model_validate(start.model_dump(mode="python"), strict=True)
            hello = RunnerHello.model_validate(runner.hello.model_dump(mode="python"), strict=True)
            entries = self._entries()
            _require(condition=account_add in entries and signin_admin in entries)
            record = signin_admin.record
            _require(condition=type(record) is BrainAdminRecord)
            if type(record) is not BrainAdminRecord:
                raise _held()
            provider, account = runner.provider_id, start.account_id
            _require(
                condition=runner.peer_uid == UID_OF[provider] + 30
                and hello.provider_id is provider
                and record.verb is AdminVerb.SIGNIN_START
                and (record.provider_id, record.account_id) == (provider, account)
                and type(mint_tip) is str
                and _SHA.fullmatch(mint_tip) is not None
                and start.session_id == signin_session_id_of(provider, account, mint_tip)
            )
            index = (
                -1
                if mint_tip == GENESIS_HASH
                else next(
                    (n for n, entry in enumerate(entries) if entry.record_hash == mint_tip), -2
                )
            )
            end = entries.index(signin_admin)
            _require(
                condition=-1 <= index < end
                and all(
                    type(entry.record) in {DayAnchorRecord, CheckpointRecord, CheckpointRecordV2}
                    for entry in entries[index + 1 : end]
                )
            )
            row = AccountBook.of(self.journal).account(provider, account)
            _require(
                condition=row is not None
                and row.removed_utc_ns is None
                and row.added_hash == account_add.record_hash
                and entries.index(account_add) < end
                and type(account_add.record) in {BrainAdminRecord, BrainAdminRecordV2}
                and getattr(account_add.record, "verb", None) is AdminVerb.ACCOUNT_ADD
            )
            _require(
                condition=not any(
                    isinstance(entry.record, (BrainAdminRecord, BrainAdminRecordV2))
                    and entry.record.provider_id is provider
                    for entry in entries[end + 1 :]
                )
            )
            issued, expires = self._window(record.at_utc_ns, deadline_utc_ns)
            identity = self._measured()
            return self._publish(
                "login",
                f"{provider.value}.json",
                {
                    "format": "brain.account-login-context.v1",
                    "provider_id": provider.value,
                    "runner_uid": runner.peer_uid,
                    "account_id": account,
                    "core_signin_session_id": start.session_id,
                    "account_add_record_hash": account_add.record_hash,
                    "signin_admin_record_hash": signin_admin.record_hash,
                    "boot_id": identity.boot_id,
                    "time_namespace": identity.time_namespace,
                    "issued_mono_ns": issued,
                    "expires_mono_ns": expires,
                    "start_nonce": hello.start_nonce,
                },
            )
        except (OSError, ValueError, RuntimeError):
            raise _held() from None

    def retire_login(self, provider: ProviderId, core_signin_session_id: str) -> None:
        """Retire exactly this permit; never evict a different account/session."""
        _require(
            condition=type(provider) is ProviderId
            and type(core_signin_session_id) is str
            and _SESSION.fullmatch(core_signin_session_id) is not None
        )
        directories = _Directories("login")
        try:
            name = f"{provider.value}.json"
            current = directories.read(name)
            if current is None:
                return
            data, identity = current
            value = _login_document(data)
            _require(
                condition=value.get("format") == "brain.account-login-context.v1"
                and value.get("provider_id") == provider.value
                and value.get("core_signin_session_id") == core_signin_session_id
                and _canonical(value) + b"\n" == data
            )
            directories.check()
            _require(condition=directories.read(name) == (data, identity))
            os.unlink(name, dir_fd=directories.fd)
            os.fsync(directories.fd)
            directories.check()
        except (OSError, ValueError, RuntimeError):
            self._failed = True
            raise _held() from None
        finally:
            directories.close()

    def capture_completion_clock(self) -> tuple[ClockBracketRead, str, str] | None:
        """Capture actual receipt before audit I/O; missing observations remain unknown."""
        reader = getattr(self.clock, "read_bracket", None)
        if not callable(reader):
            return None
        try:
            identity = self._measured()
            bracket = reader()
            if type(bracket) is not ClockBracketRead or self._measured() != identity:
                return None
        except (OSError, RuntimeError, ValueError):
            return None
        else:
            return bracket, identity.boot_id, identity.time_namespace

    def capture_original_call_window(
        self,
        factory: Callable[[], OriginalDeadlineV1],
        *,
        observe: Callable[[], ExchangeTimingV1],
    ) -> tuple[OriginalDeadlineV1, OriginalCallWindowV1]:
        """Capture one fresh original factory result inside this owner's measured domain.

        Both callbacks are the existing cycle factory and its Runtime observer.
        This is observation before activity, not completion or publication proof.
        History without the original pair cannot call this to renew its authority.
        """
        before = self.capture_completion_clock()
        if before is None:
            raise _held()
        original = factory()
        current = observe()
        after = self.capture_completion_clock()
        if after is None:
            raise _held()
        first, boot, namespace = before
        last, after_boot, after_namespace = after
        origin, point = original.origin.observation, current.observation
        timing = assess_owned_call_timing(original, current)
        if origin is None or point is None or timing.deadline_mono_ns is None:
            raise _held()
        _require(
            condition=(boot, namespace) == (after_boot, after_namespace)
            and 0
            <= first.monotonic_before_ns
            <= first.monotonic_after_ns
            <= origin.monotonic_ns
            <= point.monotonic_ns
            <= last.monotonic_before_ns
            <= last.monotonic_after_ns
            <= _MAX
            and 0 <= first.host_utc_ns <= _MAX
            and 0 <= last.host_utc_ns <= _MAX
            and timing.state is CallTimingState.IN_WINDOW
            and last.monotonic_after_ns < timing.deadline_mono_ns
        )
        return original, OriginalCallWindowV1(
            issued_mono_ns=origin.monotonic_ns,
            expires_mono_ns=timing.deadline_mono_ns,
            boot_id=boot,
            time_namespace=namespace,
        )

    def capture_work_operation_window(self, deadline_utc_ns: int) -> OriginalCallWindowV1:
        """Capture the supplied graph deadline once, before its durable declaration."""
        captured = self.capture_completion_clock()
        if captured is None:
            raise _held()
        bracket, boot, namespace = captured
        _require(
            condition=type(deadline_utc_ns) is int
            and 0 <= bracket.monotonic_before_ns <= bracket.monotonic_after_ns <= _MAX
            and 0 <= bracket.host_utc_ns < deadline_utc_ns <= _MAX
        )
        expires = bracket.monotonic_before_ns + deadline_utc_ns - bracket.host_utc_ns
        _require(condition=bracket.monotonic_after_ns < expires <= _MAX)
        return OriginalCallWindowV1(
            issued_mono_ns=bracket.monotonic_after_ns,
            expires_mono_ns=expires,
            boot_id=boot,
            time_namespace=namespace,
        )

    def capture_work_call_window(self, operation: OriginalCallWindowV1) -> OriginalCallWindowV1:
        """One original call cap inside the graph's original monotonic bound."""
        captured = self.capture_completion_clock()
        if captured is None:
            raise _held()
        bracket, boot, namespace = captured
        _require(
            condition=(boot, namespace) == (operation.boot_id, operation.time_namespace)
            and operation.issued_mono_ns
            <= bracket.monotonic_before_ns
            <= bracket.monotonic_after_ns
            < operation.expires_mono_ns
        )
        expires = min(operation.expires_mono_ns, bracket.monotonic_before_ns + _LIFETIME_NS)
        _require(condition=bracket.monotonic_after_ns < expires <= _MAX)
        return OriginalCallWindowV1(
            issued_mono_ns=bracket.monotonic_after_ns,
            expires_mono_ns=expires,
            boot_id=boot,
            time_namespace=namespace,
        )

    def read_original_call_export(
        self, original: JournalEntry, dispatch: JournalEntry, invocation: JournalEntry
    ) -> InvocationPublication | None:
        """Read one original locator, never scan or grant execution/Parsed authority.

        Called outside Core's loop. All journal inputs are the frozen original
        prefix; this read touches neither live journal, clock nor Runtime state.
        The existing directory owner still checks mount/file custody and closes
        every descriptor. A bounded file size is not a latency guarantee.
        """
        record = invocation.record
        if (
            not isinstance(record, AiInvocationRecordV3 | AiInvocationRecordV4)
            or record.call_payload_sha256 is None
        ):
            return None
        name = f"{record.context.call_id}.{record.call_payload_sha256}.json"
        directories = _Directories("calls")
        try:
            found = directories.read(name)
            if found is None:
                return None
            raw = found[0]
            value = read_call_export(raw)
            publication = InvocationPublication(
                context_ref=f"calls/{name}",
                context_sha256=hashlib.sha256(raw).hexdigest(),
                call_payload_sha256=record.call_payload_sha256,
                dispatch_record_hash=dispatch.record_hash,
                invocation_record_hash=invocation.record_hash,
                issued_mono_ns=cast("int", value["issued_mono_ns"]),
                expires_mono_ns=cast("int", value["expires_mono_ns"]),
                boot_id=cast("str", value["boot_id"]),
                time_namespace=cast("str", value["time_namespace"]),
            )
            _require(
                condition=(
                    work_call_export(original, dispatch, invocation, publication)
                    if isinstance(record, AiInvocationRecordV4)
                    else management_call_export(original, dispatch, invocation, publication)
                )
                == value
            )
            return publication
        finally:
            directories.close()

    def _management_window(
        self, horizon: ManagementOperationHorizonV1
    ) -> tuple[int, int, ContextIdentity]:
        """Use the retained original native cap, with the existing export lifetime bound."""
        identity = self._measured()
        issued = self.clock.monotonic_ns()
        remaining = horizon.remaining_ns(
            monotonic_ns=issued,
            boot_id=identity.boot_id,
            time_namespace=identity.time_namespace,
        )
        if remaining is None:
            raise RuntimeRefusedError("MANAGEMENT_HORIZON_REFUSED")
        return issued, min(horizon.deadline_mono_ns, issued + _LIFETIME_NS), identity

    def check_management_horizon(self, horizon: ManagementOperationHorizonV1) -> int:
        """Actual current-domain check; the caller cannot renew the supplied original cap."""
        issued, _, _ = self._management_window(horizon)
        return horizon.deadline_mono_ns - issued

    def management_slot_lifetime(
        self, horizon: ManagementOperationHorizonV1, publication: InvocationPublication | None
    ) -> SlotLifetime:
        """Read original native occupation; unavailable identity is never expiry."""
        try:
            identity = self._measured()
            now = self.clock.monotonic_ns()
        except (OSError, RuntimeError, ValueError):
            return "UNKNOWN"
        if (
            type(now) is not int
            or (identity.boot_id, identity.time_namespace)
            != (horizon.boot_id, horizon.time_namespace)
            or now < horizon.issued_mono_ns
        ):
            return "UNKNOWN"
        if now >= horizon.deadline_mono_ns:
            return "EXPIRED"
        if publication is None:
            return "LIVE"
        if (
            (publication.boot_id, publication.time_namespace)
            != (identity.boot_id, identity.time_namespace)
            or not horizon.issued_mono_ns
            <= publication.issued_mono_ns
            < publication.expires_mono_ns
            <= horizon.deadline_mono_ns
            or now < publication.issued_mono_ns
        ):
            return "UNKNOWN"
        return "EXPIRED" if now >= publication.expires_mono_ns else "LIVE"

    def publish_current_status(
        self,
        runner: Session,
        operation: CurrentStatusOperationData,
        observed_installation_sha256: str,
        *,
        deadline_utc_ns: int | None = None,
    ) -> CurrentStatusIntent:
        """Publish HUMAN metadata; the original producer owns code/session proof."""
        try:
            _require(condition=type(runner) is Session)
            current_status_operation_id_of(operation)
            _require(
                condition=operation.purpose in {"STARTUP", "VERIFIED_VERSION"}
                and runner.provider_id is operation.provider
                and runner.peer_uid == UID_OF[operation.provider] + 30
                and runner.hello.provider_id is operation.provider
                and runner.hello.start_nonce == operation.start_nonce
            )
            entries = self._entries()
            _current_status_provenance(entries, operation, self.clock.now_utc_ns())
            measured = self._measured()
            _require(
                condition=(operation.boot_id, operation.time_namespace)
                == (measured.boot_id, measured.time_namespace)
            )
            issued, expires = self._window(self.clock.now_utc_ns(), deadline_utc_ns)
            document: dict[str, object] = {
                "format": "brain.account-current-status-context.v1",
                "purpose": operation.purpose,
                "provider_id": operation.provider.value,
                "runner_uid": runner.peer_uid,
                "account_id": operation.account_id,
                "account_add_record_hash": operation.account_add_record_hash,
                "activation_record_hash": operation.activation_record_hash,
                "context_generation": operation.context_generation,
                "start_nonce": operation.start_nonce,
                "boot_id": operation.boot_id,
                "time_namespace": operation.time_namespace,
                "issued_mono_ns": issued,
                "expires_mono_ns": expires,
                "stable_installation_sha256": operation.stable_installation_sha256,
                "observed_installation_sha256": observed_installation_sha256,
                "operation_id": current_status_operation_id_of(operation),
            }
            raw = _canonical(document) + b"\n"
            _current_status_document(raw)
            _require(condition=self._entries() == entries)
            result = self._publish("status", f"{operation.provider.value}.json", document)
            return CurrentStatusIntent(
                operation,
                result.context_ref,
                result.context_sha256,
                observed_installation_sha256,
                issued,
                expires,
            )
        except (OSError, ValueError, RuntimeError):
            if self._failed:
                raise StatusContextIOError from None
            raise _held() from None

    def check_current_status(self, intent: CurrentStatusIntent) -> None:
        """Reopen the same current permit; no completed receipt is restored here."""
        _require(condition=type(intent) is CurrentStatusIntent)
        intent.__post_init__()
        entries = self._entries()
        with ExitStack() as stack:
            directories = _Directories("status")
            stack.callback(directories.close)
            candidate = _recovery_candidate(directories, f"{intent.provider_id.value}.json", stack)
            _require(condition=candidate is not None)
            if candidate is None:
                raise _held()
            document = _current_status_document(candidate.data)
            _require(
                condition=hashlib.sha256(candidate.data).hexdigest() == intent.context_sha256
                and _current_status_operation(document) == intent.operation
                and document["observed_installation_sha256"] == intent.observed_installation_sha256
                and (document["issued_mono_ns"], document["expires_mono_ns"])
                == (intent.issued_mono_ns, intent.expires_mono_ns)
            )
            _current_status_provenance(entries, intent.operation, self.clock.now_utc_ns())
            measured = self._measured()
            now = self.clock.monotonic_ns()
            _require(
                condition=type(now) is int
                and intent.issued_mono_ns <= now < intent.expires_mono_ns
                and (measured.boot_id, measured.time_namespace)
                == (intent.operation.boot_id, intent.operation.time_namespace)
            )
            _check_recovery_candidate(directories, candidate)
            _require(condition=self._entries() == entries and self._measured() == measured)
            after = self.clock.monotonic_ns()
            _require(condition=type(after) is int and now <= after < intent.expires_mono_ns)

    def retire_current_status(self, intent: CurrentStatusIntent) -> None:
        """Remove only the exact original current permit, preserving foreign/unknown bytes."""
        try:
            _require(condition=type(intent) is CurrentStatusIntent)
            intent.__post_init__()
            with ExitStack() as stack:
                directories = _Directories("status")
                stack.callback(directories.close)
                candidate = _recovery_candidate(
                    directories, f"{intent.provider_id.value}.json", stack
                )
                if candidate is None:
                    return
                document = _current_status_document(candidate.data)
                _require(
                    condition=document["operation_id"] == intent.operation_id
                    and hashlib.sha256(candidate.data).hexdigest() == intent.context_sha256
                )
                _remove_status(directories, candidate)
        except (OSError, ValueError, RuntimeError, KeyError, TypeError):
            self._failed = True
            raise StatusContextIOError from None


def _rename_new(directory: int, temporary: str, target: str) -> None:
    """Linux atomic no-replace; never expose a second alias or overwrite a permit."""
    try:
        rename = ctypes.CDLL(None, use_errno=True).renameat2
    except AttributeError:
        raise _held() from None
    rename.argtypes = (ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint)
    rename.restype = ctypes.c_int
    if (
        rename(
            directory,
            temporary.encode("ascii"),
            directory,
            target.encode("ascii"),
            _RENAME_NOREPLACE,
        )
        != 0
    ):
        raise _held()


def _login_document(data: bytes) -> dict[str, object]:
    """Strict retirement DATA decoder; no file or source authority by itself."""
    value: object = json.loads(data)
    if type(value) is not dict:
        raise _held()
    row = cast("dict[str, object]", value)
    _require(condition=set(row) == _LOGIN_FIELDS and _canonical(row) + b"\n" == data)
    provider = ProviderId(cast("str", row["provider_id"]))
    _require(
        condition=row["format"] == "brain.account-login-context.v1"
        and type(row["runner_uid"]) is int
        and row["runner_uid"] == UID_OF[provider] + 30
    )
    for field, pattern in (
        ("account_id", _ACCOUNT),
        ("core_signin_session_id", _SESSION),
        ("account_add_record_hash", _SHA),
        ("signin_admin_record_hash", _SHA),
        ("start_nonce", _NONCE),
        ("boot_id", _BOOT),
        ("time_namespace", _DOMAIN),
    ):
        entry = row[field]
        _require(condition=type(entry) is str and pattern.fullmatch(entry) is not None)
    issued, expires = row["issued_mono_ns"], row["expires_mono_ns"]
    _require(condition=type(issued) is int and type(expires) is int)
    _require(condition=0 <= cast("int", issued) < cast("int", expires) <= _MAX)
    _require(condition=cast("int", expires) - cast("int", issued) <= _LIFETIME_NS)
    return row
