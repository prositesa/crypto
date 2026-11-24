#!/usr/local/bin/python3
# ruff: noqa: SLF001 -- This fixed Root composition reuses the original held metadata/peer/framing contracts.
"""Explicit Root TLS action in the authenticated IMAGE interpreter, never startup.

No vault credential is obtained by this wrapper. The existing Root-owned1010
setup worker retains its original opaque intake; only CSR/certificates cross.
"""

from __future__ import annotations

import array
import importlib.util
import json
import os
import socket
import stat
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Final, cast

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping
    from types import ModuleType

LIB: Final = Path("/usr/local/lib/trader-vps")
TLS_INIT_MS: Final[int | None] = None  # Actual Linux/native measurement must qualify this job.
_LIMIT: Final = 65_536
_HELD_DESCRIPTORS: Final = 3


class TlsControlError(ValueError):
    """Fixed secret-free explicit action refusal."""


def _release() -> ModuleType:
    path = LIB / "sbox_release.py"
    directory = LIB.lstat()
    if (
        not stat.S_ISDIR(directory.st_mode)
        or (directory.st_uid, directory.st_gid, stat.S_IMODE(directory.st_mode)) != (0, 0, 0o755)
        or LIB.resolve(strict=True) != LIB
    ):
        raise TlsControlError("TLS_CONTROL_IMAGE_REFUSED")
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)

    def identity(info: os.stat_result) -> tuple[int, ...]:
        return (
            info.st_dev,
            info.st_ino,
            info.st_mode,
            info.st_uid,
            info.st_gid,
            info.st_nlink,
            info.st_size,
            info.st_mtime_ns,
            info.st_ctime_ns,
        )

    try:
        before = os.fstat(descriptor)
        if (
            not stat.S_ISREG(before.st_mode)
            or (before.st_uid, before.st_gid, before.st_nlink, stat.S_IMODE(before.st_mode))
            != (0, 0, 1, 0o644)
            or not 0 < before.st_size <= 4 * 1024 * 1024
        ):
            raise TlsControlError("TLS_CONTROL_IMAGE_REFUSED")
        raw = os.read(descriptor, 4 * 1024 * 1024 + 1)
        if (
            len(raw) != before.st_size
            or identity(os.fstat(descriptor)) != identity(before)
            or identity(path.lstat()) != identity(before)
        ):
            raise TlsControlError("TLS_CONTROL_IMAGE_CHANGED")
    finally:
        os.close(descriptor)
    spec = importlib.util.spec_from_file_location("_tls_sbox_release", path)
    if spec is None:
        raise TlsControlError("TLS_CONTROL_IMAGE_REFUSED")
    result = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = result
    exec(compile(raw, str(path), "exec"), result.__dict__)  # noqa: S102 -- Fixed held Root-owned IMAGE helper only.
    return result


class NativeTlsExchange:
    def __init__(
        self,
        kernel: ModuleType,
        state: ModuleType,
        release: ModuleType,
        live_role: Callable[[], Mapping[str, object]],
    ) -> None:
        self.kernel, self.state, self.release, self.live_role = kernel, state, release, live_role

    def initialize(
        self, payload: Mapping[str, object], descriptors: tuple[int, ...], *, deadline_ns: int
    ) -> Mapping[str, object]:
        if len(descriptors) != _HELD_DESCRIPTORS or payload.get("operation") != "tls.initialize":
            raise TlsControlError("TLS_CONTROL_REQUEST_REFUSED")
        role = dict(self.live_role())
        clock = self.kernel.NativeClock

        def remaining() -> float:
            left = deadline_ns - cast("int", clock.mono_ns())
            if left <= 0:
                raise TlsControlError("TLS_CONTROL_DEADLINE")
            return left / 1_000_000_000

        body = self.release._canonical({"v": 1, "verb": "vault", "payload": dict(payload)})[:-1]
        frame = len(body).to_bytes(4, "big") + body
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as channel:
            channel.settimeout(remaining())
            channel.connect(self.state.ADDRESS)
            daemon = self.state._peer(channel, role)
            channel.settimeout(remaining())
            count = channel.sendmsg(
                [frame[:1]], [(socket.SOL_SOCKET, socket.SCM_RIGHTS, array.array("i", descriptors))]
            )
            if count != 1:
                raise TlsControlError("TLS_CONTROL_DESCRIPTOR_SEND_REFUSED")
            channel.settimeout(remaining())
            channel.sendall(frame[1:])

            def exact(size: int) -> bytes:
                answer = bytearray()
                while len(answer) < size:
                    channel.settimeout(remaining())
                    part = self.state._reply_piece(channel, size - len(answer))
                    if not part:
                        raise TlsControlError("TLS_CONTROL_REPLY_INCOMPLETE")
                    answer.extend(part)
                return bytes(answer)

            size = int.from_bytes(exact(4), "big")
            if not 0 < size <= _LIMIT:
                raise TlsControlError("TLS_CONTROL_REPLY_SIZE")
            answer = self.release._json(exact(size) + b"\n")
            if (
                set(answer) != {"v", "verb", "payload"}
                or type(answer["v"]) is not int
                or answer["v"] != 1
                or answer["verb"] != "vault"
                or type(answer["payload"]) is not dict
            ):
                raise TlsControlError("TLS_CONTROL_REPLY_REFUSED")
            channel.settimeout(remaining())
            if self.state._reply_piece(channel, 1):
                raise TlsControlError("TLS_CONTROL_TRAILING_REPLY")
            if self.state._peer(channel, self.live_role()) != daemon:
                raise TlsControlError("TLS_CONTROL_DAEMON_CHANGED")
            remaining()
            return cast("Mapping[str, object]", answer["payload"])


def initialize(*, deadline_ns: int) -> Mapping[str, object]:
    """Native-only functional qualification may supply its own explicit test budget."""
    if sys.platform != "linux" or os.getresuid() != (0,) * 3 or os.getresgid() != (0,) * 3:
        raise TlsControlError("TLS_CONTROL_ROOT_REQUIRED")
    release = _release()
    image = release._module("supervisor_image")
    kernel = image.load_kernel()
    live = image._sbox_live_role(kernel)
    live()
    image._sbox_program()
    state = release._module("safebox_state")
    tls = release._module("safebox_tls")
    descriptors = state.open_init_metadata()
    if descriptors is None:
        raise TlsControlError("TLS_CONTROL_INIT_BOUND_REQUIRED")
    try:
        result = tls.initialize(
            NativeTlsExchange(kernel, state, release, live), descriptors, deadline_ns=deadline_ns
        )
        live()
        return {
            "format": "trader.sbweb-tls-setup-receipt.v1",
            "state_id": result.state_id,
            "intent_sha256": result.intent_sha256,
            "ca_sha256": result.ca_sha256,
            "certificate_sha256": result.certificate_sha256,
            "not_after_ns": result.not_after_ns,
            "vault_generation": result.vault_generation,
        }
    finally:
        primary = sys.exception()
        failure: OSError | None = None
        for descriptor in descriptors:
            try:
                os.close(descriptor)
            except OSError as error:
                failure = failure or error
        if failure is not None:
            if primary is None:
                raise failure
            primary.add_note("TLS_CONTROL_METADATA_RETIREMENT_FAILED")


def main() -> int:
    try:
        if len(sys.argv) != 1 or TLS_INIT_MS is None:
            sys.stderr.write("TLS_CONTROL_TIMING_UNQUALIFIED\n")
            return 78
        release = _release()
        kernel = release._module("supervisor").NativeClock
        result = initialize(deadline_ns=kernel.mono_ns() + TLS_INIT_MS * 1_000_000)
        sys.stdout.write(json.dumps(dict(result), sort_keys=True, separators=(",", ":")) + "\n")
    except Exception:  # noqa: BLE001 -- No key, native error or caller content is printed.
        sys.stderr.write("TLS_SETUP_UNCONFIRMED\n")
        return 78
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
