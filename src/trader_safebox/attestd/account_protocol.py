"""Closed account-operation DATA codec. Decoding never grants execution authority."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import asdict, dataclass
from typing import Final, cast

MAX_BYTES: Final = 8192
RPC_BYTES: Final = 4096
MAX_NS: Final = 2**63 - 1
_STATUS_BYTE: Final = 255
_MAX_SIGNAL: Final = 64
_PHASE_COUNT: Final = 2
UIDS: Final = {
    "claude_cli": 1101,
    "agy_cli": 1102,
    "codex_cli": 1103,
    "grok_cli": 1104,
    "copilot_cli": 1105,
    "kimi_cli": 1106,
    "vibe_cli": 1107,
    "ollama": 1109,
}
_HASH: Final = re.compile(r"[0-9a-f]{64}")
_NONCE: Final = re.compile(r"[0-9a-f]{32}")
_ACCOUNT: Final = re.compile(r"acc_[0-9A-HJKMNP-TV-Z]{26}")
_REQUEST: Final = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}")
_REASONS: Final = frozenset(
    {
        "OPERATION_NOT_CURRENT",
        "ACCOUNT_BUSY",
        "ACCOUNT_REFUSED",
        "CONTEXT_REFUSED",
        "REQUEST_REPLAYED",
        "PROFILE_HELD",
        "BUDGET_UNAVAILABLE",
        "SIGNED_OUT_VERIFIER_UNAVAILABLE",
        "OFFICIAL_LOGOUT_UNCAPTURED",
        "NATIVE_IDENTITY_REFUSED",
        "DEADLINE",
        "CANCELLED",
        "CLEANUP_UNCONFIRMED",
        "EFFECT_UNKNOWN",
        "ROOT_IO_REFUSED",
        "JOURNAL_IO_REFUSED",
    }
)
CANCEL_REASONS: Final = frozenset({"CANCELLED", "DEADLINE", "SESSION_ENDED", "ACCOUNT_REVOKED"})


class AccountProtocolError(ValueError):
    """Fixed data-free protocol refusal."""


def require(*, condition: bool) -> None:
    if not condition:
        raise AccountProtocolError("account operation protocol refused")


def canonical(value: object, *, cap: int = MAX_BYTES) -> bytes:
    try:
        data = json.dumps(
            value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False
        ).encode("ascii")
    except (ValueError, TypeError, RecursionError):
        raise AccountProtocolError("account operation JSON refused") from None
    require(condition=0 < len(data) <= cap)
    return data


def _pairs(items: list[tuple[str, object]]) -> dict[str, object]:
    result = dict(items)
    require(condition=len(result) == len(items))
    return result


def _number(value: str) -> object:
    del value
    raise AccountProtocolError("account operation numeric form refused")


def decode(data: bytes, *, cap: int = MAX_BYTES) -> dict[str, object]:
    require(condition=type(data) is bytes and 0 < len(data) <= cap)
    try:
        value = json.loads(
            data.decode("ascii"),
            object_pairs_hook=_pairs,
            parse_constant=_number,
            parse_float=_number,
        )
    except (ValueError, UnicodeError, RecursionError):
        raise AccountProtocolError("account operation JSON refused") from None
    require(condition=type(value) is dict and canonical(value, cap=cap) == data)
    return cast("dict[str, object]", value)


def fields(value: object, names: set[str]) -> dict[str, object]:
    require(condition=type(value) is dict and set(value) == names)
    return cast("dict[str, object]", value)


def count(value: object, maximum: int = MAX_NS) -> int:
    require(condition=type(value) is int and 0 <= value <= maximum)
    return cast("int", value)


def text(value: object, pattern: re.Pattern[str]) -> str:
    require(condition=type(value) is str and pattern.fullmatch(value) is not None)
    return cast("str", value)


def digest(value: object) -> str:
    return text(value, _HASH)


def nonce(value: object) -> str:
    return text(value, _NONCE)


@dataclass(frozen=True, slots=True)
class AccountOperationRequest:
    provider_id: str
    account_id: str
    request_id: str
    purpose: str
    operation_id: str
    admin_record_hash: str
    intent_record_hash: str
    publication_record_hash: str
    context_sha256: str
    start_nonce: str
    boot_id: str
    time_namespace: str
    issued_mono_ns: int
    expires_mono_ns: int
    account_operation_version: int = 1
    action: str = "RUN"

    def __post_init__(self) -> None:
        require(
            condition=type(self.account_operation_version) is int
            and self.account_operation_version == 1
        )
        require(condition=self.action == "RUN" and self.purpose in {"LOGOUT", "REMOVE"})
        require(condition=type(self.provider_id) is str and self.provider_id in UIDS)
        text(self.account_id, _ACCOUNT)
        text(self.request_id, _REQUEST)
        for value in (
            self.operation_id,
            self.admin_record_hash,
            self.intent_record_hash,
            self.publication_record_hash,
            self.context_sha256,
        ):
            digest(value)
        nonce(self.start_nonce)
        text(self.boot_id, re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}"))
        text(self.time_namespace, re.compile(r"time:\[[1-9][0-9]{0,19}\]|kernel-global"))
        require(condition=count(self.issued_mono_ns) < count(self.expires_mono_ns))

    def bytes(self) -> bytes:
        self.__post_init__()
        return canonical(asdict(self))


def decode_request(data: bytes) -> AccountOperationRequest:
    value = fields(decode(data), set(AccountOperationRequest.__dataclass_fields__))
    try:
        result = AccountOperationRequest(**value)  # type: ignore[arg-type]
    except TypeError:
        raise AccountProtocolError("account operation request refused") from None
    require(condition=result.bytes() == data)
    return result


def correlate(row: dict[str, object], request: AccountOperationRequest) -> None:
    expected = asdict(request)
    for key in expected.keys() - {
        "action",
        "account_operation_version",
        "boot_id",
        "time_namespace",
        "issued_mono_ns",
        "expires_mono_ns",
    }:
        require(
            condition=row.get(key) == expected[key] and type(row.get(key)) is type(expected[key])
        )


def current_reply(data: bytes, token: str, request: AccountOperationRequest) -> dict[str, object]:
    row = fields(
        decode(data, cap=RPC_BYTES),
        {
            "format",
            "nonce",
            "request",
            "account_add_record_hash",
            "boot_id",
            "time_namespace",
            "issued_mono_ns",
            "expires_mono_ns",
            "runner_uid",
            "cli_uid",
            "cli_version",
            "tree_sha256",
            "installation_sha256",
            "budget_policy_sha256",
            "release",
            "stage",
        },
    )
    require(
        condition=row["format"] == "brain.account-operation.current.reply.v1"
        and row["nonce"] == token
    )
    require(condition=canonical(row["request"]) == request.bytes())
    for name in (
        "account_add_record_hash",
        "tree_sha256",
        "installation_sha256",
        "budget_policy_sha256",
    ):
        digest(row[name])
    require(condition=count(row["cli_uid"]) == UIDS[request.provider_id])
    require(condition=count(row["runner_uid"]) == UIDS[request.provider_id] + 30)
    require(condition=count(row["issued_mono_ns"]) < count(row["expires_mono_ns"]))
    text(row["boot_id"], re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}"))
    text(row["time_namespace"], re.compile(r"time:\[[1-9][0-9]{0,19}\]|kernel-global"))
    text(row["cli_version"], re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}"))
    require(
        condition=all(
            row[name] == getattr(request, name)
            for name in ("boot_id", "time_namespace", "issued_mono_ns", "expires_mono_ns")
        )
    )
    require(condition=row["stage"] in {"PUBLISHED", "DISPATCH_CLAIMED"})
    release = fields(
        row["release"], {"sv", "seq", "bundle_sha256", "table_sha256", "receipt_sha256"}
    )
    text(release["sv"], re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}"))
    require(condition=count(release["seq"]) > 0)
    for name in ("bundle_sha256", "table_sha256", "receipt_sha256"):
        digest(release[name])
    return row


def phase(value: object) -> dict[str, object]:
    row = fields(
        value,
        {
            "phase",
            "terminal",
            "stdout_bytes",
            "stderr_bytes",
            "stdout_sha256",
            "stderr_sha256",
            "detector_id",
            "detector_sha256",
            "verdict",
        },
    )
    require(condition=row["phase"] in {"LOGOUT", "POST_LOGOUT_STATUS"})
    terminal = fields(
        row["terminal"], {"type", "version", "reason", "wait_status", "peak_rss_bytes", "cleanup"}
    )
    require(
        condition=terminal["type"] == "helper.exit"
        and type(terminal["version"]) is int
        and terminal["version"] == 1
    )
    require(condition=terminal["cleanup"] == "COMPLETE")
    require(
        condition=terminal["reason"]
        in {"EXITED", "RSS_LIMIT", "TIMEOUT", "CANCELLED", "DISCONNECTED", "INVALID_CONTROL"}
    )
    status = count(terminal["wait_status"], 65535)
    require(
        condition=(status & _STATUS_BYTE == 0)
        or (0 < status <= _STATUS_BYTE and 1 <= status & 127 <= _MAX_SIGNAL)
    )
    count(terminal["peak_rss_bytes"])
    count(row["stdout_bytes"], 4 * 1024 * 1024)
    count(row["stderr_bytes"], 256 * 1024)
    digest(row["stdout_sha256"])
    digest(row["stderr_sha256"])
    if row["phase"] == "LOGOUT":
        require(condition=row["detector_id"] is None and row["detector_sha256"] is None)
        require(condition=row["verdict"] in {"LOGOUT_COMMAND_COMPLETE", "UNKNOWN"})
    else:
        text(row["detector_id"], re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}"))
        digest(row["detector_sha256"])
        require(condition=row["verdict"] in {"VERIFIED_SIGNED_OUT", "UNKNOWN"})
    return row


def terminal(data: bytes, request: AccountOperationRequest, claim_hash: str) -> dict[str, object]:
    row = fields(
        decode(data),
        {
            "format",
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
        },
    )
    require(condition=row["format"] == "helper.account-operation.exit.v1")
    correlate(row, request)
    require(condition=digest(row["core_dispatch_claim_sha256"]) == digest(claim_hash))
    require(condition=row["disposition"] in {"COMPLETED", "REFUSED", "CANCELLED", "UNKNOWN"})
    require(condition=row["effect"] in {"NONE_PROVEN", "SIGNED_OUT", "REMOVED", "UNKNOWN"})
    require(condition=row["cleanup"] in {"NOT_STARTED", "COMPLETE", "UNCONFIRMED"})
    require(
        condition=row["reason"] is None
        or (type(row["reason"]) is str and row["reason"] in _REASONS)
    )
    require(condition=type(row["phases"]) is list and len(row["phases"]) <= _PHASE_COUNT)
    phases = [phase(item) for item in cast("list[object]", row["phases"])]
    require(
        condition=[item["phase"] for item in phases]
        in [[], ["LOGOUT"], ["LOGOUT", "POST_LOGOUT_STATUS"]]
    )
    claimed_not_started = (
        row["disposition"] == "UNKNOWN"
        and row["effect"] == "UNKNOWN"
        and row["cleanup"] == "NOT_STARTED"
        and not phases
        and row["root_claim_id"] is not None
        and row["root_claim_sha256"] is not None
        and row["home_custody_sha256"] is not None
        and row["reason"] in {"EFFECT_UNKNOWN", "ROOT_IO_REFUSED"}
        and row["home_outcome"] == ("UNCHANGED" if request.purpose == "LOGOUT" else "UNKNOWN")
    )
    if row["cleanup"] == "NOT_STARTED":
        require(condition=row["root_claim_id"] is None or claimed_not_started)
    if row["root_claim_id"] is None:
        require(
            condition=row["root_claim_sha256"] is None
            and not phases
            and row["cleanup"] == "NOT_STARTED"
        )
        require(
            condition=row["effect"] == "NONE_PROVEN"
            and (
                row["disposition"] == "REFUSED"
                or (
                    row["disposition"] == "CANCELLED"
                    and row["reason"] == "CANCELLED"
                    and row["home_outcome"] == "UNCHANGED"
                )
            )
        )
    else:
        nonce(row["root_claim_id"])
        digest(row["root_claim_sha256"])
    if row["home_custody_sha256"] is not None:
        digest(row["home_custody_sha256"])
    require(condition=row["home_outcome"] in {"UNCHANGED", "REMOVED_VERIFIED", "UNKNOWN"})
    if row["effect"] == "NONE_PROVEN":
        require(condition=not phases)
    if row["effect"] in {"SIGNED_OUT", "REMOVED"}:
        require(
            condition=len(phases) == _PHASE_COUNT and phases[1]["verdict"] == "VERIFIED_SIGNED_OUT"
        )
        require(
            condition=all(
                cast("dict[str, object]", item["terminal"])["reason"] == "EXITED" for item in phases
            )
        )
        require(condition=row["cleanup"] == "COMPLETE" and row["home_custody_sha256"] is not None)
    if row["effect"] == "REMOVED" or row["home_outcome"] == "REMOVED_VERIFIED":
        require(
            condition=request.purpose == "REMOVE"
            and row["effect"] == "REMOVED"
            and row["home_outcome"] == "REMOVED_VERIFIED"
        )
    if row["disposition"] == "COMPLETED":
        require(condition=row["reason"] is None and row["cleanup"] == "COMPLETE")
        require(
            condition=row["home_outcome"]
            == ("UNCHANGED" if request.purpose == "LOGOUT" else "REMOVED_VERIFIED")
        )
        require(
            condition=row["effect"] == ("SIGNED_OUT" if request.purpose == "LOGOUT" else "REMOVED")
        )
    else:
        require(condition=row["reason"] is not None)
    if row["disposition"] == "REFUSED":
        require(condition=row["effect"] == "NONE_PROVEN" and not phases)
    return row


@dataclass(frozen=True, slots=True)
class AccountOperationCancel:
    """Correlated CANCEL DATA only; actual connection cancellation still uses owned literal C."""

    request: AccountOperationRequest
    reason: str

    def bytes(self) -> bytes:
        self.request.bytes()
        require(condition=type(self.reason) is str and self.reason in CANCEL_REASONS)
        return canonical({**asdict(self.request), "action": "CANCEL", "reason": self.reason})


def decode_cancel(data: bytes) -> AccountOperationCancel:
    row = fields(decode(data), set(AccountOperationRequest.__dataclass_fields__) | {"reason"})
    require(condition=row["action"] == "CANCEL")
    request = decode_request(
        canonical(
            {
                key: ("RUN" if key == "action" else value)
                for key, value in row.items()
                if key != "reason"
            }
        )
    )
    result = AccountOperationCancel(request, cast("str", row["reason"]))
    require(condition=result.bytes() == data)
    return result


def decode_result(
    data: bytes, request: AccountOperationRequest, claim_hash: str
) -> dict[str, object]:
    """Strict public Result DATA shape, never a way to construct native ownership."""
    row = decode(data)
    require(condition=row.get("format") == "brain.account-operation.result.v1")
    require(condition="root_terminal_sha256" in row)
    terminal_hash = row["root_terminal_sha256"]
    root = {key: value for key, value in row.items() if key != "root_terminal_sha256"}
    root["format"] = "helper.account-operation.exit.v1"
    observed = terminal(canonical(root), request, claim_hash)
    if terminal_hash is None:
        require(
            condition=observed["cleanup"] == "NOT_STARTED" and observed["root_claim_id"] is None
        )
    else:
        digest(terminal_hash)
    return row


@dataclass(frozen=True, slots=True)
class AccountOperationLookup:
    """Current-session metadata correlation DATA, never an operation permit."""

    operation_id: str
    provider_id: str
    account_id: str
    session_start_nonce: str
    lookup_nonce: str
    format: str = "account.operation.lookup.v1"

    def __post_init__(self) -> None:
        require(condition=self.format == "account.operation.lookup.v1")
        digest(self.operation_id)
        require(condition=type(self.provider_id) is str and self.provider_id in UIDS)
        text(self.account_id, _ACCOUNT)
        nonce(self.session_start_nonce)
        nonce(self.lookup_nonce)

    def bytes(self) -> bytes:
        return canonical(asdict(self))


def decode_lookup(data: bytes) -> AccountOperationLookup:
    row = fields(decode(data), set(AccountOperationLookup.__dataclass_fields__))
    result = AccountOperationLookup(**cast("dict[str, str]", row))
    require(condition=result.bytes() == data)
    return result


def history_reply(data: bytes, token: str, operation_id: str) -> dict[str, object]:
    row = fields(
        decode(data, cap=RPC_BYTES),
        {
            "format",
            "nonce",
            "operation_id",
            "request",
            "request_sha256",
            "core_dispatch_claim_sha256",
            "record_hash",
            "stage",
            "result",
            "result_sha256",
        },
    )
    require(
        condition=row["format"] == "brain.account-operation.history.reply.v1"
        and row["nonce"] == nonce(token)
        and row["operation_id"] == digest(operation_id)
    )
    request = decode_request(canonical(row["request"]))
    require(
        condition=request.operation_id == operation_id
        and row["request_sha256"] == hashlib.sha256(request.bytes()).hexdigest()
    )
    digest(row["core_dispatch_claim_sha256"])
    digest(row["record_hash"])
    require(condition=row["stage"] in {"UNKNOWN", "TERMINAL"})
    if row["result"] is None:
        require(condition=row["result_sha256"] is None and row["stage"] == "UNKNOWN")
    else:
        result = canonical(row["result"])
        decode_result(result, request, digest(row["core_dispatch_claim_sha256"]))
        require(condition=row["result_sha256"] == hashlib.sha256(result).hexdigest())
    return row


def root_lookup_reply(
    data: bytes,
    token: str,
    request: AccountOperationRequest,
    claim_hash: str,
) -> dict[str, object]:
    row = fields(
        decode(data),
        {
            "format",
            "nonce",
            "request_sha256",
            "core_dispatch_claim_sha256",
            "state",
            "root_claim_sha256",
            "terminal_sha256",
            "terminal",
        },
    )
    require(
        condition=row["format"] == "helper.account-operation.lookup.reply.v1"
        and row["nonce"] == nonce(token)
        and row["request_sha256"] == hashlib.sha256(request.bytes()).hexdigest()
        and row["core_dispatch_claim_sha256"] == digest(claim_hash)
    )
    require(condition=row["state"] in {"FOUND", "ABSENT", "UNRESOLVED"})
    if row["root_claim_sha256"] is not None:
        digest(row["root_claim_sha256"])
    if row["state"] == "FOUND":
        encoded = canonical(row["terminal"])
        observed = terminal(encoded, request, claim_hash)
        require(
            condition=row["terminal_sha256"] == hashlib.sha256(encoded).hexdigest()
            and row["root_claim_sha256"] == observed["root_claim_sha256"]
        )
    else:
        require(condition=row["terminal"] is None and row["terminal_sha256"] is None)
        if row["state"] == "ABSENT":
            require(condition=row["root_claim_sha256"] is None)
    return row


def lookup_complete_reply(
    data: bytes,
    token: str,
    history: dict[str, object],
    result: dict[str, object],
) -> dict[str, object]:
    row = fields(
        decode(data, cap=RPC_BYTES),
        {
            "format",
            "nonce",
            "operation_id",
            "request_sha256",
            "core_dispatch_claim_sha256",
            "root_claim_sha256",
            "root_terminal_sha256",
            "result_sha256",
            "previous_record_hash",
            "record_hash",
            "stage",
            "state",
        },
    )
    require(
        condition=row["format"] == "brain.account-operation.lookup-complete.reply.v1"
        and row["nonce"] == nonce(token)
        and row["stage"] == "UNKNOWN"
        and row["state"] in {"COMMITTED", "RETAINED_IDENTICAL"}
    )
    for name in ("operation_id", "request_sha256", "core_dispatch_claim_sha256"):
        require(condition=row[name] == history[name])
    for name in ("root_claim_sha256", "root_terminal_sha256"):
        require(condition=row[name] == result[name])
    require(
        condition=row["result_sha256"] == hashlib.sha256(canonical(result)).hexdigest()
        and row["previous_record_hash"] == history["record_hash"]
    )
    digest(row["record_hash"])
    return row


def lookup_reply(data: bytes, request: AccountOperationLookup) -> dict[str, object]:
    row = fields(decode(data), set(asdict(request)) | {"record_hash", "stage", "result_sha256"})
    require(
        condition=row["format"] == "account.operation.lookup.reply.v1" and row["stage"] == "UNKNOWN"
    )
    for name, value in asdict(request).items():
        if name != "format":
            require(condition=row[name] == value)
    digest(row["record_hash"])
    digest(row["result_sha256"])
    return row
