"""Pairing a device with the safe-box page, sbox's side (task SI8; ATK-13).

Owner document: .cache/si-design/PLAN.md 4.8 "Pairing": POST /pair/start creates a pending
    request with a random 256-bit pre-pair token (a cookie, Max-Age 600), a NON-SECRET display id
    of 6 unambiguous base32 characters shown as XXX-XXX (unique among pending requests), the
    source address, a short device summary and the creation time; at most 3 pending requests,
    TTL 600 s, at most 10 starts an hour per source; he approves at the router terminal
    (``trader-safebox pair list`` / ``pair approve XXX-XXX``, root.sock pair.list, pair.approve,
    pair.reject); the page polls pair.status (read-only); pair.finish exchanges the pre-pair
    cookie for the device cookie (180 days) and sbox stores only sha256(cookie); "Renewal from a
    device": a paired device approves a new device's pending request (web.sock device.add);
    "Manage paired devices" (device.remove). 4.4: pair.start, pair.status and pair.finish are
    web.sock's only verbs without a device; the source is in {10.77.0.2, 192.168.0.100}.

sbox keeps sha256 of each token only. The pre-pair token goes to sbweb once (pair.start's answer,
for its Set-Cookie) and the device cookie once (pair.finish's answer); neither is ever answered
again. A pre-pair token is single use: pair.finish closes its request in the same statement that
checks it, so a replay finds nothing; a token presented from another source than its start is a
theft: it is refused with a SECURITY_EVENT and the request is void. A request refused by
sbweb's Host, Origin, content-type or source checks never reaches sbox, so it is never counted
against him (4.8).
"""

import hashlib
import ipaddress
import secrets
import sqlite3
import threading
from collections.abc import Mapping
from pathlib import Path
from types import MappingProxyType
from typing import Final

from trader_safebox.gate.server import Events
from trader_safebox.gate.web import DeviceError, Devices, WebHandler
from trader_safebox.vault.clock import Clock

SOURCES: Final = frozenset({"10.77.0.2", "192.168.0.100"})
"""4.8: the phone's WireGuard address and the laptop at home."""
PAIR_TTL_NS: Final = 600 * 1_000_000_000
PENDING_MAX: Final = 3
STARTS_PER_HOUR: Final = 10
HOUR_NS: Final = 3_600 * 1_000_000_000
ALPHABET: Final = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
"""Base32 without I, O, 0 and 1 (unambiguous on a phone screen and at the terminal)."""
DISPLAY_LEN: Final = 6
TOKEN_BYTES: Final = 32
LABEL_MAX: Final = 40
TOKEN_MAX: Final = 64
ADDRESS_MAX: Final = 45
"""The longest IPv6 address text."""
ROOT_REFERENCE_LEN: Final = 20
PENDING: Final = "PENDING"
APPROVED: Final = "APPROVED"
REJECTED: Final = "REJECTED"
FINISHED: Final = "FINISHED"
EXPIRED: Final = "EXPIRED"
UNKNOWN: Final = "UNKNOWN"
_TABLE: Final = (
    "CREATE TABLE IF NOT EXISTS pair_request ("
    "request_id TEXT PRIMARY KEY, pair_code TEXT NOT NULL, source_ip TEXT NOT NULL, "
    "device_label TEXT NOT NULL, pre_cookie_sha256 TEXT NOT NULL UNIQUE, "
    "created_ns INTEGER NOT NULL, expires_ns INTEGER NOT NULL, state TEXT NOT NULL)"
)


class PairingError(ValueError):
    """The pairing store is unavailable (fixed text)."""


def _sha(token: str) -> str:
    return hashlib.sha256(token.encode("ascii")).hexdigest()


def _source(value: object, allowed: frozenset[str]) -> str | None:
    if type(value) is not str or len(value) > ADDRESS_MAX:
        return None
    try:
        text = str(ipaddress.ip_address(value))
    except ValueError:
        return None
    return text if text in allowed else None


def _label(value: object) -> str | None:
    if type(value) is not str or not 0 < len(value) <= LABEL_MAX:
        return None
    if not value.isascii() or not value.isprintable():
        return None
    return value


def _token(value: object) -> str | None:
    if type(value) is not str or not 0 < len(value) <= TOKEN_MAX or not value.isascii():
        return None
    return value if value.replace("-", "").replace("_", "").isalnum() else None


def display(code: str) -> str:
    return f"{code[:3]}-{code[3:]}"


def _code(value: object) -> str | None:
    if type(value) is not str:
        return None
    code = value.replace("-", "").upper()
    if len(code) != DISPLAY_LEN or any(ch not in ALPHABET for ch in code):
        return None
    return code


class Pairing:
    """sbox.db pair_request, beside sbox.db device (gate/web.py ``Devices``)."""

    def __init__(
        self,
        path: Path,
        devices: Devices,
        events: Events,
        clock: Clock,
        *,
        sources: frozenset[str] = SOURCES,
    ) -> None:
        self._lock = threading.Lock()
        self._devices = devices
        self._events = events
        self._clock = clock
        self._sources = sources
        try:
            self._db = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
            self._db.execute("PRAGMA journal_mode=WAL")
            self._db.execute("PRAGMA synchronous=FULL")
            self._db.execute(_TABLE)
        except sqlite3.Error:
            raise PairingError("pairing store unavailable") from None

    def close(self) -> None:
        with self._lock:
            self._db.close()

    # --- web.sock, without a device -----------------------------------------------------------

    def web_handlers(self) -> Mapping[str, WebHandler]:
        """serve_web's ``no_device`` table."""
        return MappingProxyType(
            {"pair.start": self.start, "pair.status": self.status, "pair.finish": self.finish}
        )

    def _expire(self, now_ns: int) -> None:
        self._db.execute(
            "UPDATE pair_request SET state = ? WHERE state IN (?, ?) AND expires_ns <= ?",
            (EXPIRED, PENDING, APPROVED, now_ns),
        )

    def start(self, args: Mapping[str, object]) -> Mapping[str, object] | None:
        """{source, device}: a new pending request, or refused CAP or RATE (nothing written)."""
        source = _source(args.get("source"), self._sources)
        label = _label(args.get("device"))
        if set(args) != {"source", "device"} or label is None:
            return None
        if source is None:
            self._security("PAIR_SOURCE", "pair.start")
            return {"refused": "SOURCE"}
        now = self._clock.now_utc_ns()
        token = secrets.token_urlsafe(TOKEN_BYTES)
        with self._lock:
            try:
                self._db.execute("BEGIN IMMEDIATE")
                try:
                    answer = self._start(source, label, token, now)
                except BaseException:
                    self._db.execute("ROLLBACK")
                    raise
                self._db.execute("COMMIT")
            except sqlite3.Error:
                raise PairingError("pairing store unavailable") from None
        return answer

    def _start(self, source: str, label: str, token: str, now: int) -> Mapping[str, object]:
        self._expire(now)
        (pending,) = self._db.execute(
            "SELECT COUNT(*) FROM pair_request WHERE state IN (?, ?)", (PENDING, APPROVED)
        ).fetchone()
        if int(pending) >= PENDING_MAX:
            return {"refused": "CAP"}
        (recent,) = self._db.execute(
            "SELECT COUNT(*) FROM pair_request WHERE source_ip = ? AND created_ns > ?",
            (source, now - HOUR_NS),
        ).fetchone()
        if int(recent) >= STARTS_PER_HOUR:
            return {"refused": "RATE"}
        taken = {
            str(row[0])
            for row in self._db.execute(
                "SELECT pair_code FROM pair_request WHERE state IN (?, ?)", (PENDING, APPROVED)
            )
        }
        code = "".join(secrets.choice(ALPHABET) for _ in range(DISPLAY_LEN))
        while code in taken:
            code = "".join(secrets.choice(ALPHABET) for _ in range(DISPLAY_LEN))
        self._db.execute(
            "INSERT INTO pair_request (request_id, pair_code, source_ip, device_label, "
            "pre_cookie_sha256, created_ns, expires_ns, state) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            ("prq_" + secrets.token_hex(8), code, source, label, _sha(token), now,
             now + PAIR_TTL_NS, PENDING),
        )  # fmt: skip
        return {"display_id": display(code), "pre": token, "ttl_s": PAIR_TTL_NS // 10**9}

    def status(self, args: Mapping[str, object]) -> Mapping[str, object] | None:
        """{pre}: the state of the request behind a pre-pair token (read only)."""
        token = _token(args.get("pre"))
        if set(args) != {"pre"}:
            return None
        if token is None:
            return {"state": UNKNOWN}
        now = self._clock.now_utc_ns()
        with self._lock:
            try:
                found = self._db.execute(
                    "SELECT pair_code, state, expires_ns FROM pair_request "
                    "WHERE pre_cookie_sha256 = ?",
                    (_sha(token),),
                ).fetchone()
            except sqlite3.Error:
                raise PairingError("pairing store unavailable") from None
        if found is None:
            return {"state": UNKNOWN}
        code, state, expires = str(found[0]), str(found[1]), int(found[2])
        if state in {PENDING, APPROVED} and now >= expires:
            state = EXPIRED
        return {"display_id": display(code), "state": state}

    def finish(self, args: Mapping[str, object]) -> Mapping[str, object] | None:
        """{pre, source}: the device cookie for an APPROVED request, once, from its own source."""
        token = _token(args.get("pre"))
        if set(args) != {"pre", "source"}:
            return None
        source = _source(args.get("source"), self._sources)
        if token is None or source is None:
            self._security("PAIR_FINISH", "pair.finish")
            return {"refused": "PAIR"}
        now = self._clock.now_utc_ns()
        cookie = secrets.token_urlsafe(TOKEN_BYTES)
        with self._lock:
            try:
                found = self._db.execute(
                    "SELECT request_id, source_ip, device_label, state, expires_ns "
                    "FROM pair_request WHERE pre_cookie_sha256 = ?",
                    (_sha(token),),
                ).fetchone()
                answer: Mapping[str, object]
                if found is None:
                    reason, answer = "PAIR_REPLAY", {"refused": "PAIR"}
                elif str(found[1]) != source:
                    # A token shown from another address was taken, whatever the request's state
                    # (a thief need not wait for the approval): a live request is void at once.
                    self._db.execute(
                        "UPDATE pair_request SET state = ? WHERE request_id = ? "
                        "AND state IN (?, ?)",
                        (REJECTED, found[0], PENDING, APPROVED),
                    )
                    reason, answer = "PAIR_THEFT", {"refused": "PAIR"}
                elif str(found[3]) != APPROVED or now >= int(found[4]):
                    refused = "PAIR" if str(found[3]) == FINISHED else "STATE"
                    reason = "PAIR_REPLAY" if refused == "PAIR" else ""
                    answer = {"refused": refused}
                else:
                    closed = self._db.execute(
                        "UPDATE pair_request SET state = ? WHERE request_id = ? AND state = ?",
                        (FINISHED, found[0], APPROVED),
                    ).rowcount
                    reason, answer = "", {"device": cookie, "label": str(found[2])}
                    if closed != 1:
                        reason, answer = "PAIR_REPLAY", {"refused": "PAIR"}
            except sqlite3.Error:
                raise PairingError("pairing store unavailable") from None
        if reason:
            self._security(reason, "pair.finish")
            return answer
        if "device" in answer:
            try:
                self._devices.add(cookie, str(answer["label"]), now)
            except (DeviceError, sqlite3.Error):
                raise PairingError("device store unavailable") from None
        return answer

    # --- web.sock, with a device (after serve_web's device check) -------------------------------

    def device_handlers(self) -> Mapping[str, WebHandler]:
        return MappingProxyType({"device.add": self.device_add, "device.remove": self.remove})

    def device_add(self, args: Mapping[str, object]) -> Mapping[str, object] | None:
        """{display_id}: a paired device approves a new device's pending request (renewal)."""
        code = _code(args.get("display_id"))
        if set(args) != {"display_id"} or code is None:
            return None
        return self._decide(code, approve=True)

    def remove(self, args: Mapping[str, object]) -> Mapping[str, object] | None:
        device = args.get("id")
        if set(args) != {"id"} or type(device) is not int or device <= 0:
            return None
        return {"removed": self._devices.remove(device, self._clock.now_utc_ns())}

    def view_devices(self, args: Mapping[str, object]) -> Mapping[str, object] | None:
        """view {section: devices}: the devices in force and the pending requests (no token)."""
        if set(args) != {"section"}:
            return None
        now = self._clock.now_utc_ns()
        return {
            "available": True,
            "section": "devices",
            "devices": self._devices.listing(now),
            "pending": self.pending(now),
        }

    # --- root.sock: trader-safebox pair list | approve | reject ----------------------------------

    def root_handlers(self) -> Mapping[str, WebHandler]:
        return MappingProxyType(
            {"pair.list": self.list_root, "pair.approve": self.approve_root,
             "pair.reject": self.reject_root}
        )  # fmt: skip

    def pending(self, now_ns: int) -> list[dict[str, object]]:
        with self._lock:
            try:
                self._expire(now_ns)
                rows = self._db.execute(
                    "SELECT pair_code, source_ip, device_label, created_ns FROM pair_request "
                    "WHERE state = ? ORDER BY created_ns",
                    (PENDING,),
                ).fetchall()
            except sqlite3.Error:
                raise PairingError("pairing store unavailable") from None
        return [
            {"display_id": display(str(row[0])), "source": str(row[1]), "device": str(row[2]),
             "age_s": (now_ns - int(row[3])) // 10**9}
            for row in rows
        ]  # fmt: skip

    def list_root(self, args: Mapping[str, object]) -> Mapping[str, object] | None:
        if args:
            return None
        with self._lock:
            try:
                now = self._clock.now_utc_ns()
                self._expire(now)
                rows = self._db.execute(
                    "SELECT pair_code, source_ip, device_label, created_ns, request_id "
                    "FROM pair_request WHERE state = ? ORDER BY created_ns",
                    (PENDING,),
                ).fetchall()
            except sqlite3.Error:
                raise PairingError("pairing store unavailable") from None
        return {"pending": [
            {"display_id": display(str(row[0])), "source": str(row[1]),
             "device": str(row[2]), "age_s": (now - int(row[3])) // 10**9,
             "expected_ref": str(row[4])} for row in rows
        ]}  # fmt: skip

    def approve_root(self, args: Mapping[str, object]) -> Mapping[str, object] | None:
        if set(args) == {"display_id", "expected_ref"}:
            return self._conditional_root(args, approve=True)
        code = _code(args.get("display_id"))
        if set(args) != {"display_id"} or code is None:
            return None
        return self._decide(code, approve=True)

    def reject_root(self, args: Mapping[str, object]) -> Mapping[str, object] | None:
        if set(args) == {"display_id", "expected_ref"}:
            return self._conditional_root(args, approve=False)
        code = _code(args.get("display_id"))
        if set(args) != {"display_id"} or code is None:
            return None
        return self._decide(code, approve=False)

    def _conditional_root(
        self, args: Mapping[str, object], *, approve: bool
    ) -> Mapping[str, object] | None:
        code = _code(args.get("display_id"))
        reference = args.get("expected_ref")
        if (
            code is None
            or type(reference) is not str
            or len(reference) != ROOT_REFERENCE_LEN
            or not reference.startswith("prq_")
            or any(ch not in "0123456789abcdef" for ch in reference[4:])
        ):
            return None
        with self._lock:
            try:
                self._db.execute("BEGIN IMMEDIATE")
                try:
                    # Sample after both the Python lock and SQLite write turn are owned.
                    now = self._clock.now_utc_ns()
                    self._expire(now)
                    found = self._db.execute(
                        "SELECT source_ip, device_label FROM pair_request "
                        "WHERE request_id = ? AND pair_code = ? AND state = ? "
                        "AND expires_ns > ?",
                        (reference, code, PENDING, now),
                    ).fetchone()
                    changed = (
                        0
                        if found is None
                        else self._db.execute(
                            "UPDATE pair_request SET state = ? WHERE request_id = ? "
                            "AND pair_code = ? AND state = ? AND expires_ns > ?",
                            (APPROVED if approve else REJECTED, reference, code, PENDING, now),
                        ).rowcount
                    )
                    self._db.execute("COMMIT")
                except BaseException:
                    self._db.execute("ROLLBACK")
                    raise
            except sqlite3.Error:
                raise PairingError("pairing store unavailable") from None
        if found is None or changed != 1:
            return {"refused": UNKNOWN}
        return {
            "decision": APPROVED if approve else REJECTED,
            "device": str(found[1]),
            "display_id": display(code),
            "source": str(found[0]),
        }

    def _decide(self, code: str, *, approve: bool) -> Mapping[str, object]:
        now = self._clock.now_utc_ns()
        with self._lock:
            try:
                self._expire(now)
                found = self._db.execute(
                    "SELECT request_id, source_ip, device_label FROM pair_request "
                    "WHERE pair_code = ? AND state = ?",
                    (code, PENDING),
                ).fetchone()
                if found is None:
                    return {"refused": "UNKNOWN"}
                self._db.execute(
                    "UPDATE pair_request SET state = ? WHERE request_id = ? AND state = ?",
                    (APPROVED if approve else REJECTED, found[0], PENDING),
                )
            except sqlite3.Error:
                raise PairingError("pairing store unavailable") from None
        return {
            "decision": APPROVED if approve else REJECTED,
            "device": str(found[2]),
            "display_id": display(code),
            "source": str(found[1]),
        }

    def _security(self, reason: str, verb: str) -> None:
        self._events.record(
            "SECURITY_EVENT", {"reason": reason, "socket": "web.sock", "verb": verb}
        )
