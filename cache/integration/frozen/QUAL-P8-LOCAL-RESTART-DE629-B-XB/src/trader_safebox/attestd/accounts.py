"""Protected Core account-operation contexts, independently checked by attestd.

The raw six-field call stays unchanged. Only the Core-owned immutable metadata
binds its selected account to one operation. A returned HOME is prospective;
only root's separately verified leased handoff establishes actual HOME custody.
No credential content, active-account inference or generation is read here.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import stat
import sys
from contextlib import contextmanager
from pathlib import Path
from typing import TYPE_CHECKING, Final, cast

from trader_safebox.attestd.execution import AccountBinding
from trader_safebox.attestd.helper_client import HelperHeldError, now, validate_account_binding
from trader_safebox.attestd.identity import ContextIdentity, IdentityPort
from trader_safebox.attestd.local_render_protocol import LocalRenderContext, LocalRenderRequestV1
from trader_safebox.attestd.protocol import BoundCall, bind_call, encode_call
from trader_safebox.attestd.spawn_profile import LaunchProfile, ProfileTable
from trader_safebox.attestd.status_protocol import (
    AccountStatusRequestV1,
    AccountStatusRequestV2,
    StatusBinding,
    StatusBindingV2,
    validate_status_binding,
    validate_status_binding_v2,
)

if TYPE_CHECKING:
    from collections.abc import Iterator

    from trader_safebox.vault.clock import Clock

__all__ = ["AccountBindings", "AccountContextError", "ContextIdentity", "IdentityPort"]

CONTEXT_ROOT: Final = Path("/run/trader-brain-context")
MAX_CONTEXT_BYTES: Final = 8192
_CORE_UID: Final = 1001
_ATTESTD_UID: Final = 1120
_MAX_NS: Final = 2**63 - 1
_MAX_LIFETIME_NS: Final = 300000 * 1_000_000
_MOUNT_CAP: Final = 1024 * 1024
_DIR_MODE: Final = 0o755
_FILE_MODE: Final = 0o444
_MOUNT_MIN_FIELDS: Final = 10
_MOUNT_PREFIX_FIELDS: Final = 6
_MOUNT_SUFFIX_FIELDS: Final = 4
_SHA: Final = re.compile(r"[0-9a-f]{64}")
_NONCE: Final = re.compile(r"[0-9a-f]{32}")
_BOOT: Final = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")
_DOMAIN: Final = re.compile(r"(?:time:\[[1-9][0-9]{0,19}\]|kernel-global)")
_ACCOUNT: Final = re.compile(r"acc_[0-9A-HJKMNP-TV-Z]{26}")
_CALL: Final = re.compile(r"cal_[0-9A-HJKMNP-TV-Z]{26}")
_EPISODE: Final = re.compile(r"epi_[0-9A-HJKMNP-TV-Z]{26}")
_SESSION: Final = re.compile(r"sgn_[0-9A-HJKMNP-TV-Z]{26}")
_COMMON: Final = frozenset(
    {
        "format",
        "provider_id",
        "runner_uid",
        "account_id",
        "boot_id",
        "time_namespace",
        "issued_mono_ns",
        "expires_mono_ns",
        "start_nonce",
    }
)
_CALL_FIELDS: Final = _COMMON | {
    "call_id",
    "call_payload_sha256",
    "kind",
    "model",
    "episode_id",
    "request_sha256",
    "dispatch_record_hash",
    "invocation_record_hash",
}
_LOGIN_FIELDS: Final = _COMMON | {
    "core_signin_session_id",
    "account_add_record_hash",
    "signin_admin_record_hash",
}
_ESCAPES: Final = {"040": " ", "011": "\t", "012": "\n", "134": "\\"}


class AccountContextError(HelperHeldError):
    """Missing, changed or unsafe context; no foreign DATA or path is echoed."""


def _refuse() -> AccountContextError:
    return AccountContextError("authenticated account context unavailable")


def _canonical(value: dict[str, object]) -> bytes:
    return (
        json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode("ascii")
        + b"\n"
    )


def _pairs(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise _refuse()
    return result


def _number(_value: str) -> object:
    raise _refuse()


def _matches(value: object, pattern: re.Pattern[str]) -> bool:
    return type(value) is str and pattern.fullmatch(value) is not None


def _decode(
    raw: bytes,
    profile: LaunchProfile,
    *,
    clock_ns: int,
    boot_id: str,
    time_namespace: str,
    call: BoundCall | None = None,
    account_id: str | None = None,
) -> AccountBinding:
    """Validate DATA only; the concrete owner must prove native custody first.

    request_sha256 refers to the complete Core request, whose private fields are
    absent from raw6. Its actual Core-owned journal lineage is the authority;
    only call_payload_sha256 can be independently recomputed from raw6 here.
    """
    if type(raw) is not bytes or not 0 < len(raw) <= MAX_CONTEXT_BYTES:
        raise _refuse()
    try:
        value = json.loads(
            raw.decode("ascii"),
            object_pairs_hook=_pairs,
            parse_float=_number,
            parse_constant=_number,
        )
    except (ValueError, UnicodeError, RecursionError):
        raise _refuse() from None
    fields = _LOGIN_FIELDS if call is None else _CALL_FIELDS
    if type(value) is not dict or set(value) != fields or _canonical(value) != raw:
        raise _refuse()
    row = cast("dict[str, object]", value)
    issued, expires = row["issued_mono_ns"], row["expires_mono_ns"]
    if (
        type(profile) is not LaunchProfile
        or type(clock_ns) is not int
        or not 0 <= clock_ns <= _MAX_NS
        or not _matches(boot_id, _BOOT)
        or not _matches(time_namespace, _DOMAIN)
        or row["boot_id"] != boot_id
        or row["time_namespace"] != time_namespace
        or type(issued) is not int
        or type(expires) is not int
        or not 0 <= issued <= clock_ns < expires <= _MAX_NS
        or not 0 < expires - issued <= _MAX_LIFETIME_NS
        or row["provider_id"] != profile.provider
        or type(row["provider_id"]) is not str
        or type(row["runner_uid"]) is not int
        or row["runner_uid"] != profile.runner_uid
        or profile.runner_uid != profile.cli_uid + 30
        or not _matches(row["account_id"], _ACCOUNT)
        or not _matches(row["start_nonce"], _NONCE)
    ):
        raise _refuse()
    profile.require_ready()
    account = cast("str", row["account_id"])
    if call is None:
        if (
            row["format"] != "brain.account-login-context.v1"
            or account != account_id
            or not _matches(account_id, _ACCOUNT)
            or not _matches(row["core_signin_session_id"], _SESSION)
            or not _matches(row["account_add_record_hash"], _SHA)
            or not _matches(row["signin_admin_record_hash"], _SHA)
        ):
            raise _refuse()
        reference = f"login/{profile.provider}.json"
    else:
        if type(call) is not BoundCall or call.profile != profile:
            raise _refuse()
        request = call.request
        payload_sha = hashlib.sha256(encode_call(request)).hexdigest()
        if (
            row["format"] != "brain.account-call-context.v1"
            or not _matches(row["call_id"], _CALL)
            or row["call_id"] != request.call_id
            or row["call_payload_sha256"] != payload_sha
            or row["kind"] != request.kind.value
            or type(row["kind"]) is not str
            or request.kind.value in {"STATUS", "VERSION"}
            or row["model"] != request.model
            or type(row["model"]) is not str
            or row["episode_id"] != request.episode_id
            or (row["episode_id"] is not None and not _matches(row["episode_id"], _EPISODE))
            or not _matches(row["request_sha256"], _SHA)
            or not _matches(row["dispatch_record_hash"], _SHA)
            or not _matches(row["invocation_record_hash"], _SHA)
        ):
            raise _refuse()
        reference = f"calls/{request.call_id}.{payload_sha}.json"
    binding = AccountBinding(
        account,
        profile.provider,
        profile.cli_uid,
        f"/home/ai/{profile.provider.removesuffix('_cli')}/accounts/{account}/home",
        reference,
        hashlib.sha256(raw).hexdigest(),
    )
    validate_account_binding(binding, profile, call=call)
    return binding


def _decode_status(
    raw: bytes,
    profile: LaunchProfile,
    request: AccountStatusRequestV1,
    stamp: ContextIdentity,
    clock_ns: int,
) -> StatusBinding:
    # This codec handles public DATA only. _load_status owns real UID/mount/FD/clock proof.
    if type(raw) is not bytes or not 0 < len(raw) <= MAX_CONTEXT_BYTES:
        raise _refuse()
    request.__post_init__()
    stamp.__post_init__()
    profile.require_ready()
    try:
        row = json.loads(
            raw.decode("ascii"),
            object_pairs_hook=_pairs,
            parse_float=_number,
            parse_constant=_number,
        )
    except (ValueError, UnicodeError, RecursionError):
        raise _refuse() from None
    fields = _COMMON | {
        "purpose",
        "operation_id",
        "core_signin_session_id",
        "account_add_record_hash",
        "signin_admin_record_hash",
    }
    if type(row) is not dict or set(row) != fields or _canonical(row) != raw:
        raise _refuse()
    issued, expires = row["issued_mono_ns"], row["expires_mono_ns"]
    if (
        row["format"] != "brain.account-status-context.v1"
        or row["purpose"] != "POST_SIGNIN_STATUS"
        or row["provider_id"] != profile.provider
        or type(row["provider_id"]) is not str
        or type(row["runner_uid"]) is not int
        or row["runner_uid"] != profile.runner_uid
        or row["account_id"] != request.account_id
        or row["core_signin_session_id"] != request.session_id
        or row["operation_id"] != request.operation_id
        or hashlib.sha256(raw).hexdigest() != request.context_sha256
        or row["boot_id"] != stamp.boot_id
        or row["time_namespace"] != stamp.time_namespace
        or type(clock_ns) is not int
        or type(issued) is not int
        or type(expires) is not int
        or not 0 <= issued <= clock_ns < expires <= _MAX_NS
        or not 0 < expires - issued <= _MAX_LIFETIME_NS
        or not _matches(row["account_add_record_hash"], _SHA)
        or not _matches(row["signin_admin_record_hash"], _SHA)
        or not _matches(row["start_nonce"], _NONCE)
    ):
        raise _refuse()
    identity = {
        "format": "brain.post-signin-status-id.v1",
        **{
            key: row[key]
            for key in (
                "provider_id",
                "account_id",
                "core_signin_session_id",
                "signin_admin_record_hash",
                "start_nonce",
            )
        },
    }
    if hashlib.sha256(_canonical(identity)[:-1]).hexdigest() != request.operation_id:
        raise _refuse()
    binding = StatusBinding(
        profile.provider,
        profile.runner_uid,
        profile.cli_uid,
        request,
        issued,
        expires,
        stamp.boot_id,
        stamp.time_namespace,
        row["start_nonce"],
    )
    validate_status_binding(binding, profile, request)
    return binding


def _directory_identity(info: os.stat_result) -> tuple[int, ...]:
    return info.st_dev, info.st_ino, info.st_uid, info.st_gid, info.st_mode


def _file_identity(info: os.stat_result) -> tuple[int, ...]:
    # atime alone can legitimately change while reading.
    return (
        *_directory_identity(info),
        info.st_nlink,
        info.st_size,
        info.st_mtime_ns,
        info.st_ctime_ns,
    )


def _directory(info: os.stat_result, owner: int, *, exact: bool) -> None:
    if (
        not stat.S_ISDIR(info.st_mode)
        or (info.st_uid, info.st_gid) != (owner, owner)
        or info.st_mode & 0o022
        or (exact and stat.S_IMODE(info.st_mode) != _DIR_MODE)
    ):
        raise _refuse()


def _check_directories(
    held: list[int], names: tuple[str, ...], identities: list[tuple[int, ...]]
) -> None:
    for index, descriptor in enumerate(held):
        owner = _CORE_UID if index == len(held) - 1 else 0
        _directory(os.fstat(descriptor), owner, exact=index >= len(held) - 2)
        current = (
            Path("/").lstat()
            if index == 0
            else os.stat(names[index - 1], dir_fd=held[index - 1], follow_symlinks=False)
        )
        if _directory_identity(os.fstat(descriptor)) != identities[index] or (
            _directory_identity(current) != identities[index]
        ):
            raise _refuse()


@contextmanager
def _parent(folder: str) -> Iterator[int]:
    if folder not in {"calls", "login", "status"}:
        raise _refuse()
    names = (*CONTEXT_ROOT.parts[1:], folder)
    held: list[int] = []
    identities: list[tuple[int, ...]] = []
    flags = os.O_PATH | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
    try:
        held.append(os.open("/", flags))
        for index, name in enumerate(names):
            owner = _CORE_UID if index == len(names) else 0
            _directory(os.fstat(held[-1]), owner, exact=index == len(names) - 1)
            held.append(os.open(name, flags, dir_fd=held[-1]))
        identities.extend(_directory_identity(os.fstat(descriptor)) for descriptor in held)
        _check_directories(held, names, identities)
        # The context subtree is independently mounted RO here, never caller DATA.
        if not os.fstatvfs(held[-1]).f_flag & os.ST_RDONLY:
            raise _refuse()
        yield held[-1]
        _check_directories(held, names, identities)
        if not os.fstatvfs(held[-1]).f_flag & os.ST_RDONLY:
            raise _refuse()
    finally:
        for descriptor in reversed(held):
            os.close(descriptor)


def _file(info: os.stat_result) -> None:
    if (
        not stat.S_ISREG(info.st_mode)
        or (info.st_uid, info.st_gid) != (_CORE_UID, _CORE_UID)
        or stat.S_IMODE(info.st_mode) != _FILE_MODE
        or info.st_nlink != 1
        or not 0 < info.st_size <= MAX_CONTEXT_BYTES
    ):
        raise _refuse()


def _read(reference: str, *, mounts: bytes) -> bytes:
    folder, separator, name = reference.partition("/")
    if not separator or "/" in name or name in {"", ".", ".."}:
        raise _refuse()
    if folder == "calls" and re.fullmatch(_CALL.pattern + r"\.[0-9a-f]{64}\.json", name) is None:
        raise _refuse()
    if folder in {"login", "status"} and re.fullmatch(r"[a-z][a-z0-9_]{0,31}\.json", name) is None:
        raise _refuse()
    with _parent(folder) as directory:
        _readonly_export(mounts, device=os.fstat(directory).st_dev)
        path_before = os.stat(name, dir_fd=directory, follow_symlinks=False)
        _file(path_before)
        descriptor = os.open(
            name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC, dir_fd=directory
        )
        try:
            before = os.fstat(descriptor)
            _file(before)
            if _file_identity(path_before) != _file_identity(before):
                raise _refuse()
            data = bytearray()
            while len(data) <= MAX_CONTEXT_BYTES:
                part = os.read(descriptor, MAX_CONTEXT_BYTES + 1 - len(data))
                if not part:
                    break
                data.extend(part)
            after = os.fstat(descriptor)
            current = os.stat(name, dir_fd=directory, follow_symlinks=False)
            if (
                _file_identity(before) != _file_identity(after)
                or _file_identity(after) != _file_identity(current)
                or len(data) != before.st_size
            ):
                raise _refuse()
            return bytes(data)
        finally:
            os.close(descriptor)


def _mount_path(value: str) -> str:
    def replace(match: re.Match[str]) -> str:
        replacement = _ESCAPES.get(match[1])
        if replacement is None:
            raise _refuse()
        return replacement

    result = re.sub(r"\\([0-9]{3})", replace, value)
    if (
        not result.startswith("/")
        or "\\" in result
        or "\x00" in result
        or (result != "/" and any(part in {"", ".", ".."} for part in result.split("/")[1:]))
    ):
        raise _refuse()
    return result


def _mount_row(line: str) -> tuple[int, int, str, str, tuple[int, int]]:
    fields = line.split()
    if len(fields) < _MOUNT_MIN_FIELDS or fields.count("-") != 1:
        raise _refuse()
    separator = fields.index("-")
    if (
        separator < _MOUNT_PREFIX_FIELDS
        or len(fields) != separator + _MOUNT_SUFFIX_FIELDS
        or re.fullmatch(r"[1-9][0-9]*", fields[0]) is None
        or re.fullmatch(r"[0-9]+", fields[1]) is None
        or re.fullmatch(r"[0-9]+:[0-9]+", fields[2]) is None
    ):
        raise _refuse()
    major, minor = fields[2].split(":")
    _mount_path(fields[3])
    return (
        int(fields[0]),
        int(fields[1]),
        _mount_path(fields[4]),
        fields[5],
        (int(major), int(minor)),
    )


def _readonly_export(data: bytes, *, device: int | None = None) -> None:
    """Pure mount DATA check; native identity and held fstatvfs remain mandatory."""
    if not 0 < len(data) <= _MOUNT_CAP or not data.endswith(b"\n"):
        raise _refuse()
    try:
        lines = data.decode("utf-8").splitlines()
    except UnicodeError:
        raise _refuse() from None
    found: list[tuple[int, int, str, str, tuple[int, int]]] = []
    ancestors: dict[str, int] = {}
    ids: set[int] = set()
    root = str(CONTEXT_ROOT)
    for line in lines:
        row = _mount_row(line)
        mount_id, _parent_id, target, _options, _device = row
        if mount_id in ids:
            raise _refuse()
        ids.add(mount_id)
        if target != root and (target == "/" or root.startswith(target + "/")):
            if target in ancestors:
                raise _refuse()
            ancestors[target] = mount_id
        if target == root or target.startswith(root + "/"):
            found.append(row)
    if len(found) != 1 or found[0][2] != root or not ancestors:
        raise _refuse()
    if found[0][1] != ancestors[max(ancestors, key=len)]:
        raise _refuse()
    if device is not None and found[0][4] != (os.major(device), os.minor(device)):
        raise _refuse()
    options = found[0][3].split(",")
    if len(set(options)) != len(options) or "ro" not in options or "rw" in options:
        raise _refuse()


def _mount_snapshot() -> bytes:
    # Called only inside the before/after native-identity fence. Numeric self
    # avoids a user-provided self symlink, and no-follow binds the opened file.
    path = Path("/proc") / str(os.getpid()) / "mountinfo"
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
    try:
        before = os.fstat(descriptor)
        if not stat.S_ISREG(before.st_mode):
            raise _refuse()
        data = bytearray()
        while len(data) <= _MOUNT_CAP:
            part = os.read(descriptor, _MOUNT_CAP + 1 - len(data))
            if not part:
                break
            data.extend(part)
        if _file_identity(before) != _file_identity(os.fstat(descriptor)) or (
            _file_identity(path.lstat()) != _file_identity(before)
        ):
            raise _refuse()
        return bytes(data)
    finally:
        os.close(descriptor)


class AccountBindings:
    """Re-read one actual protected Core permit at every operation boundary.

    Reads never consume or renew a permit. Durable one-shot claim/replay refusal
    belongs to root's per-account catalog, before fork. A retired/missing or
    changed export is refused locally, including during the helper send check.
    """

    def __init__(
        self, clock: Clock, profiles: ProfileTable, *, identity: IdentityPort | None = None
    ) -> None:
        if type(profiles) is not ProfileTable:
            raise _refuse()
        profiles.__post_init__()
        self.clock, self.profiles = clock, profiles
        self.identity = identity
        now(clock)

    async def _measure(self, *, cached: bool = False) -> ContextIdentity:
        if self.identity is None:
            raise AccountContextError("account context native identity producer unavailable")
        before = now(self.clock)
        measured = await self.identity.measure_cached() if cached else await self.identity.measure()
        after = now(self.clock)
        if type(measured) is not ContextIdentity:
            raise _refuse()
        measured.__post_init__()
        if not before <= measured.measured_mono_ns <= after:
            raise _refuse()
        return measured

    async def _load(
        self,
        profile: LaunchProfile,
        reference: str,
        *,
        call: BoundCall | None = None,
        account_id: str | None = None,
        cached: bool = False,
    ) -> AccountBinding:
        result, _raw = await self._load_context(
            profile, reference, call=call, account_id=account_id, cached=cached
        )
        return result

    async def _load_context(
        self,
        profile: LaunchProfile,
        reference: str,
        *,
        call: BoundCall | None = None,
        account_id: str | None = None,
        cached: bool = False,
    ) -> tuple[AccountBinding, bytes]:
        if (
            sys.platform != "linux"
            or os.getresuid() != (_ATTESTD_UID,) * 3
            or type(profile) is not LaunchProfile
            or self.profiles.for_peer(profile.runner_uid) != profile
        ):
            raise _refuse()
        try:
            before = await self._measure(cached=cached)
            mounts = _mount_snapshot()
            _readonly_export(mounts)
            raw = _read(reference, mounts=mounts)
            result = _decode(
                raw,
                profile,
                clock_ns=now(self.clock),
                boot_id=before.boot_id,
                time_namespace=before.time_namespace,
                call=call,
                account_id=account_id,
            )
            after = await self._measure(cached=cached)
            if (
                (after.boot_id, after.time_namespace) != (before.boot_id, before.time_namespace)
                or after.measured_mono_ns < before.measured_mono_ns
                or _mount_snapshot() != mounts
            ):
                raise _refuse()
            # Include the time spent checking the after-identity in freshness.
            if result != _decode(
                raw,
                profile,
                clock_ns=now(self.clock),
                boot_id=before.boot_id,
                time_namespace=before.time_namespace,
                call=call,
                account_id=account_id,
            ):
                raise _refuse()
        except (OSError, ValueError, AttributeError, OverflowError):
            raise _refuse() from None
        else:
            return result, raw

    async def for_local_render(
        self, call: BoundCall, request: LocalRenderRequestV1
    ) -> LocalRenderContext:
        request.__post_init__()
        if (
            type(call) is not BoundCall
            or call.profile.provider != "ollama"
            or call.request != request.call
            or bind_call(call.request, peer_uid=call.profile.runner_uid, profiles=self.profiles)
            != call
        ):
            raise _refuse()
        binding, raw = await self._load_context(
            call.profile,
            f"calls/{call.request.call_id}.{request.call_payload_sha256}.json",
            call=call,
        )
        value: object = json.loads(raw)
        if type(value) is not dict:
            raise _refuse()
        row = cast("dict[str, object]", value)
        context = LocalRenderContext(
            binding.account_id,
            cast("str", row["start_nonce"]),
            cast("str", row["request_sha256"]),
            cast("str", row["dispatch_record_hash"]),
            cast("str", row["invocation_record_hash"]),
            hashlib.sha256(raw).hexdigest(),
            cast("str", row["boot_id"]),
            cast("str", row["time_namespace"]),
            cast("int", row["issued_mono_ns"]),
            cast("int", row["expires_mono_ns"]),
        )
        context.require_request(request)
        return context

    async def bind(self, profile: LaunchProfile, account_id: str) -> AccountBinding:
        if type(profile) is not LaunchProfile or not _matches(account_id, _ACCOUNT):
            raise _refuse()
        return await self._load(profile, f"login/{profile.provider}.json", account_id=account_id)

    async def for_call(self, call: BoundCall) -> AccountBinding:
        if type(call) is not BoundCall or type(call.profile) is not LaunchProfile:
            raise _refuse()
        if (
            bind_call(call.request, peer_uid=call.profile.runner_uid, profiles=self.profiles)
            != call
        ):
            raise _refuse()
        if not _matches(call.request.call_id, _CALL) or call.request.kind.value in {
            "STATUS",
            "VERSION",
        }:
            raise _refuse()
        digest = hashlib.sha256(encode_call(call.request)).hexdigest()
        return await self._load(
            call.profile, f"calls/{call.request.call_id}.{digest}.json", call=call
        )

    async def revalidate(
        self, binding: AccountBinding, profile: LaunchProfile, *, call: BoundCall | None = None
    ) -> AccountBinding:
        """Post-connect check: cached native proof only, never a nested CLOCK RPC."""
        validate_account_binding(binding, profile, call=call)
        if binding.context_ref is None:
            raise _refuse()
        checked = await self._load(
            profile,
            binding.context_ref,
            call=call,
            account_id=binding.account_id if call is None else None,
            cached=True,
        )
        if checked != binding:
            raise _refuse()
        return checked

    async def _load_status(
        self,
        profile: LaunchProfile,
        request: AccountStatusRequestV1,
        *,
        cached: bool,
    ) -> StatusBinding:
        if (
            sys.platform != "linux"
            or os.getresuid() != (_ATTESTD_UID,) * 3
            or type(profile) is not LaunchProfile
            or self.profiles.for_peer(profile.runner_uid) != profile
        ):
            raise _refuse()
        try:
            before = await self._measure(cached=cached)
            mounts = _mount_snapshot()
            _readonly_export(mounts)
            raw = _read("status/" + profile.provider + ".json", mounts=mounts)
            result = _decode_status(raw, profile, request, before, now(self.clock))
            after = await self._measure(cached=True)
            if (
                (after.boot_id, after.time_namespace) != (before.boot_id, before.time_namespace)
                or after.measured_mono_ns < before.measured_mono_ns
                or _mount_snapshot() != mounts
            ):
                raise _refuse()
            if _decode_status(raw, profile, request, after, now(self.clock)) != result:
                raise _refuse()
        except (OSError, ValueError, AttributeError, OverflowError):
            raise _refuse() from None
        else:
            return result

    async def for_status(
        self,
        profile: LaunchProfile,
        account_id: str,
        core_signin_session_id: str,
        operation_id: str,
        context_sha256: str,
    ) -> StatusBinding:
        request = AccountStatusRequestV1(
            account_id, core_signin_session_id, operation_id, context_sha256
        )
        return await self._load_status(profile, request, cached=False)

    async def revalidate_status(
        self, binding: StatusBinding, profile: LaunchProfile
    ) -> StatusBinding:
        validate_status_binding(binding, profile, binding.request)
        current = await self._load_status(profile, binding.request, cached=True)
        if current != binding:
            raise _refuse()
        return current

    async def _load_current_status(
        self,
        profile: LaunchProfile,
        request: AccountStatusRequestV2,
        *,
        cached: bool,
    ) -> StatusBindingV2:
        if (
            sys.platform != "linux"
            or os.getresuid() != (_ATTESTD_UID,) * 3
            or type(profile) is not LaunchProfile
            or self.profiles.for_peer(profile.runner_uid) != profile
        ):
            raise _refuse()
        try:
            before = await self._measure(cached=cached)
            mounts = _mount_snapshot()
            _readonly_export(mounts)
            reference = "status/" + profile.provider + ".json"
            raw = _read(reference, mounts=mounts)
            binding = _decode_current_status(raw, profile, request, before, now(self.clock))
            after = await self._measure(cached=True)
            if (
                (after.boot_id, after.time_namespace) != (before.boot_id, before.time_namespace)
                or after.measured_mono_ns < before.measured_mono_ns
                or _mount_snapshot() != mounts
                or _read(reference, mounts=mounts) != raw
                or _decode_current_status(raw, profile, request, after, now(self.clock)) != binding
            ):
                raise _refuse()
        except (OSError, ValueError, AttributeError, OverflowError):
            raise _refuse() from None
        else:
            return binding

    async def for_current_status(
        self, profile: LaunchProfile, request: AccountStatusRequestV2
    ) -> StatusBindingV2:
        return await self._load_current_status(profile, request, cached=False)

    async def revalidate_current_status(
        self, binding: StatusBindingV2, profile: LaunchProfile
    ) -> StatusBindingV2:
        validate_status_binding_v2(binding, profile, binding.request)
        current = await self._load_current_status(profile, binding.request, cached=True)
        if current != binding:
            raise _refuse()
        return current


def _decode_current_status(
    raw: bytes,
    profile: LaunchProfile,
    request: AccountStatusRequestV2,
    stamp: ContextIdentity,
    clock_ns: int,
) -> StatusBindingV2:
    """Closed public DATA; native UID/mount/FD/Clock proof stays in its loader."""
    if type(raw) is not bytes or not 0 < len(raw) <= MAX_CONTEXT_BYTES:
        raise _refuse()
    if type(request) is not AccountStatusRequestV2:
        raise _refuse()
    request.__post_init__()
    stamp.__post_init__()
    profile.require_ready()
    try:
        row = json.loads(
            raw.decode("ascii"),
            object_pairs_hook=_pairs,
            parse_float=_number,
            parse_constant=_number,
        )
    except (ValueError, UnicodeError, RecursionError):
        raise _refuse() from None
    fields = _COMMON | {
        "purpose",
        "account_add_record_hash",
        "activation_record_hash",
        "context_generation",
        "stable_installation_sha256",
        "observed_installation_sha256",
        "operation_id",
    }
    if type(row) is not dict or set(row) != fields or _canonical(row) != raw:
        raise _refuse()
    issued, expires, generation = (
        row["issued_mono_ns"],
        row["expires_mono_ns"],
        row["context_generation"],
    )
    if (
        row["format"] != "brain.account-current-status-context.v1"
        or type(row["purpose"]) is not str
        or row["purpose"] not in {"STARTUP", "VERIFIED_VERSION"}
        or type(row["provider_id"]) is not str
        or row["provider_id"] != profile.provider
        or type(row["runner_uid"]) is not int
        or row["runner_uid"] != profile.runner_uid
        or row["account_id"] != request.account_id
        or row["operation_id"] != request.operation_id
        or hashlib.sha256(raw).hexdigest() != request.context_sha256
        or row["boot_id"] != stamp.boot_id
        or row["time_namespace"] != stamp.time_namespace
        or type(clock_ns) is not int
        or type(issued) is not int
        or type(expires) is not int
        or not 0 <= issued <= clock_ns < expires <= _MAX_NS
        or not 0 < expires - issued <= _MAX_LIFETIME_NS
        or type(generation) is not int
        or not 1 <= generation <= _MAX_NS
        or not _matches(row["account_add_record_hash"], _SHA)
        or not _matches(row["activation_record_hash"], _SHA)
        or not _matches(row["stable_installation_sha256"], _SHA)
        or not _matches(row["observed_installation_sha256"], _SHA)
        or not _matches(row["start_nonce"], _NONCE)
    ):
        raise _refuse()
    identity = {
        "format": "brain.current-account-status/v1",
        "provider": row["provider_id"],
        **{
            key: row[key]
            for key in (
                "purpose",
                "account_id",
                "account_add_record_hash",
                "activation_record_hash",
                "context_generation",
                "start_nonce",
                "boot_id",
                "time_namespace",
                "stable_installation_sha256",
            )
        },
    }
    if hashlib.sha256(_canonical(identity)[:-1]).hexdigest() != request.operation_id:
        raise _refuse()
    binding = StatusBindingV2(
        profile.provider,
        profile.runner_uid,
        profile.cli_uid,
        request,
        issued,
        expires,
        stamp.boot_id,
        stamp.time_namespace,
        row["start_nonce"],
        row["purpose"],
        row["account_add_record_hash"],
        row["activation_record_hash"],
        generation,
        row["stable_installation_sha256"],
        row["observed_installation_sha256"],
    )
    validate_status_binding_v2(binding, profile, request)
    return binding
