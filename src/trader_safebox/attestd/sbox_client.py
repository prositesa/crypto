"""The actual paired SI6A AttestationPort/CharterPort on the fixed sbox socket.

Only IMAGE's protected installed approval identity is sent. The read-only mount
and native SO_PEERCRED sbox uid1010 are checked BEFORE any request bytes. PA mode
is an explicit IMAGE policy input: PA-2 stays HELD without its actual key owner;
there is no automatic downgrade to uid mode or guessed signed-hello protocol.

SI5 outer framing is mirrored strictly, not imported from an unavailable server.
The paired payload ABI is gate.attest: progress/EOF/refusal are never success.
An ACK must identify these exact full bytes after the receiver's durable commit.
Charter bytes must come from the real stored SI7 owner; its absence stays HELD.
"""

from __future__ import annotations

import asyncio
import base64
import json
import os
import socket
import stat
import struct
from pathlib import Path
from typing import TYPE_CHECKING, Final, cast

from trader_safebox import wire
from trader_safebox.attestd.protocol import MAX_CALL_BYTES
from trader_safebox.attestd.render import MAX_CHARTER_BYTES
from trader_safebox.gate.attest import (
    CHUNK_BYTES,
    FRAME_CAP,
    FRAME_DEADLINE_MS,
    MAX_CONNECTIONS,
    SBOX_UID,
    SOCKET_PATH,
    AttestError,
    canonical,
    checked_frame,
    digest,
    hash_text,
    integer,
    unbase64,
)

if TYPE_CHECKING:
    from trader_safebox.vault.clock import Clock

_UCRED: Final = struct.Struct("3i")
_MAX_NS: Final = 2**63 - 1
_NS_PER_MS: Final = 1_000_000
_REFUSED: Final = "HELD_SBOX_ATTEST_TRANSPORT"
_SOCKET_MODE: Final = 0o666
_PUBLIC_MODE: Final = 0o444
_FINGERPRINT_BYTES: Final = 65
_DER_BYTES: Final = 44
_MOUNT_MODE: Final = 0o755


class SboxError(ValueError):
    """A fixed refusal: no remote bytes, socket exception or private path echoed."""


def _now(clock: Clock) -> int:
    return integer(clock.monotonic_ns(), 0, _MAX_NS)


def _directory(path: Path) -> None:
    for current in (path, *path.parents):
        info = current.lstat()
        if (
            not stat.S_ISDIR(info.st_mode)
            or info.st_uid != 0
            or stat.S_IMODE(info.st_mode) not in {0o711, 0o755}
        ):
            raise SboxError(_REFUSED)


def _endpoint() -> tuple[Path, tuple[int, int]]:
    path = Path(SOCKET_PATH)
    # The leaf is writable by SI5's actual sbox uid to bind its listener. The
    # reader mounts it RO; this operational IMAGE layout awaits target P0 proof.
    _directory(path.parent.parent)
    folder = path.parent.lstat()
    if (
        not stat.S_ISDIR(folder.st_mode)
        or folder.st_uid != SBOX_UID
        or folder.st_gid != SBOX_UID
        or stat.S_IMODE(folder.st_mode) != _MOUNT_MODE
    ):
        raise SboxError(_REFUSED)
    descriptor = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        if not os.fstatvfs(descriptor).f_flag & os.ST_RDONLY:
            raise SboxError(_REFUSED)
        info = os.stat(path.name, dir_fd=descriptor, follow_symlinks=False)
        if (
            not stat.S_ISSOCK(info.st_mode)
            or info.st_uid != SBOX_UID
            or info.st_nlink != 1
            or stat.S_IMODE(info.st_mode) != _SOCKET_MODE
        ):
            raise SboxError(_REFUSED)
        return path, (info.st_dev, info.st_ino)
    finally:
        os.close(descriptor)


def _public_file(path: Path, cap: int) -> bytes:
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK)
    try:
        info = os.fstat(descriptor)
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_uid != 0
            or info.st_nlink != 1
            or stat.S_IMODE(info.st_mode) != _PUBLIC_MODE
            or not 0 < info.st_size <= cap
        ):
            raise SboxError(_REFUSED)
        raw = os.read(descriptor, cap + 1)
        after = os.fstat(descriptor)
        if len(raw) != info.st_size or (
            info.st_dev,
            info.st_ino,
            info.st_size,
            info.st_mtime_ns,
            info.st_ctime_ns,
        ) != (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns, after.st_ctime_ns):
            raise SboxError(_REFUSED)
        return raw
    finally:
        os.close(descriptor)


def installed_approval(release: Path) -> str:
    """Measure the actual protected IMAGE install, never a caller-supplied fingerprint.

    The root0400 private approval.pin remains IMAGE's. Its installed public copy
    and PEM are root0444 inside the same fully checked immutable release tree.
    runtime.release_identity rechecks the real interpreter/package/archive/receipt
    chain; an arbitrary ReleaseIdentity object or path argument cannot replace it.
    """
    from trader_safebox.attestd.runtime import release_identity  # noqa: PLC0415 - actual startup identity at the operation boundary, avoids composition cycle

    identity = release_identity(release)
    _directory(identity.path)
    raw = _public_file(identity.path / "approval.sha256", _FINGERPRINT_BYTES)
    if len(raw) != _FINGERPRINT_BYTES or raw[-1:] != b"\n":
        raise SboxError(_REFUSED)
    fingerprint = hash_text(raw[:-1].decode("ascii"))
    pem = _public_file(identity.path / "approval_pub.pem", 1024)
    header, footer = b"-----BEGIN PUBLIC KEY-----\n", b"-----END PUBLIC KEY-----\n"
    if not pem.startswith(header) or not pem.endswith(footer):
        raise SboxError(_REFUSED)
    der = unbase64(pem[len(header) : -len(footer)].removesuffix(b"\n").decode("ascii"), _DER_BYTES)
    if (
        len(der) != _DER_BYTES
        or not der.startswith(bytes.fromhex("302a300506032b6570032100"))
        or digest(der) != fingerprint
        or pem != header + base64.b64encode(der) + b"\n" + footer
    ):
        raise SboxError(_REFUSED)
    return fingerprint


def _pairs(items: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for name, value in items:
        if name in result:
            raise SboxError(_REFUSED)
        result[name] = value
    return result


def _fraction(_text: str) -> object:
    raise SboxError(_REFUSED)


def decode_answer(raw: bytes, verb: str) -> dict[str, object]:
    if type(raw) is not bytes or not 0 < len(raw) <= FRAME_CAP:
        raise SboxError(_REFUSED)
    try:
        outer: object = json.loads(
            raw.decode("ascii"),
            object_pairs_hook=_pairs,
            parse_float=_fraction,
            parse_constant=_fraction,
        )
        if (
            not isinstance(outer, dict)
            or set(outer) != {"payload", "v", "verb"}
            or type(outer["v"]) is not int
            or outer["v"] != 1
            or outer["verb"] != verb
            or not isinstance(outer["payload"], dict)
            or canonical(outer) != raw
        ):
            raise SboxError(_REFUSED)
        return cast("dict[str, object]", outer["payload"])
    except (ValueError, TypeError, UnicodeError, RecursionError):
        raise SboxError(_REFUSED) from None


class _Connection:
    def __init__(self, raw: socket.socket, clock: Clock) -> None:
        self.raw, self.clock = raw, clock

    async def exchange(self, verb: str, payload: dict[str, object]) -> dict[str, object]:
        body = canonical({"payload": payload, "v": 1, "verb": verb})
        if not 0 < len(body) <= FRAME_CAP:
            raise SboxError(_REFUSED)
        loop = asyncio.get_running_loop()
        started = _now(self.clock)
        deadline = started + FRAME_DEADLINE_MS * _NS_PER_MS
        previous = started

        async def exact(size: int) -> bytes:
            nonlocal previous
            result = bytearray()
            while len(result) < size:
                now = _now(self.clock)
                if not previous <= now < deadline:
                    raise SboxError(_REFUSED)
                chunk = await loop.sock_recv(self.raw, size - len(result))
                finished = _now(self.clock)
                if not now <= finished < deadline or not chunk:
                    raise SboxError(_REFUSED)
                previous = finished
                result.extend(chunk)
            return bytes(result)

        try:
            async with asyncio.timeout(FRAME_DEADLINE_MS / 1000):
                await loop.sock_sendall(self.raw, len(body).to_bytes(4, "big") + body)
                length = int.from_bytes(await exact(4), "big")
                if not 0 < length <= FRAME_CAP:
                    raise SboxError(_REFUSED)
                return decode_answer(await exact(length), verb)
        except (OSError, TimeoutError, AttestError):
            raise SboxError(_REFUSED) from None


class SboxClient:
    """Concrete AttestationPort and CharterPort. Trusted IMAGE PA mode has no default."""

    def __init__(self, release: Path, clock: Clock, *, peer_auth: str) -> None:
        if type(peer_auth) is not str or peer_auth not in {"uid", "key"}:
            raise SboxError(_REFUSED)
        self._release, self._clock, self._peer_auth = release, clock, peer_auth
        self._slots = asyncio.Semaphore(MAX_CONNECTIONS)

    async def _open(self) -> tuple[_Connection, str]:
        if self._peer_auth != "uid":
            raise SboxError("HELD_SBOX_PA2_KEY_OWNER_UNAVAILABLE")
        # This is explicit PA-1 composition, not a claim that the target P0
        # cross-container UID-map probe has been accepted.
        fingerprint = installed_approval(self._release)
        path, identity = _endpoint()
        raw = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM | socket.SOCK_CLOEXEC)
        raw.setblocking(False)  # noqa: FBT003 - native socket API
        try:
            async with asyncio.timeout(FRAME_DEADLINE_MS / 1000):
                await asyncio.get_running_loop().sock_connect(raw, str(path))
            pid, uid, gid = _UCRED.unpack(
                raw.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, _UCRED.size)
            )
            # Cross-container peers can have pid=0 in this PID namespace. The
            # existing matrix's namespace-PID rule belongs to local root/web
            # peers, not this sbox server. UID remains the PA-1 authenticator.
            if pid < 0 or gid < 0 or uid != SBOX_UID or _endpoint() != (path, identity):
                raise SboxError(_REFUSED)  # noqa: TRY301 - close the owned socket on refusal
            # No request/hello byte is sent until the kernel and mount checks pass.
            return _Connection(raw, self._clock), fingerprint
        except BaseException:
            raw.close()
            raise

    @staticmethod
    async def _hello(connection: _Connection, fingerprint: str) -> None:
        answer = await connection.exchange(
            "attest",
            {
                "op": "hello",
                "format": 1,
                "approval_sha256": fingerprint,
                "transfer": "chunks-v1",
            },
        )
        expected = {
            "type": "attest.hello",
            "format": 1,
            "approval_sha256": fingerprint,
            "transfer": "chunks-v1",
            "chunk_bytes": CHUNK_BYTES,
            "max_call_bytes": MAX_CALL_BYTES,
        }
        if canonical(answer) != canonical(expected):
            raise SboxError(_REFUSED)

    @staticmethod
    def _ack(answer: dict[str, object], raw: bytes, fingerprint: str) -> None:
        frame = checked_frame(raw)
        received = integer(answer.get("recv_ns"), 0, _MAX_NS)
        expected = {
            "type": "attest.ack",
            "format": 1,
            "call_id": frame.call_id,
            "episode_id": frame.episode_id,
            "provider_id": frame.provider_id,
            "call_kind": frame.call_kind.value,
            "role": frame.role,
            "model": frame.model,
            "cli_version": frame.cli_version,
            "answer_sha256": frame.answer_sha256,
            "frame_bytes": len(raw),
            "frame_sha256": digest(raw),
            "recv_ns": received,
            "approval_sha256": fingerprint,
        }
        if isinstance(frame, wire.ArmingAttestFrame):
            expected["arming_operation_record_hash"] = frame.arming_operation_record_hash
        if canonical(answer) != canonical(expected):
            raise SboxError(_REFUSED)

    @staticmethod
    def _progress(answer: dict[str, object], common: dict[str, object], offset: int) -> None:
        expected = {
            "type": "attest.progress",
            "format": 1,
            "call_id": common["call_id"],
            "frame_bytes": common["frame_bytes"],
            "frame_sha256": common["frame_sha256"],
            "next_offset": offset,
        }
        if canonical(answer) != canonical(expected):
            raise SboxError(_REFUSED)

    async def submit(self, frame: wire.NativeAttestFrame) -> bool:
        if type(frame) not in (wire.AttestFrame, wire.ArmingAttestFrame):
            raise SboxError(_REFUSED)
        raw = wire.encode(frame)
        checked_frame(raw)
        try:
            async with self._slots:
                connection, fingerprint = await self._open()
                try:
                    await self._hello(connection, fingerprint)
                    common: dict[str, object] = {
                        "call_id": frame.call_id,
                        "frame_bytes": len(raw),
                        "frame_sha256": digest(raw),
                    }
                    answer = await connection.exchange("attest", {"op": "begin", **common})
                    if answer.get("type") != "attest.ack":
                        self._progress(answer, common, 0)
                        for offset in range(0, len(raw), CHUNK_BYTES):
                            chunk = raw[offset : offset + CHUNK_BYTES]
                            answer = await connection.exchange(
                                "attest",
                                {
                                    "op": "chunk",
                                    **common,
                                    "offset": offset,
                                    "data_b64": base64.b64encode(chunk).decode("ascii"),
                                },
                            )
                            if offset + len(chunk) < len(raw):
                                self._progress(answer, common, offset + len(chunk))
                    self._ack(answer, raw, fingerprint)
                    if wire.encode(frame) != raw:
                        raise SboxError(_REFUSED)
                    return True
                finally:
                    connection.raw.close()
        except SboxError:
            raise
        except (OSError, ValueError, RuntimeError, TimeoutError):
            raise SboxError(_REFUSED) from None

    async def charter_core(self) -> bytes:
        try:
            async with self._slots:
                connection, fingerprint = await self._open()
                try:
                    await self._hello(connection, fingerprint)
                    answer = await connection.exchange(
                        "charter.get",
                        {
                            "op": "get",
                            "format": 1,
                            "approval_sha256": fingerprint,
                        },
                    )
                    if set(answer) != {
                        "type",
                        "format",
                        "approval_sha256",
                        "core_bytes",
                        "core_sha256",
                        "core_b64",
                    }:
                        raise SboxError(_REFUSED)
                    raw = unbase64(answer["core_b64"], MAX_CHARTER_BYTES)
                    expected = {
                        "type": "charter.core",
                        "format": 1,
                        "approval_sha256": fingerprint,
                        "core_bytes": len(raw),
                        "core_sha256": digest(raw),
                        "core_b64": base64.b64encode(raw).decode("ascii"),
                    }
                    raw.decode("utf-8")
                    if canonical(answer) != canonical(expected):
                        raise SboxError(_REFUSED)
                    return raw
                finally:
                    connection.raw.close()
        except SboxError:
            raise
        except (OSError, ValueError, RuntimeError, TimeoutError):
            raise SboxError(_REFUSED) from None
