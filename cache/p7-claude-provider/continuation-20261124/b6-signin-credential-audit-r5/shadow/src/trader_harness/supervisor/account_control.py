"""Independent STATUS v1 consumer; no SafeBox import or credential/logout authority.

Only the actual uid1120 exchange can return a report. Decoding DATA alone never
proves a native peer, cleanup or authentication. Unknown transport cleanup stays
unconfirmed; LOGOUT and REMOVE still require their genuine Root producer.
"""

from __future__ import annotations

import asyncio
import errno
import hashlib
import json
import os
import re
import stat
import sys
from contextlib import suppress
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING, Final, Never, Protocol, cast

from trader_domain.brain_catalog import UID_OF
from trader_domain.brain_cli import parse_status
from trader_domain.brain_specs import StatusParser
from trader_domain.brain_wire import (
    AccountOperationLookupControlV1,
    AccountOperationLookupReportV1,
    AccountOperationReportV1,
    AccountOperationRequestV1,
    AccountOperationResultV1,
    AccountStatusCheckV1,
    AccountStatusCheckV2,
    AccountStatusReportV1,
    AccountStatusReportV2,
    BrainReason,
)
from trader_harness.supervisor import attest_client, attest_output

if TYPE_CHECKING:
    from collections.abc import Callable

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


def encode_current_status(check: AccountStatusCheckV2) -> bytes:
    """Independent strict STRING2 metadata; this pure codec authenticates no caller."""
    if type(check) is not AccountStatusCheckV2:
        raise AccountControlError("current_status_operation_required")
    native = AccountStatusCheckV2.model_validate(
        {name: getattr(check, name) for name in AccountStatusCheckV2.model_fields}, strict=True
    )
    return _canonical(
        {
            "type": "account.status",
            "version": "2",
            "account_id": native.account_id,
            "operation_id": native.operation_id,
            "context_sha256": native.context_sha256,
        }
    )


def decode_current_status(
    raw: bytes, check: AccountStatusCheckV2, hello: RunnerHello
) -> dict[str, object]:
    """Closed independent mirror; only original native IO supplies peer/EOF/sealed output."""
    encode_current_status(check)
    if type(raw) is not bytes or not 0 < len(raw) <= _MAX_STATUS_BYTES or not raw.isascii():
        raise AccountControlError("current_status_frame_refused")
    try:
        value: object = json.loads(
            raw, object_pairs_hook=_pairs, parse_float=_no_float, parse_constant=_no_float
        )
        if type(value) is not dict or _canonical(value) != raw:
            raise AccountControlError("current_status_canonical_required")
        row = cast("dict[str, object]", value)
        kind = row.get("type")
        if (
            type(row.get("version")) is not str
            or row["version"] != "2"
            or kind not in {"account.status.output", "account.status.refused"}
            or (kind == "account.status.output" and set(row) != _OUTPUT - {"session_id"})
            or (kind == "account.status.refused" and set(row) != _REFUSED - {"session_id"})
        ):
            raise AccountControlError("current_status_schema_refused")
        expected = {
            "provider_id": hello.provider_id.value,
            "runner_uid": UID_OF[hello.provider_id] + 30,
            "account_id": check.account_id,
            "operation_id": check.operation_id,
            "context_sha256": check.context_sha256,
        }
        if any(type(row[k]) is not type(v) or row[k] != v for k, v in expected.items()):
            raise AccountControlError("current_status_identity_refused")
        if kind == "account.status.refused":
            if type(row["code"]) is not str or row["code"] not in _CODES:
                raise AccountControlError("current_status_refusal_refused")
        else:
            _validate_output(row, hello)
    except (ValueError, TypeError, UnicodeError, RecursionError):
        raise AccountControlError("current_status_reply_refused") from None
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
            and os.WIFEXITED(terminal["wait_status"])
            and row["output_stop"] is None
        ):
            data = stderr if self._spec.status_parser is StatusParser.CODEX_LOGIN_STATUS else stdout
            try:
                auth = parse_status(self._hello.provider_id, data.decode("utf-8"))
            except UnicodeError:
                pass
            else:
                # The captured signed-out STATUS exits1. A clean nonzero exit
                # may preserve a recognized denial, never a signed-in success.
                if terminal["wait_status"] == 0 or auth.reason in (
                    BrainReason.NOT_SIGNED_IN,
                    BrainReason.AUTH_METHOD_REFUSED,
                ):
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

    async def check_current(self, check: AccountStatusCheckV2) -> AccountStatusReportV2:
        """One actual no-SID exchange; old v1 check and its lifetime stay unchanged."""
        payload = encode_current_status(check)
        if os.geteuid() != UID_OF[self._hello.provider_id] + 30:
            raise AccountControlError("status_native_runner_uid_required")
        if self._spec.status_argv is None or self._spec.status_parser is StatusParser.NONE:
            return self._current_not_started(check)
        admitted, duration = self._clock.monotonic_ns(), self._frame_ms * 1_000_000
        if type(admitted) is not int or not 0 <= admitted <= _MAX_NS - duration:
            raise AccountControlError("current_status_clock_refused")
        deadline, last = admitted + duration, admitted

        def current() -> None:
            nonlocal last
            now = self._clock.monotonic_ns()
            if type(now) is not int or now < last or now >= deadline:
                raise AccountControlError("current_status_deadline_refused")
            last = now

        writer: asyncio.StreamWriter | None = None
        descriptors: list[int] = []
        try:
            try:
                async with asyncio.timeout(self._frame_ms / 1000):
                    current()
                    reader, writer = await asyncio.open_unix_connection("/run/brain/attestd.sock")
                    peer = attest_client._peer_stamp(writer)  # noqa: SLF001 -- Original UID1120 owner before any write.
                    current()
                    cast("attest_client._PauseTransport", writer.transport).pause_reading()  # noqa: SLF001 -- Original ancillary FD custody.
                    writer.write(len(payload).to_bytes(4, "big") + payload)
                    await writer.drain()
                    body, descriptors = await _read_status_reply(
                        reader, writer, self._frame_ms / 1000
                    )
                    row = decode_current_status(body, check, self._hello)
                    if attest_client._peer_stamp(writer) != peer or await reader.read(1) != b"":  # noqa: SLF001 -- Same authenticated process through EOF.
                        raise AccountControlError("current_status_peer_or_eof_refused")
                    current()
                    stdout, stderr = read_output(row, descriptors)
                    current()
                    report = self._current_report(row, stdout, stderr, check)
                    current()
            except asyncio.CancelledError:
                if writer is not None:
                    with suppress(OSError, RuntimeError):
                        writer.write(b"C")
                # A local cancelled Task is not a native terminal/EOF cleanup receipt.
                raise
            except (OSError, ValueError, RuntimeError, asyncio.IncompleteReadError, TimeoutError):
                raise AccountControlError("current_status_exchange_unconfirmed") from None
        except BaseException as primary:
            await _close_failed_current_status(writer, descriptors, self._cancel_s, primary)
            raise
        await attest_client._close_exchange(writer, descriptors, self._cancel_s)  # noqa: SLF001 -- Original owned transport/descriptor retirement.
        current()
        return report

    def _current_not_started(self, check: AccountStatusCheckV2) -> AccountStatusReportV2:
        """Known before any socket/FD/Root IO; no physical cleanup is asserted."""
        return AccountStatusReportV2(
            operation_version=2,
            operation_id=check.operation_id,
            context_sha256=check.context_sha256,
            provider_id=self._hello.provider_id,
            account_id=check.account_id,
            installed=True,
            cli_version=self._hello.cli_version,
            tree_sha256=self._hello.tree_sha256,
            version_ok=True,
            signed_in=None,
            auth_method=None,
            reason=BrainReason.CLI_ERROR,
            observed_utc_ns=self._clock.now_utc_ns(),
        )

    def _current_report(
        self,
        row: dict[str, object],
        stdout: bytes,
        stderr: bytes,
        check: AccountStatusCheckV2,
    ) -> AccountStatusReportV2:
        reason: BrainReason | None = BrainReason.CLI_ERROR
        signed_in: bool | None = None
        method: str | None = None
        terminal = row.get("terminal")
        if (
            type(terminal) is dict
            and terminal["reason"] == "EXITED"
            and os.WIFEXITED(terminal["wait_status"])
            and row["output_stop"] is None
        ):
            output = (
                stderr if self._spec.status_parser is StatusParser.CODEX_LOGIN_STATUS else stdout
            )
            try:
                auth = parse_status(self._hello.provider_id, output.decode("utf-8"))
            except UnicodeError:
                pass
            else:
                # The captured signed-out STATUS exits1. A clean nonzero exit
                # may preserve a recognized denial, never a signed-in success.
                if terminal["wait_status"] == 0 or auth.reason in (
                    BrainReason.NOT_SIGNED_IN,
                    BrainReason.AUTH_METHOD_REFUSED,
                ):
                    reason, signed_in, method = auth.reason, auth.signed_in, auth.auth_method
        return AccountStatusReportV2(
            operation_version=2,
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


_NATIVE_BOOT_BYTES: Final = 37


class AccountOperationClient:
    """Same actual runner HELLO/Clock, exact UID1120 peer, original operation deadline."""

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
            type(value) is not int or not 0 < value <= _MAX_NS
            for value in (frame_timeout_ms, cancel_timeout_ms)
        ):
            raise AccountControlError("account_operation_transport_budget_required")
        if (hello.provider_id, hello.cli_version, hello.tree_sha256) != (
            spec.provider,
            spec.version_pin,
            spec.tree_sha256,
        ):
            raise AccountControlError("account_operation_installation_binding_required")
        self._hello, self._spec, self._clock = hello.model_copy(deep=True), replace(spec), clock
        self._frame_ms, self._cancel_s = frame_timeout_ms, cancel_timeout_ms / 1000
        self._active: tuple[str, asyncio.StreamWriter] | None = None
        self._lookup_active: asyncio.Task[object] | None = None

    @staticmethod
    def _native_domain() -> tuple[str, str]:
        # Hidden/missing namespace anchors remain HELD. In particular, absence is
        # never invented into kernel-global proof on the target's P0 route.
        descriptor = os.open(
            "/proc/sys/kernel/random/boot_id", os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC
        )
        try:
            raw_boot = os.read(descriptor, _NATIVE_BOOT_BYTES + 1)
            if len(raw_boot) != _NATIVE_BOOT_BYTES or not raw_boot.endswith(b"\n"):
                raise AccountControlError("account_operation_native_boot_unavailable")
            boot = raw_boot[:-1].decode("ascii")
        finally:
            os.close(descriptor)
        namespace = _clock_domain()
        if re.fullmatch(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", boot) is None:
            raise AccountControlError("account_operation_native_domain_unavailable")
        return boot, namespace

    @staticmethod
    def _lookup_report(data: bytes, fields: dict[str, object]) -> AccountOperationLookupReportV1:
        row = json.loads(data)
        if (
            type(row) is not dict
            or set(row) != set(fields) | {"format", "record_hash", "stage", "result_sha256"}
            or row.get("format") != "account.operation.lookup.reply.v1"
            or _canonical(row) != data
            or any(row.get(name) != value for name, value in fields.items())
        ):
            raise AccountControlError("account_metadata_reply_correlation_refused")
        return AccountOperationLookupReportV1.model_validate_json(
            _canonical(
                {
                    **{name: value for name, value in row.items() if name != "format"},
                    "account_operation_version": 1,
                    "action": "LOOKUP_RESULT",
                }
            )
        )

    async def lookup_metadata(
        self,
        control: AccountOperationLookupControlV1,
    ) -> AccountOperationLookupReportV1:
        """One independent metadata frame; no RUN/cancel or physical debt mutation."""
        from trader_domain.clock import SystemClock  # noqa: PLC0415 - native production clock boundary.

        control = AccountOperationLookupControlV1.model_validate_json(
            control.model_dump_json(warnings="error")
        )
        task = asyncio.current_task()
        if (
            type(self._clock) is not SystemClock
            or self._lookup_active is not None
            or task is None
            or os.geteuid() != UID_OF[self._hello.provider_id] + 30
            or control.provider_id != self._hello.provider_id
            or control.session_start_nonce != self._hello.start_nonce
        ):
            raise AccountControlError("account_metadata_native_session_required")
        domain = self._native_domain()
        last = self._clock.monotonic_ns()
        deadline = last + self._frame_ms * 1_000_000
        if type(last) is not int or not 0 <= last < deadline <= _MAX_NS:
            raise AccountControlError("account_metadata_deadline_required")
        self._lookup_active = task

        def current() -> None:
            nonlocal last
            value = self._clock.monotonic_ns()
            if (
                type(value) is not int
                or not last <= value < deadline
                or self._native_domain() != domain
            ):
                raise AccountControlError("account_metadata_native_deadline_refused")
            last = value

        fields = {
            name: value
            for name, value in control.model_dump(mode="json", warnings="error").items()
            if name not in {"account_operation_version", "action"}
        }
        payload = _canonical({"format": "account.operation.lookup.v1", **fields})
        writer: asyncio.StreamWriter | None = None
        descriptors: list[int] = []
        try:
            current()
            async with asyncio.timeout((deadline - last) / 1_000_000_000):
                reader, writer = await asyncio.open_unix_connection("/run/brain/attestd.sock")
                peer = attest_client._peer_stamp(writer)  # noqa: SLF001 - actual UID1120 birth stamp.
                current()
                cast("attest_client._PauseTransport", writer.transport).pause_reading()  # noqa: SLF001 - actual ancillary owner.
                writer.write(len(payload).to_bytes(4, "big") + payload)
                await writer.drain()
                current()
                data, descriptors = await _read_status_reply(
                    reader, writer, (deadline - last) / 1_000_000_000
                )
                if descriptors:
                    raise AccountControlError("account_metadata_reply_has_rights")
                report = self._lookup_report(data, fields)
                if attest_client._peer_stamp(writer) != peer or await reader.read(1) != b"":  # noqa: SLF001 - actual native peer through EOF.
                    raise AccountControlError("account_metadata_peer_or_eof_refused")
                current()
        except (OSError, ValueError, RuntimeError, TimeoutError, asyncio.IncompleteReadError):
            raise AccountControlError("account_metadata_exchange_unconfirmed") from None
        finally:
            try:
                await attest_client._close_exchange(writer, descriptors, self._cancel_s)  # noqa: SLF001 - only this metadata connection; never C.
            finally:
                if self._lookup_active is task:
                    self._lookup_active = None
        current()
        return report

    async def cancel(self, operation_id: str) -> None:
        active = self._active
        if active is None or active[0] != operation_id:
            return  # A stale/foreign cancel cannot affect another account's connection.
        active[1].write(b"C")
        async with asyncio.timeout(self._cancel_s):
            await active[1].drain()
        # A successful write is not a terminal/cleanup receipt. execute still owns EOF/result.

    async def execute(self, request: AccountOperationRequestV1) -> AccountOperationReportV1:  # noqa: C901, PLR0915 - One original deadline includes native exchange and cleanup.
        from trader_domain.clock import SystemClock  # noqa: PLC0415 - exact production clock at native boundary.

        request = AccountOperationRequestV1.model_validate_json(
            request.model_dump_json(warnings="error")
        )
        if (
            type(self._clock) is not SystemClock
            or self._active is not None
            or os.geteuid() != UID_OF[self._hello.provider_id] + 30
            or request.provider_id != self._hello.provider_id
            or request.start_nonce != self._hello.start_nonce
        ):
            raise AccountControlError("account_operation_native_session_required")
        domain = self._native_domain()
        if domain != (request.boot_id, request.time_namespace):
            raise AccountControlError("account_operation_native_domain_differs")
        deadline, last = int(request.expires_mono_ns), self._clock.monotonic_ns()

        def current() -> None:
            nonlocal last
            value = self._clock.monotonic_ns()
            if (
                type(value) is not int
                or value < last
                or not request.issued_mono_ns <= value < deadline
            ):
                raise AccountControlError("account_operation_original_deadline_refused")
            if self._native_domain() != domain:
                raise AccountControlError("account_operation_native_domain_changed")
            last = value

        payload = _canonical(request.model_dump(mode="json", warnings="error"))
        if len(payload) > _MAX_STATUS_BYTES:
            raise AccountControlError("account_operation_request_bound_refused")
        writer: asyncio.StreamWriter | None = None
        descriptors: list[int] = []
        try:
            current()
            async with asyncio.timeout(max(0, deadline - last) / 1_000_000_000):
                async with asyncio.timeout(
                    min(self._frame_ms / 1000, (deadline - last) / 1_000_000_000)
                ):
                    reader, writer = await asyncio.open_unix_connection("/run/brain/attestd.sock")
                    peer = attest_client._peer_stamp(writer)  # noqa: SLF001 - same native uid1120 boundary.
                    current()
                    cast("attest_client._PauseTransport", writer.transport).pause_reading()  # noqa: SLF001 - native ancillary owner.
                    self._active = (request.operation_id, writer)
                    writer.write(len(payload).to_bytes(4, "big") + payload)
                    await writer.drain()
                current()
                data, descriptors = await _read_status_reply(
                    reader, writer, (deadline - last) / 1_000_000_000
                )
                if descriptors:
                    raise AccountControlError("account_operation_result_has_rights")
                result = AccountOperationResultV1.model_validate_json(data)
                if _canonical(result.model_dump(mode="json", warnings="error")) != data:
                    raise AccountControlError("account_operation_result_noncanonical")
                expected = request.model_dump(mode="json", warnings="error")
                actual = result.model_dump(mode="json", warnings="error")
                for name in expected.keys() - {
                    "account_operation_version",
                    "action",
                    "boot_id",
                    "time_namespace",
                    "issued_mono_ns",
                    "expires_mono_ns",
                }:
                    if actual.get(name) != expected[name]:
                        raise AccountControlError("account_operation_result_correlation_refused")
                if attest_client._peer_stamp(writer) != peer or await reader.read(1) != b"":  # noqa: SLF001 - same native peer through EOF.
                    raise AccountControlError("account_operation_peer_or_eof_refused")
                current()
                report = AccountOperationReportV1(
                    account_operation_version=1, action="RESULT", result=result
                )
        except asyncio.CancelledError:
            if writer is not None:
                with suppress(OSError, RuntimeError):
                    writer.write(b"C")
            raise  # Unconfirmed debt is retained by the actual worker, never a clean ack.
        except (OSError, ValueError, RuntimeError, TimeoutError, asyncio.IncompleteReadError):
            raise AccountControlError("account_operation_exchange_unconfirmed") from None
        finally:
            await attest_client._close_exchange(writer, descriptors, self._cancel_s)  # noqa: SLF001 - actual owned exchange cleanup.
            self._active = None
        current()  # Original deadline also includes local cleanup; no refreshed allowance.
        return report


# Exact native measurement mirror; no Core import or authority DTO.
_MOUNT_FIELDS: Final = 10
_CLOCK_PROC: Final = Path("/proc")
_CLOCK_GLOBAL: Final = "kernel-global"
_CLOCK_PROC_MAGIC: Final = 0x9FA0
_CLOCK_DATA_CAP: Final = 1024 * 1024
_CLOCK_OFFSET_CAP: Final = 4096
_CLOCK_READ_CHUNK: Final = 8192
_CLOCK_OPENAT2: Final = 437  # Linux5.6 x86_64 and asm-generic/aarch64 syscall tables.
_CLOCK_RESOLVE: Final = 0x01 | 0x04 | 0x08  # NO_XDEV | NO_SYMLINKS | BENEATH.
_CLOCK_STATFS_SIZE: Final = 120  # Supported LP64 Linux statfs ABI only.
_CLOCK_HOW_SIZE: Final = 24
_CLOCK_WORD_BYTES: Final = 8
_CLOCK_MOUNT_PREFIX: Final = 6
_CLOCK_MOUNT_TAIL: Final = 4
_CLOCK_OFFSET_LINES: Final = 2
_CLOCK_OFFSET_FIELDS: Final = 3
_CLOCK_NS_PER_SECOND: Final = 1_000_000_000
_CLOCK_INODE: Final = r"[1-9][0-9]{0,19}"
_CLOCK_ESCAPES: Final = {"040": " ", "011": "\t", "012": "\n", "134": "\\"}


class _ClockDomainError(ValueError):
    """A fixed refusal; no foreign path, kernel text or errno is exposed."""


class _ClockNativeCall(Protocol):
    argtypes: list[object]
    restype: object

    def __call__(self, *args: object) -> int: ...


def _clock_native() -> tuple[Callable[[int], int], Callable[[int, str, int], int]]:
    """Load libc only at the checked Linux operation boundary; never at import.

    Sources: Linuxv5.6 asm-generic/statfs.h, openat2.h, syscall_64.tbl and
    asm-generic/unistd.h. Unknown ABI or unavailable/denied calls stay HELD.
    """
    import ctypes  # noqa: PLC0415 -- No ctypes/libc operation at application import.

    if (
        sys.platform != "linux"
        or os.uname().machine not in {"x86_64", "aarch64"}
        or ctypes.sizeof(ctypes.c_void_p) != _CLOCK_WORD_BYTES
        or ctypes.sizeof(ctypes.c_long) != _CLOCK_WORD_BYTES
    ):
        raise _ClockDomainError

    class StatFS(ctypes.Structure):
        f_type: int
        _fields_ = [
            ("f_type", ctypes.c_long),
            ("f_bsize", ctypes.c_long),
            ("f_blocks", ctypes.c_ulong),
            ("f_bfree", ctypes.c_ulong),
            ("f_bavail", ctypes.c_ulong),
            ("f_files", ctypes.c_ulong),
            ("f_ffree", ctypes.c_ulong),
            ("f_fsid", ctypes.c_int * 2),
            ("f_namelen", ctypes.c_long),
            ("f_frsize", ctypes.c_long),
            ("f_flags", ctypes.c_long),
            ("f_spare", ctypes.c_long * 4),
        ]

    class OpenHow(ctypes.Structure):
        _fields_ = [
            ("flags", ctypes.c_uint64),
            ("mode", ctypes.c_uint64),
            ("resolve", ctypes.c_uint64),
        ]

    if ctypes.sizeof(StatFS) != _CLOCK_STATFS_SIZE or ctypes.sizeof(OpenHow) != _CLOCK_HOW_SIZE:
        raise _ClockDomainError
    library = ctypes.CDLL(None, use_errno=True)
    fstatfs = cast("_ClockNativeCall", library.fstatfs)
    fstatfs.argtypes = [ctypes.c_int, ctypes.POINTER(StatFS)]
    fstatfs.restype = ctypes.c_int
    syscall = cast("_ClockNativeCall", library.syscall)
    syscall.argtypes = [
        ctypes.c_long,
        ctypes.c_int,
        ctypes.c_char_p,
        ctypes.POINTER(OpenHow),
        ctypes.c_size_t,
    ]
    syscall.restype = ctypes.c_long

    def fs_type(descriptor: int) -> int:
        value = StatFS()
        if fstatfs(descriptor, ctypes.byref(value)) != 0:
            raise OSError(ctypes.get_errno(), "native proc filesystem unavailable")
        return value.f_type

    def open_at(directory: int, name: str, flags: int) -> int:
        how = OpenHow(flags, 0, _CLOCK_RESOLVE)
        result = syscall(
            _CLOCK_OPENAT2, directory, name.encode("ascii"), ctypes.byref(how), ctypes.sizeof(how)
        )
        if result < 0:
            raise OSError(ctypes.get_errno(), "native proc path unavailable")
        return result

    return fs_type, open_at


def _clock_identity(info: os.stat_result) -> tuple[int, ...]:
    return info.st_dev, info.st_ino, info.st_mode, info.st_uid, info.st_gid, info.st_nlink


def _clock_proc_fd(descriptor: int, fs_type: Callable[[int], int]) -> os.stat_result:
    info = os.fstat(descriptor)
    if fs_type(descriptor) != _CLOCK_PROC_MAGIC:
        raise _ClockDomainError
    return info


def _clock_read_fd(descriptor: int, cap: int) -> bytes:
    data = bytearray()
    while len(data) <= cap:
        part = os.read(descriptor, min(_CLOCK_READ_CHUNK, cap + 1 - len(data)))
        if not part:
            return bytes(data)
        data.extend(part)
    raise _ClockDomainError


def _clock_data_fd(descriptor: int, cap: int, fs_type: Callable[[int], int]) -> bytes:
    before = _clock_proc_fd(descriptor, fs_type)
    if not stat.S_ISREG(before.st_mode):
        raise _ClockDomainError
    value = _clock_read_fd(descriptor, cap)
    if _clock_identity(os.fstat(descriptor)) != _clock_identity(before):
        raise _ClockDomainError
    return value


def _clock_data(
    directory: int,
    name: str,
    cap: int,
    native: tuple[Callable[[int], int], Callable[[int, str, int], int]],
) -> bytes:
    fs_type, open_at = native
    descriptor = open_at(
        directory, name, os.O_RDONLY | os.O_CLOEXEC | os.O_NOFOLLOW | os.O_NONBLOCK
    )
    try:
        return _clock_data_fd(descriptor, cap, fs_type)
    finally:
        os.close(descriptor)


def _clock_link_fd(descriptor: int, fs_type: Callable[[int], int]) -> str:
    before = _clock_proc_fd(descriptor, fs_type)
    if not stat.S_ISLNK(before.st_mode):
        raise _ClockDomainError
    # Empty-path readlinkat reads this held proc symlink, not a new pathname.
    value = os.readlink("", dir_fd=descriptor)
    if _clock_identity(os.fstat(descriptor)) != _clock_identity(before):
        raise _ClockDomainError
    return value


def _clock_link(
    directory: int,
    name: str,
    native: tuple[Callable[[int], int], Callable[[int, str, int], int]],
) -> str:
    fs_type, open_at = native
    descriptor = open_at(directory, name, os.O_PATH | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        return _clock_link_fd(descriptor, fs_type)
    finally:
        os.close(descriptor)


def _clock_open_feature(
    directory: int, name: str, flags: int, open_at: Callable[[int, str, int], int]
) -> int | None:
    # Only failed native LOOKUP may establish absence; readlink/read failures
    # after a successful open (including ENOENT) must remain refusals.
    try:
        return open_at(directory, name, flags)
    except OSError as error:
        if error.errno != errno.ENOENT:
            raise
        return None


def _clock_ns_value(value: str, kind: str) -> str:
    if re.fullmatch(re.escape(kind) + r":\[" + _CLOCK_INODE + r"\]", value) is None:
        raise _ClockDomainError
    return value


def _clock_path(value: str) -> str:
    output: list[str] = []
    index = 0
    while index < len(value):
        if value[index] == "\\":
            code = value[index + 1 : index + 4]
            if code not in _CLOCK_ESCAPES:
                raise _ClockDomainError
            output.append(_CLOCK_ESCAPES[code])
            index += 4
        else:
            output.append(value[index])
            index += 1
    result = "".join(output)
    if (
        not result.startswith("/")
        or "\x00" in result
        or (result != "/" and any(part in {"", ".", ".."} for part in result.split("/")[1:]))
    ):
        raise _ClockDomainError
    return result


def _clock_mount_row(line: str) -> tuple[int, int, tuple[int, int], str, str, str]:
    fields = line.split()
    if len(fields) < _MOUNT_FIELDS or fields.count("-") != 1:
        raise _ClockDomainError
    separator = fields.index("-")
    if separator < _CLOCK_MOUNT_PREFIX or len(fields) != separator + _CLOCK_MOUNT_TAIL:
        raise _ClockDomainError
    if (
        re.fullmatch(r"[1-9][0-9]*", fields[0]) is None
        or re.fullmatch(r"[0-9]+", fields[1]) is None
    ):
        raise _ClockDomainError
    if re.fullmatch(r"[0-9]+:[0-9]+", fields[2]) is None:
        raise _ClockDomainError
    major, minor = fields[2].split(":")
    return (
        int(fields[0]),
        int(fields[1]),
        (int(major), int(minor)),
        _clock_path(fields[3]),
        _clock_path(fields[4]),
        fields[separator + 1],
    )


def _clock_under(path: str, ancestor: str) -> bool:
    return path == ancestor or path.startswith(ancestor.rstrip("/") + "/")


def _clock_mounts(
    data: bytes, pid: int, device: int
) -> tuple[int, int, tuple[int, int], str, str, str]:
    """Pure mount DATA; only the descriptor-guarded caller establishes authority."""
    text = data.decode("utf-8")
    if not text or not text.endswith("\n"):
        raise _ClockDomainError
    rows = [_clock_mount_row(line) for line in text.splitlines()]
    if len({row[0] for row in rows}) != len(rows):
        raise _ClockDomainError
    proc = [row for row in rows if row[4] == "/proc"]
    if len(proc) != 1 or proc[0][3] != "/" or proc[0][5] != "proc":
        raise _ClockDomainError
    if proc[0][2] != (os.major(device), os.minor(device)):
        raise _ClockDomainError
    targets = (f"/proc/{pid}", "/proc/self")
    for row in rows:
        if any(_clock_under(row[4], target) for target in targets):
            raise _ClockDomainError
        if any(_clock_under(target, row[4]) for target in targets) and row[4] not in {"/", "/proc"}:
            raise _ClockDomainError
    return proc[0]


def _clock_status(data: bytes, pid: int) -> None:
    found: dict[bytes, bytes] = {}
    for line in data.splitlines():
        name, separator, value = line.partition(b":")
        if name in {b"Pid", b"Tgid"}:
            if not separator or name in found:
                raise _ClockDomainError
            found[name] = value.strip()
    if found != {b"Pid": str(pid).encode("ascii"), b"Tgid": str(pid).encode("ascii")}:
        raise _ClockDomainError


def _clock_offsets(data: bytes) -> bytes:
    lines = [line.split() for line in data.splitlines()]
    if len(lines) != _CLOCK_OFFSET_LINES or {line[0] for line in lines if line} != {
        b"monotonic",
        b"boottime",
    }:
        raise _ClockDomainError
    for line in lines:
        if (
            len(line) != _CLOCK_OFFSET_FIELDS
            or re.fullmatch(rb"-?[0-9]+", line[1]) is None
            or (
                re.fullmatch(rb"[0-9]+", line[2]) is None
                or not 0 <= int(line[2]) < _CLOCK_NS_PER_SECOND
            )
        ):
            raise _ClockDomainError
    return data


def _clock_features(
    process: int,
    namespaces: int,
    native: tuple[Callable[[int], int], Callable[[int, str, int], int]],
) -> tuple[str | None, str | None, bytes | None]:
    fs_type, open_at = native
    links: list[str | None] = []
    for name in ("time", "time_for_children"):
        descriptor = _clock_open_feature(
            namespaces, name, os.O_PATH | os.O_NOFOLLOW | os.O_CLOEXEC, open_at
        )
        if descriptor is None:
            links.append(None)
        else:
            try:
                links.append(_clock_ns_value(_clock_link_fd(descriptor, fs_type), "time"))
            finally:
                os.close(descriptor)
    descriptor = _clock_open_feature(
        process,
        "timens_offsets",
        os.O_RDONLY | os.O_CLOEXEC | os.O_NOFOLLOW | os.O_NONBLOCK,
        open_at,
    )
    offsets = None
    if descriptor is not None:
        try:
            offsets = _clock_offsets(_clock_data_fd(descriptor, _CLOCK_OFFSET_CAP, fs_type))
        finally:
            os.close(descriptor)
    return links[0], links[1], offsets


def _clock_feature_domain(
    before: tuple[str | None, str | None, bytes | None],
    after: tuple[str | None, str | None, bytes | None],
) -> str:
    """Pure snapshot DATA; not a way to skip native proc or mint a domain token."""
    if before != after:
        raise _ClockDomainError
    if before == (None, None, None):
        return _CLOCK_GLOBAL
    current, child, offsets = before
    if current is None or child is None or offsets is None:
        raise _ClockDomainError
    _clock_ns_value(child, "time")  # A legitimate child namespace may differ.
    _clock_offsets(offsets)
    return _clock_ns_value(current, "time")


def _clock_proc_identities(
    infos: tuple[os.stat_result, ...],
) -> tuple[tuple[int, ...], tuple[int, ...], tuple[int, ...]]:
    # proc-root nlink is its fixed entries plus the KERNEL-WIDE process count: any
    # process birth or exit on this kernel (any container) changes it. Its stable
    # structural identity still fences the held FD against the path; /proc/<pid>
    # and its ns directory keep their link counts (brain_clock_probe projection).
    proc, process, namespaces = infos
    return _clock_identity(proc)[:5], _clock_identity(process), _clock_identity(namespaces)


def _clock_context(
    descriptors: tuple[int, int, int],
    pid: int,
    native: tuple[Callable[[int], int], Callable[[int, str, int], int]],
) -> tuple[object, ...]:
    root, process, namespaces = descriptors
    fs_type, _open_at = native
    identities = _clock_proc_identities(tuple(_clock_proc_fd(fd, fs_type) for fd in descriptors))
    if any(not stat.S_ISDIR(os.fstat(fd).st_mode) for fd in descriptors):
        raise _ClockDomainError
    paths = (
        _CLOCK_PROC.lstat(),
        os.stat(str(pid), dir_fd=root, follow_symlinks=False),
        os.stat("ns", dir_fd=process, follow_symlinks=False),
    )
    if _clock_proc_identities(paths) != identities:
        raise _ClockDomainError
    if _clock_link(root, "self", native) != str(pid) or os.getpid() != pid:
        raise _ClockDomainError
    _clock_status(_clock_data(process, "status", _CLOCK_DATA_CAP, native), pid)
    return (
        *identities,
        str(pid),
        _clock_ns_value(_clock_link(namespaces, "mnt", native), "mnt"),
        _clock_ns_value(_clock_link(namespaces, "user", native), "user"),
    )


def _clock_domain() -> str:
    """Actual native context or HELD; no uname/version-based unsupported fallback."""
    if sys.platform != "linux":
        raise _ClockDomainError
    native = _clock_native()
    fs_type, open_at = native
    descriptors: list[int] = []
    try:
        root = os.open(_CLOCK_PROC, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
        descriptors.append(root)
        _clock_proc_fd(root, fs_type)
        pid = os.getpid()
        flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
        process = open_at(root, str(pid), flags)
        descriptors.append(process)
        namespaces = open_at(process, "ns", flags | os.O_PATH)
        descriptors.append(namespaces)
        held = root, process, namespaces
        before = _clock_context(held, pid, native)
        mounts_before = _clock_data(process, "mountinfo", _CLOCK_DATA_CAP, native)
        _clock_mounts(mounts_before, pid, os.fstat(root).st_dev)
        features_before = _clock_features(process, namespaces, native)
        features_after = _clock_features(process, namespaces, native)
        mounts_after = _clock_data(process, "mountinfo", _CLOCK_DATA_CAP, native)
        _clock_mounts(mounts_after, pid, os.fstat(root).st_dev)
        if mounts_before != mounts_after or _clock_context(held, pid, native) != before:
            raise _ClockDomainError
        return _clock_feature_domain(features_before, features_after)
    finally:
        for descriptor in reversed(descriptors):
            os.close(descriptor)


async def _close_failed_current_status(
    writer: asyncio.StreamWriter | None,
    descriptors: list[int],
    seconds: float,
    primary: BaseException,
) -> Never:
    try:
        await attest_client._close_exchange(writer, descriptors, seconds)  # noqa: SLF001 -- Join the same original native cleanup; this helper grants no ACK.
    except BaseException as cleanup:
        raise primary from cleanup
    raise primary
