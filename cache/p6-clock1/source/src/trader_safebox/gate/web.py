"""web.sock, the human-act socket of sbweb (task SI5: view, halt, venue.stop, si.freeze and
release.rollback_parent; PC2-04).

Owner document: .cache/si-design/PLAN.md 4.4 "web.sock, the human-act socket" (ATK-01): a peer is
    accepted only with SO_PEERCRED uid 1012 AND pid != 0 (admission.py, the matrix row's
    pid_in_namespace); web.sock sits outside the sbox.sock quotas, so his STOP and his acts on the
    safe-box page always work; "sbox checks the device cookie itself before answering any
    section, and never returns header without a valid device"; "With every state-changing
    request sbweb passes the raw device cookie and the request's canonical content. sbox looks
    up sha256(cookie) in sbox.db.device itself and refuses with a SECURITY_EVENT on any
    mismatch".

Every request's payload is {"args": {...}, "cookie": <the raw device cookie>}. The device check
runs before anything else; a mismatch answers {"refused": "DEVICE"} and records SECURITY_EVENT.
The other verbs of sbweb's row (keys, his numbers, trading, the pipeline, devices, pairing) are
their own tasks (SI7, SI8): with no handler the connection closes with no answer.
"""

import hashlib
import sqlite3
import threading
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Final, cast

from trader_safebox.gate.admission import AcceptedConnection, AdmissionError
from trader_safebox.gate.conn import FrameError, read_request, send_answer
from trader_safebox.gate.server import ConnectionHandler, Events
from trader_safebox.gate.stops import ALL_VENUES, Stops, UnstableLatch
from trader_safebox.ledger import LedgerError, LedgerTransaction
from trader_safebox.vault.clock import Clock
from trader_safebox.wire import Venue

WEB_SOCKET: Final = "web.sock"
WEB_MODE: Final = 0o660
_SBWEB_UID: Final = 1012
"""4.4: socket 0660 in sbox:sbweb 0750."""
VIEW_SECTIONS: Final = frozenset(
    {
        "header", "golive_package", "numbers", "approvals", "approval", "devices", "touchpoints",
        "canary", "venue", "gap",
    }
)  # fmt: skip
"""The closed enum of view {section} (peers.toml view_sections)."""
COOKIE_MAX: Final = 256
DEVICE_LIFETIME_NS: Final = 180 * 24 * 60 * 60 * 1_000_000_000
_MAX_STAMP: Final = (1 << 63) - 1
RELEASE_ID_MAX: Final = 64
_SCHEMA: Final = (
    "CREATE TABLE IF NOT EXISTS device ("
    "sha TEXT PRIMARY KEY, label TEXT NOT NULL, added_ns INTEGER NOT NULL, removed_ns INTEGER)"
)

WebHandler = Callable[[Mapping[str, object]], Mapping[str, object] | None]
LeaseWebHandler = Callable[
    [AcceptedConnection, str, Mapping[str, object]], Mapping[str, object] | None
]


class DeviceError(ValueError):
    """The device store is unavailable (fixed text)."""


@dataclass(frozen=True, slots=True)
class DeviceIdentity:
    """Persisted identity metadata, never a caller's authorization token."""

    sha256: str
    added_ns: int
    expires_ns: int


def cookie_sha(cookie: str) -> str:
    return hashlib.sha256(cookie.encode("utf-8")).hexdigest()


class Devices:
    """sbox.db.device: sha256(cookie) of each paired device; sbweb keeps no copy (4.4, 4.8)."""

    def __init__(self, path: Path) -> None:
        self._lock = threading.Lock()
        try:
            self._db = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
            self._db.execute("PRAGMA journal_mode=WAL")
            self._db.execute("PRAGMA synchronous=FULL")
            self._db.execute(_SCHEMA)
            self._path = Path(self._db.execute("PRAGMA database_list").fetchone()[2])
        except sqlite3.Error:
            raise DeviceError("device store unavailable") from None

    def close(self) -> None:
        with self._lock:
            self._db.close()

    def add(self, cookie: str, label: str, now_ns: int) -> None:
        """Pairing's write (pair.finish, 4.8, its own task); here for that task and the tests."""
        with self._lock:
            self._db.execute(
                "INSERT INTO device (sha, label, added_ns, removed_ns) VALUES (?, ?, ?, NULL)",
                (cookie_sha(cookie), label, now_ns),
            )

    def known(self, cookie: object) -> bool:
        if type(cookie) is not str or not 0 < len(cookie) <= COOKIE_MAX or not cookie.isascii():
            return False
        with self._lock:
            try:
                found = self._db.execute(
                    "SELECT 1 FROM device WHERE sha = ? AND removed_ns IS NULL",
                    (cookie_sha(cookie),),
                ).fetchone()
            except sqlite3.Error:
                return False
        return found is not None

    def require_in(
        self, transaction: LedgerTransaction, cookie: object, now_ns: int
    ) -> DeviceIdentity:
        """Recheck the actual device row inside the state writer's transaction.

        The 180-day expiry is measured from stored UTC added_ns (SI4.8); a
        clock before pairing, or at/after expiry, cannot authorize a write.
        No second connection/lock is acquired while the writer lock holds.
        """
        if (
            type(transaction) is not LedgerTransaction
            or type(cookie) is not str
            or not 0 < len(cookie) <= COOKIE_MAX
            or not cookie.isascii()
            or type(now_ns) is not int
            or not 0 <= now_ns <= _MAX_STAMP
        ):
            raise DeviceError("paired device unavailable")
        try:
            transaction.require_database(self._path)
            rows = transaction.rows(
                "SELECT added_ns, removed_ns FROM device WHERE sha = ?", (cookie_sha(cookie),)
            )
        except (LedgerError, sqlite3.Error):
            raise DeviceError("paired device unavailable") from None
        if len(rows) != 1:
            raise DeviceError("paired device unavailable")
        added_ns, removed_ns = rows[0]
        if (
            type(added_ns) is not int
            or not 0 <= added_ns <= _MAX_STAMP - DEVICE_LIFETIME_NS
            or removed_ns is not None
            or not added_ns <= now_ns < added_ns + DEVICE_LIFETIME_NS
        ):
            raise DeviceError("paired device unavailable")
        return DeviceIdentity(cookie_sha(cookie), added_ns, added_ns + DEVICE_LIFETIME_NS)


def require_web_lease(lease: AcceptedConnection, verb: str) -> None:
    """Native admission and an active sbweb lease, never a body-supplied identity."""
    if (
        type(lease) is not AcceptedConnection
        or lease.uid != _SBWEB_UID
        or lease.role != "sbweb"
        or lease.pid <= 0
    ):
        raise AdmissionError("native sbweb connection required")
    lease.require_verb(verb)


def _leased_answer(
    handler: LeaseWebHandler,
    lease: AcceptedConnection,
    verb: str,
    cookie: object,
    args: Mapping[str, object],
) -> Mapping[str, object] | None:
    require_web_lease(lease, verb)
    if type(cookie) is not str:
        raise DeviceError("paired device unavailable")
    return handler(lease, cookie, args)


class WebActs:
    """The SI5 verbs of web.sock, each after the device check."""

    def __init__(
        self, stops: Stops, unstable: UnstableLatch, *, pass_freeze: Callable[[], None]
    ) -> None:
        self._stops = stops
        self._unstable = unstable
        self._pass_freeze = pass_freeze

    def handlers(self) -> Mapping[str, WebHandler]:
        return MappingProxyType(
            {
                "view": self.view,
                "halt": self.halt,
                "venue.stop": self.venue_stop,
                "si.freeze": self.freeze,
                "release.rollback_parent": self.rollback_parent,
            }
        )

    def view(self, args: Mapping[str, object]) -> Mapping[str, object] | None:
        section = args.get("section")
        if type(section) is not str or section not in VIEW_SECTIONS:
            return None
        if section == "venue":
            name = args.get("v")
            if set(args) != {"section", "v"} or type(name) is not str:
                return None
            try:
                venue = Venue(name)
            except ValueError:
                return None
            return {
                "available": True,
                "halt": self._stops.halted,
                "section": "venue",
                "sbox_unstable": self._unstable.active(),
                "v": venue.value,
                "venue_switch": self._stops.switch(venue).value,
            }
        # The other sections read data of later tasks (SI7, SI8, SI23): not available yet.
        return {"available": False, "section": section}

    def halt(self, args: Mapping[str, object]) -> Mapping[str, object] | None:
        if args:
            return None
        self._stops.halt(actor="HUMAN_SAFEBOX", peer="sbweb", verb="halt")
        return {"halted": True}

    def venue_stop(self, args: Mapping[str, object]) -> Mapping[str, object] | None:
        target = args.get("v")
        if set(args) != {"v"} or type(target) is not str:
            return None
        if target != ALL_VENUES and target not in {venue.value for venue in Venue}:
            return None
        self._stops.venue_stop(target, actor="HUMAN_SAFEBOX", peer="sbweb", verb="venue.stop")
        return {"switch": "STOPPED", "v": target}

    def freeze(self, args: Mapping[str, object]) -> Mapping[str, object] | None:
        if args:
            return None
        self._stops.freeze(actor="HUMAN_SAFEBOX")
        self._pass_freeze()
        return {"frozen": True}

    def rollback_parent(self, args: Mapping[str, object]) -> Mapping[str, object] | None:
        release = args.get("release_id")
        if set(args) != {"release_id"} or type(release) is not str:
            return None
        if (
            not release
            or len(release) > RELEASE_ID_MAX
            or not release.isascii()
            or not release.isprintable()
        ):
            return None
        self._stops.rollback_parent(release, actor="HUMAN_SAFEBOX")
        return {"release_suspect": release, "trigger": "R3"}


def serve_web(
    handlers: Mapping[str, WebHandler],
    devices: Devices,
    events: Events,
    clock: Clock,
    *,
    lease_handlers: Mapping[str, LeaseWebHandler] | None = None,
) -> ConnectionHandler:
    """One generic request after another; the device cookie is checked before every verb."""
    table = MappingProxyType(dict(handlers))
    leased = MappingProxyType({} if lease_handlers is None else dict(lease_handlers))
    if set(table) & set(leased):
        raise DeviceError("duplicate web handler")

    def handle(lease: AcceptedConnection) -> None:
        while True:
            try:
                request = read_request(lease, clock=clock)
            except (FrameError, AdmissionError):
                return
            handler = table.get(request.verb)
            lease_handler = leased.get(request.verb)
            payload = request.payload
            args = payload.get("args")
            if (
                (handler is None and lease_handler is None)
                or set(payload) != {"args", "cookie"}
                or not isinstance(args, dict)
            ):
                lease.close()
                return
            if lease_handler is not None:
                try:
                    answer = _leased_answer(
                        lease_handler,
                        lease,
                        request.verb,
                        payload.get("cookie"),
                        cast("dict[str, object]", args),
                    )
                except AdmissionError:
                    lease.close()
                    return
                except DeviceError:
                    events.record(
                        "SECURITY_EVENT",
                        {"reason": "DEVICE_MISMATCH", "socket": WEB_SOCKET, "verb": request.verb},
                    )
                    answer = {"refused": "DEVICE"}
            elif not devices.known(payload.get("cookie")):
                events.record(
                    "SECURITY_EVENT",
                    {"reason": "DEVICE_MISMATCH", "socket": WEB_SOCKET, "verb": request.verb},
                )
                answer = {"refused": "DEVICE"}
            else:
                answer = cast("WebHandler", handler)(cast("dict[str, object]", args))
            if answer is None:
                lease.close()
                return
            try:
                send_answer(lease, request.verb, answer)
            except FrameError:
                return

    return handle
