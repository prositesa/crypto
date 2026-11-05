"""Independent STATUS v1 consumer; no SafeBox import or credential/logout authority.

Only the actual uid1120 exchange can return a report. Decoding DATA alone never
proves a native peer, cleanup or authentication. Unknown transport cleanup stays
unconfirmed; LOGOUT and REMOVE still require their genuine Root producer.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
from contextlib import suppress
from dataclasses import replace
from typing import TYPE_CHECKING, cast

from trader_domain.brain_catalog import UID_OF
from trader_domain.brain_cli import parse_status
from trader_domain.brain_specs import StatusParser
from trader_domain.brain_wire import AccountStatusCheckV1, AccountStatusReportV1, BrainReason
from trader_harness.supervisor import attest_client, attest_output

if TYPE_CHECKING:
    from trader_domain.brain_specs import ProviderSpec
    from trader_domain.brain_wire import RunnerHello
    from trader_domain.clock import Clock

_IDENTITY = frozenset(
    {"provider_id", "runner_uid", "account_id", "session_id", "operation_id", "context_sha256"}
)
_REFUSED = _IDENTITY | {"type", "version", "code"}
_OUTPUT = _IDENTITY | {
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
_CODES = frozenset(
    {
        "NOT_SIGNED_IN",
        "ACCOUNT_METADATA_REFUSED",
        "PROFILE_HELD",
        "SLOT_BUSY",
        "SIGN_IN_IN_PROGRESS",
        "CANCELLED",
    }
)
_STOPS = frozenset(
    {"TIMEOUT", "CANCELLED", "RSS_LIMIT", "OUTPUT_LIMIT", "SIGN_IN_PROMPT", "SPAWN_ERROR"}
)
_REASONS = frozenset(
    {"EXITED", "RSS_LIMIT", "TIMEOUT", "CANCELLED", "DISCONNECTED", "INVALID_CONTROL"}
)
_MAX_NS = 2**63 - 1
_MAX_STATUS_BYTES = 8192
_STATUS_BYTE = 255
_MAX_SIGNAL = 64
_SHA_LENGTH = 64
_HEADER_BYTES = 4


class AccountControlError(ValueError):
    """Fixed refusal; never foreign output, request data or exception text."""


def _canonical(row: dict[str, object]) -> bytes:
    return json.dumps(row, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")


def _pairs(rows: list[tuple[str, object]]) -> dict[str, object]:
    row = dict(rows)
    if len(row) != len(rows):
        raise AccountControlError("status_duplicate_field")
    return row


def _no_float(_value: str) -> object:
    raise AccountControlError("status_number_refused")


def _count(value: object, cap: int) -> int:
    if type(value) is not int or not 0 <= value <= cap:
        raise AccountControlError("status_count_refused")
    return value


def encode_status(check: AccountStatusCheckV1) -> bytes:
    if type(check) is not AccountStatusCheckV1:
        raise AccountControlError("status_operation_required")
    native = AccountStatusCheckV1.model_validate_json(check.model_dump_json(warnings="error"))
    return _canonical(
        {
            "type": "account.status",
            "version": "1",
            "account_id": native.account_id,
            "session_id": native.session_id,
            "operation_id": native.operation_id,
            "context_sha256": native.context_sha256,
        }
    )


def decode_status(raw: bytes, check: AccountStatusCheckV1, hello: RunnerHello) -> dict[str, object]:
    """Strict DATA mirror; caller still owns peer, FD, EOF and Clock evidence."""
    if type(raw) is not bytes or not 0 < len(raw) <= _MAX_STATUS_BYTES or not raw.isascii():
        raise AccountControlError("status_frame_refused")
    try:
        row: object = json.loads(
            raw, object_pairs_hook=_pairs, parse_float=_no_float, parse_constant=_no_float
        )
        if type(row) is not dict or _canonical(row) != raw:
            raise AccountControlError("status_canonical_required")
        row = cast("dict[str, object]", row)
        kind = row.get("type")
        if (
            type(row.get("version")) is not str
            or row["version"] != "1"
            or (kind == "account.status.output" and set(row) != _OUTPUT)
            or (kind == "account.status.refused" and set(row) != _REFUSED)
            or kind not in {"account.status.output", "account.status.refused"}
        ):
            raise AccountControlError("status_schema_refused")
        expected = {
            "provider_id": hello.provider_id.value,
            "runner_uid": UID_OF[hello.provider_id] + 30,
            "account_id": check.account_id,
            "session_id": check.session_id,
            "operation_id": check.operation_id,
            "context_sha256": check.context_sha256,
        }
        if any(type(row[k]) is not type(v) or row[k] != v for k, v in expected.items()):
            raise AccountControlError("status_identity_refused")
        if kind == "account.status.refused":
            if type(row["code"]) is not str or row["code"] not in _CODES:
                raise AccountControlError("status_refusal_refused")
        else:
            _validate_output(row, hello)
    except (ValueError, TypeError, UnicodeError, RecursionError):
        raise AccountControlError("status_reply_refused") from None
    return row


def _validate_output(row: dict[str, object], hello: RunnerHello) -> None:
    if (row["cli_version"], row["tree_sha256"]) != (hello.cli_version, hello.tree_sha256):
        raise AccountControlError("status_installation_refused")
    terminal = row["terminal"]
    if type(terminal) is not dict or set(terminal) != {
        "type",
        "version",
        "reason",
        "wait_status",
        "peak_rss_bytes",
        "cleanup",
    }:
        raise AccountControlError("status_terminal_refused")
    if (
        terminal["type"] != "helper.exit"
        or type(terminal["version"]) is not int
        or terminal["version"] != 1
        or terminal["cleanup"] != "COMPLETE"
        or type(terminal["reason"]) is not str
        or terminal["reason"] not in _REASONS
    ):
        raise AccountControlError("status_terminal_refused")
    status = _count(terminal["wait_status"], 65535)
    if not (
        os.WIFEXITED(status)
        or (
            os.WIFSIGNALED(status)
            and status <= _STATUS_BYTE
            and 1 <= os.WTERMSIG(status) <= _MAX_SIGNAL
        )
    ):
        raise AccountControlError("status_terminal_refused")
    _count(terminal["peak_rss_bytes"], _MAX_NS)
    if row["output_stop"] is not None and (
        type(row["output_stop"]) is not str or row["output_stop"] not in _STOPS
    ):
        raise AccountControlError("status_stop_refused")
    for name, cap in (("stdout", 4 * 1024 * 1024), ("stderr", 256 * 1024)):
        _count(row[name + "_bytes"], cap)
        value = row[name + "_sha256"]
        if (
            type(value) is not str
            or len(value) != _SHA_LENGTH
            or any(ch not in "0123456789abcdef" for ch in value)
        ):
            raise AccountControlError("status_digest_refused")


def read_output(row: dict[str, object], descriptors: list[int]) -> tuple[bytes, bytes]:
    """Verify sealed byte sections only; this DATA helper authenticates no peer."""
    stdout = stderr = b""
    if row["type"] == "account.status.output":
        if len(descriptors) != 1:
            raise AccountControlError("status_one_sealed_output_required")
        stdout, stderr = attest_output.read_sealed(
            descriptors[0], cast("int", row["stdout_bytes"]), cast("int", row["stderr_bytes"])
        )
        if any(
            hashlib.sha256(data).hexdigest() != row[name + "_sha256"]
            for name, data in (("stdout", stdout), ("stderr", stderr))
        ):
            raise AccountControlError("status_output_digest_refused")
    elif descriptors:
        raise AccountControlError("status_refusal_has_descriptor")
    return stdout, stderr


async def _read_status_reply(
    reader: asyncio.StreamReader,
    writer: asyncio.StreamWriter,
    seconds: float,
) -> tuple[bytes, list[int]]:
    # Reuse the native ancillary receiver but enforce STATUS's actual8KiB ABI,
    # rather than borrowing the generic call reply's larger frame allowance.
    cast("attest_client._PauseTransport", writer.transport).pause_reading()  # noqa: SLF001 - existing same-package paused SCM_RIGHTS protocol.
    descriptors: list[int] = []
    complete, paused = False, True
    try:
        first, descriptors, _ = await attest_client._receive_first(writer, seconds)  # noqa: SLF001 - existing native descriptor receive owner.
        cast("attest_client._PauseTransport", writer.transport).resume_reading()  # noqa: SLF001 - pair this exact transport pause.
        paused = False
        frame = first
        if len(frame) < _HEADER_BYTES:
            frame += await reader.readexactly(_HEADER_BYTES - len(frame))
        length = int.from_bytes(frame[:_HEADER_BYTES], "big")
        if not 0 < length <= _MAX_STATUS_BYTES or len(frame) > length + _HEADER_BYTES:
            raise AccountControlError("status_reply_frame_refused")
        body = frame[_HEADER_BYTES:]
        if len(body) < length:
            body += await reader.readexactly(length - len(body))
        complete = True
        return body, descriptors
    finally:
        if not complete:
            attest_client._discard_descriptors(descriptors)  # noqa: SLF001 - retire any failed ancillary handoff here.
        if paused:
            cast("attest_client._PauseTransport", writer.transport).resume_reading()  # noqa: SLF001 - never leave an owned transport paused.


class AccountStatusClient:
    """One native correlated STATUS exchange on the actual session Clock/HELLO."""

    def __init__(
        self,
        hello: RunnerHello,
        spec: ProviderSpec,
        clock: Clock,
        *,
        frame_timeout_ms: int,
        cancel_timeout_ms: int,
    ) -> None:
        if any(
            type(v) is not int or not 0 < v <= _MAX_NS
            for v in (frame_timeout_ms, cancel_timeout_ms)
        ):
            raise AccountControlError("status_budget_required")
        if (hello.provider_id, hello.cli_version, hello.tree_sha256) != (
            spec.provider,
            spec.version_pin,
            spec.tree_sha256,
        ):
            raise AccountControlError("status_installation_binding_required")
        self._hello, self._spec, self._clock = hello.model_copy(deep=True), replace(spec), clock
        self._frame_ms, self._cancel_s = frame_timeout_ms, cancel_timeout_ms / 1000

    async def check(self, check: AccountStatusCheckV1) -> AccountStatusReportV1:
        payload = encode_status(check)
        if os.geteuid() != UID_OF[self._hello.provider_id] + 30:
            raise AccountControlError("status_native_runner_uid_required")
        admitted = self._clock.monotonic_ns()
        if type(admitted) is not int or admitted < 0:
            raise AccountControlError("status_clock_refused")
        deadline, last = admitted + self._frame_ms * 1_000_000, admitted

        def current() -> None:
            nonlocal last
            now = self._clock.monotonic_ns()
            if type(now) is not int or now < last or now >= deadline:
                raise AccountControlError("status_deadline_refused")
            last = now

        writer: asyncio.StreamWriter | None = None
        descriptors: list[int] = []
        try:
            async with asyncio.timeout(self._frame_ms / 1000):
                current()
                reader, writer = await asyncio.open_unix_connection("/run/brain/attestd.sock")
                peer = attest_client._peer_stamp(writer)  # noqa: SLF001 - same-package native uid1120 owner.
                current()
                cast("attest_client._PauseTransport", writer.transport).pause_reading()  # noqa: SLF001 - preserve SCM_RIGHTS before asyncio stream ingestion.
                writer.write(len(payload).to_bytes(4, "big") + payload)
                await writer.drain()
                body, descriptors = await _read_status_reply(reader, writer, self._frame_ms / 1000)
                row = decode_status(body, check, self._hello)
                if attest_client._peer_stamp(writer) != peer or await reader.read(1) != b"":  # noqa: SLF001 - same authenticated process until EOF.
                    raise AccountControlError("status_peer_or_eof_refused")
                current()
                stdout, stderr = read_output(row, descriptors)
                current()
                report = self._report(row, stdout, stderr, check)
                current()
        except asyncio.CancelledError:
            if writer is not None:
                with suppress(OSError, RuntimeError):
                    writer.write(b"C")
            # No terminal/EOF receipt on this cancellation path: caller retains
            # UNCONFIRMED debt, never fabricates a Core cancelled acknowledgement.
            raise
        except (OSError, ValueError, RuntimeError, asyncio.IncompleteReadError, TimeoutError):
            raise AccountControlError("status_exchange_unconfirmed") from None
        finally:
            await attest_client._close_exchange(writer, descriptors, self._cancel_s)  # noqa: SLF001 - always retire received descriptors and owned transport.
        current()  # Cleanup time is inside the SAME captured Clock deadline.
        return report

    def _report(
        self,
        row: dict[str, object],
        stdout: bytes,
        stderr: bytes,
        check: AccountStatusCheckV1,
    ) -> AccountStatusReportV1:
        reason: BrainReason | None = BrainReason.CLI_ERROR
        signed_in: bool | None = None
        method: str | None = None
        terminal = row.get("terminal")
        if (
            type(terminal) is dict
            and terminal["reason"] == "EXITED"
            and terminal["wait_status"] == 0
            and row["output_stop"] is None
        ):
            data = stderr if self._spec.status_parser is StatusParser.CODEX_LOGIN_STATUS else stdout
            try:
                auth = parse_status(self._hello.provider_id, data.decode("utf-8"))
            except UnicodeError:
                pass
            else:
                reason, signed_in, method = auth.reason, auth.signed_in, auth.auth_method
        return AccountStatusReportV1(
            operation_version=1,
            session_id=check.session_id,
            operation_id=check.operation_id,
            context_sha256=check.context_sha256,
            provider_id=self._hello.provider_id,
            account_id=check.account_id,
            installed=True,
            cli_version=self._hello.cli_version,
            tree_sha256=self._hello.tree_sha256,
            version_ok=True if row["type"] == "account.status.output" else None,
            signed_in=signed_in,
            auth_method=method,
            reason=reason,
            observed_utc_ns=self._clock.now_utc_ns(),
        )
