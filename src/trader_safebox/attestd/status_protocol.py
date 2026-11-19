"""Closed local STATUS DATA codecs; none of these records proves execution/authentication."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final, Protocol, cast

from trader_safebox.attestd.spawn_profile import LaunchProfile

if TYPE_CHECKING:
    from trader_safebox.attestd.helper_client import TerminalReceipt

MAX_STATUS_BYTES: Final = 8192
STDOUT_CAP: Final = 4 * 1024 * 1024
STDERR_CAP: Final = 256 * 1024
_MAX_NS: Final = 2**63 - 1
_SHA: Final = re.compile(r"[0-9a-f]{64}")
_ACCOUNT: Final = re.compile(r"acc_[0-9A-HJKMNP-TV-Z]{26}")
_SESSION: Final = re.compile(r"sgn_[0-9A-HJKMNP-TV-Z]{26}")
_TOKEN: Final = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}")
_BOOT: Final = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")
_DOMAIN: Final = re.compile(r"(?:time:\[[1-9][0-9]{0,19}\]|kernel-global)")
_NONCE: Final = re.compile(r"[0-9a-f]{32}")
_REQUEST: Final = frozenset(
    {"type", "version", "account_id", "session_id", "operation_id", "context_sha256"}
)
_IDENTITY: Final = frozenset(
    {"provider_id", "runner_uid", "account_id", "session_id", "operation_id", "context_sha256"}
)
_OUTPUT: Final = _IDENTITY | {
    "type",
    "version",
    "cli_version",
    "tree_sha256",
    "terminal",
    "output_stop",
    "stdout_bytes",
    "stderr_bytes",
    "stdout_sha256",
    "stderr_sha256",
}
_REFUSED: Final = _IDENTITY | {"type", "version", "code"}
_STOPS: Final = frozenset(
    {"TIMEOUT", "CANCELLED", "RSS_LIMIT", "OUTPUT_LIMIT", "SIGN_IN_PROMPT", "SPAWN_ERROR"}
)
_CODES: Final = frozenset(
    {
        "NOT_SIGNED_IN",
        "ACCOUNT_METADATA_REFUSED",
        "PROFILE_HELD",
        "SLOT_BUSY",
        "SIGN_IN_IN_PROGRESS",
        "CANCELLED",
    }
)


class StatusProtocolError(ValueError):
    """Constant public protocol refusal; never includes context/output bytes."""


class StatusNotStartedError(StatusProtocolError):
    """Only a local fence BEFORE credential request bytes; CLOCK/connect never spawn."""


def _text(value: object, pattern: re.Pattern[str]) -> str:
    if type(value) is not str or pattern.fullmatch(value) is None:
        raise StatusProtocolError("invalid STATUS field")
    return value


def _count(value: object, cap: int) -> int:
    if type(value) is not int or not 0 <= value <= cap:
        raise StatusProtocolError("invalid STATUS count")
    return value


def _pairs(rows: list[tuple[str, object]]) -> dict[str, object]:
    result = dict(rows)
    if len(result) != len(rows):
        raise StatusProtocolError("duplicate STATUS field")
    return result


def _number(_value: str) -> object:
    raise StatusProtocolError("invalid STATUS number")


def _json(value: dict[str, object]) -> bytes:
    data = json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode(
        "ascii"
    )
    if not 0 < len(data) <= MAX_STATUS_BYTES:
        raise StatusProtocolError("STATUS metadata exceeds bound")
    return data


def _object(raw: bytes) -> dict[str, object]:
    if type(raw) is not bytes or not 0 < len(raw) <= MAX_STATUS_BYTES or not raw.isascii():
        raise StatusProtocolError("invalid STATUS bytes")
    try:
        value: object = json.loads(
            raw, object_pairs_hook=_pairs, parse_float=_number, parse_constant=_number
        )
    except (ValueError, UnicodeError, RecursionError):
        raise StatusProtocolError("invalid STATUS JSON") from None
    if type(value) is not dict or _json(value) != raw:
        raise StatusProtocolError("noncanonical STATUS metadata")
    return cast("dict[str,object]", value)


@dataclass(frozen=True, slots=True)
class AccountStatusRequestV1:
    account_id: str
    session_id: str
    operation_id: str
    context_sha256: str

    def __post_init__(self) -> None:
        for value, pattern in (
            (self.account_id, _ACCOUNT),
            (self.session_id, _SESSION),
            (self.operation_id, _SHA),
            (self.context_sha256, _SHA),
        ):
            _text(value, pattern)


def encode_status_request(value: AccountStatusRequestV1) -> bytes:
    if type(value) is not AccountStatusRequestV1:
        raise StatusProtocolError("invalid STATUS request type")
    value.__post_init__()
    return _json(
        {
            "type": "account.status",
            "version": "1",
            "account_id": value.account_id,
            "session_id": value.session_id,
            "operation_id": value.operation_id,
            "context_sha256": value.context_sha256,
        }
    )


def decode_status_request(raw: bytes) -> AccountStatusRequestV1:
    row = _object(raw)
    if (
        set(row) != _REQUEST
        or row["type"] != "account.status"
        or type(row["version"]) is not str
        or row["version"] != "1"
    ):
        raise StatusProtocolError("invalid STATUS request schema")
    value = AccountStatusRequestV1(
        *(
            _text(row[name], pattern)
            for name, pattern in (
                ("account_id", _ACCOUNT),
                ("session_id", _SESSION),
                ("operation_id", _SHA),
                ("context_sha256", _SHA),
            )
        )
    )
    if encode_status_request(value) != raw:
        raise StatusProtocolError("invalid STATUS request encoding")
    return value


@dataclass(frozen=True, slots=True)
class StatusBinding:
    provider_id: str
    runner_uid: int
    cli_uid: int
    request: AccountStatusRequestV1
    issued_mono_ns: int
    expires_mono_ns: int
    boot_id: str
    time_namespace: str
    start_nonce: str

    @property
    def context_ref(self) -> str:
        return "status/" + self.provider_id + ".json"

    def __post_init__(self) -> None:
        _text(self.provider_id, _TOKEN)
        encode_status_request(self.request)
        if (
            _count(self.cli_uid, _MAX_NS) == 0
            or self.runner_uid != self.cli_uid + 30
            or type(self.runner_uid) is not int
        ):
            raise StatusProtocolError("invalid STATUS UID binding")
        issued = _count(self.issued_mono_ns, _MAX_NS)
        expires = _count(self.expires_mono_ns, _MAX_NS)
        if not 0 < expires - issued <= 300000 * 1_000_000:
            raise StatusProtocolError("invalid STATUS lifetime")
        _text(self.boot_id, _BOOT)
        _text(self.time_namespace, _DOMAIN)
        _text(self.start_nonce, _NONCE)


class StatusBindingPort(Protocol):
    async def for_status(
        self,
        profile: LaunchProfile,
        account_id: str,
        core_signin_session_id: str,
        operation_id: str,
        context_sha256: str,
    ) -> StatusBinding: ...
    async def revalidate_status(
        self, binding: StatusBinding, profile: LaunchProfile
    ) -> StatusBinding:
        """Cached native proof only; never a nested CLOCK after helper authentication."""
        ...


def validate_status_binding(
    binding: StatusBinding, profile: LaunchProfile, request: AccountStatusRequestV1
) -> None:
    if type(binding) is not StatusBinding or type(profile) is not LaunchProfile:
        raise StatusProtocolError("invalid STATUS binding type")
    binding.__post_init__()
    profile.require_ready()
    encode_status_request(request)
    if binding.request != request or (binding.provider_id, binding.runner_uid, binding.cli_uid) != (
        profile.provider,
        profile.runner_uid,
        profile.cli_uid,
    ):
        raise StatusProtocolError("foreign STATUS binding")


@dataclass(frozen=True, slots=True)
class StatusRefused:
    provider_id: str
    runner_uid: int
    request: AccountStatusRequestV1
    code: str

    def __post_init__(self) -> None:
        _identity(self.provider_id, self.runner_uid, self.request)
        if type(self.code) is not str or self.code not in _CODES:
            raise StatusProtocolError("invalid STATUS refusal")


@dataclass(frozen=True, slots=True)
class StatusOutput:
    provider_id: str
    runner_uid: int
    request: AccountStatusRequestV1
    cli_version: str
    tree_sha256: str
    terminal: TerminalReceipt
    output_stop: str | None
    stdout_bytes: int
    stderr_bytes: int
    stdout_sha256: str
    stderr_sha256: str

    def __post_init__(self) -> None:
        from trader_safebox.attestd.helper_client import (  # noqa: PLC0415 -- helper imports the request codec; receipt validation is lazy.
            HelperError,
            TerminalReceipt,
            decode_terminal,
        )

        _identity(self.provider_id, self.runner_uid, self.request)
        _text(self.cli_version, _TOKEN)
        _text(self.tree_sha256, _SHA)
        if type(self.terminal) is not TerminalReceipt or any(
            value is not None and type(value) is not int
            for value in (self.terminal.exit_code, self.terminal.signal)
        ):
            raise StatusProtocolError("invalid STATUS terminal type")
        try:
            decoded = decode_terminal(_terminal(self.terminal))
        except HelperError:
            raise StatusProtocolError("invalid STATUS terminal") from None
        if decoded != self.terminal:
            raise StatusProtocolError("contradictory STATUS terminal")
        if self.output_stop is not None and (
            type(self.output_stop) is not str or self.output_stop not in _STOPS
        ):
            raise StatusProtocolError("invalid STATUS stop")
        _count(self.stdout_bytes, STDOUT_CAP)
        _count(self.stderr_bytes, STDERR_CAP)
        _text(self.stdout_sha256, _SHA)
        _text(self.stderr_sha256, _SHA)


def _identity(provider: str, uid: int, request: AccountStatusRequestV1) -> dict[str, object]:
    _text(provider, _TOKEN)
    if _count(uid, _MAX_NS) == 0:
        raise StatusProtocolError("invalid STATUS peer")
    encode_status_request(request)
    return {
        "provider_id": provider,
        "runner_uid": uid,
        "account_id": request.account_id,
        "session_id": request.session_id,
        "operation_id": request.operation_id,
        "context_sha256": request.context_sha256,
    }


def _terminal(receipt: TerminalReceipt) -> dict[str, object]:
    return {
        "type": "helper.exit",
        "version": 1,
        "reason": receipt.reason,
        "wait_status": receipt.wait_status,
        "peak_rss_bytes": receipt.peak_rss_bytes,
        "cleanup": "COMPLETE",
    }


def encode_status_reply(value: StatusOutput | StatusRefused) -> bytes:
    if type(value) not in (StatusOutput, StatusRefused):
        raise StatusProtocolError("invalid STATUS reply type")
    value.__post_init__()
    row = _identity(value.provider_id, value.runner_uid, value.request)
    if isinstance(value, StatusRefused):
        row.update({"type": "account.status.refused", "version": "1", "code": value.code})
    else:
        row.update(
            {
                "type": "account.status.output",
                "version": "1",
                "cli_version": value.cli_version,
                "tree_sha256": value.tree_sha256,
                "terminal": _terminal(value.terminal),
                "output_stop": value.output_stop,
                "stdout_bytes": value.stdout_bytes,
                "stderr_bytes": value.stderr_bytes,
                "stdout_sha256": value.stdout_sha256,
                "stderr_sha256": value.stderr_sha256,
            }
        )
    return _json(row)


def decode_status_reply(raw: bytes) -> StatusOutput | StatusRefused:
    from trader_safebox.attestd.helper_client import HelperError, decode_terminal  # noqa: PLC0415 -- no import cycle at codec module initialization.

    row = _object(raw)
    if row.get("version") != "1" or type(row.get("version")) is not str:
        raise StatusProtocolError("invalid STATUS reply version")
    kind = row.get("type")
    if (kind == "account.status.output" and set(row) != _OUTPUT) or (
        kind == "account.status.refused" and set(row) != _REFUSED
    ):
        raise StatusProtocolError("invalid STATUS reply schema")
    if type(kind) is not str or kind not in {"account.status.output", "account.status.refused"}:
        raise StatusProtocolError("invalid STATUS reply type")
    request = AccountStatusRequestV1(
        *(
            _text(row[name], pattern)
            for name, pattern in (
                ("account_id", _ACCOUNT),
                ("session_id", _SESSION),
                ("operation_id", _SHA),
                ("context_sha256", _SHA),
            )
        )
    )
    provider = _text(row["provider_id"], _TOKEN)
    uid = _count(row["runner_uid"], _MAX_NS)
    if kind == "account.status.refused":
        value: StatusOutput | StatusRefused = StatusRefused(
            provider, uid, request, cast("str", row["code"])
        )
    else:
        if type(row["terminal"]) is not dict:
            raise StatusProtocolError("invalid STATUS terminal schema")
        try:
            terminal = decode_terminal(cast("dict[str,object]", row["terminal"]))
        except HelperError:
            raise StatusProtocolError("invalid STATUS terminal") from None
        value = StatusOutput(
            provider,
            uid,
            request,
            _text(row["cli_version"], _TOKEN),
            _text(row["tree_sha256"], _SHA),
            terminal,
            cast("str | None", row["output_stop"]),
            _count(row["stdout_bytes"], STDOUT_CAP),
            _count(row["stderr_bytes"], STDERR_CAP),
            _text(row["stdout_sha256"], _SHA),
            _text(row["stderr_sha256"], _SHA),
        )
    if encode_status_reply(value) != raw:
        raise StatusProtocolError("invalid STATUS reply encoding")
    return value


# Explicit version2 DATA only. The old request/reply codecs remain version1-only;
# no generic request router, native binding or execution consumer is added here.
_CURRENT_REQUEST: Final = _REQUEST - {"session_id"}
_CURRENT_OUTPUT: Final = _OUTPUT - {"session_id"}
_CURRENT_REFUSED: Final = _REFUSED - {"session_id"}


@dataclass(frozen=True, slots=True)
class AccountStatusRequestV2:
    account_id: str
    operation_id: str
    context_sha256: str

    def __post_init__(self) -> None:
        _text(self.account_id, _ACCOUNT)
        _text(self.operation_id, _SHA)
        _text(self.context_sha256, _SHA)


def encode_status_request_v2(value: AccountStatusRequestV2) -> bytes:
    if type(value) is not AccountStatusRequestV2:
        raise StatusProtocolError("invalid current STATUS request type")
    value.__post_init__()
    return _json(
        {
            "type": "account.status",
            "version": "2",
            "account_id": value.account_id,
            "operation_id": value.operation_id,
            "context_sha256": value.context_sha256,
        }
    )


def decode_status_request_v2(raw: bytes) -> AccountStatusRequestV2:
    row = _object(raw)
    if set(row) != _CURRENT_REQUEST or row["type"] != "account.status" or row["version"] != "2":
        raise StatusProtocolError("invalid current STATUS request schema")
    value = AccountStatusRequestV2(
        _text(row["account_id"], _ACCOUNT),
        _text(row["operation_id"], _SHA),
        _text(row["context_sha256"], _SHA),
    )
    if encode_status_request_v2(value) != raw:
        raise StatusProtocolError("invalid current STATUS request encoding")
    return value


def _current_identity(
    provider: str, uid: int, request: AccountStatusRequestV2
) -> dict[str, object]:
    _text(provider, _TOKEN)
    if _count(uid, _MAX_NS) == 0:
        raise StatusProtocolError("invalid current STATUS peer")
    encode_status_request_v2(request)
    return {
        "provider_id": provider,
        "runner_uid": uid,
        "account_id": request.account_id,
        "operation_id": request.operation_id,
        "context_sha256": request.context_sha256,
    }


@dataclass(frozen=True, slots=True)
class StatusRefusedV2:
    provider_id: str
    runner_uid: int
    request: AccountStatusRequestV2
    code: str

    def __post_init__(self) -> None:
        _current_identity(self.provider_id, self.runner_uid, self.request)
        if type(self.code) is not str or self.code not in _CODES:
            raise StatusProtocolError("invalid current STATUS refusal")


@dataclass(frozen=True, slots=True)
class StatusOutputV2:
    provider_id: str
    runner_uid: int
    request: AccountStatusRequestV2
    cli_version: str
    tree_sha256: str
    terminal: TerminalReceipt
    output_stop: str | None
    stdout_bytes: int
    stderr_bytes: int
    stdout_sha256: str
    stderr_sha256: str

    def __post_init__(self) -> None:
        from trader_safebox.attestd.helper_client import (  # noqa: PLC0415 -- Original receipt validator; helper imports these codecs.
            HelperError,
            TerminalReceipt,
            decode_terminal,
        )

        _current_identity(self.provider_id, self.runner_uid, self.request)
        _text(self.cli_version, _TOKEN)
        _text(self.tree_sha256, _SHA)
        if type(self.terminal) is not TerminalReceipt or any(
            value is not None and type(value) is not int
            for value in (self.terminal.exit_code, self.terminal.signal)
        ):
            raise StatusProtocolError("invalid current STATUS terminal type")
        try:
            decoded = decode_terminal(_terminal(self.terminal))
        except HelperError:
            raise StatusProtocolError("invalid current STATUS terminal") from None
        if decoded != self.terminal:
            raise StatusProtocolError("contradictory current STATUS terminal")
        if self.output_stop is not None and (
            type(self.output_stop) is not str or self.output_stop not in _STOPS
        ):
            raise StatusProtocolError("invalid current STATUS stop")
        _count(self.stdout_bytes, STDOUT_CAP)
        _count(self.stderr_bytes, STDERR_CAP)
        _text(self.stdout_sha256, _SHA)
        _text(self.stderr_sha256, _SHA)


def encode_status_reply_v2(value: StatusOutputV2 | StatusRefusedV2) -> bytes:
    if type(value) not in (StatusOutputV2, StatusRefusedV2):
        raise StatusProtocolError("invalid current STATUS reply type")
    value.__post_init__()
    row = _current_identity(value.provider_id, value.runner_uid, value.request)
    if isinstance(value, StatusRefusedV2):
        row.update({"type": "account.status.refused", "version": "2", "code": value.code})
    else:
        row.update(
            {
                "type": "account.status.output",
                "version": "2",
                "cli_version": value.cli_version,
                "tree_sha256": value.tree_sha256,
                "terminal": _terminal(value.terminal),
                "output_stop": value.output_stop,
                "stdout_bytes": value.stdout_bytes,
                "stderr_bytes": value.stderr_bytes,
                "stdout_sha256": value.stdout_sha256,
                "stderr_sha256": value.stderr_sha256,
            }
        )
    return _json(row)


def decode_status_reply_v2(raw: bytes) -> StatusOutputV2 | StatusRefusedV2:
    from trader_safebox.attestd.helper_client import HelperError, decode_terminal  # noqa: PLC0415 -- Original lazy validator avoids import cycle.

    row = _object(raw)
    if type(row.get("version")) is not str or row["version"] != "2":
        raise StatusProtocolError("invalid current STATUS reply version")
    kind = row.get("type")
    if (kind == "account.status.output" and set(row) != _CURRENT_OUTPUT) or (
        kind == "account.status.refused" and set(row) != _CURRENT_REFUSED
    ):
        raise StatusProtocolError("invalid current STATUS reply schema")
    if type(kind) is not str or kind not in {"account.status.output", "account.status.refused"}:
        raise StatusProtocolError("invalid current STATUS reply type")
    request = AccountStatusRequestV2(
        _text(row["account_id"], _ACCOUNT),
        _text(row["operation_id"], _SHA),
        _text(row["context_sha256"], _SHA),
    )
    provider = _text(row["provider_id"], _TOKEN)
    uid = _count(row["runner_uid"], _MAX_NS)
    if kind == "account.status.refused":
        value: StatusOutputV2 | StatusRefusedV2 = StatusRefusedV2(
            provider, uid, request, cast("str", row["code"])
        )
    else:
        if type(row["terminal"]) is not dict:
            raise StatusProtocolError("invalid current STATUS terminal schema")
        try:
            terminal = decode_terminal(cast("dict[str, object]", row["terminal"]))
        except HelperError:
            raise StatusProtocolError("invalid current STATUS terminal") from None
        value = StatusOutputV2(
            provider,
            uid,
            request,
            _text(row["cli_version"], _TOKEN),
            _text(row["tree_sha256"], _SHA),
            terminal,
            cast("str | None", row["output_stop"]),
            _count(row["stdout_bytes"], STDOUT_CAP),
            _count(row["stderr_bytes"], STDERR_CAP),
            _text(row["stdout_sha256"], _SHA),
            _text(row["stderr_sha256"], _SHA),
        )
    if encode_status_reply_v2(value) != raw:
        raise StatusProtocolError("invalid current STATUS reply encoding")
    return value


@dataclass(frozen=True, slots=True)
class StatusBindingV2:
    """Current-account metadata DATA; native AccountBindings owns its proof."""

    provider_id: str
    runner_uid: int
    cli_uid: int
    request: AccountStatusRequestV2
    issued_mono_ns: int
    expires_mono_ns: int
    boot_id: str
    time_namespace: str
    start_nonce: str
    purpose: str
    account_add_record_hash: str
    activation_record_hash: str
    context_generation: int
    stable_installation_sha256: str
    observed_installation_sha256: str

    @property
    def context_ref(self) -> str:
        return "status/" + self.provider_id + ".json"

    def __post_init__(self) -> None:
        _text(self.provider_id, _TOKEN)
        encode_status_request_v2(self.request)
        if (
            _count(self.cli_uid, _MAX_NS) == 0
            or _count(self.runner_uid, _MAX_NS) != self.cli_uid + 30
            or type(self.purpose) is not str
            or self.purpose not in {"STARTUP", "VERIFIED_VERSION"}
            or _count(self.context_generation, _MAX_NS) == 0
        ):
            raise StatusProtocolError("invalid current STATUS binding")
        issued = _count(self.issued_mono_ns, _MAX_NS)
        expires = _count(self.expires_mono_ns, _MAX_NS)
        if not 0 < expires - issued <= 300000 * 1_000_000:
            raise StatusProtocolError("invalid current STATUS lifetime")
        _text(self.boot_id, _BOOT)
        _text(self.time_namespace, _DOMAIN)
        _text(self.start_nonce, _NONCE)
        for digest in (
            self.account_add_record_hash,
            self.activation_record_hash,
            self.stable_installation_sha256,
            self.observed_installation_sha256,
        ):
            _text(digest, _SHA)


class StatusBindingPortV2(Protocol):
    async def for_current_status(
        self, profile: LaunchProfile, request: AccountStatusRequestV2
    ) -> StatusBindingV2: ...

    async def revalidate_current_status(
        self, binding: StatusBindingV2, profile: LaunchProfile
    ) -> StatusBindingV2:
        """Cached native proof only; no nested CLOCK after Root authentication."""
        ...


def validate_status_binding_v2(
    binding: StatusBindingV2, profile: LaunchProfile, request: AccountStatusRequestV2
) -> None:
    if type(binding) is not StatusBindingV2 or type(profile) is not LaunchProfile:
        raise StatusProtocolError("invalid current STATUS binding type")
    binding.__post_init__()
    profile.require_ready()
    encode_status_request_v2(request)
    if binding.request != request or (binding.provider_id, binding.runner_uid, binding.cli_uid) != (
        profile.provider,
        profile.runner_uid,
        profile.cli_uid,
    ):
        raise StatusProtocolError("foreign current STATUS binding")
