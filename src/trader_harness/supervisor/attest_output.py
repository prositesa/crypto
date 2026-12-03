"""Independent runner mirror of attestd's CallOutput v1 and sealed-output reader.

The decoded record is untrusted data until the transport authenticates attestd and
verifies the descriptor and both content digests. No SAFE_BOX code is imported.
"""

import fcntl
import hashlib
import json
import os
import re
import stat
from dataclasses import dataclass
from enum import StrEnum
from typing import Final, cast

MAX_CALL_BYTES: Final = 512 * 1024
STDOUT_CAP_BYTES: Final = 4 * 1024 * 1024
STDERR_CAP_BYTES: Final = 256 * 1024
MAX_EXIT_CODE: Final = 255
MAX_SIGNAL: Final = 64
_CHUNK: Final = 64 * 1024
_MAX_INT64: Final = 2**63 - 1
_TOKEN: Final = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}")
_ROLE: Final = re.compile(r"[A-Z][A-Z0-9_]{0,63}")
_HASH: Final = re.compile(r"[0-9a-f]{64}")
_OUTPUT_FIELDS: Final = frozenset(
    {
        "type",
        "version",
        "provider_id",
        "runner_uid",
        "call_id",
        "episode_id",
        "kind",
        "role",
        "model",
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


class AttestOutputError(ValueError):
    """The reply or its handoff is invalid; output text is never echoed."""


class CallKind(StrEnum):
    FINAL = "FINAL"
    RISK = "RISK"
    BULL = "BULL"
    BEAR = "BEAR"
    ARMING = "ARMING"
    DRILL_CONSENT = "DRILL_CONSENT"
    CODE_REVIEW = "CODE_REVIEW"


class RunKind(StrEnum):
    FORECASTER = "FORECASTER"
    ADVISOR = "ADVISOR"
    PROBE = "PROBE"
    STATUS = "STATUS"
    VERSION = "VERSION"


class OutputStop(StrEnum):
    TIMEOUT = "TIMEOUT"
    CANCELLED = "CANCELLED"
    RSS_LIMIT = "RSS_LIMIT"
    OUTPUT_LIMIT = "OUTPUT_LIMIT"
    SIGN_IN_PROMPT = "SIGN_IN_PROMPT"
    SPAWN_ERROR = "SPAWN_ERROR"


class PreSpawnCode(StrEnum):
    NOT_SIGNED_IN = "NOT_SIGNED_IN"
    ACCOUNT_METADATA_REFUSED = "ACCOUNT_METADATA_REFUSED"
    PROFILE_HELD = "PROFILE_HELD"
    SLOT_BUSY = "SLOT_BUSY"
    PROMPT_TOO_LARGE = "PROMPT_TOO_LARGE"
    SETTINGS_REFUSED = "SETTINGS_REFUSED"
    SPAWN_FAILED = "SPAWN_FAILED"
    SIGN_IN_IN_PROGRESS = "SIGN_IN_IN_PROGRESS"
    CHARTER_BINDING_REFUSED = "CHARTER_BINDING_REFUSED"


ADMISSION_CODES: Final = frozenset(
    {PreSpawnCode.PROFILE_HELD, PreSpawnCode.SLOT_BUSY, PreSpawnCode.SIGN_IN_IN_PROGRESS}
)

type CallRunKind = CallKind | RunKind
_NULL_EPISODE_KINDS: Final = frozenset(
    {RunKind.FORECASTER, RunKind.PROBE, RunKind.STATUS, RunKind.VERSION}
)


def _text(value: object, pattern: re.Pattern[str]) -> str:
    if type(value) is not str or pattern.fullmatch(value) is None:
        raise AttestOutputError("invalid output field")
    return value


def _count(value: object, maximum: int = _MAX_INT64) -> int:
    if type(value) is not int or not 0 <= value <= maximum:
        raise AttestOutputError("invalid output integer")
    return value


def _optional_count(value: object, low: int, high: int) -> int | None:
    if value is None:
        return None
    if type(value) is not int or not low <= value <= high:
        raise AttestOutputError("invalid output integer")
    return value


def _kind_member(value: object) -> CallRunKind:
    if isinstance(value, CallKind | RunKind) and type(value) in (CallKind, RunKind):
        return value
    raise AttestOutputError("unknown output kind")


def _kind(value: object) -> CallRunKind:
    if type(value) is str:
        for vocabulary in (CallKind, RunKind):
            try:
                return vocabulary(value)
            except ValueError:
                continue
    raise AttestOutputError("unknown output kind")


def _episode(
    value: object, kind: CallRunKind, *, arming_operation_record_hash: str | None = None
) -> str | None:
    if arming_operation_record_hash is not None:
        _text(arming_operation_record_hash, _HASH)
        if value is not None or kind not in (CallKind.RISK, CallKind.ARMING):
            raise AttestOutputError("closed ARMING operation required")
        return None
    if value is None:
        if type(kind) is RunKind and kind in _NULL_EPISODE_KINDS:
            return None
        raise AttestOutputError("a discussion or attested call requires its episode")
    return _text(value, _TOKEN)


def _runner_uid(value: object) -> int:
    if type(value) is not int or not 0 < value <= _MAX_INT64:
        raise AttestOutputError("invalid output runner uid")
    return value


@dataclass(frozen=True, slots=True)
class PreSpawnFault:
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
            raise AttestOutputError("unknown pre-spawn code")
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
                raise AttestOutputError("an admission refusal names no call")
            return
        _text(self.call_id, _TOKEN)
        _episode(
            self.episode_id,
            _kind_member(self.kind),
            arming_operation_record_hash=self.arming_operation_record_hash,
        )
        if self.arming_operation_record_hash is not None and (
            (self.kind, self.role) not in ((CallKind.RISK, "RISK"), (CallKind.ARMING, "FINAL"))
        ):
            raise AttestOutputError("closed ARMING stage differs")
        _text(self.role, _ROLE)
        _text(self.model, _TOKEN)


def encode_prespawn(fault: PreSpawnFault) -> bytes:
    if type(fault) is not PreSpawnFault:
        raise AttestOutputError("invalid pre-spawn type")
    fault.__post_init__()
    data = json.dumps(
        {
            "type": "call.refused",
            "version": "1",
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
        },
        ensure_ascii=True,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("ascii")
    if len(data) > MAX_CALL_BYTES:
        raise AttestOutputError("pre-spawn reply exceeds its bound")
    return data


def decode_prespawn(data: bytes) -> PreSpawnFault:
    if type(data) is not bytes or not data or len(data) > MAX_CALL_BYTES:
        raise AttestOutputError("invalid pre-spawn bytes")
    try:
        value: object = json.loads(
            data.decode("utf-8"),
            object_pairs_hook=_pairs,
            parse_float=_no_float,
            parse_constant=_no_float,
        )
    except (UnicodeError, ValueError, RecursionError):
        raise AttestOutputError("invalid pre-spawn JSON") from None
    fields = {
        "type",
        "version",
        "provider_id",
        "runner_uid",
        "code",
        "call_id",
        "episode_id",
        "kind",
        "role",
        "model",
    }
    if type(value) is dict and "arming_operation_record_hash" in value:
        fields.add("arming_operation_record_hash")
    if type(value) is not dict or set(value) != fields:
        raise AttestOutputError("missing or unknown pre-spawn field")
    row = cast("dict[str, object]", value)
    if row["type"] != "call.refused" or row["version"] != "1":
        raise AttestOutputError("unknown pre-spawn protocol")
    try:
        code = PreSpawnCode(_text(row["code"], _TOKEN))
    except ValueError:
        raise AttestOutputError("unknown pre-spawn code") from None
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
        raise AttestOutputError("pre-spawn reply is not canonical")
    return fault


@dataclass(frozen=True, slots=True)
class CallOutput:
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
        _episode(
            self.episode_id,
            _kind_member(self.kind),
            arming_operation_record_hash=self.arming_operation_record_hash,
        )
        if self.arming_operation_record_hash is not None and (
            (self.kind, self.role) not in ((CallKind.RISK, "RISK"), (CallKind.ARMING, "FINAL"))
        ):
            raise AttestOutputError("closed ARMING stage differs")
        _text(self.role, _ROLE)
        exit_code = _optional_count(self.exit_code, 0, MAX_EXIT_CODE)
        signal = _optional_count(self.signal, 1, MAX_SIGNAL)
        if exit_code is not None and signal is not None:
            raise AttestOutputError("a process ends with an exit code or a signal, not both")
        if self.stop is not None and type(self.stop) is not OutputStop:
            raise AttestOutputError("unknown output stop")
        if _count(self.t_end_ns) < _count(self.t_start_ns):
            raise AttestOutputError("invalid output interval")
        _count(self.stdout_bytes, STDOUT_CAP_BYTES)
        _count(self.stderr_bytes, STDERR_CAP_BYTES)
        _text(self.stdout_sha256, _HASH)
        _text(self.stderr_sha256, _HASH)
        if self.schema_sha256 is not None:
            _text(self.schema_sha256, _HASH)
        if type(self.attested) is not bool:
            raise AttestOutputError("invalid attested flag")
        if self.attested != (self.answer_sha256 is not None):
            raise AttestOutputError("an answer digest exists exactly for an attested answer")
        if self.attested and (
            type(self.kind) is not CallKind or self.stop is not None or exit_code != 0
        ):
            raise AttestOutputError("only a clean attested call carries an answer")
        if self.answer_sha256 is not None:
            _text(self.answer_sha256, _HASH)


def _dump(output: CallOutput) -> bytes:
    data = json.dumps(
        {
            "type": "call.output",
            "version": "1",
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
        },
        ensure_ascii=True,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("ascii")
    if len(data) > MAX_CALL_BYTES:
        raise AttestOutputError("output reply exceeds its bound")
    return data


def encode_output(output: CallOutput) -> bytes:
    if type(output) is not CallOutput:
        raise AttestOutputError("invalid output type")
    output.__post_init__()
    return _dump(output)


def _pairs(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for name, value in pairs:
        if name in result:
            raise AttestOutputError("duplicate output field")
        result[name] = value
    return result


def _no_float(_value: str) -> object:
    raise AttestOutputError("unsupported output number")


def _load(data: bytes) -> dict[str, object]:
    if type(data) is not bytes or not data or len(data) > MAX_CALL_BYTES:
        raise AttestOutputError("invalid output bytes")
    try:
        value: object = json.loads(
            data.decode("utf-8"),
            object_pairs_hook=_pairs,
            parse_float=_no_float,
            parse_constant=_no_float,
        )
    except (UnicodeError, ValueError, RecursionError):
        raise AttestOutputError("invalid output JSON") from None
    expected = (
        _OUTPUT_FIELDS | {"arming_operation_record_hash"}
        if isinstance(value, dict) and "arming_operation_record_hash" in value
        else _OUTPUT_FIELDS
    )
    if type(value) is not dict or set(value) != expected:
        raise AttestOutputError("missing or unknown output field")
    row = cast("dict[str, object]", value)
    if row["type"] != "call.output" or row["version"] != "1":
        raise AttestOutputError("unknown output protocol")
    return row


def decode_output(data: bytes) -> CallOutput:
    row = _load(data)
    stop = row["stop"]
    try:
        parsed_stop = None if stop is None else OutputStop(_text(stop, _TOKEN))
    except ValueError:
        raise AttestOutputError("unknown output stop") from None
    kind = _kind(row["kind"])
    output = CallOutput(
        _text(row["provider_id"], _TOKEN),
        _runner_uid(row["runner_uid"]),
        _text(row["call_id"], _TOKEN),
        _episode(
            row["episode_id"],
            kind,
            arming_operation_record_hash=cast(
                "str | None", row.get("arming_operation_record_hash")
            ),
        ),
        kind,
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
        raise AttestOutputError("output reply is not canonical")
    return output


def _required_seals() -> int:
    try:
        return int(fcntl.F_SEAL_SEAL | fcntl.F_SEAL_SHRINK | fcntl.F_SEAL_GROW | fcntl.F_SEAL_WRITE)
    except AttributeError:
        raise AttestOutputError("file seals are unavailable") from None


def _check_sealed(descriptor: int, size: int) -> None:
    info = os.fstat(descriptor)
    if not stat.S_ISREG(info.st_mode) or info.st_size != size:
        raise AttestOutputError("handoff is not the sealed output")
    seals = fcntl.fcntl(descriptor, fcntl.F_GET_SEALS)
    required = _required_seals()
    if seals & required != required:
        raise AttestOutputError("handoff is not fully sealed")


def read_sealed(descriptor: int, stdout_bytes: int, stderr_bytes: int) -> tuple[bytes, bytes]:
    if type(descriptor) is not int or descriptor < 0:
        raise AttestOutputError("invalid handoff descriptor")
    for value, cap in ((stdout_bytes, STDOUT_CAP_BYTES), (stderr_bytes, STDERR_CAP_BYTES)):
        if type(value) is not int or not 0 <= value <= cap:
            raise AttestOutputError("invalid handoff section size")
    try:
        _check_sealed(descriptor, stdout_bytes + stderr_bytes)
        if fcntl.fcntl(descriptor, fcntl.F_GETFL) & os.O_ACCMODE != os.O_RDONLY:
            raise AttestOutputError("handoff descriptor is writable")
        data = b""
        while len(data) < stdout_bytes + stderr_bytes:
            chunk = os.pread(descriptor, _CHUNK, len(data))
            if not chunk:
                raise AttestOutputError("handoff ended early")
            data += chunk
    except OSError:
        raise AttestOutputError("handoff read failed") from None
    return data[:stdout_bytes], data[stdout_bytes:]


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()
