"""Fixed keyless read/stream transport; expected-peer DATA never approves a slot.

Only the image composition supplies ChannelProfileSource. Absence refuses before
socket I/O. Peer PID may be zero across native container namespaces (PA1); this
transport never adopts, signals or fabricates process identity. The first wire
frame remains the original gate.read or stream.attach, with no invented HELLO.
"""

from __future__ import annotations

# ruff: noqa: SLF001 -- Link and opener share one exact private native lifetime.
import asyncio
import os
import socket
import stat
import struct
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Final

from trader.adapters.base.face_context import RegistryBinding, RegistryInput
from trader.adapters.base.sbox_client import (
    ChannelLimits,
    ChannelProfile,
    ClientRefusedError,
    ImagePeerPin,
    PeerMode,
)
from trader.adapters.base.sbox_verbs import (
    FRAME_CAP_BYTES,
    SboxGateReader,
    StreamLink,
    VerbRefusedError,
)
from trader.adapters.binance.trade_endpoints import WRITE_TABLE as _BINANCE_ROWS
from trader.adapters.bybit.trade_endpoints import WRITE_TABLE as _BYBIT_ROWS
from trader.adapters.okx.trade_endpoints import WRITE_TABLE as _OKX_ROWS
from trader.config.keys import EXEC_GATE_READ_TIMEOUT_MS, EXEC_GATE_WRITE_TIMEOUT_MS
from trader.config.settings import Settings
from trader.sys.service.gate_timeouts import GateTimeouts
from trader.sys.service.retained_job import RetainedJob
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.contract_family import ContractVenue
from trader_domain.venue_write_binding import WriteOperation, WriteRow
from trader_domain.venues import VenueId

if TYPE_CHECKING:
    from trader.adapters.base.sbox_client import ChannelProfileSource
    from trader.adapters.base.sbox_verbs import SboxConnectionLease
    from trader_domain.clock import Clock

_SOCKET = Path("/run/trader-sbox/sbox.sock")
_PEER = struct.Struct("=iII")
_SOCKET_MODE: Final = 0o666


def _identity(value: os.stat_result) -> tuple[int, ...]:
    return (value.st_dev, value.st_ino, value.st_uid, value.st_gid, value.st_mode, value.st_nlink)


def _observe_close(task: asyncio.Task[None]) -> None:
    if not task.cancelled():
        task.exception()


_POLICY_DIRECTORY: Final = "trader-sbox-channel"
_POLICY_FILE: Final = "policy.json"
_POLICY_CAP: Final = 4096
_CORE_UID: Final = 1001
_POLICY_DIRECTORY_MODE: Final = 0o750
_POLICY_FILE_MODE: Final = 0o440


def _policy_body(
    *,
    write_status: bool = True,
    extended: bool = False,
    session_liveness: bool = False,
    mail: bool = False,
) -> dict[str, object]:
    if extended and not write_status:
        raise ValueError("extended policy requires write.status")
    if session_liveness and not extended:
        raise ValueError("session liveness requires extended policy")
    if mail and not extended:
        raise ValueError("mail requires extended policy")
    return {
        "format": (
            "trader.sbox-channel.policy.v5"
            if mail
            else "trader.sbox-channel.policy.v4"
            if session_liveness
            else "trader.sbox-channel.policy.v3"
            if extended
            else "trader.sbox-channel.policy.v2"
            if write_status
            else "trader.sbox-channel.policy.v1"
        ),
        "peer_mode": "uid",
        "peer_uid": 1010,
        "socket_path": str(_SOCKET),
        "frame_deadline_ms": 1000,
        "max_frame_bytes": FRAME_CAP_BYTES,
        "core_connections": 6,
        "purposes": (
            [
                "gate.read",
                "stream.attach",
                "write.status",
                "charter.get",
                "guard.facts",
                "guard.leverage_bound",
                "ceilings.get",
            ]
            + (["stream.session"] if session_liveness else [])
            + (["mail.send"] if mail else [])
            if extended
            else ["gate.read", "stream.attach", "write.status"]
            if write_status
            else ["gate.read", "stream.attach"]
        ),
    }


_MAIL_POLICY: Final = canonical_bytes(_policy_body(extended=True, mail=True)) + b"\n"
_SESSION_MAIL_POLICY: Final = (
    canonical_bytes(_policy_body(extended=True, session_liveness=True, mail=True)) + b"\n"
)
_SESSION_POLICY: Final = canonical_bytes(_policy_body(extended=True, session_liveness=True)) + b"\n"
_EXTENDED_POLICY: Final = canonical_bytes(_policy_body(extended=True)) + b"\n"
_STATUS_POLICY: Final = canonical_bytes(_policy_body()) + b"\n"
_LEGACY_POLICY: Final = canonical_bytes(_policy_body(write_status=False)) + b"\n"


def _policy_bytes(
    raw: bytes, *, require_write_status: bool = False, purpose: str | None = None
) -> bool:
    # A protected old publication grants only its originally named purposes.
    if type(raw) is not bytes or (purpose is not None and type(purpose) is not str):
        return False
    if purpose not in {
        None,
        "gate.read",
        "stream.attach",
        "write.status",
        "charter.get",
        "guard.facts",
        "guard.leverage_bound",
        "ceilings.get",
        "stream.session",
        "mail.send",
    }:
        return False
    if purpose == "mail.send":
        return raw in (_MAIL_POLICY, _SESSION_MAIL_POLICY)
    if purpose == "stream.session":
        return raw in (_SESSION_POLICY, _SESSION_MAIL_POLICY)
    if purpose in {"charter.get", "guard.facts", "guard.leverage_bound", "ceilings.get"}:
        return raw in (_SESSION_MAIL_POLICY, _MAIL_POLICY, _SESSION_POLICY, _EXTENDED_POLICY)
    return raw in (
        _SESSION_MAIL_POLICY,
        _MAIL_POLICY,
        _SESSION_POLICY,
        _EXTENDED_POLICY,
        _STATUS_POLICY,
    ) or (not require_write_status and purpose != "write.status" and raw == _LEGACY_POLICY)


def _fixed_policy_read() -> bytes | None:  # noqa: C901, PLR0912, PLR0915 -- One fixed native FD lifetime with independent cleanup.
    """Native Core reads one protected Root publication; no arbitrary path or effect."""
    if sys.platform != "linux" or os.geteuid() != _CORE_UID:
        return None
    descriptors: list[int] = []
    failure: BaseException | None = None
    result = None
    try:
        flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
        root = os.open("/", flags)
        descriptors.append(root)
        run = os.open("run", flags, dir_fd=root)
        descriptors.append(run)
        for descriptor in (root, run):
            current = os.fstat(descriptor)
            if current.st_uid != 0 or not stat.S_ISDIR(current.st_mode) or current.st_mode & 0o022:
                raise VerbRefusedError("SBOX_POLICY_ANCESTRY_REFUSED")  # noqa: TRY301 -- Same held FD cleanup.
        directory = os.open(_POLICY_DIRECTORY, flags, dir_fd=run)
        descriptors.append(directory)
        parent = os.fstat(directory)
        if (
            parent.st_uid != 0
            or parent.st_gid != _CORE_UID
            or stat.S_IMODE(parent.st_mode) != _POLICY_DIRECTORY_MODE
        ):
            raise VerbRefusedError("SBOX_POLICY_DIRECTORY_REFUSED")  # noqa: TRY301 -- Same held FD cleanup.
        descriptor = os.open(
            _POLICY_FILE,
            os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK,
            dir_fd=directory,
        )
        descriptors.append(descriptor)
        before = os.fstat(descriptor)
        if (
            not stat.S_ISREG(before.st_mode)
            or before.st_uid != 0
            or before.st_gid != _CORE_UID
            or stat.S_IMODE(before.st_mode) != _POLICY_FILE_MODE
            or before.st_nlink != 1
            or not 0 < before.st_size <= _POLICY_CAP
        ):
            raise VerbRefusedError("SBOX_POLICY_FILE_REFUSED")  # noqa: TRY301 -- Same held FD cleanup.
        chunks: list[bytes] = []
        remaining = before.st_size + 1
        while remaining:
            chunk = os.read(descriptor, remaining)
            if not chunk:
                break
            chunks.append(chunk)
            remaining -= len(chunk)
        raw = b"".join(chunks)
        after = os.fstat(descriptor)
        named = os.stat(_POLICY_FILE, dir_fd=directory, follow_symlinks=False)
        if (
            len(raw) != before.st_size
            or _identity(before) != _identity(after)
            or before.st_size != after.st_size
            or before.st_mtime_ns != after.st_mtime_ns
            or before.st_ctime_ns != after.st_ctime_ns
            or _identity(after) != _identity(named)
            or named.st_size != after.st_size
            or named.st_mtime_ns != after.st_mtime_ns
            or named.st_ctime_ns != after.st_ctime_ns
            or _identity(os.fstat(directory)) != _identity(parent)
            or _identity(os.stat(_POLICY_DIRECTORY, dir_fd=run, follow_symlinks=False))
            != _identity(parent)
            or _identity(os.stat("run", dir_fd=root, follow_symlinks=False))
            != _identity(os.fstat(run))
            or not _policy_bytes(raw)
        ):
            raise VerbRefusedError("SBOX_POLICY_CHANGED_OR_REFUSED")  # noqa: TRY301 -- Same held FD cleanup.
        result = raw
    except (OSError, ValueError):
        # Missing/unsafe publication is unavailable, never a default profile.
        result = None
    except BaseException as error:  # noqa: BLE001 -- Preserve original failure after every FD attempt.
        failure = error
    cleanup: list[BaseException] = []
    for descriptor in reversed(descriptors):
        try:
            os.close(descriptor)
        except BaseException as error:  # noqa: BLE001 -- Every exact FD is consumed once.
            cleanup.append(error)
    if cleanup:
        raise BaseExceptionGroup(
            "SBOX_POLICY_FD_RETIREMENT_UNCONFIRMED",
            ([] if failure is None else [failure]) + cleanup,
        )
    if failure is not None:
        raise failure
    return result


class NativeImageChannelProfile:
    """Protected IMAGE transport policy, never active-slot/consent authority."""

    def __init__(self, settings: Settings, clock: Clock) -> None:
        if type(settings) is not Settings:
            raise TypeError("SBOX_NATIVE_PROFILE_SETTINGS_REQUIRED")
        self._settings, self._clock = settings, clock
        self._timeouts = GateTimeouts.from_settings(settings, clock)
        self._job: RetainedJob[bytes | None] | None = None
        self._lock: asyncio.Lock | None = None
        self._closed = False

    def closed_now(self) -> bool:
        return self._closed

    async def channel_profile(
        self, *, deadline_ns: int, require_write_status: bool = False, purpose: str | None = None
    ) -> ChannelProfile | None:
        profile, _guard, _session = await self._profile_and_capabilities(
            deadline_ns=deadline_ns, require_write_status=require_write_status, purpose=purpose
        )
        return profile

    async def _profile_and_guard(
        self, *, deadline_ns: int, require_write_status: bool = False, purpose: str | None = None
    ) -> tuple[ChannelProfile | None, bool]:
        """Preserve the original v1-v3 profile/guard observation contract."""
        profile, guard, _session = await self._profile_and_capabilities(
            deadline_ns=deadline_ns, require_write_status=require_write_status, purpose=purpose
        )
        return profile, guard

    async def _profile_and_capabilities(
        self, *, deadline_ns: int, require_write_status: bool = False, purpose: str | None = None
    ) -> tuple[ChannelProfile | None, bool, bool]:
        if type(deadline_ns) is not int or deadline_ns <= 0:
            raise VerbRefusedError("SBOX_PROFILE_DEADLINE_REFUSED")
        if self.closed_now():
            return None, False, False
        duration = self._settings.get(EXEC_GATE_READ_TIMEOUT_MS)
        end = min(deadline_ns, self._timeouts.read_deadline_ns())
        if self._lock is None:
            self._lock = asyncio.Lock()
        async with asyncio.timeout((end - self._clock.monotonic_ns()) / 1_000_000_000):
            async with self._lock:
                if self.closed_now():
                    return None, False, False
                if self._job is None:
                    self._job = RetainedJob(self._clock, wait_ms=duration)
                job = self._job
                if job.uncollected:
                    if job.pending:
                        return None, False, False
                    # A late prior read is drained, never donated to this operation.
                    await job.collect(deadline_ns=end)
                job.start(_fixed_policy_read, deadline_ns=end)
                raw = await job.collect(deadline_ns=end)
                if (
                    self.closed_now()
                    or raw is None
                    or not _policy_bytes(
                        raw, require_write_status=require_write_status, purpose=purpose
                    )
                ):
                    return None, False, False
                return (
                    ChannelProfile(
                        ImagePeerPin(PeerMode.UID, 1010),
                        ChannelLimits(duration, 1000, FRAME_CAP_BYTES),
                    ),
                    raw in (_SESSION_MAIL_POLICY, _MAIL_POLICY, _SESSION_POLICY, _EXTENDED_POLICY),
                    raw in (_SESSION_POLICY, _SESSION_MAIL_POLICY),
                )

    async def close(self) -> None:
        self._closed = True
        if self._job is not None:
            await self._job.reap()

    @property
    def release_ready(self) -> bool:
        return self._closed and (
            self._job is None
            or (
                self._job.physical_reaped
                and self._job.last_error is None
                and not self._job.uncollected
            )
        )


class _Endpoint:
    def __init__(self, pin: ImagePeerPin) -> None:
        self._fd = os.open(
            _SOCKET.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
        )
        try:
            parent = os.fstat(self._fd)
            if (
                not stat.S_ISDIR(parent.st_mode)
                or parent.st_uid not in (0, pin.uid)
                or stat.S_IMODE(parent.st_mode) & 0o022
            ):
                raise VerbRefusedError("SBOX_PARENT_REFUSED")  # noqa: TRY301 -- Same held FD cleanup.
            endpoint = os.stat(_SOCKET.name, dir_fd=self._fd, follow_symlinks=False)
            if (
                not stat.S_ISSOCK(endpoint.st_mode)
                or endpoint.st_uid != pin.uid
                or endpoint.st_nlink != 1
                or stat.S_IMODE(endpoint.st_mode) != _SOCKET_MODE
            ):
                raise VerbRefusedError("SBOX_ENDPOINT_REFUSED")  # noqa: TRY301 -- Same held FD cleanup.
            self._parent, self._endpoint = _identity(parent), _identity(endpoint)
        except BaseException:
            os.close(self._fd)
            raise

    def check(self) -> None:
        if (
            _identity(os.fstat(self._fd)) != self._parent
            or _identity(_SOCKET.parent.stat(follow_symlinks=False)) != self._parent
            or _identity(os.stat(_SOCKET.name, dir_fd=self._fd, follow_symlinks=False))
            != self._endpoint
        ):
            raise VerbRefusedError("SBOX_ENDPOINT_CHANGED")

    def close(self) -> None:
        descriptor, self._fd = self._fd, -1
        if descriptor >= 0:
            os.close(descriptor)


def _peer(writer: asyncio.StreamWriter, pin: ImagePeerPin) -> None:
    peer = writer.get_extra_info("socket")
    if peer is None:
        raise VerbRefusedError("SBOX_PEER_UNOBSERVED")
    raw: object = peer.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, _PEER.size)
    if type(raw) is not bytes or len(raw) != _PEER.size:
        raise VerbRefusedError("SBOX_PEER_UNOBSERVED")
    _pid, uid, _gid = _PEER.unpack(raw)
    if uid != pin.uid:
        raise VerbRefusedError("SBOX_PEER_REFUSED")


class NativeGateWriteProfile:
    """Borrow the same protected peer DATA for the original SignedVenueClient.

    The policy's read/stream purposes and parser stay exact. This view grants
    neither a connection nor write authority; the original client still checks
    its software lock and the native SafeBox still judges each request. The
    composition owner alone retires the shared metadata worker.
    """

    def __init__(
        self,
        settings: Settings,
        clock: Clock,
        *,
        metadata: NativeImageChannelProfile,
    ) -> None:
        if (
            type(settings) is not Settings
            or type(metadata) is not NativeImageChannelProfile
            or metadata._settings is not settings
            or metadata._clock is not clock
        ):
            raise TypeError("SBOX_WRITE_PROFILE_OWNER_REQUIRED")
        self._settings, self._clock, self._metadata = settings, clock, metadata

    def _current(self) -> bool:
        return (
            self._metadata._settings is self._settings
            and self._metadata._clock is self._clock
            and not self._metadata.closed_now()
        )

    async def channel_profile(self, *, deadline_ns: int) -> ChannelProfile | None:
        if type(deadline_ns) is not int or deadline_ns <= 0:
            raise VerbRefusedError("SBOX_WRITE_PROFILE_DEADLINE_REFUSED")
        if not self._current():
            return None
        duration = self._settings.get(EXEC_GATE_WRITE_TIMEOUT_MS)
        end = min(deadline_ns, self._metadata._timeouts.write_deadline_ns())
        started = self._clock.monotonic_ns()
        if type(started) is not int or not 0 <= started < end:
            return None
        # The original shared observation retains its stricter read bound and
        # late-result rules. No second executor, cached pass or policy is made.
        observed = await self._metadata.channel_profile(deadline_ns=end)
        if not self._current() or type(observed) is not ChannelProfile:
            return None
        now = self._clock.monotonic_ns()
        if type(now) is not int or not started <= now < end:
            return None
        pin, limits = observed.peer_pin, observed.limits
        if type(pin) is not ImagePeerPin or type(limits) is not ChannelLimits:
            return None
        return ChannelProfile(
            pin, ChannelLimits(duration, limits.frame_timeout_ms, limits.reply_cap_bytes)
        )


class NativeReadOpener:
    """One fixed endpoint and one closed read purpose; no write connection escape.

    A profile is expected identity/limits DATA. Genuine installed IMAGE provenance
    belongs to its actual production source, while active-slot state remains a
    separate Recon/start dependency. A caller-created profile is not that source.
    """

    def __init__(
        self,
        clock: Clock,
        *,
        profile_source: ChannelProfileSource | None,
        purpose: str,
        nonprotective_reader: SboxGateReader | None = None,
    ) -> None:
        if type(purpose) is not str or purpose not in {
            "gate.read",
            "stream.attach",
            "write.status",
            "charter.get",
            "guard.facts",
            "guard.leverage_bound",
            "ceilings.get",
            "mail.send",
        }:
            raise VerbRefusedError("SBOX_READ_PURPOSE_REFUSED")
        if purpose == "mail.send":
            if type(nonprotective_reader) is not SboxGateReader:
                raise VerbRefusedError("SBOX_MAIL_ADMISSION_REQUIRED")
        elif nonprotective_reader is not None:
            raise VerbRefusedError("SBOX_MAIL_ADMISSION_UNEXPECTED")
        self._nonprotective_reader = nonprotective_reader
        self._open_cleanup_error: BaseException | None = None
        self._clock, self._source, self._purpose = clock, profile_source, purpose
        self._last = -1
        self._closed = False
        self._links: set[_PurposeLink] = set()
        self._opening: set[asyncio.Task[_PurposeLink]] = set()
        self._closing: asyncio.Task[None] | None = None

    def sample(self) -> int:
        now = self._clock.monotonic_ns()
        if (
            self._closed
            or self._open_cleanup_error is not None
            or type(now) is not int
            or now < 0
            or now < self._last
        ):
            raise VerbRefusedError("SBOX_READ_CLOCK_OR_LIFETIME_REFUSED")
        self._last = now
        return now

    def remaining(self, deadline_ns: int) -> float:
        now = self.sample()
        if (
            self._closed
            or type(deadline_ns) is not int
            or type(now) is not int
            or now < 0
            or now < self._last
            or now >= deadline_ns
        ):
            raise VerbRefusedError("SBOX_READ_CLOCK_OR_LIFETIME_REFUSED")
        self._last = now
        return (deadline_ns - now) / 1_000_000_000

    async def open(self, *, deadline_ns: int) -> _PurposeLink:
        # An observer cancellation revokes only this exact opening, never its
        # retained native task or another read/subscription.
        revoked = False

        async def owned() -> _PurposeLink:
            try:
                link = await self._open(deadline_ns=deadline_ns)
            except ClientRefusedError:
                raise VerbRefusedError("SBOX_IMAGE_PROFILE_REFUSED") from None
            if revoked or self._closed:
                await link.close()
                raise VerbRefusedError("SBOX_READ_OPEN_REVOKED")
            return link

        task = asyncio.create_task(owned())
        self._opening.add(task)

        def observed(done: asyncio.Task[_PurposeLink]) -> None:
            self._opening.discard(done)
            if not done.cancelled():
                done.exception()

        task.add_done_callback(observed)
        try:
            return await asyncio.shield(task)
        except BaseException:
            revoked = True
            if task.done() and not task.cancelled() and task.exception() is None:
                await task.result().close()
            raise

    async def _open(self, *, deadline_ns: int) -> _PurposeLink:  # noqa: C901, PLR0912 -- One native open retains its exact slot and partial-close debt.
        if sys.platform != "linux" or self._source is None:
            raise VerbRefusedError("SBOX_IMAGE_PROFILE_UNAVAILABLE")
        guard_allowed = False
        session_allowed = False
        async with asyncio.timeout(self.remaining(deadline_ns)):
            if self._purpose == "stream.attach" and type(self._source) is NativeImageChannelProfile:
                (
                    profile,
                    guard_allowed,
                    session_allowed,
                ) = await self._source._profile_and_capabilities(
                    deadline_ns=deadline_ns, purpose="stream.attach"
                )
            elif self._purpose in {
                "write.status",
                "charter.get",
                "guard.facts",
                "guard.leverage_bound",
                "ceilings.get",
                "mail.send",
            }:
                if type(self._source) is not NativeImageChannelProfile:
                    raise VerbRefusedError("SBOX_IMAGE_PROFILE_UNAVAILABLE")
                profile = await self._source.channel_profile(
                    deadline_ns=deadline_ns, purpose=self._purpose
                )
            else:
                profile = await self._source.channel_profile(deadline_ns=deadline_ns)
        if type(profile) is not ChannelProfile:
            raise VerbRefusedError("SBOX_IMAGE_PROFILE_UNAVAILABLE")
        pin, limits = profile.peer_pin, profile.limits
        if type(pin) is not ImagePeerPin or type(limits) is not ChannelLimits:
            raise VerbRefusedError("SBOX_IMAGE_PROFILE_UNAVAILABLE")
        # Revalidate original closed value types; no new default or alternate mode.
        if pin != ImagePeerPin(pin.mode, pin.uid) or pin.mode is not PeerMode.UID:
            raise VerbRefusedError("SBOX_IMAGE_PEER_MODE_REFUSED")
        limits = ChannelLimits(
            limits.connect_timeout_ms, limits.frame_timeout_ms, limits.reply_cap_bytes
        )
        self.remaining(deadline_ns)
        endpoint = _Endpoint(pin)
        link = None
        nonprotective_lease = None
        try:
            endpoint.check()
            if self._nonprotective_reader is not None:
                nonprotective_lease = (
                    await self._nonprotective_reader.acquire_nonprotective_connection(
                        deadline_ns=deadline_ns
                    )
                )
            async with asyncio.timeout(
                min(self.remaining(deadline_ns), limits.connect_timeout_ms / 1000)
            ):
                reader, writer = await asyncio.open_unix_connection(str(_SOCKET))
            link = _PurposeLink(
                self,
                reader,
                writer,
                endpoint,
                pin,
                limits,
                deadline_ns,
                guard_facts_allowed=guard_allowed,
                session_liveness_allowed=session_allowed,
                nonprotective_lease=nonprotective_lease,
            )
            self._links.add(link)
            _peer(writer, pin)
            endpoint.check()
            self.remaining(deadline_ns)
        except BaseException as original:
            if link is not None:
                await link.close()
            else:
                try:
                    endpoint.close()
                except BaseException as cleanup:  # noqa: BLE001 -- Retain original cleanup uncertainty.
                    self._open_cleanup_error = cleanup
                    raise BaseExceptionGroup(
                        "SBOX_OPEN_AND_ENDPOINT_RETIREMENT_UNCONFIRMED", [original, cleanup]
                    ) from None
                if nonprotective_lease is not None:
                    nonprotective_lease.release()
            raise
        else:
            return link

    @property
    def release_ready(self) -> bool:
        return (
            self._closed
            and self._open_cleanup_error is None
            and not self._links
            and not self._opening
            and (
                self._closing is None
                or (
                    self._closing.done()
                    and not self._closing.cancelled()
                    and self._closing.exception() is None
                )
            )
        )

    async def _retire(self) -> None:
        failures: list[BaseException] = []
        for link in tuple(self._links):
            try:
                await link.close()
            except BaseException as error:  # noqa: BLE001 -- Preserve every actual owned close failure.
                failures.append(error)
        if self._opening:
            # These are exact internal open tasks, not their callers' larger tasks.
            await asyncio.gather(*tuple(self._opening), return_exceptions=True)
        if self._links:
            failures.append(VerbRefusedError("SBOX_READ_LINKS_REMAIN_HELD"))
        if self._open_cleanup_error is not None:
            failures.append(self._open_cleanup_error)
        if failures:
            raise BaseExceptionGroup("SBOX_READ_RETIREMENT_UNCONFIRMED", failures)

    async def close(self) -> None:
        self._closed = True
        if self._closing is None:
            self._closing = asyncio.create_task(self._retire())
            self._closing.add_done_callback(_observe_close)
        await asyncio.shield(self._closing)


class _PurposeLink:
    def __init__(  # noqa: PLR0913 -- The original link owns these exact profile and transport facts.
        self,
        owner: NativeReadOpener,
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
        endpoint: _Endpoint,
        pin: ImagePeerPin,
        limits: ChannelLimits,
        deadline: int,
        *,
        guard_facts_allowed: bool,
        session_liveness_allowed: bool,
        nonprotective_lease: SboxConnectionLease | None = None,
    ) -> None:
        self._nonprotective_lease = nonprotective_lease
        self._guard_facts_allowed = guard_facts_allowed
        self._session_liveness_allowed = session_liveness_allowed
        self._owner, self._writer, self._endpoint = owner, writer, endpoint
        self._pin, self._limits, self._deadline = pin, limits, deadline
        self._frames = StreamLink(reader, writer)
        self._closing: asyncio.Task[None] | None = None
        self._stream_attached = False

    @property
    def guard_facts_allowed(self) -> bool:
        return self._guard_facts_allowed

    @property
    def session_liveness_allowed(self) -> bool:
        return self._session_liveness_allowed

    def _check(self) -> None:
        if self._closing is not None:
            raise VerbRefusedError("SBOX_READ_LINK_CLOSED")
        if self._stream_attached:
            self._owner.sample()
        else:
            self._owner.remaining(self._deadline)
        _peer(self._writer, self._pin)
        self._endpoint.check()

    async def send(self, body: bytes) -> None:
        self._check()
        if type(body) is not bytes or not 0 < len(body) <= FRAME_CAP_BYTES:
            raise VerbRefusedError("SBOX_READ_FRAME_REFUSED")
        frame = loads_strict(body)
        if (
            type(frame) is not dict
            or set(frame) != {"v", "verb", "payload"}
            or type(frame["v"]) is not int
            or frame["v"] != 1
            or not (
                frame["verb"] == self._owner._purpose
                or (
                    self._owner._purpose == "stream.attach"
                    and self.guard_facts_allowed
                    and frame["verb"] == "guard.facts"
                )
            )
            or type(frame["payload"]) is not dict
            or (
                frame["verb"] == "stream.attach"
                and set(frame["payload"]) in ({"venue", "segment"}, {"venue", "scoped_frames"})
                and not self.session_liveness_allowed
            )
            or canonical_bytes(frame) != body
        ):
            raise VerbRefusedError("SBOX_READ_PURPOSE_REFUSED")
        timeout = (
            self._limits.frame_timeout_ms / 1000
            if self._stream_attached
            else self._owner.remaining(self._deadline)
        )
        async with asyncio.timeout(timeout):
            await self._frames.send(body)
        self._check()
        self._stream_attached = self._owner._purpose == "stream.attach"

    async def receive(self) -> bytes:
        self._check()
        # StreamHub owns its original silence/ping lifetime. The connect
        # deadline must not expire an otherwise live multi-venue subscription.
        timeout = None if self._stream_attached else self._owner.remaining(self._deadline)
        async with asyncio.timeout(timeout):
            body = await self._frames.receive()
        if len(body) > self._limits.reply_cap_bytes:
            raise VerbRefusedError("SBOX_READ_REPLY_REFUSED")
        if self._owner._purpose == "mail.send":
            # A complete queue ACK stays a fact at H; no further I/O is admitted.
            if self._closing is not None:
                raise VerbRefusedError("SBOX_READ_LINK_CLOSED")
            self._owner.sample()
            _peer(self._writer, self._pin)
            self._endpoint.check()
        else:
            self._check()
        return body

    async def _retire(self) -> None:
        failures: list[BaseException] = []
        try:
            self._writer.close()
            async with asyncio.timeout(self._limits.frame_timeout_ms / 1000):
                await self._writer.wait_closed()
        except BaseException as error:  # noqa: BLE001 -- Hold actual transport uncertainty.
            failures.append(error)
        try:
            self._endpoint.close()
        except BaseException as error:  # noqa: BLE001 -- Independent FD attempt, never repeat close.
            failures.append(error)
        if failures:
            raise BaseExceptionGroup("SBOX_READ_LINK_RETIREMENT_UNCONFIRMED", failures)
        if self._nonprotective_lease is not None:
            self._nonprotective_lease.release()
            self._nonprotective_lease = None
        self._owner._links.discard(self)

    async def close(self) -> None:
        if self._closing is None:
            self._closing = asyncio.create_task(self._retire())
            self._closing.add_done_callback(_observe_close)
        await asyncio.shield(self._closing)


_REGISTRY_FILE: Final = "registry.json"
_REGISTRY_CAP: Final = FRAME_CAP_BYTES
_SHA256_HEX_LENGTH: Final = 64
_REGISTRY_TABLES: Final = (
    (VenueId.BINANCE, _BINANCE_ROWS),
    (VenueId.BYBIT, _BYBIT_ROWS),
    (VenueId.OKX, _OKX_ROWS),
)


@dataclass(frozen=True, slots=True)
class _RegistryRecord:
    venue: VenueId
    source_sha256: str
    rows: tuple[WriteRow, ...]


def _registry_row(value: object) -> WriteRow | None:
    if type(value) is not dict or set(value) != {
        "endpoint_id",
        "segment",
        "operation",
        "method",
        "path",
        "algo_params_verified",
    }:
        return None
    endpoint, segment, operation, method, path, proof = (
        value["endpoint_id"],
        value["segment"],
        value["operation"],
        value["method"],
        value["path"],
        value["algo_params_verified"],
    )
    if any(type(item) is not str for item in (endpoint, segment, operation, method, path)):
        return None
    if proof is not None and type(proof) is not bool:
        return None
    try:
        return WriteRow(
            endpoint, ContractVenue(segment), WriteOperation(operation), method, path, proof
        )
    except ValueError:
        return None


def _registry_bytes(raw: bytes) -> tuple[_RegistryRecord, ...] | None:  # noqa: PLR0911 -- Closed enum/type/alias/source-shape refusals are independent.
    """Installed planning DATA only; no current slot, vendor proof or write admission."""
    if type(raw) is not bytes or not 0 < len(raw) <= _REGISTRY_CAP or not raw.endswith(b"\n"):
        return None
    try:
        document = loads_strict(raw[:-1])
    except ValueError:
        return None
    if (
        type(document) is not dict
        or set(document) != {"format", "registries"}
        or document["format"] != "trader.sbox-registry-metadata.v1"
        or canonical_bytes(document) + b"\n" != raw
    ):
        return None
    records = document["registries"]
    if type(records) is not list or len(records) != len(_REGISTRY_TABLES):
        return None
    result: list[_RegistryRecord] = []
    for (venue, original), record in zip(_REGISTRY_TABLES, records, strict=True):
        if type(record) is not dict or set(record) != {"venue", "source_sha256", "rows"}:
            return None
        digest = record["source_sha256"]
        if (
            type(record["venue"]) is not str
            or record["venue"] != venue.value
            or type(digest) is not str
            or len(digest) != _SHA256_HEX_LENGTH
            or any(char not in "0123456789abcdef" for char in digest)
            or type(record["rows"]) is not list
        ):
            return None
        rows: list[WriteRow] = []
        for value in record["rows"]:
            row = _registry_row(value)
            if row is None or row in rows:
                return None
            aliases = [old for old in rows if old.endpoint_id == row.endpoint_id]
            if any(
                (old.segment, old.method, old.path, old.algo_params_verified)
                != (row.segment, row.method, row.path, row.algo_params_verified)
                for old in aliases
            ):
                return None
            rows.append(row)
        # These are the original Core planning subsets, never a substitute SB
        # allow-list. Full rows/order/null-vs-bool stay exact for every venue.
        if tuple(rows) != original:
            return None
        result.append(_RegistryRecord(venue, digest, tuple(rows)))
    return tuple(result)


def _fixed_registry_read() -> bytes | None:  # noqa: C901, PLR0912, PLR0915 -- One fixed native FD lifetime with independent cleanup.
    """Native Core reads one protected Root registry publication; no arbitrary path or effect."""
    if sys.platform != "linux" or os.geteuid() != _CORE_UID:
        return None
    descriptors: list[int] = []
    failure: BaseException | None = None
    result = None
    try:
        flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
        root = os.open("/", flags)
        descriptors.append(root)
        run = os.open("run", flags, dir_fd=root)
        descriptors.append(run)
        for descriptor in (root, run):
            current = os.fstat(descriptor)
            if current.st_uid != 0 or not stat.S_ISDIR(current.st_mode) or current.st_mode & 0o022:
                raise ValueError("SBOX_REGISTRY_ANCESTRY_REFUSED")  # noqa: TRY301 -- Same held FD cleanup.
        directory = os.open(_POLICY_DIRECTORY, flags, dir_fd=run)
        descriptors.append(directory)
        parent = os.fstat(directory)
        if (
            parent.st_uid != 0
            or parent.st_gid != _CORE_UID
            or stat.S_IMODE(parent.st_mode) != _POLICY_DIRECTORY_MODE
        ):
            raise ValueError("SBOX_REGISTRY_DIRECTORY_REFUSED")  # noqa: TRY301 -- Same held FD cleanup.
        descriptor = os.open(
            _REGISTRY_FILE,
            os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK,
            dir_fd=directory,
        )
        descriptors.append(descriptor)
        before = os.fstat(descriptor)
        if (
            not stat.S_ISREG(before.st_mode)
            or before.st_uid != 0
            or before.st_gid != _CORE_UID
            or stat.S_IMODE(before.st_mode) != _POLICY_FILE_MODE
            or before.st_nlink != 1
            or not 0 < before.st_size <= _REGISTRY_CAP
        ):
            raise ValueError("SBOX_REGISTRY_FILE_REFUSED")  # noqa: TRY301 -- Same held FD cleanup.
        chunks: list[bytes] = []
        remaining = before.st_size + 1
        while remaining:
            chunk = os.read(descriptor, remaining)
            if not chunk:
                break
            chunks.append(chunk)
            remaining -= len(chunk)
        raw = b"".join(chunks)
        after = os.fstat(descriptor)
        named = os.stat(_REGISTRY_FILE, dir_fd=directory, follow_symlinks=False)
        if (
            len(raw) != before.st_size
            or _identity(before) != _identity(after)
            or before.st_size != after.st_size
            or before.st_mtime_ns != after.st_mtime_ns
            or before.st_ctime_ns != after.st_ctime_ns
            or _identity(after) != _identity(named)
            or named.st_size != after.st_size
            or named.st_mtime_ns != after.st_mtime_ns
            or named.st_ctime_ns != after.st_ctime_ns
            or _identity(os.fstat(directory)) != _identity(parent)
            or _identity(os.stat(_POLICY_DIRECTORY, dir_fd=run, follow_symlinks=False))
            != _identity(parent)
            or _identity(os.stat("run", dir_fd=root, follow_symlinks=False))
            != _identity(os.fstat(run))
            or _registry_bytes(raw) is None
        ):
            raise ValueError("SBOX_REGISTRY_CHANGED_OR_REFUSED")  # noqa: TRY301 -- Same held FD cleanup.
        result = raw
    except (OSError, ValueError):
        # Missing/unsafe publication is unavailable, never a default profile.
        result = None
    except BaseException as error:  # noqa: BLE001 -- Preserve original failure after every FD attempt.
        failure = error
    cleanup: list[BaseException] = []
    for descriptor in reversed(descriptors):
        try:
            os.close(descriptor)
        except BaseException as error:  # noqa: BLE001 -- Every exact FD is consumed once.
            cleanup.append(error)
    if cleanup:
        raise BaseExceptionGroup(
            "SBOX_REGISTRY_FD_RETIREMENT_UNCONFIRMED",
            ([] if failure is None else [failure]) + cleanup,
        )
    if failure is not None:
        raise failure
    return result


class NativeImageRegistry:
    """Fresh fixed IMAGE metadata; the native face and gate keep all authority."""

    def __init__(self, settings: Settings, clock: Clock, *, venue: VenueId) -> None:
        if type(settings) is not Settings or type(venue) is not VenueId:
            raise TypeError("SBOX_NATIVE_REGISTRY_SETTINGS_VENUE_REQUIRED")
        if venue not in tuple(row[0] for row in _REGISTRY_TABLES):
            raise VerbRefusedError("SBOX_NATIVE_REGISTRY_VENUE_UNAVAILABLE")
        self._settings, self._clock, self._venue = settings, clock, venue
        self._timeouts = GateTimeouts.from_settings(settings, clock)
        self._job: RetainedJob[bytes | None] | None = None
        self._lock: asyncio.Lock | None = None
        self._pin: str | None = None
        self._closed = False

    def closed_now(self) -> bool:
        return self._closed

    async def _read(self, deadline_ns: int) -> _RegistryRecord | None:
        if type(deadline_ns) is not int or deadline_ns <= 0:
            raise VerbRefusedError("SBOX_REGISTRY_DEADLINE_REFUSED")
        if self.closed_now():
            return None
        duration = self._settings.get(EXEC_GATE_READ_TIMEOUT_MS)
        end = min(deadline_ns, self._timeouts.read_deadline_ns())
        if self._lock is None:
            self._lock = asyncio.Lock()
        async with asyncio.timeout((end - self._clock.monotonic_ns()) / 1_000_000_000):
            async with self._lock:
                if self.closed_now():
                    return None
                if self._job is None:
                    self._job = RetainedJob(self._clock, wait_ms=duration)
                job = self._job
                if job.uncollected:
                    if job.pending:
                        return None
                    await job.collect(deadline_ns=end)  # Drain late DATA, never donate it.
                job.start(_fixed_registry_read, deadline_ns=end)
                raw = await job.collect(deadline_ns=end)
                records = None if raw is None else _registry_bytes(raw)
                if self.closed_now() or records is None:
                    return None
                return next(record for record in records if record.venue is self._venue)

    async def load(self, *, deadline_ns: int) -> RegistryInput | None:
        record = await self._read(deadline_ns)
        if record is None or (self._pin is not None and self._pin != record.source_sha256):
            return None
        if self._pin is None:
            self._pin = record.source_sha256
        return RegistryInput(self, self._pin)

    async def row(self, endpoint_id: str, *, deadline_ns: int) -> RegistryBinding | None:
        if type(endpoint_id) is not str or self._pin is None:
            return None
        record = await self._read(deadline_ns)
        if record is None or record.source_sha256 != self._pin:
            return None
        # Original table order defines the equivalent shared-endpoint projection.
        # Binance's original receiver still requires full row equality.
        row = next((item for item in record.rows if item.endpoint_id == endpoint_id), None)
        return None if row is None else RegistryBinding(row, self._pin)

    async def close(self) -> None:
        self._closed = True
        if self._job is not None:
            await self._job.reap()

    @property
    def release_ready(self) -> bool:
        return self._closed and (
            self._job is None
            or (
                self._job.physical_reaped
                and self._job.last_error is None
                and not self._job.uncollected
            )
        )
