"""attestd.sock replies beyond CallFault v1: pre-spawn refusals and CallOutput v1 (P78-2 R2).

Owner documents: .cache/si-design/PLAN.md 4.7 (SI6A) and the P78-2 runtime design (G2, D3).
Before R2 a refusal sent no body, so the runner could not tell a busy slot from a dead attestd,
and a CLI that ran without answering had no reply at all. Two closed records fix that:

* ``PreSpawnFault`` (``call.refused`` v1): a closed code set for refusals before any process
  starts. Admission refusals (PROFILE_HELD, SLOT_BUSY, SIGN_IN_IN_PROGRESS) are sent before the
  call is read, so they carry the provider and runner uid from the table and no call identity;
  every other code names the bound call.
* ``CallOutput`` (``call.output`` v1): one executed call, identity from the bound profile, the
  process end, attestd's own stop, the byte counts and sha256 of the stdout and stderr bytes
  attestd drained (handed over in a sealed memfd, ``output.py``) and, for an attested kind whose
  answer attestd extracted and sbox acknowledged, ``answer_sha256``.

Both are untrusted DATA until the runner authenticates attestd (SO_PEERCRED uid 1120) on the one
connection that carried its own call. Neither grants authority; no answer text travels here.
"""

import json
import re
from dataclasses import dataclass
from enum import StrEnum
from typing import Final, cast

from trader_safebox import wire
from trader_safebox.attestd.protocol import (
    MAX_CALL_BYTES,
    BoundCall,
    CallRunKind,
    CallRunV2,
    ProtocolError,
    encode_call,
    is_attested,
    validate_episode_id,
)
from trader_safebox.attestd.spawn_profile import STDERR_CAP_BYTES, LaunchProfile, RunKind

STDOUT_CAP_BYTES: Final = 4 * 1024 * 1024
"""AMENDMENT 6 ``raw_output_cap_bytes``: the stdout cap holds through the memfd handoff."""
MAX_EXIT_CODE: Final = 255
MAX_SIGNAL: Final = 64
_MAX_INT64: Final = 2**63 - 1
_TOKEN: Final = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}")
_ROLE: Final = re.compile(r"[A-Z][A-Z0-9_]{0,63}")
_HASH: Final = re.compile(r"[0-9a-f]{64}")
_VERSION: Final = "1"
_REFUSED_TYPE: Final = "call.refused"
_OUTPUT_TYPE: Final = "call.output"
_IDENTITY_FIELDS: Final = ("call_id", "episode_id", "kind", "role", "model")
_REFUSED_FIELDS: Final = frozenset(
    {"type", "version", "provider_id", "runner_uid", "code", *_IDENTITY_FIELDS}
)
_OUTPUT_FIELDS: Final = frozenset(
    {
        "type",
        "version",
        "provider_id",
        "runner_uid",
        *_IDENTITY_FIELDS,
        "cli_version",
        "exit_code",
        "signal",
        "stop",
        "t_start_ns",
        "t_end_ns",
        "stdout_bytes",
        "stdout_sha256",
        "stderr_bytes",
        "stderr_sha256",
        "schema_sha256",
        "attested",
        "answer_sha256",
    }
)


class PreSpawnCode(StrEnum):
    """Why no CLI process was started for a call (P78-2 D3; closed set)."""

    NOT_SIGNED_IN = "NOT_SIGNED_IN"
    ACCOUNT_METADATA_REFUSED = "ACCOUNT_METADATA_REFUSED"
    PROFILE_HELD = "PROFILE_HELD"
    SLOT_BUSY = "SLOT_BUSY"
    PROMPT_TOO_LARGE = "PROMPT_TOO_LARGE"
    SETTINGS_REFUSED = "SETTINGS_REFUSED"
    SIGN_IN_IN_PROGRESS = "SIGN_IN_IN_PROGRESS"
    CHARTER_BINDING_REFUSED = "CHARTER_BINDING_REFUSED"


ADMISSION_CODES: Final = frozenset(
    {PreSpawnCode.PROFILE_HELD, PreSpawnCode.SLOT_BUSY, PreSpawnCode.SIGN_IN_IN_PROGRESS}
)
"""Refused before the call frame is read: no call identity exists to echo."""


class OutputStop(StrEnum):
    """attestd's own reason for ending a call (the L0 ``brain_cli.RunnerStop`` vocabulary).

    OUTPUT_LIMIT and SIGN_IN_PROMPT are the drainer's own stops (``drain.DRAIN_STOPS``), the
    rest the owner's. A live lockdown stop has no member, as in B5: the drainer keeps standard
    output up to the breaching line and L0 ``classify`` reads that breach before any stop.
    """

    TIMEOUT = "TIMEOUT"
    CANCELLED = "CANCELLED"
    RSS_LIMIT = "RSS_LIMIT"
    OUTPUT_LIMIT = "OUTPUT_LIMIT"
    SIGN_IN_PROMPT = "SIGN_IN_PROMPT"
    SPAWN_ERROR = "SPAWN_ERROR"


def _text(value: object, pattern: re.Pattern[str]) -> str:
    if type(value) is not str or pattern.fullmatch(value) is None:
        raise ProtocolError("invalid reply field")
    return value


def _count(value: object, maximum: int = _MAX_INT64) -> int:
    if type(value) is not int or not 0 <= value <= maximum:
        raise ProtocolError("invalid reply integer")
    return value


def _optional_count(value: object, low: int, high: int) -> int | None:
    if value is None:
        return None
    if type(value) is not int or not low <= value <= high:
        raise ProtocolError("invalid reply integer")
    return value


def _kind_member(value: object) -> CallRunKind:
    if isinstance(value, wire.CallKind | RunKind) and type(value) in (wire.CallKind, RunKind):
        return value
    raise ProtocolError("unknown reply kind")


def _kind(value: object) -> CallRunKind:
    """Decode a kind name; an attested name always decodes to ``wire.CallKind``."""
    if type(value) is str:
        for vocabulary in (wire.CallKind, RunKind):
            try:
                return vocabulary(value)
            except ValueError:
                continue
    raise ProtocolError("unknown reply kind")


def _runner_uid(value: object) -> int:
    if type(value) is not int or not 0 < value <= _MAX_INT64:
        raise ProtocolError("invalid reply runner uid")
    return value


@dataclass(frozen=True, slots=True)
class PreSpawnFault:
    """One closed pre-spawn refusal; identity is null exactly for the admission codes."""

    provider_id: str
    runner_uid: int
    code: PreSpawnCode
    call_id: str | None = None
    episode_id: str | None = None
    kind: CallRunKind | None = None
    role: str | None = None
    model: str | None = None

    arming_operation_record_hash: str | None = None

    def __post_init__(self) -> None:
        _text(self.provider_id, _TOKEN)
        _runner_uid(self.runner_uid)
        if type(self.code) is not PreSpawnCode:
            raise ProtocolError("unknown pre-spawn code")
        identity = (
            self.call_id,
            self.episode_id,
            self.kind,
            self.role,
            self.model,
            self.arming_operation_record_hash,
        )
        if self.code in ADMISSION_CODES:
            if any(value is not None for value in identity):
                raise ProtocolError("an admission refusal names no call")
            return
        _text(self.call_id, _TOKEN)
        kind = _kind_member(self.kind)
        validate_episode_id(
            self.episode_id,
            kind,
            arming_operation_record_hash=self.arming_operation_record_hash,
        )
        if self.arming_operation_record_hash is not None and (
            (kind.value, self.role) not in (("RISK", "RISK"), ("ARMING", "FINAL"))
        ):
            raise ProtocolError("closed ARMING stage differs")
        _text(self.role, _ROLE)
        _text(self.model, _TOKEN)


def admission_fault(profile: LaunchProfile, code: PreSpawnCode) -> PreSpawnFault:
    """A refusal before the call is read, from the table row of the authenticated peer."""
    if type(profile) is not LaunchProfile or code not in ADMISSION_CODES:
        raise ProtocolError("not an admission refusal")
    return PreSpawnFault(profile.provider, profile.runner_uid, code)


def prespawn_fault_for_call(call: BoundCall, code: PreSpawnCode) -> PreSpawnFault:
    """A refusal of one bound call before its process starts; identity from the bound call."""
    if type(call) is not BoundCall or type(call.profile) is not LaunchProfile:
        raise ProtocolError("invalid bound call")
    if type(code) is not PreSpawnCode or code in ADMISSION_CODES:
        raise ProtocolError("not a call-bound pre-spawn code")
    encode_call(call.request)
    request = call.request
    return PreSpawnFault(
        call.profile.provider,
        call.profile.runner_uid,
        code,
        request.call_id,
        request.episode_id,
        request.kind,
        request.role,
        request.model,
        arming_operation_record_hash=(
            request.arming_operation_record_hash if isinstance(request, CallRunV2) else None
        ),
    )


def _dump(value: dict[str, object]) -> bytes:
    data = json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode(
        "ascii"
    )
    if len(data) > MAX_CALL_BYTES:
        raise ProtocolError("reply exceeds transport bound")
    return data


def _pairs(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for name, value in pairs:
        if name in result:
            raise ProtocolError("duplicate field")
        result[name] = value
    return result


def _no_float(_value: str) -> object:
    raise ProtocolError("unsupported reply number")


def _load(data: bytes, fields: frozenset[str], kind: str) -> dict[str, object]:
    if type(data) is not bytes or not data or len(data) > MAX_CALL_BYTES:
        raise ProtocolError("invalid reply bytes")
    try:
        value: object = json.loads(
            data.decode("utf-8"),
            object_pairs_hook=_pairs,
            parse_float=_no_float,
            parse_constant=_no_float,
        )
    except (UnicodeError, ValueError, RecursionError):
        raise ProtocolError("invalid reply JSON") from None
    expected = (
        fields | {"arming_operation_record_hash"}
        if isinstance(value, dict) and "arming_operation_record_hash" in value
        else fields
    )
    if type(value) is not dict or set(value) != expected:
        raise ProtocolError("missing or unknown reply field")
    row = cast("dict[str, object]", value)
    if row["type"] != kind or row["version"] != _VERSION:
        raise ProtocolError("unknown reply protocol")
    return row


def encode_prespawn(fault: PreSpawnFault) -> bytes:
    if type(fault) is not PreSpawnFault:
        raise ProtocolError("invalid pre-spawn fault type")
    fault.__post_init__()
    return _dump(
        {
            "type": _REFUSED_TYPE,
            "version": _VERSION,
            "provider_id": fault.provider_id,
            "runner_uid": fault.runner_uid,
            "code": fault.code.value,
            "call_id": fault.call_id,
            "episode_id": fault.episode_id,
            "kind": None if fault.kind is None else fault.kind.value,
            "role": fault.role,
            "model": fault.model,
            **(
                {"arming_operation_record_hash": fault.arming_operation_record_hash}
                if fault.arming_operation_record_hash is not None
                else {}
            ),
        }
    )


def decode_prespawn(data: bytes) -> PreSpawnFault:
    """Strict canonical decoder; its output alone has no peer authenticity."""
    row = _load(data, _REFUSED_FIELDS, _REFUSED_TYPE)
    try:
        code = PreSpawnCode(_text(row["code"], _TOKEN))
    except ValueError:
        raise ProtocolError("unknown pre-spawn code") from None
    kind = row["kind"]
    fault = PreSpawnFault(
        _text(row["provider_id"], _TOKEN),
        _runner_uid(row["runner_uid"]),
        code,
        cast("str | None", row["call_id"]),
        cast("str | None", row["episode_id"]),
        None if kind is None else _kind(kind),
        cast("str | None", row["role"]),
        cast("str | None", row["model"]),
        arming_operation_record_hash=cast("str | None", row.get("arming_operation_record_hash")),
    )
    if encode_prespawn(fault) != data:
        raise ProtocolError("pre-spawn fault is not canonical")
    return fault


@dataclass(frozen=True, slots=True)
class CallOutput:
    """One executed call as attestd observed it; the bytes themselves travel in the memfd."""

    provider_id: str
    runner_uid: int
    call_id: str
    episode_id: str | None
    kind: CallRunKind
    role: str
    model: str
    cli_version: str
    exit_code: int | None
    signal: int | None
    stop: OutputStop | None
    t_start_ns: int
    t_end_ns: int
    stdout_bytes: int
    stdout_sha256: str
    stderr_bytes: int
    stderr_sha256: str
    schema_sha256: str | None
    attested: bool
    answer_sha256: str | None

    arming_operation_record_hash: str | None = None

    def __post_init__(self) -> None:
        for value in (self.provider_id, self.call_id, self.model):
            _text(value, _TOKEN)
        _text(self.cli_version, _TOKEN)
        _runner_uid(self.runner_uid)
        validate_episode_id(
            self.episode_id,
            _kind_member(self.kind),
            arming_operation_record_hash=self.arming_operation_record_hash,
        )
        if self.arming_operation_record_hash is not None and (
            (_kind_member(self.kind).value, self.role)
            not in (("RISK", "RISK"), ("ARMING", "FINAL"))
        ):
            raise ProtocolError("closed ARMING stage differs")
        _text(self.role, _ROLE)
        exit_code = _optional_count(self.exit_code, 0, MAX_EXIT_CODE)
        signal = _optional_count(self.signal, 1, MAX_SIGNAL)
        if exit_code is not None and signal is not None:
            raise ProtocolError("a process ends with an exit code or a signal, not both")
        if self.stop is not None and type(self.stop) is not OutputStop:
            raise ProtocolError("unknown output stop")
        if _count(self.t_end_ns) < _count(self.t_start_ns):
            raise ProtocolError("invalid output interval")
        _count(self.stdout_bytes, STDOUT_CAP_BYTES)
        _count(self.stderr_bytes, STDERR_CAP_BYTES)
        _text(self.stdout_sha256, _HASH)
        _text(self.stderr_sha256, _HASH)
        if self.schema_sha256 is not None:
            _text(self.schema_sha256, _HASH)
        if type(self.attested) is not bool:
            raise ProtocolError("invalid attested flag")
        if self.attested != (self.answer_sha256 is not None):
            raise ProtocolError("an answer digest exists exactly for an attested answer")
        if self.attested and (
            not is_attested(self.kind) or self.stop is not None or exit_code != 0
        ):
            raise ProtocolError("only a clean exit of an attested kind carries an answer")
        if self.answer_sha256 is not None:
            _text(self.answer_sha256, _HASH)


def encode_output(output: CallOutput) -> bytes:
    if type(output) is not CallOutput:
        raise ProtocolError("invalid output type")
    output.__post_init__()
    return _dump(
        {
            "type": _OUTPUT_TYPE,
            "version": _VERSION,
            "provider_id": output.provider_id,
            "runner_uid": output.runner_uid,
            "call_id": output.call_id,
            "episode_id": output.episode_id,
            "kind": output.kind.value,
            "role": output.role,
            "model": output.model,
            "cli_version": output.cli_version,
            "exit_code": output.exit_code,
            "signal": output.signal,
            "stop": None if output.stop is None else output.stop.value,
            "t_start_ns": output.t_start_ns,
            "t_end_ns": output.t_end_ns,
            "stdout_bytes": output.stdout_bytes,
            "stdout_sha256": output.stdout_sha256,
            "stderr_bytes": output.stderr_bytes,
            "stderr_sha256": output.stderr_sha256,
            "schema_sha256": output.schema_sha256,
            "attested": output.attested,
            "answer_sha256": output.answer_sha256,
            **(
                {"arming_operation_record_hash": output.arming_operation_record_hash}
                if output.arming_operation_record_hash is not None
                else {}
            ),
        }
    )


def decode_output(data: bytes) -> CallOutput:
    """Strict canonical decoder; the runner still checks the memfd against these digests."""
    row = _load(data, _OUTPUT_FIELDS, _OUTPUT_TYPE)
    stop = row["stop"]
    try:
        parsed_stop = None if stop is None else OutputStop(_text(stop, _TOKEN))
    except ValueError:
        raise ProtocolError("unknown output stop") from None
    output = CallOutput(
        _text(row["provider_id"], _TOKEN),
        _runner_uid(row["runner_uid"]),
        _text(row["call_id"], _TOKEN),
        None if row["episode_id"] is None else _text(row["episode_id"], _TOKEN),
        _kind(row["kind"]),
        _text(row["role"], _ROLE),
        _text(row["model"], _TOKEN),
        _text(row["cli_version"], _TOKEN),
        cast("int | None", row["exit_code"]),
        cast("int | None", row["signal"]),
        parsed_stop,
        cast("int", row["t_start_ns"]),
        cast("int", row["t_end_ns"]),
        cast("int", row["stdout_bytes"]),
        cast("str", row["stdout_sha256"]),
        cast("int", row["stderr_bytes"]),
        cast("str", row["stderr_sha256"]),
        cast("str | None", row["schema_sha256"]),
        cast("bool", row["attested"]),
        cast("str | None", row["answer_sha256"]),
        arming_operation_record_hash=cast("str | None", row.get("arming_operation_record_hash")),
    )
    if encode_output(output) != data:
        raise ProtocolError("call output is not canonical")
    return output
