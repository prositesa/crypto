# IMAGE standalone namespace; no Core, Domain or SafeBox imports.
# ruff: noqa: INP001, SLF001
"""Root-owned account effects, with native phase custody and durable uncertainty.

Decoded requests are DATA. Only the installed RootPolicy plus native AccountHomes,
protected Core current witness, provider lock and actual helper socket admit effects.
No operation is retried after its durable claim, including a failed/unknown operation.
The operations context category must already exist on the qualified read-only mount.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import select
import stat
import sys
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType, ModuleType
from typing import TYPE_CHECKING, cast

if TYPE_CHECKING:
    import socket
    from collections.abc import Callable, Mapping

    from deploy.router import brain_account_homes as homes
    from deploy.router import brain_root_policy as root_policy
    from deploy.router import brain_spawn_helper as helper

_DIGEST = re.compile(r"[0-9a-f]{64}")
_NONCE = re.compile(r"[0-9a-f]{32}")
_ACCOUNT = re.compile(r"acc_[0-9A-HJKMNP-TV-Z]{26}")
_REQUEST = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}")
_REQUEST_FIELDS = frozenset(
    {
        "account_operation_version",
        "action",
        "provider_id",
        "account_id",
        "request_id",
        "purpose",
        "operation_id",
        "admin_record_hash",
        "intent_record_hash",
        "publication_record_hash",
        "context_sha256",
        "start_nonce",
        "boot_id",
        "time_namespace",
        "issued_mono_ns",
        "expires_mono_ns",
    }
)
_CONTEXT_FIELDS = frozenset(
    {
        "format",
        "provider_id",
        "account_id",
        "request_id",
        "purpose",
        "operation_id",
        "admin_record_hash",
        "intent_record_hash",
        "start_nonce",
        "account_add_record_hash",
        "human_device_id",
        "boot_id",
        "time_namespace",
        "issued_mono_ns",
        "expires_mono_ns",
        "cli_version",
        "tree_sha256",
        "installation_sha256",
        "budget_policy_sha256",
    }
)
_WITNESS_FIELDS = frozenset(
    {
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
)
_MAX_REQUEST_BYTES = 8192
_MAX_TIMEOUT_MS = 300000
_HOME_MODE = 0o700
_KEY = object()


class OperationRefusedError(ValueError):
    """Fixed refusal; never includes CLI output, account contents or native paths."""


def canonical(value: object) -> bytes:
    return (json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)).encode(
        "ascii"
    )


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _pairs(rows: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for name, value in rows:
        if name in result:
            raise OperationRefusedError("OPERATION_DUPLICATE_FIELD")
        result[name] = value
    return result


def _invalid_number(_value: str) -> object:
    raise OperationRefusedError("OPERATION_NUMBER_REFUSED")


def decode(raw: bytes) -> dict[str, object]:
    if type(raw) is not bytes or not 0 < len(raw) <= _MAX_REQUEST_BYTES:
        raise OperationRefusedError("OPERATION_SIZE_REFUSED")
    try:
        value = json.loads(
            raw,
            object_pairs_hook=_pairs,
            parse_float=_invalid_number,
            parse_constant=_invalid_number,
        )
    except (ValueError, UnicodeError, RecursionError):
        raise OperationRefusedError("OPERATION_JSON_REFUSED") from None
    if type(value) is not dict:
        raise OperationRefusedError("OPERATION_OBJECT_REQUIRED")
    return value


def request(value: object) -> dict[str, object]:
    if type(value) is not dict or set(value) != _REQUEST_FIELDS:
        raise OperationRefusedError("OPERATION_REQUEST_FIELDS")
    if (
        type(value["account_operation_version"]) is not int
        or value["account_operation_version"] != 1
    ):
        raise OperationRefusedError("OPERATION_VERSION")
    if value["action"] != "RUN" or value["purpose"] not in {"LOGOUT", "REMOVE"}:
        raise OperationRefusedError("OPERATION_PURPOSE")
    if type(value["provider_id"]) is not str or value["provider_id"] not in {
        "claude_cli",
        "agy_cli",
        "codex_cli",
        "grok_cli",
        "copilot_cli",
        "kimi_cli",
        "vibe_cli",
        "ollama",
    }:
        raise OperationRefusedError("OPERATION_PROVIDER")
    for name, pattern in {
        "account_id": _ACCOUNT,
        "request_id": _REQUEST,
        "start_nonce": _NONCE,
    }.items():
        if type(value[name]) is not str or pattern.fullmatch(value[name]) is None:
            raise OperationRefusedError("OPERATION_IDENTITY")
    for name in _REQUEST_FIELDS - {
        "account_operation_version",
        "action",
        "provider_id",
        "account_id",
        "request_id",
        "purpose",
        "start_nonce",
        "boot_id",
        "time_namespace",
        "issued_mono_ns",
        "expires_mono_ns",
    }:
        if type(value[name]) is not str or _DIGEST.fullmatch(value[name]) is None:
            raise OperationRefusedError("OPERATION_DIGEST")
    if (
        type(value["boot_id"]) is not str
        or re.fullmatch(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", value["boot_id"]) is None
        or type(value["time_namespace"]) is not str
        or re.fullmatch(r"(?:time:\[[1-9][0-9]{0,19}\]|kernel-global)", value["time_namespace"])
        is None
    ):
        raise OperationRefusedError("OPERATION_CLOCK_DATA")
    if (
        any(
            type(value[n]) is not int or not 0 <= value[n] <= 2**63 - 1
            for n in ("issued_mono_ns", "expires_mono_ns")
        )
        or value["expires_mono_ns"] <= value["issued_mono_ns"]
    ):
        raise OperationRefusedError("OPERATION_DEADLINE_DATA")
    return value.copy()


@dataclass(frozen=True)
class RegisteredAccountOperationProfile:
    provider: str
    version: str
    timeout_ms: int
    purposes: tuple[str, ...]
    logout: Mapping[str, object]
    verifier: Mapping[str, object]
    logout_sha256: str
    verifier_sha256: str


def validated_registration(
    provider: str, version: str, row: object
) -> tuple[tuple[str, ...], Mapping[str, object], Mapping[str, object]]:
    """Strict captured registration DATA, independent of availability/current version."""
    if (
        type(version) is not str
        or re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}", version) is None
        or type(row) is not dict
    ):
        raise OperationRefusedError("OPERATION_CAPTURED_VERSION")
    if (
        set(row) != {"purposes", "cli_version", "logout", "verifier"}
        or row["cli_version"] != version
    ):
        raise OperationRefusedError("OPERATION_REGISTRATION_FIELDS")
    purposes = row["purposes"]
    if (
        type(purposes) is not list
        or not purposes
        or any(type(item) is not str or item not in {"LOGOUT", "REMOVE"} for item in purposes)
        or purposes != list(dict.fromkeys(purposes))
    ):
        raise OperationRefusedError("OPERATION_REGISTERED_PURPOSE")
    logout, verifier = row["logout"], row["verifier"]
    if type(logout) is not dict or set(logout) != {"argv", "capture_sha256"}:
        raise OperationRefusedError("OPERATION_LOGOUT_REGISTRATION")
    if type(verifier) is not dict or set(verifier) != {
        "parser_id",
        "status_argv",
        "stream",
        "signed_out_wait_status",
        "capture_sha256",
        "parser_source_sha256",
    }:
        raise OperationRefusedError("OPERATION_VERIFIER_REGISTRATION")
    known = {
        "claude_cli": ("CLAUDE_AUTH_STATUS_JSON_V1", "STDOUT", 256),
        "codex_cli": ("CODEX_LOGIN_STATUS_TEXT_V1", "STDERR", 256),
        "grok_cli": ("GROK_MODELS_TEXT_V1", "STDOUT", 0),
    }
    if (
        provider not in known
        or (verifier["parser_id"], verifier["stream"], verifier["signed_out_wait_status"])
        != known[provider]
    ):
        raise OperationRefusedError("OPERATION_VERIFIER_HELD")
    if type(verifier["signed_out_wait_status"]) is not int:
        raise OperationRefusedError("OPERATION_WAIT_STATUS")
    for argv in (logout["argv"], verifier["status_argv"]):
        if (
            type(argv) is not list
            or not argv
            or any(type(arg) is not str or not arg or "\x00" in arg or "{" in arg for arg in argv)
        ):
            raise OperationRefusedError("OPERATION_CAPTURED_ARGV")
    for pin in (
        logout["capture_sha256"],
        verifier["capture_sha256"],
        verifier["parser_source_sha256"],
    ):
        if type(pin) is not str or _DIGEST.fullmatch(pin) is None:
            raise OperationRefusedError("OPERATION_CAPTURE_PIN")
    return (
        tuple(purposes),
        MappingProxyType(logout | {"argv": tuple(logout["argv"])}),
        MappingProxyType(verifier | {"status_argv": tuple(verifier["status_argv"])}),
    )


def registered_profile(
    provider: str, version: str, value: Mapping[str, object]
) -> RegisteredAccountOperationProfile:
    """Combine strictly parsed captured DATA with the separately approved private budget."""
    timeout = value.get("account_operation_timeout_ms")
    row = value.get("account_operation_registration")
    if type(timeout) is not int or not 1 <= timeout <= _MAX_TIMEOUT_MS or type(row) is not dict:
        raise OperationRefusedError("OPERATION_REGISTRATION_HELD")
    purposes, logout, verifier = validated_registration(provider, version, row)
    return RegisteredAccountOperationProfile(
        provider,
        version,
        timeout,
        purposes,
        logout,
        verifier,
        digest(canonical(dict(logout))),
        digest(canonical(dict(verifier))),
    )


class AccountOperationLease:
    """Factory-owned live native HOME/context/peer custody; not a decoded context."""

    def __init__(
        self,
        key: object,
        owner: homes.AccountHomes,
        launch: OwnedAccountOperationLaunch,
        peer: tuple[int, int, int],
        context: dict[str, object],
        home: homes.HomeIdentity,
        profile: RegisteredAccountOperationProfile,
    ) -> None:
        if key is not _KEY:
            raise OperationRefusedError("OPERATION_OWNED_LEASE_REQUIRED")
        self.owner, self.launch, self.peer = owner, launch, peer
        self.context, self.home, self.profile = context, home, profile
        self.closed, self.last = False, cast("int", context["issued_mono_ns"])
        self.peer_identity = owner.measure_peer(*peer)
        self.claim: RootAccountClaim | None = None

    def revalidate(self, phase: str) -> None:
        if self.closed:
            raise OperationRefusedError("OPERATION_LEASE_CLOSED")
        self.launch.policy.accounts_module._lease(
            self.launch.provider_lease, self.launch.request["provider_id"]
        )
        self.owner.require_operation_current(self, phase)
        self.home.check()
        measured = self.owner.measure_peer(*self.peer)
        # Samples may advance; every identity field must remain the same.
        for field in (
            "peer_pid",
            "peer_uid",
            "peer_start_ticks",
            "peer_proc_dev",
            "peer_proc_ino",
            "peer_ns_dev",
            "peer_ns_ino",
            "boot_id",
            "time_namespace",
        ):
            if getattr(measured, field) != getattr(self.peer_identity, field):
                raise OperationRefusedError("OPERATION_PEER_CHANGED")
        if measured.monotonic_ns < self.last or measured.monotonic_ns >= cast(
            "int", self.context["expires_mono_ns"]
        ):
            raise OperationRefusedError("OPERATION_PEER_CLOCK_RETIRED")
        self.last = measured.monotonic_ns
        if self.claim is not None:
            self.claim.check()

    def close(self) -> None:
        if not self.closed:
            self.closed = True
            try:
                self.home.close()
            finally:
                if self.claim is not None:
                    self.claim.close()


class RootAccountClaim:
    """An exclusive durable operation claim plus immutable phase records."""

    def __init__(
        self,
        key: object,
        accounts: ModuleType,
        descriptor: int,
        name: str,
        raw: bytes,
        claim_id: str,
        lease: AccountOperationLease,
    ) -> None:
        if key is not _KEY:
            raise OperationRefusedError("OPERATION_OWNED_CLAIM_REQUIRED")
        self.accounts, self.fd, self.name, self.raw = accounts, descriptor, name, raw
        self.claim_id, self.lease, self.closed = claim_id, lease, False
        self.identity = accounts._directory_identity(os.fstat(descriptor))
        self.claim_fd: int | None = None
        try:
            self.claim_fd = os.open(
                name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC, dir_fd=descriptor
            )
            self.file_identity = accounts._file_identity(os.fstat(self.claim_fd))
            self.check()
        except BaseException:
            self.closed = True
            if self.claim_fd is not None:
                os.close(self.claim_fd)
            os.close(descriptor)
            raise
        self.phase_index = 0

    def check(self) -> None:
        if self.closed or self.accounts._directory_identity(os.fstat(self.fd)) != self.identity:
            raise OperationRefusedError("OPERATION_CLAIM_CLOSED")
        root = self.accounts._open_root(self.accounts.CATALOG_ROOT, 0o700)
        try:
            if (
                self.accounts._directory_identity(
                    os.stat("claims", dir_fd=root, follow_symlinks=False)
                )
                != self.identity
            ):
                raise OperationRefusedError("OPERATION_CLAIM_DIRECTORY_CHANGED")
            if (
                self.claim_fd is None
                or self.accounts._file_identity(os.fstat(self.claim_fd)) != self.file_identity
                or self.accounts._file_identity(
                    os.stat(self.name, dir_fd=self.fd, follow_symlinks=False)
                )
                != self.file_identity
            ):
                raise OperationRefusedError("OPERATION_CLAIM_FILE_CHANGED")
            if self.accounts._read(self.fd, self.name, 0) != self.raw:
                raise OperationRefusedError("OPERATION_CLAIM_CHANGED")
            if self.accounts._file_identity(os.fstat(self.claim_fd)) != self.file_identity:
                raise OperationRefusedError("OPERATION_CLAIM_FILE_CHANGED")
        finally:
            os.close(root)

    def record(self, phase: str, payload: object = None) -> None:
        self.check()
        name = self.name.removesuffix(".json") + f".{self.phase_index:02d}.json"
        self.accounts._publish_new(
            self.fd,
            name,
            {
                "format": "brain.account-operation.phase.v1",
                "root_claim_sha256": digest(self.raw),
                "phase": phase,
                "payload": payload,
            },
        )
        self.check()
        self.phase_index += 1

    def close(self) -> None:
        if not self.closed:
            self.closed = True
            try:
                if self.claim_fd is not None:
                    os.close(self.claim_fd)
            finally:
                os.close(self.fd)


def existing_operation_claim(launch: OwnedAccountOperationLaunch) -> dict[str, object] | None:
    """Read-only replay fence. Existing history never makes RUN fresh or reusable."""
    accounts = launch.policy.accounts_module
    if launch.provider_lease is None:
        raise OperationRefusedError("OPERATION_PROVIDER_LEASE_REQUIRED")
    accounts._lease(launch.provider_lease, launch.request["provider_id"])
    try:
        root = accounts._open_root(accounts.CATALOG_ROOT, 0o700)
    except FileNotFoundError:
        return None
    claims = None
    try:
        claims = accounts._open_child(root, "claims", 0, 0o700)
        name = "operation." + str(launch.request["operation_id"]) + ".json"
        try:
            raw = accounts._read(claims, name, 0)
        except FileNotFoundError:
            prefix = name.removesuffix(".json") + "."
            if any(n.startswith(prefix) for n in os.listdir(claims)):  # noqa: PTH208 -- Native held directory FD.
                raise OperationRefusedError("OPERATION_HISTORY_WITHOUT_CLAIM") from None
            return None
        claim = decode(raw)
        if (
            set(claim)
            != {
                "format",
                "root_claim_id",
                "request",
                "core_dispatch_claim_sha256",
                "home_custody_sha256",
            }
            or claim["format"] != "brain.account-operation.root-claim.v1"
            or claim["request"] != dict(launch.request)
            or claim["core_dispatch_claim_sha256"] != launch.core_claim
        ):
            raise OperationRefusedError("OPERATION_REPLAY_IDENTITY_CONFLICT")
        if accounts._directory_identity(
            os.stat("claims", dir_fd=root, follow_symlinks=False)
        ) != accounts._directory_identity(os.fstat(claims)) or accounts._directory_identity(
            accounts.CATALOG_ROOT.lstat()
        ) != accounts._directory_identity(os.fstat(root)):
            raise OperationRefusedError("OPERATION_HISTORY_DIRECTORY_CHANGED")
        return claim | {"sha256": digest(raw)}
    finally:
        if claims is not None:
            os.close(claims)
        os.close(root)


def resolve_lease(
    owner: homes.AccountHomes, launch: OwnedAccountOperationLaunch, peer: tuple[int, int, int]
) -> AccountOperationLease:
    accounts = launch.policy.accounts_module
    accounts.require_root()
    accounts._owned_operation_policy(launch.policy, owner)
    if launch.provider_lease is None or launch.acknowledged_uid != accounts._UIDS.get(
        launch.request["provider_id"]
    ):
        raise OperationRefusedError("OPERATION_ACKNOWLEDGED_PROVIDER_LEASE_REQUIRED")
    accounts._lease(launch.provider_lease, launch.request["provider_id"])
    current = read_current(owner, launch)
    context = current[0]
    if launch.profile is None:
        raise OperationRefusedError("OPERATION_PROFILE_HELD")
    reference = (
        "operations/context."
        + str(launch.request["provider_id"])
        + "."
        + str(launch.request["operation_id"])
        + ".json"
    )
    raw = accounts._read_context(reference)
    # Read without any LOGIN/CALL decode or borrowed STATUS claim.
    legacy = accounts.AccountContext(
        str(launch.request["provider_id"]),
        str(launch.request["account_id"]),
        str(launch.request["purpose"]),
        "",
        "",
        reference,
        digest(raw),
        raw,
        MappingProxyType(context),
    )
    bindings = accounts._chain(legacy, create=False)
    root = homes = claims = None
    home = None
    try:
        root, homes, claims = accounts._store()
        catalog = accounts._read(
            homes, accounts._catalog_name(legacy.provider, legacy.account_id), 0
        )
        if accounts._catalog(catalog, legacy) != tuple(
            binding.identity for binding in bindings[1:]
        ):
            raise OperationRefusedError("OPERATION_HOME_CATALOG_CHANGED")  # noqa: TRY301 -- Preserve owned native cleanup in finally.
        home = accounts.HomeIdentity(legacy, bindings, catalog, os.dup(homes))
        bindings = ()
        lease = AccountOperationLease(_KEY, owner, launch, peer, context, home, launch.profile)
        lease.revalidate("ADMIT")
    except BaseException:
        if home is not None:
            home.close()
        for binding in reversed(bindings):
            os.close(binding.descriptor)
        raise
    finally:
        for fd in (claims, homes, root):
            if fd is not None:
                os.close(fd)
    return lease


def read_current(  # noqa: C901, PLR0912 -- One strict context/current identity fence.
    owner: homes.AccountHomes, launch: OwnedAccountOperationLaunch
) -> tuple[dict[str, object], dict[str, object]]:
    accounts = launch.policy.accounts_module
    req = launch.request
    if launch.profile is None:
        raise OperationRefusedError("OPERATION_PROFILE_HELD")
    provider, operation = req["provider_id"], req["operation_id"]
    if provider not in accounts._UIDS:
        raise OperationRefusedError("OPERATION_PROVIDER")
    raw = accounts._read_context(f"operations/context.{provider}.{operation}.json")
    context = decode(raw)
    witness = decode(
        accounts._read_context(f"operations/current.{provider}.{req['account_id']}.json")
    )
    if set(context) != _CONTEXT_FIELDS or context["format"] != "brain.account-operation.context.v1":
        raise OperationRefusedError("OPERATION_CONTEXT_FIELDS")
    if (
        set(witness) != _WITNESS_FIELDS
        or witness["format"] != "brain.account-operation.current-witness.v1"
    ):
        raise OperationRefusedError("OPERATION_CURRENT_FIELDS")
    if (
        digest(raw) != req["context_sha256"]
        or witness["request"] != dict(req)
        or witness["stage"] != "DISPATCH_CLAIMED"
    ):
        raise OperationRefusedError("OPERATION_CURRENT_RETIRED")
    if witness["core_dispatch_claim_sha256"] != launch.core_claim:
        raise OperationRefusedError("OPERATION_DISPATCH_CLAIM_CHANGED")
    for field in (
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
    ):
        if context[field] != req[field]:
            raise OperationRefusedError("OPERATION_CONTEXT_IDENTITY")
    for field in (
        "account_add_record_hash",
        "boot_id",
        "time_namespace",
        "issued_mono_ns",
        "expires_mono_ns",
        "budget_policy_sha256",
        "installation_sha256",
    ):
        if witness[field] != context[field]:
            raise OperationRefusedError("OPERATION_WITNESS_CHANGED")
    if (
        witness["context_sha256"] != req["context_sha256"]
        or witness["publication_record_hash"] != req["publication_record_hash"]
    ):
        raise OperationRefusedError("OPERATION_PUBLICATION_CHANGED")
    stamp = owner._stamp()
    issued, expires = context["issued_mono_ns"], context["expires_mono_ns"]
    if any(type(n) is not int or not 0 <= n <= 2**63 - 1 for n in (issued, expires)):
        raise OperationRefusedError("OPERATION_DEADLINE")
    issued, expires = cast("int", issued), cast("int", expires)
    if not issued <= stamp.monotonic_ns < expires:
        raise OperationRefusedError("OPERATION_DEADLINE")
    if (context["boot_id"], context["time_namespace"]) != (stamp.boot_id, stamp.time_namespace):
        raise OperationRefusedError("OPERATION_CLOCK_DOMAIN")
    if expires - issued != launch.profile.timeout_ms * 1000000:
        raise OperationRefusedError("OPERATION_REGISTERED_BUDGET")
    launch.policy.validate_operation_policy(launch, context, stamp)
    return context, witness


def claim_lease(lease: AccountOperationLease) -> RootAccountClaim:
    lease.revalidate("CLAIMED")
    accounts = lease.launch.policy.accounts_module
    root, homes, claims = accounts._store()
    try:
        claim_id = secrets.token_hex(16)
        name = "operation." + str(lease.launch.request["operation_id"]) + ".json"
        raw = accounts._publish_new(
            claims,
            name,
            {
                "format": "brain.account-operation.root-claim.v1",
                "root_claim_id": claim_id,
                "request": dict(lease.launch.request),
                "core_dispatch_claim_sha256": lease.launch.core_claim,
                "home_custody_sha256": digest(lease.home.catalog),
            },
        )
        claim = RootAccountClaim(_KEY, accounts, os.dup(claims), name, raw, claim_id, lease)
        lease.claim = claim
        return claim
    finally:
        os.close(claims)
        os.close(homes)
        os.close(root)


@dataclass(frozen=True)
class OwnedAccountOperationLaunch:
    policy: root_policy.RootPolicy
    request: Mapping[str, object]
    core_claim: str
    profile: RegisteredAccountOperationProfile | None
    provider_lease: int | None = None
    acknowledged_uid: int | None = None


@dataclass(frozen=True)
class _CapturedProbe:
    owner: object
    lease: AccountOperationLease
    phase: str
    terminal: Mapping[str, object]
    stdout: bytes
    stderr: bytes


@dataclass(frozen=True)
class _SignedOut:
    owner: object
    lease: AccountOperationLease
    probe: _CapturedProbe


# Semantic mirror of existing brain_cli terminal normalization; no runtime import.
_OSC = r"(?:\x1b\]|\x9d)(?P<osc>[^\x07\x1b\x9c]*)(?:\x07|\x1b\\|\x9c)"

_STRING_SEQUENCE = r"(?:\x1b[PX^_]|[\x90\x98\x9e\x9f])[^\x1b\x9c]*(?:\x1b\\|\x9c)"

_CSI = r"(?:\x1b\[|\x9b)[0-?]*[ -/]*[@-~]"

_CHARSET = r"\x1b[()*+\-./][ -~]"

_OTHER_ESCAPE = r"\x1b[ -/]*[0-~]"

_TERMINAL = re.compile(f"{_OSC}|{_STRING_SEQUENCE}|{_CSI}|{_CHARSET}|{_OTHER_ESCAPE}")

_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]")

_OSC_LINK = "8;"

_OSC_LINK_FIELDS = 3

_ERROR_PREFIX = re.compile(r"(?i)^(?:(?:api\s+)?error:\s*)+")


def _terminal_piece(match: re.Match[str]) -> str:
    osc = match["osc"]
    if osc is not None and osc.startswith(_OSC_LINK):
        fields = osc.split(";", _OSC_LINK_FIELDS - 1)
        target = fields[-1] if len(fields) == _OSC_LINK_FIELDS else ""
        return f"{target} " if target else ""
    return ""


def strip_terminal(text: str) -> str:
    """``text`` without terminal escapes: CSI, OSC, DCS/SOS/PM/APC strings, charset and other ESC
    sequences and control characters are removed; the target of an OSC-8 hyperlink is kept
    (followed by a space) so that the URL a link really opens can be checked; ``\\r\\n`` and a
    lone ``\\r`` become ``\\n``; tabs and newlines stay."""
    plain = _TERMINAL.sub(_terminal_piece, text)
    plain = plain.replace("\r\n", "\n").replace("\r", "\n")
    return _CONTROL.sub("", plain)


def _claude_signed_out(raw: bytes) -> bool:
    # Exact auth precedence from the existing Domain parser: foreign API first.
    try:
        value = json.loads(
            strip_terminal(raw.decode("utf-8")),
            object_pairs_hook=_pairs,
            parse_float=_invalid_number,
            parse_constant=_invalid_number,
        )
    except (ValueError, UnicodeError, RecursionError):
        return False
    if type(value) is not dict:
        return False
    api = value.get("apiProvider")
    api = api if isinstance(api, str) else None
    return (api is None or api == "firstParty") and value.get("loggedIn") is False


def _signed_out_parser(
    profile: RegisteredAccountOperationProfile, stdout: bytes, stderr: bytes
) -> bool:
    raw = stdout if profile.verifier["stream"] == "STDOUT" else stderr
    if profile.provider == "claude_cli":
        return _claude_signed_out(raw)
    try:
        lines = [
            _ERROR_PREFIX.sub("", line.strip())
            for line in strip_terminal(raw.decode("utf-8")).splitlines()
        ]
    except UnicodeError:
        return False
    # Text providers stay unavailable unless their captured logout is registered.
    if profile.provider == "codex_cli":
        return "Not logged in" in lines and "Logged in using ChatGPT" not in lines
    if profile.provider == "grok_cli":
        return (
            "You are not authenticated." in lines
            and "You are logged in with grok.com." not in lines
        )
    return False


def _entry_identity(info: os.stat_result) -> tuple[int, ...]:
    return info.st_dev, info.st_ino, info.st_mode, info.st_uid, info.st_gid


def _mount_id(fd: int) -> int:
    for line in Path(f"/proc/self/fdinfo/{fd}").read_text(encoding="ascii").splitlines():
        if line.startswith("mnt_id:\t"):
            return int(line.split()[1])
    raise OperationRefusedError("OPERATION_HOME_MOUNT_UNKNOWN")


_LOOKUP_PHASE_COUNT = 2
_LOOKUP_BUDGET_FIELDS = 2
_LOOKUP_FIELDS = frozenset({"format", "nonce", "request", "core_dispatch_claim_sha256"})
_HISTORICAL_ONLY = frozenset(
    {
        "account_operation_version",
        "action",
        "boot_id",
        "time_namespace",
        "issued_mono_ns",
        "expires_mono_ns",
    }
)


def lookup_request(value: object) -> tuple[dict[str, object], str, str]:
    """Closed metadata DATA, never an effect request or a refreshed old deadline."""
    if type(value) is not dict or set(value) != _LOOKUP_FIELDS:
        raise OperationRefusedError("OPERATION_LOOKUP_FIELDS")
    if value["format"] != "helper.account-operation.lookup.request.v1":
        raise OperationRefusedError("OPERATION_LOOKUP_FORMAT")
    nonce, claim = value["nonce"], value["core_dispatch_claim_sha256"]
    if type(nonce) is not str or _NONCE.fullmatch(nonce) is None:
        raise OperationRefusedError("OPERATION_LOOKUP_NONCE")
    if type(claim) is not str or _DIGEST.fullmatch(claim) is None:
        raise OperationRefusedError("OPERATION_LOOKUP_CLAIM")
    return request(value["request"]), claim, nonce


class _HistorySnapshot:
    """Read-only native FDs retained through the final complete-prefix/path recheck."""

    def __init__(self, accounts: ModuleType, check: Callable[[], None]) -> None:
        accounts.require_root()
        self.accounts, self.check = accounts, check
        self.root: int | None = None
        self.claims: int | None = None
        self.files: dict[str, tuple[int, tuple[int, ...], bytes]] = {}
        try:
            check()
            self.root = accounts._open_root(accounts.CATALOG_ROOT, 0o700)
            self.claims = accounts._open_child(self.root, "claims", 0, 0o700)
            self.root_identity = accounts._directory_identity(os.fstat(self.root))
            self.claims_identity = accounts._directory_identity(os.fstat(self.claims))
            self.recheck()
        except BaseException:
            self.close()
            raise

    def names(self, prefix: str) -> list[str]:
        self.check()
        if self.claims is None:
            raise OperationRefusedError("OPERATION_LOOKUP_CLOSED")
        names = []
        with os.scandir(self.claims) as entries:
            for entry in entries:
                self.check()
                if entry.name.startswith(prefix) and entry.name != prefix + "json":
                    names.append(entry.name)
        self.check()
        return sorted(names)

    def read(self, name: str) -> bytes:
        self.check()
        if self.claims is None or name in self.files:
            raise OperationRefusedError("OPERATION_LOOKUP_READ_OWNER")
        descriptor = os.open(
            name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC, dir_fd=self.claims
        )
        try:
            identity = self.accounts._file_identity(os.fstat(descriptor))
            raw = self.accounts._read(self.claims, name, 0)
            if self.accounts._file_identity(os.fstat(descriptor)) != identity:
                raise OperationRefusedError("OPERATION_LOOKUP_FILE_CHANGED")  # noqa: TRY301 - Retire only this retained descriptor on failure.
            self.files[name] = descriptor, identity, raw
        except BaseException:
            os.close(descriptor)
            raise
        self.check()
        return cast("bytes", raw)

    def recheck(self) -> None:
        self.check()
        if self.root is None or self.claims is None:
            raise OperationRefusedError("OPERATION_LOOKUP_CLOSED")
        a = self.accounts
        fresh = a._open_root(a.CATALOG_ROOT, 0o700)
        try:
            if (
                a._directory_identity(os.fstat(fresh)) != self.root_identity
                or a._directory_identity(os.fstat(self.root)) != self.root_identity
                or a._directory_identity(os.stat("claims", dir_fd=fresh, follow_symlinks=False))
                != self.claims_identity
                or a._directory_identity(os.fstat(self.claims)) != self.claims_identity
            ):
                raise OperationRefusedError("OPERATION_LOOKUP_DIRECTORY_CHANGED")
            for name, (descriptor, identity, raw) in self.files.items():
                self.check()
                if (
                    a._file_identity(os.fstat(descriptor)) != identity
                    or a._file_identity(os.stat(name, dir_fd=self.claims, follow_symlinks=False))
                    != identity
                    or a._read(self.claims, name, 0) != raw
                    or a._file_identity(os.fstat(descriptor)) != identity
                ):
                    raise OperationRefusedError("OPERATION_LOOKUP_FILE_CHANGED")
        finally:
            os.close(fresh)
        self.check()

    def close(self) -> None:
        descriptors = [descriptor for descriptor, _identity, _raw in self.files.values()]
        self.files.clear()
        for field in ("claims", "root"):
            descriptor = getattr(self, field)
            if descriptor is not None:
                setattr(self, field, None)
                descriptors.append(descriptor)
        errors = []
        for descriptor in descriptors:
            try:
                os.close(descriptor)
            except OSError as error:
                errors.append(error)
        if errors:
            raise OperationRefusedError("OPERATION_LOOKUP_FD_CLOSE_UNCONFIRMED") from errors[0]


def _history_json(raw: bytes, accounts: ModuleType) -> dict[str, object]:
    row = decode(raw)
    if accounts._canonical(row) != raw:
        raise OperationRefusedError("OPERATION_LOOKUP_NONCANONICAL_HISTORY")
    return row


def _history_terminal(
    value: object, original: dict[str, object], claim: dict[str, object], claim_sha: str
) -> dict[str, object]:
    identity = {k: v for k, v in original.items() if k not in _HISTORICAL_ONLY}
    fields = {
        "format",
        "core_dispatch_claim_sha256",
        "root_claim_id",
        "root_claim_sha256",
        "disposition",
        "effect",
        "cleanup",
        "reason",
        "phases",
        "home_custody_sha256",
        "home_outcome",
    }
    if type(value) is not dict or set(value) != set(identity) | fields:
        raise OperationRefusedError("OPERATION_LOOKUP_TERMINAL_FIELDS")
    if (
        value["format"] != "helper.account-operation.exit.v1"
        or any(value[k] != v for k, v in identity.items())
        or value["core_dispatch_claim_sha256"] != claim["core_dispatch_claim_sha256"]
        or value["root_claim_id"] != claim["root_claim_id"]
        or value["root_claim_sha256"] != claim_sha
        or value["home_custody_sha256"] != claim["home_custody_sha256"]
    ):
        raise OperationRefusedError("OPERATION_LOOKUP_TERMINAL_IDENTITY")
    if (
        value["disposition"] not in {"COMPLETED", "UNKNOWN"}
        or value["effect"] not in {"SIGNED_OUT", "REMOVED", "UNKNOWN"}
        or value["cleanup"] not in {"NOT_STARTED", "COMPLETE", "UNCONFIRMED"}
        or value["home_outcome"] not in {"UNCHANGED", "REMOVED_VERIFIED", "UNKNOWN"}
        or type(value["phases"]) is not list
        or len(value["phases"]) > _LOOKUP_PHASE_COUNT
    ):
        raise OperationRefusedError("OPERATION_LOOKUP_TERMINAL_RELATION")
    if value["cleanup"] == "NOT_STARTED" and not _claimed_not_started(value, original["purpose"]):
        raise OperationRefusedError("OPERATION_LOOKUP_TERMINAL_RELATION")
    phases = value["phases"]
    for index, phase in enumerate(phases):
        if type(phase) is not dict or phase.get("phase") != (
            "LOGOUT" if index == 0 else "POST_LOGOUT_STATUS"
        ):
            raise OperationRefusedError("OPERATION_LOOKUP_PHASE_ORDER")
        _history_receipt(phase)
    if value["disposition"] == "COMPLETED":
        if (
            value["reason"] is not None
            or value["cleanup"] != "COMPLETE"
            or len(phases) != _LOOKUP_PHASE_COUNT
            or phases[0]["verdict"] != "LOGOUT_COMMAND_COMPLETE"
            or phases[1]["verdict"] != "VERIFIED_SIGNED_OUT"
            or phases[0]["terminal"]["wait_status"] != 0
            or any(
                p["terminal"]["reason"] != "EXITED" or p["terminal"]["cleanup"] != "COMPLETE"
                for p in phases
            )
            or value["effect"] != ("REMOVED" if original["purpose"] == "REMOVE" else "SIGNED_OUT")
            or value["home_outcome"]
            != ("REMOVED_VERIFIED" if original["purpose"] == "REMOVE" else "UNCHANGED")
        ):
            raise OperationRefusedError("OPERATION_LOOKUP_COMPLETED_RELATION")
    elif (
        value["reason"] not in {"EFFECT_UNKNOWN", "ROOT_IO_REFUSED"} or value["effect"] != "UNKNOWN"
    ):
        raise OperationRefusedError("OPERATION_LOOKUP_UNKNOWN_RELATION")
    return value.copy()


def _claimed_not_started(value: Mapping[str, object], purpose: object) -> bool:
    """Negative metadata only; a durable claim never becomes retry authority."""
    return (
        value["disposition"] == "UNKNOWN"
        and value["effect"] == "UNKNOWN"
        and value["cleanup"] == "NOT_STARTED"
        and value["phases"] == []
        and value["reason"] in ("EFFECT_UNKNOWN", "ROOT_IO_REFUSED")
        and value["root_claim_id"] is not None
        and value["root_claim_sha256"] is not None
        and value["home_custody_sha256"] is not None
        and value["home_outcome"] == ("UNCHANGED" if purpose == "LOGOUT" else "UNKNOWN")
    )


def _history_receipt(value: object) -> dict[str, object]:
    fields = {
        "phase",
        "terminal",
        "stdout_bytes",
        "stderr_bytes",
        "stdout_sha256",
        "stderr_sha256",
        "detector_id",
        "detector_sha256",
        "verdict",
    }
    if type(value) is not dict or set(value) != fields:
        raise OperationRefusedError("OPERATION_LOOKUP_RECEIPT_FIELDS")
    terminal = value["terminal"]
    if (
        type(terminal) is not dict
        or set(terminal)
        != {"type", "version", "reason", "wait_status", "peak_rss_bytes", "cleanup"}
        or terminal["type"] != "helper.exit"
        or type(terminal["version"]) is not int
        or terminal["version"] != 1
        or terminal["reason"]
        not in {"EXITED", "RSS_LIMIT", "TIMEOUT", "CANCELLED", "DISCONNECTED", "INVALID_CONTROL"}
        or terminal["cleanup"] not in {"COMPLETE", "FAILED"}
        or type(terminal["wait_status"]) is not int
        or not 0 <= terminal["wait_status"] < 2**31
        or not (os.WIFEXITED(terminal["wait_status"]) or os.WIFSIGNALED(terminal["wait_status"]))
        or type(terminal["peak_rss_bytes"]) is not int
        or not 0 <= terminal["peak_rss_bytes"] < 2**63
    ):
        raise OperationRefusedError("OPERATION_LOOKUP_NATIVE_TERMINAL")
    for field, cap in (("stdout_bytes", 4 * 1024 * 1024), ("stderr_bytes", 256 * 1024)):
        if type(value[field]) is not int or not 0 <= value[field] <= cap:
            raise OperationRefusedError("OPERATION_LOOKUP_CAPTURE_SIZE")
    for field in ("stdout_sha256", "stderr_sha256"):
        if type(value[field]) is not str or _DIGEST.fullmatch(value[field]) is None:
            raise OperationRefusedError("OPERATION_LOOKUP_CAPTURE_HASH")
    if value["phase"] == "LOGOUT":
        if value["detector_id"] is not None or value["detector_sha256"] is not None:
            raise OperationRefusedError("OPERATION_LOOKUP_LOGOUT_DETECTOR")
    elif (
        value["phase"] != "POST_LOGOUT_STATUS"
        or value["detector_id"]
        not in {"CLAUDE_AUTH_STATUS_JSON_V1", "CODEX_LOGIN_STATUS_TEXT_V1", "GROK_MODELS_TEXT_V1"}
        or type(value["detector_sha256"]) is not str
        or _DIGEST.fullmatch(value["detector_sha256"]) is None
    ):
        raise OperationRefusedError("OPERATION_LOOKUP_STATUS_DETECTOR")
    if value["verdict"] not in {"LOGOUT_COMMAND_COMPLETE", "VERIFIED_SIGNED_OUT", "UNKNOWN"}:
        raise OperationRefusedError("OPERATION_LOOKUP_VERDICT")
    return value


def _history_capture_failure(value: object, *, with_phase: bool = False) -> None:
    fields = {
        "native_wait_status",
        "peak_rss_bytes",
        "cleanup",
        "capture_complete",
        "stdout_prefix_bytes",
        "stderr_prefix_bytes",
        "stdout_prefix_sha256",
        "stderr_prefix_sha256",
    }
    if with_phase:
        fields.add("phase")
    if (
        type(value) is not dict
        or set(value) != fields
        or value["capture_complete"] is not False
        or value["cleanup"] not in {"COMPLETE", "UNCONFIRMED"}
        or type(value["native_wait_status"]) is not int
        or not 0 <= value["native_wait_status"] < 2**31
        or not (
            os.WIFEXITED(value["native_wait_status"]) or os.WIFSIGNALED(value["native_wait_status"])
        )
        or type(value["peak_rss_bytes"]) is not int
        or not 0 <= value["peak_rss_bytes"] < 2**63
    ):
        raise OperationRefusedError("OPERATION_LOOKUP_CAPTURE_FAILURE")
    if with_phase and (
        value["phase"] not in {"LOGOUT", "POST_LOGOUT_STATUS"} or value["cleanup"] != "UNCONFIRMED"
    ):
        raise OperationRefusedError("OPERATION_LOOKUP_CAPTURE_FAILURE_PHASE")
    for name, cap in (
        ("stdout_prefix_bytes", 4 * 1024 * 1024),
        ("stderr_prefix_bytes", 256 * 1024),
    ):
        if type(value[name]) is not int or not 0 <= value[name] <= cap:
            raise OperationRefusedError("OPERATION_LOOKUP_CAPTURE_FAILURE_SIZE")
    for name in ("stdout_prefix_sha256", "stderr_prefix_sha256"):
        if type(value[name]) is not str or _DIGEST.fullmatch(value[name]) is None:
            raise OperationRefusedError("OPERATION_LOOKUP_CAPTURE_FAILURE_HASH")


def _history_phase_relation(
    terminal: dict[str, object],
    stage: str,
    failed_capture: str | None,
    receipt: dict[str, object] | None,
    *,
    capture_unconfirmed: bool,
) -> None:
    """Match run's actual append order; verifier negatives need no finished row."""
    phases = cast("list[dict[str, object]]", terminal["phases"])
    if stage == "START" and not phases and not _claimed_not_started(terminal, terminal["purpose"]):
        raise OperationRefusedError("OPERATION_LOOKUP_TERMINAL_BEFORE_START")
    if terminal["cleanup"] == "NOT_STARTED" and (
        stage not in {"START", "LOGOUT_STARTED"}
        or failed_capture is not None
        or receipt is not None
        or capture_unconfirmed
        or not _claimed_not_started(terminal, terminal["purpose"])
    ):
        raise OperationRefusedError("OPERATION_LOOKUP_TERMINAL_PHASE_RELATION")
    expected = {
        "START": {0},
        "LOGOUT_STARTED": {0},
        "LOGOUT_FINISHED": {1},
        "VERIFY_STARTED": {1, 2},
        "VERIFIED_SIGNED_OUT": {2},
        "DELETE_STARTED": {2},
        "HOME_REMOVED": {2},
        "FAILED": {0} if failed_capture == "LOGOUT" else {1},
    }
    if capture_unconfirmed and terminal["cleanup"] != "UNCONFIRMED":
        raise OperationRefusedError("OPERATION_LOOKUP_CLEANUP_PREFIX")
    if len(phases) not in expected[stage]:
        raise OperationRefusedError("OPERATION_LOOKUP_TERMINAL_PHASE_RELATION")
    if receipt is not None:
        native = cast("dict[str, object]", receipt["terminal"])
        verdict = (
            "LOGOUT_COMMAND_COMPLETE"
            if native["reason"] == "EXITED" and native["wait_status"] == 0
            else "UNKNOWN"
        )
        if phases[0] != {**receipt, "verdict": verdict}:
            raise OperationRefusedError("OPERATION_LOOKUP_LOGOUT_PREFIX")
    if (
        stage == "VERIFY_STARTED"
        and len(phases) == _LOOKUP_PHASE_COUNT
        and phases[1]["verdict"] != "UNKNOWN"
    ):
        raise OperationRefusedError("OPERATION_LOOKUP_VERIFIER_PREFIX")


def _lookup_prefix(  # noqa: C901, PLR0912, PLR0915 - One complete producer sequence under one held snapshot.
    accounts: ModuleType,
    original: dict[str, object],
    core_claim: str,
    check: Callable[[], None],
    *,
    final_check: Callable[[], None] | None = None,
) -> tuple[str | None, dict[str, object] | None]:
    snapshot = _HistorySnapshot(accounts, check)
    try:
        name = "operation." + str(original["operation_id"]) + ".json"
        prefix = name.removesuffix(".json") + "."
        names = snapshot.names(prefix)
        try:
            raw = snapshot.read(name)
        except FileNotFoundError:
            if names:
                raise OperationRefusedError("OPERATION_LOOKUP_ORPHAN_HISTORY") from None
            if final_check is not None:
                final_check()
            snapshot.recheck()
            if snapshot.names(prefix):
                raise OperationRefusedError("OPERATION_LOOKUP_PREFIX_CHANGED") from None
            try:
                os.stat(name, dir_fd=snapshot.claims, follow_symlinks=False)
            except FileNotFoundError:
                snapshot.recheck()
                return None, None
            raise OperationRefusedError("OPERATION_LOOKUP_PREFIX_CHANGED") from None
        claim = _history_json(raw, accounts)
        if (
            set(claim)
            != {
                "format",
                "root_claim_id",
                "request",
                "core_dispatch_claim_sha256",
                "home_custody_sha256",
            }
            or claim["format"] != "brain.account-operation.root-claim.v1"
            or canonical(request(claim["request"])) != canonical(original)
            or claim["core_dispatch_claim_sha256"] != core_claim
            or type(claim["root_claim_id"]) is not str
            or _NONCE.fullmatch(claim["root_claim_id"]) is None
            or type(claim["home_custody_sha256"]) is not str
            or _DIGEST.fullmatch(claim["home_custody_sha256"]) is None
        ):
            raise OperationRefusedError("OPERATION_LOOKUP_CLAIM_IDENTITY")
        claim_sha, terminal, stage = digest(raw), None, "START"
        receipt: dict[str, object] | None = None
        verified_receipt: dict[str, object] | None = None
        failed_capture: str | None = None
        capture_unconfirmed = False
        for index, phase_name in enumerate(names):
            check()
            if phase_name != prefix + f"{index:02d}.json" or terminal is not None:
                raise OperationRefusedError("OPERATION_LOOKUP_HISTORY_GAP")
            row = _history_json(snapshot.read(phase_name), accounts)
            if (
                set(row) != {"format", "root_claim_sha256", "phase", "payload"}
                or row["format"] != "brain.account-operation.phase.v1"
                or row["root_claim_sha256"] != claim_sha
            ):
                raise OperationRefusedError("OPERATION_LOOKUP_PHASE_IDENTITY")
            phase, payload = row["phase"], row["payload"]
            if phase == "UNKNOWN" and type(payload) is dict and "format" not in payload:
                _history_capture_failure(payload, with_phase=True)
                capture_unconfirmed = payload["cleanup"] == "UNCONFIRMED"
                if (payload["phase"] == "LOGOUT" and stage != "LOGOUT_STARTED") or (
                    payload["phase"] == "POST_LOGOUT_STATUS" and stage != "VERIFY_STARTED"
                ):
                    raise OperationRefusedError("OPERATION_LOOKUP_CAPTURE_FAILURE_SEQUENCE")
                failed_capture = cast("str", payload["phase"])
                stage = "FAILED"
            elif phase in {"TERMINAL", "UNKNOWN"}:
                terminal = _history_terminal(payload, original, claim, claim_sha)
                terminal_phases = cast("list[dict[str, object]]", terminal["phases"])
                if (phase == "TERMINAL") != (terminal["disposition"] == "COMPLETED") or (
                    phase == "TERMINAL"
                    and stage
                    != (
                        "HOME_REMOVED" if original["purpose"] == "REMOVE" else "VERIFIED_SIGNED_OUT"
                    )
                ):
                    raise OperationRefusedError("OPERATION_LOOKUP_TERMINAL_STAGE")
                if verified_receipt is not None and (
                    len(terminal_phases) != _LOOKUP_PHASE_COUNT
                    or terminal_phases[1] != verified_receipt
                ):
                    raise OperationRefusedError("OPERATION_LOOKUP_VERIFIER_PREFIX")
                _history_phase_relation(
                    terminal,
                    stage,
                    failed_capture,
                    receipt,
                    capture_unconfirmed=capture_unconfirmed,
                )
            elif phase == "LOGOUT_STARTED" and stage == "START" and payload is None:
                stage = "LOGOUT_STARTED"
            elif phase in {"LOGOUT_FINISHED", "POST_LOGOUT_STATUS_FINISHED"} and stage in {
                "LOGOUT_STARTED",
                "VERIFY_STARTED",
            }:
                expected_capture = (
                    "LOGOUT"
                    if stage == "LOGOUT_STARTED"
                    else "POST_LOGOUT_STATUS"
                    if stage == "VERIFY_STARTED"
                    else failed_capture
                )
                if phase != str(expected_capture) + "_FINISHED":
                    raise OperationRefusedError("OPERATION_LOOKUP_CAPTURE_SEQUENCE")
                if type(payload) is dict and "native_wait_status" in payload:
                    _history_capture_failure(payload)
                    capture_unconfirmed = payload["cleanup"] == "UNCONFIRMED"
                    failed_capture = expected_capture
                    stage = "FAILED"
                elif phase == "LOGOUT_FINISHED" and stage == "LOGOUT_STARTED":
                    receipt = _history_receipt(payload)
                    if receipt["phase"] != "LOGOUT" or receipt["verdict"] != "UNKNOWN":
                        raise OperationRefusedError("OPERATION_LOOKUP_LOGOUT_PHASE")
                    stage = "LOGOUT_FINISHED"
                else:
                    raise OperationRefusedError("OPERATION_LOOKUP_CAPTURE_SEQUENCE")
            elif phase == "VERIFY_STARTED" and stage == "LOGOUT_FINISHED" and payload is None:
                logout_exit = (
                    None if receipt is None else cast("dict[str, object]", receipt["terminal"])
                )
                if (
                    logout_exit is None
                    or logout_exit["reason"] != "EXITED"
                    or logout_exit["wait_status"] != 0
                    or logout_exit["cleanup"] != "COMPLETE"
                ):
                    raise OperationRefusedError("OPERATION_LOOKUP_LOGOUT_NOT_COMPLETE")
                stage = "VERIFY_STARTED"
            elif phase == "VERIFIED_SIGNED_OUT" and stage == "VERIFY_STARTED":
                verified = _history_receipt(payload)
                if (
                    verified["phase"] != "POST_LOGOUT_STATUS"
                    or verified["verdict"] != "VERIFIED_SIGNED_OUT"
                ):
                    raise OperationRefusedError("OPERATION_LOOKUP_VERIFIED_PHASE")
                verified_receipt = verified
                stage = "VERIFIED_SIGNED_OUT"
            elif (
                phase == "DELETE_STARTED"
                and stage == "VERIFIED_SIGNED_OUT"
                and original["purpose"] == "REMOVE"
                and payload is None
            ):
                stage = "DELETE_STARTED"
            elif phase == "HOME_REMOVED" and stage == "DELETE_STARTED":
                if (
                    type(payload) is not dict
                    or set(payload) != {"catalog_sha256", "home_identity"}
                    or payload["catalog_sha256"] != claim["home_custody_sha256"]
                    or type(payload["home_identity"]) is not list
                    or not payload["home_identity"]
                    or any(type(v) is not int or v < 0 for v in payload["home_identity"])
                ):
                    raise OperationRefusedError("OPERATION_LOOKUP_REMOVAL_RECORD")
                stage = "HOME_REMOVED"
            else:
                raise OperationRefusedError("OPERATION_LOOKUP_PHASE_SEQUENCE")
        if final_check is not None:
            final_check()
        snapshot.recheck()
        if snapshot.names(prefix) != names:
            raise OperationRefusedError("OPERATION_LOOKUP_PREFIX_CHANGED")
        return claim_sha, terminal  # noqa: TRY300 - Snapshot finally closes all owned FDs on every result.
    except (KeyError, TypeError, IndexError):
        raise OperationRefusedError("OPERATION_LOOKUP_HISTORY_SCHEMA") from None
    finally:
        snapshot.close()


class AccountOperationOperator:
    """One actual helper channel, original deadline, no injectable phase results."""

    def __init__(
        self,
        policy: root_policy.RootPolicy,
        homes: homes.AccountHomes,
        clock: helper.ClockPort,
        profile_registry: root_policy.RootPolicy,
    ) -> None:
        policy_modules = (
            sys.modules.get("brain_root_policy"),
            sys.modules.get("deploy.router.brain_root_policy"),
        )
        if (
            not any(
                module is not None and type(policy) is getattr(module, "RootPolicy", None)
                for module in policy_modules
            )
            or type(homes) is not policy.accounts_module.AccountHomes
            or homes is not policy.account_homes
            or profile_registry is not policy
        ):
            raise OperationRefusedError("OPERATION_FACTORY_OWNER_REQUIRED")
        self.policy, self.homes, self.clock = policy, homes, clock
        self.helper = policy.helper_module
        self._key = object()
        self.control_consumed = False
        self._cleanup_state = "NOT_STARTED"
        self._cleanup_failed = False
        self._spawn_attempted: bool | None = None
        self._previous_cleanup = "NOT_STARTED"

    def lookup(  # noqa: C901, PLR0915 - One native metadata deadline and peer/FD ownership lifetime.
        self,
        original_request: object,
        core_claim: str,
        nonce: str,
        native_peer: tuple[int, int, int],
        *,
        _deadline_ns: int | None = None,
        _started_ns: int | None = None,
    ) -> dict[str, object]:
        """Read retained bytes only; current peer/Clock custody never revives old RUN."""
        original, core_claim, nonce = lookup_request(
            {
                "format": "helper.account-operation.lookup.request.v1",
                "nonce": nonce,
                "request": original_request,
                "core_dispatch_claim_sha256": core_claim,
            }
        )
        budget_value: object = self.policy.clock_limits
        if (
            type(budget_value) is not tuple
            or len(budget_value) != _LOOKUP_BUDGET_FIELDS
            or any(type(v) is not int or not 1 <= v <= _MAX_TIMEOUT_MS for v in budget_value)
        ):
            raise OperationRefusedError("OPERATION_LOOKUP_NATIVE_BUDGET_REQUIRED")
        limits = cast("tuple[int, int]", budget_value)
        start = self.helper._now(self.clock)
        if _started_ns is not None and (
            type(_started_ns) is not int or _started_ns < 0 or start < _started_ns
        ):
            raise OperationRefusedError("OPERATION_LOOKUP_CLOCK_RETIRED")
        deadline = start + limits[0] * 1_000_000
        if _deadline_ns is not None:
            if type(_deadline_ns) is not int or _deadline_ns <= start:
                raise OperationRefusedError("OPERATION_LOOKUP_DEADLINE")
            deadline = min(deadline, _deadline_ns)
        last = start

        def check() -> None:
            nonlocal last
            stamp = self.helper._now(self.clock)
            if stamp < last or stamp >= deadline:
                raise OperationRefusedError("OPERATION_LOOKUP_CLOCK_RETIRED")
            last = stamp
            self._lookup_last_ns = stamp

        def measure() -> homes.PeerKernelStamp:
            check()
            operation = self.homes.begin_measure_peer(
                *native_peer,
                deadline_ns=deadline,
                cleanup_deadline_ns=deadline + limits[1] * 1_000_000,
            )
            try:
                while True:
                    check()
                    stamp = operation.poll()
                    if stamp is not None:
                        if (
                            type(stamp) is not self.policy.accounts_module.PeerKernelStamp
                            or (stamp.peer_pid, stamp.peer_uid) != native_peer[:2]
                        ):
                            raise OperationRefusedError("OPERATION_LOOKUP_NATIVE_PEER_REQUIRED")
                        stamp.__post_init__()
                        if not operation.closed:
                            raise OperationRefusedError("OPERATION_LOOKUP_MEASUREMENT_UNCONFIRMED")
                        check()
                        return cast("homes.PeerKernelStamp", stamp)
                    if operation.closed:
                        raise OperationRefusedError("OPERATION_LOOKUP_MEASUREMENT_REFUSED")
                    remaining = deadline - self.helper._now(self.clock)
                    select.select(
                        list(operation.descriptors),
                        [],
                        [],
                        min(0.01, max(0, remaining) / 1_000_000_000),
                    )
            finally:
                if not operation.closed:
                    operation.abort()
                    cleanup_end = deadline + limits[1] * 1_000_000
                    while not operation.closed and self.helper._now(self.clock) < cleanup_end:
                        # Poll errors are NOT cleanup proof; retain ownership and drain.
                        with suppress(OSError, RuntimeError, ValueError):
                            operation.poll()
                        if not operation.closed:
                            select.select(list(operation.descriptors), [], [], 0.001)
                    if not operation.closed:
                        raise OperationRefusedError(
                            "OPERATION_LOOKUP_MEASUREMENT_CLEANUP_UNCONFIRMED"
                        )

        self.policy._current()
        check()
        peer_before = measure()

        def final_check() -> None:
            peer_after = measure()
            for field in (
                "boot_id",
                "time_namespace",
                "peer_pid",
                "peer_uid",
                "peer_start_ticks",
                "peer_proc_dev",
                "peer_proc_ino",
                "peer_ns_dev",
                "peer_ns_ino",
            ):
                if getattr(peer_before, field) != getattr(peer_after, field):
                    raise OperationRefusedError("OPERATION_LOOKUP_NATIVE_PEER_CHANGED")
            if peer_after.monotonic_ns < peer_before.monotonic_ns:
                raise OperationRefusedError("OPERATION_LOOKUP_PEER_CLOCK_ROLLBACK")
            self.policy._current()
            check()

        claim_sha, terminal = _lookup_prefix(
            self.policy.accounts_module, original, core_claim, check, final_check=final_check
        )
        check()
        return {
            "format": "helper.account-operation.lookup.reply.v1",
            "nonce": nonce,
            "request_sha256": digest(canonical(original)),
            "core_dispatch_claim_sha256": core_claim,
            "state": "ABSENT"
            if claim_sha is None
            else "UNRESOLVED"
            if terminal is None
            else "FOUND",
            "root_claim_sha256": claim_sha,
            "terminal_sha256": None if terminal is None else digest(canonical(terminal)),
            "terminal": terminal,
        }

    def _capture(  # noqa: C901, PLR0912, PLR0915 -- One owned child and unconditional native cleanup.
        self, lease: AccountOperationLease, phase: str, connection: socket.socket, run_root: Path
    ) -> _CapturedProbe:
        helper = self.helper
        self._spawn_attempted = False
        if (
            type(lease) is not AccountOperationLease
            or lease.launch.policy is not self.policy
            or lease.owner is not self.homes
        ):
            raise OperationRefusedError("OPERATION_SAME_OWNER_LEASE_REQUIRED")
        state_phase = "LOGOUT" if phase == "LOGOUT" else "VERIFY"
        lease.revalidate(state_phase + "_STARTED")
        claim = lease.claim
        if claim is None:
            raise OperationRefusedError("OPERATION_ROOT_CLAIM_REQUIRED")
        claim.record(state_phase + "_STARTED")
        profile = lease.profile
        row = self.policy._selected(profile.provider)
        launch = helper.Launch(
            row.provider,
            row.uid,
            row.binary,
            lease.home.home,
            row.pin,
            profile.timeout_ms,
            (),
            "LOGOUT" if phase == "LOGOUT" else "CALL",
            "" if phase == "LOGOUT" else "STATUS",
            protocol_version=1,
        )
        self.policy.verify_tree(launch)
        # Refuse pre-existing activity; never sweep another account to admit this one.
        if helper._orphans(launch.cli_uid):
            raise OperationRefusedError("OPERATION_ACCOUNT_BUSY")
        paths = helper._stage(run_root, launch.cli_uid)
        child = None
        completed = False
        primary = None
        out, err = bytearray(), bytearray()
        try:
            invocation = self.policy.render(launch, paths)
            expected = (
                profile.logout["argv"] if phase == "LOGOUT" else profile.verifier["status_argv"]
            )
            if invocation.argv != tuple(cast("tuple[str, ...]", expected)):
                raise OperationRefusedError("OPERATION_FROZEN_COMMAND_CHANGED")  # noqa: TRY301 -- Preserve owned native cleanup in finally.
            helper._invocation(invocation, launch, paths)
            lease.revalidate(phase + "_FORK")
            helper._prelaunch_peer(connection)
            self._spawn_attempted = True
            child = helper._spawn(launch, paths, invocation, lease.context["expires_mono_ns"])
            helper._ready(child, connection, self.clock)
            # No descriptor is handed to attestd: Root owns and drains both streams.
            stdin, stdout, stderr = child.stdio
            os.close(stdin)
            child.stdio = (stdout, stderr)
            streams = {stdout: out, stderr: err}
            reason = "EXITED"
            while streams or not helper._exited(child.pid):
                lease.revalidate(phase + "_RUNNING")
                remaining = cast("int", lease.context["expires_mono_ns"]) - helper._now(self.clock)
                if remaining <= 0:
                    reason = "TIMEOUT"
                    break
                rss = helper._uid_rss(row.uid)
                child.peak_rss_bytes = max(child.peak_rss_bytes, rss)
                if rss > helper.RSS_CAP_BYTES:
                    reason = "RSS_LIMIT"
                    break
                ready = select.select(
                    [connection, *streams], [], [], min(remaining, helper.RSS_INTERVAL_NS) / 1e9
                )[0]
                if connection in ready:
                    reason = helper._control_reason(connection)
                    child.control_consumed = True
                    self.control_consumed = True
                    break
                for fd in tuple(streams):
                    if fd not in ready:
                        continue
                    part = os.read(fd, 65536)
                    if not part:
                        del streams[fd]
                    else:
                        cap = 4194304 if fd == stdout else 262144
                        if len(streams[fd]) + len(part) > cap:
                            raise OperationRefusedError("OPERATION_OUTPUT_LIMIT")  # noqa: TRY301 -- Unconditional owned child cleanup below.
                        streams[fd].extend(part)
                if reason != "EXITED":
                    break
            status = helper._terminate(child, self.clock)
            terminal = {
                "type": "helper.exit",
                "version": 1,
                "reason": reason,
                "wait_status": status,
                "peak_rss_bytes": child.peak_rss_bytes,
                "cleanup": "UNCONFIRMED",
            }
            completed = True
        except BaseException as error:
            primary = error
            if helper._contains_cleanup_failure(error):
                self._cleanup_failed = True
            raise
        finally:
            try:
                helper._finish_stage(
                    child, paths, self.clock, uid=row.uid, completed=completed, handed_off=False
                )
            except BaseException as cleanup:
                self._cleanup_failed = True
                self._cleanup_state = "UNCONFIRMED"
                if child is not None and child.wait_status is not None:
                    try:
                        claim.record(
                            "UNKNOWN",
                            {
                                "phase": phase,
                                "native_wait_status": child.wait_status,
                                "peak_rss_bytes": child.peak_rss_bytes,
                                "cleanup": "UNCONFIRMED",
                                "capture_complete": False,
                                "stdout_prefix_bytes": len(out),
                                "stderr_prefix_bytes": len(err),
                                "stdout_prefix_sha256": digest(bytes(out)),
                                "stderr_prefix_sha256": digest(bytes(err)),
                            },
                        )
                    except BaseException as history_error:  # noqa: BLE001 -- Preserve native cleanup and history failures together.
                        errors = (
                            [cleanup, history_error]
                            if primary is None
                            else [primary, cleanup, history_error]
                        )
                        raise BaseExceptionGroup(
                            "Root cleanup and failure history failed", errors
                        ) from None
                if primary is not None:
                    raise BaseExceptionGroup(
                        "Root account phase and cleanup failed", [primary, cleanup]
                    ) from None
                raise
            if not self._cleanup_failed:
                self._cleanup_state = (
                    "COMPLETE" if self._spawn_attempted else self._previous_cleanup
                )
            else:
                self._cleanup_state = "UNCONFIRMED"
            if primary is not None and child is not None and child.wait_status is not None:
                try:
                    claim.record(
                        phase + "_FINISHED",
                        {
                            "native_wait_status": child.wait_status,
                            "peak_rss_bytes": child.peak_rss_bytes,
                            "cleanup": self._cleanup_state,
                            "capture_complete": False,
                            "stdout_prefix_bytes": len(out),
                            "stderr_prefix_bytes": len(err),
                            "stdout_prefix_sha256": digest(bytes(out)),
                            "stderr_prefix_sha256": digest(bytes(err)),
                        },
                    )
                except BaseException as history_error:  # noqa: BLE001 -- Preserve both native failure and durable-history failure.
                    raise BaseExceptionGroup(
                        "Root phase failure and history failure", [primary, history_error]
                    ) from None
        terminal["cleanup"] = self._cleanup_state
        probe = _CapturedProbe(
            self._key, lease, phase, MappingProxyType(terminal), bytes(out), bytes(err)
        )
        if phase == "LOGOUT":
            claim.record("LOGOUT_FINISHED", self._receipt(probe, "UNKNOWN"))
        return probe

    def _receipt(self, probe: _CapturedProbe, verdict: str) -> dict[str, object]:
        if probe.owner is not self._key:
            raise OperationRefusedError("OPERATION_NATIVE_CAPTURE_REQUIRED")
        verifier = probe.lease.profile.verifier
        return {
            "phase": probe.phase,
            "terminal": dict(probe.terminal),
            "stdout_bytes": len(probe.stdout),
            "stderr_bytes": len(probe.stderr),
            "stdout_sha256": digest(probe.stdout),
            "stderr_sha256": digest(probe.stderr),
            "detector_id": verifier["parser_id"] if probe.phase != "LOGOUT" else None,
            "detector_sha256": probe.lease.profile.verifier_sha256
            if probe.phase != "LOGOUT"
            else None,
            "verdict": verdict,
        }

    def verify_signed_out(
        self,
        probe: _CapturedProbe,
        profile: RegisteredAccountOperationProfile,
        lease: AccountOperationLease,
    ) -> _SignedOut:
        if (
            type(probe) is not _CapturedProbe
            or probe.owner is not self._key
            or probe.lease is not lease
            or probe.phase != "POST_LOGOUT_STATUS"
            or profile is not lease.profile
        ):
            raise OperationRefusedError("OPERATION_OWNED_PROBE_REQUIRED")
        lease.revalidate("VERIFIED_SIGNED_OUT")
        if (
            probe.terminal["reason"] != "EXITED"
            or probe.terminal["wait_status"] != profile.verifier["signed_out_wait_status"]
            or probe.terminal["cleanup"] != "COMPLETE"
        ):
            raise OperationRefusedError("OPERATION_STATUS_NOT_VERIFIED")
        if not _signed_out_parser(profile, probe.stdout, probe.stderr):
            raise OperationRefusedError("OPERATION_SIGNED_OUT_UNKNOWN")
        if lease.claim is None:
            raise OperationRefusedError("OPERATION_ROOT_CLAIM_REQUIRED")
        lease.claim.record("VERIFIED_SIGNED_OUT", self._receipt(probe, "VERIFIED_SIGNED_OUT"))
        return _SignedOut(self._key, lease, probe)

    def _inventory(
        self,
        lease: AccountOperationLease,
        parent: int,
        device: int,
        mount: int,
        entries: list[tuple[int, str, os.stat_result, int | None]],
    ) -> None:
        for name in os.listdir(parent):
            lease.revalidate("DELETE_INVENTORY")
            info = os.stat(name, dir_fd=parent, follow_symlinks=False)
            if info.st_uid != lease.home.cli_uid or info.st_dev != device:
                raise OperationRefusedError("OPERATION_DELETE_FOREIGN_ENTRY")
            if stat.S_ISREG(info.st_mode):
                if info.st_nlink != 1 or stat.S_IMODE(info.st_mode) not in {0o400, 0o600}:
                    raise OperationRefusedError("OPERATION_DELETE_FILE_CUSTODY")
                fd = os.open(
                    name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC, dir_fd=parent
                )
                try:
                    if os.fstat(fd) != info or _mount_id(fd) != mount:
                        raise OperationRefusedError("OPERATION_DELETE_FILE_CHANGED")
                finally:
                    os.close(fd)
                entries.append((parent, name, info, None))
            elif stat.S_ISDIR(info.st_mode) and stat.S_IMODE(info.st_mode) == _HOME_MODE:
                fd = os.open(
                    name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=parent
                )
                try:
                    if os.fstat(fd) != info or _mount_id(fd) != mount:
                        raise OperationRefusedError("OPERATION_DELETE_MOUNT_CHANGED")  # noqa: TRY301 -- Preserve owned native cleanup in finally.
                    entries.append((parent, name, info, fd))
                    self._inventory(lease, fd, device, mount, entries)
                except BaseException:
                    # The entry list owns this FD from append until caller cleanup.
                    if not any(item[3] == fd for item in entries):
                        os.close(fd)
                    raise
            else:
                raise OperationRefusedError("OPERATION_DELETE_SPECIAL_ENTRY")

    def remove_home(  # noqa: PLR0912 -- All destructive steps share the same held native identity.
        self, lease: AccountOperationLease, observation: _SignedOut
    ) -> None:
        if (
            type(observation) is not _SignedOut
            or observation.owner is not self._key
            or observation.lease is not lease
            or lease.launch.request["purpose"] != "REMOVE"
        ):
            raise OperationRefusedError("OPERATION_OWNED_SIGNED_OUT_REQUIRED")
        lease.revalidate("DELETE_STARTED")
        helper = self.helper
        # Same provider lease remains held; do not delete under a live CLI UID.
        if not helper._wait_uid(lease.home.cli_uid, self.clock):
            raise OperationRefusedError("OPERATION_HOME_STILL_ACTIVE")
        home = lease.home.bindings[-1]
        parent = lease.home.bindings[-2]
        entries: list[tuple[int, str, os.stat_result, int | None]] = []
        try:
            self._inventory(
                lease, home.descriptor, home.identity[0], _mount_id(home.descriptor), entries
            )
            lease.revalidate("DELETE_COMMIT")
            if lease.claim is None:
                raise OperationRefusedError("OPERATION_ROOT_CLAIM_REQUIRED")
            lease.claim.record("DELETE_STARTED")
            for fd, name, info, directory in reversed(entries):
                lease.revalidate("DELETE_ENTRY")
                if _entry_identity(
                    os.stat(name, dir_fd=fd, follow_symlinks=False)
                ) != _entry_identity(info):
                    raise OperationRefusedError("OPERATION_DELETE_ENTRY_CHANGED")
                if directory is None:
                    if os.stat(name, dir_fd=fd, follow_symlinks=False).st_nlink != 1:
                        raise OperationRefusedError("OPERATION_DELETE_HARDLINK_CHANGED")
                    os.unlink(name, dir_fd=fd)
                else:
                    os.rmdir(name, dir_fd=fd)
                os.fsync(fd)
            # Recheck bound HOME and catalog immediately before anchored removal.
            lease.revalidate("DELETE_HOME")
            os.rmdir("home", dir_fd=parent.descriptor)
            os.fsync(parent.descriptor)
            try:
                os.stat("home", dir_fd=parent.descriptor, follow_symlinks=False)
            except FileNotFoundError:
                pass
            else:
                raise OperationRefusedError("OPERATION_HOME_ABSENCE_UNCONFIRMED")
            lease.claim.record(
                "HOME_REMOVED",
                {
                    "catalog_sha256": digest(lease.home.catalog),
                    "home_identity": list(home.identity),
                },
            )
        finally:
            for _fd, _name, _info, directory in reversed(entries):
                if directory is not None:
                    os.close(directory)

    def _failure_cleanup_state(self, error: BaseException) -> str:
        if self.helper._contains_cleanup_failure(error):
            self._cleanup_failed = True
            self._cleanup_state = "UNCONFIRMED"
        elif self._spawn_attempted is False and not self._cleanup_failed:
            self._cleanup_state = self._previous_cleanup
        return self._cleanup_state

    def run(  # noqa: PLR0915 -- Actual claim, phase outcomes and durable UNKNOWN share one owner.
        self,
        launch: OwnedAccountOperationLaunch,
        peer: tuple[int, int, int],
        connection: socket.socket,
        *,
        run_root: Path,
    ) -> dict[str, object]:
        helper = self.helper
        if (
            type(launch) is not OwnedAccountOperationLaunch
            or launch.policy is not self.policy
            or helper._peer(connection) != peer
        ):
            raise OperationRefusedError("OPERATION_NATIVE_CHANNEL_REQUIRED")
        self._cleanup_state = "NOT_STARTED"
        self._cleanup_failed = False
        self._spawn_attempted = None
        self._previous_cleanup = "NOT_STARTED"
        req = dict(launch.request)
        phases: list[dict[str, object]] = []
        result = {
            k: v
            for k, v in req.items()
            if k
            not in {
                "account_operation_version",
                "action",
                "boot_id",
                "time_namespace",
                "issued_mono_ns",
                "expires_mono_ns",
            }
        }
        result.update(
            format="helper.account-operation.exit.v1",
            core_dispatch_claim_sha256=launch.core_claim,
            root_claim_id=None,
            root_claim_sha256=None,
            disposition="REFUSED",
            effect="NONE_PROVEN",
            cleanup="NOT_STARTED",
            reason="PROFILE_HELD",
            phases=phases,
            home_custody_sha256=None,
            home_outcome="UNCHANGED",
        )
        retained = existing_operation_claim(launch)
        if retained is not None:
            claim_data = retained
            # RUN is never a retained-result lookup or a renewed execution.
            result.update(
                root_claim_id=claim_data["root_claim_id"],
                root_claim_sha256=claim_data["sha256"],
                disposition="UNKNOWN",
                effect="UNKNOWN",
                cleanup="UNCONFIRMED",
                reason="REQUEST_REPLAYED",
                home_outcome="UNKNOWN",
            )
            return result
        if launch.profile is None:
            return result
        if helper._orphans(self.policy._selected(launch.profile.provider).uid):
            result["reason"] = "ACCOUNT_BUSY"
            return result
        lease = None
        claimed = False
        try:
            lease = self.homes.resolve_account_operation(launch, peer, None)
            claim = self.homes.claim_account_operation(lease)
            claimed = True
            result.update(
                root_claim_id=claim.claim_id,
                root_claim_sha256=digest(claim.raw),
                home_custody_sha256=digest(lease.home.catalog),
            )
            helper._send_frame(
                connection,
                {
                    "format": "helper.account-operation.ready.v1",
                    "operation_id": req["operation_id"],
                    "start_nonce": req["start_nonce"],
                },
            )
            self._previous_cleanup = self._cleanup_state
            self._spawn_attempted = None
            self._cleanup_state = "UNCONFIRMED"
            logout = self._capture(lease, "LOGOUT", connection, run_root)
            result["cleanup"] = self._cleanup_state
            phases.append(
                self._receipt(
                    logout,
                    "LOGOUT_COMMAND_COMPLETE"
                    if logout.terminal["reason"] == "EXITED" and logout.terminal["wait_status"] == 0
                    else "UNKNOWN",
                )
            )
            if logout.terminal["reason"] != "EXITED" or logout.terminal["wait_status"] != 0:
                raise OperationRefusedError("OPERATION_LOGOUT_FAILED")  # noqa: TRY301 -- Preserve owned native cleanup in finally.
            self._previous_cleanup = self._cleanup_state
            self._spawn_attempted = None
            self._cleanup_state = "UNCONFIRMED"
            probe = self._capture(lease, "POST_LOGOUT_STATUS", connection, run_root)
            result["cleanup"] = self._cleanup_state
            phases.append(self._receipt(probe, "UNKNOWN"))
            observation = self.verify_signed_out(probe, lease.profile, lease)
            phases[-1] = self._receipt(probe, "VERIFIED_SIGNED_OUT")
            result.update(effect="SIGNED_OUT", disposition="COMPLETED", reason=None)
            if req["purpose"] == "REMOVE":
                self.remove_home(lease, observation)
                result.update(effect="REMOVED", home_outcome="REMOVED_VERIFIED")
            claim.record("TERMINAL", result)
        except (OperationRefusedError, helper.HelperError, OSError, ValueError) as error:
            result["cleanup"] = self._failure_cleanup_state(error)
            if claimed:
                result.update(
                    disposition="UNKNOWN",
                    effect="UNKNOWN",
                    reason="EFFECT_UNKNOWN",
                    home_outcome="UNKNOWN" if req["purpose"] == "REMOVE" else "UNCHANGED",
                )
                try:
                    if lease is None or lease.claim is None:
                        raise OperationRefusedError("OPERATION_ROOT_CLAIM_REQUIRED")
                    lease.claim.record("UNKNOWN", result)
                except (OSError, ValueError):
                    # Journal/publication debt cannot invent or erase CLI containment.
                    result["reason"] = "ROOT_IO_REFUSED"
        finally:
            if lease is not None:
                lease.close()
        return result
