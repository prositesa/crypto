"""SI6A paired DATA ABI on SI5's existing ``attest``/``charter.get`` verbs.

The SI5 table dispatcher supplies an actual admitted lease AFTER reading a complete
canonical v1 frame. ``Receiver.handlers`` fits its TableHandler extension; it does
not register a permission, start a listener, grant authority or initialise sbox.db.
The table below is durable evidence only. Authority registration remains its owner.

Closed payloads (all replies also carry format=1): attest hello binds the IMAGE
approval fingerprint; begin names call_id/frame_bytes/frame_sha256; chunk repeats
that identity plus sequential offset/data_b64. Progress is NOT an ACK. Only a full
canonical AttestFrame, validated and committed with sbox's OWN recv_ns, gets an
attest.ack. A lost ACK is retried with begin: first call_id wins, exact bytes only.
At most one bounded upload per actual lease, at most two leases (the pinned matrix).
charter.get returns actual SI7-owned bytes as base64+length+SHA; no source means HELD.

These are newly defined paired payloads, not an assertion about a legacy ACK. The
outer canonical {payload,v:1,verb} and uint32BE framing remain SI5's 65536-byte ABI.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import json
import os
import re
import sqlite3
import stat
import threading
import weakref
from collections.abc import Callable, Mapping
from contextlib import contextmanager, nullcontext
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import TYPE_CHECKING, Final, Protocol

from trader_safebox import wire
from trader_safebox.approve.keys import ApprovalKeyProducer
from trader_safebox.attestd.protocol import MAX_CALL_BYTES
from trader_safebox.attestd.render import MAX_CHARTER_BYTES
from trader_safebox.gate.admission import AcceptedConnection, AdmissionError
from trader_safebox.vault.errors import VaultError
from trader_safebox.vault.keys import KeyAlgorithm

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

    from trader_safebox.ledger import LedgerTransaction
    from trader_safebox.vault.clock import Clock
    from trader_safebox.vault.init_owner import BoundState

FRAME_CAP: Final = 65_536
CHUNK_BYTES: Final = 32_768
MAX_CONNECTIONS: Final = 2
ATTESTD_UID: Final = 1120
SBOX_UID: Final = 1010
SOCKET_PATH: Final = "/run/trader-attest/attest.sock"
FRAME_DEADLINE_MS: Final = 1000
_MAX_NS: Final = 2**63 - 1
_HASH: Final = re.compile(r"[0-9a-f]{64}", re.ASCII)
_TOKEN: Final = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", re.ASCII)
_SPKI: Final = bytes.fromhex("302a300506032b6570032100")
_DER_BYTES: Final = 44
_STATE_MODE: Final = 0o700
_SQLITE_HEADER: Final = b"SQLite format 3\x00"
_SCHEMA: Final = (
    "CREATE TABLE attest_v1 (call_id TEXT PRIMARY KEY NOT NULL, "
    "frame BLOB NOT NULL, frame_sha256 TEXT NOT NULL, recv_ns INTEGER NOT NULL, "
    "approval_sha256 TEXT NOT NULL)"
)
_CODES: Final = frozenset(
    {
        "INVALID_PAYLOAD",
        "HELD_APPROVAL_KEY",
        "APPROVAL_MISMATCH",
        "CALL_CONFLICT",
        "STORE_FAILED",
        "CHARTER_UNAVAILABLE",
    }
)


class AttestError(ValueError):
    """Constant refusal, with no frame, key, charter or SQLite exception text."""

    def __init__(self, code: str = "INVALID_PAYLOAD") -> None:
        self.code = code if code in _CODES else "INVALID_PAYLOAD"
        super().__init__(self.code)


class CharterSource(Protocol):
    """Actual stored SI7 charter owner. No text is manufactured by this receiver."""

    def read_core(self) -> bytes: ...


def canonical(value: object) -> bytes:
    try:
        return json.dumps(
            value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False
        ).encode("ascii")
    except (ValueError, TypeError, UnicodeError, RecursionError):
        raise AttestError from None


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def hash_text(value: object) -> str:
    if type(value) is not str or _HASH.fullmatch(value) is None:
        raise AttestError
    return value


def token(value: object) -> str:
    if type(value) is not str or _TOKEN.fullmatch(value) is None:
        raise AttestError
    return value


def integer(value: object, low: int, high: int) -> int:
    if type(value) is not int or not low <= value <= high:
        raise AttestError
    return value


def unbase64(value: object, cap: int) -> bytes:
    if type(value) is not str or not 0 < len(value) <= 4 * ((cap + 2) // 3):
        raise AttestError
    try:
        raw = base64.b64decode(value, validate=True)
    except (ValueError, binascii.Error):
        raise AttestError from None
    if not 0 < len(raw) <= cap or base64.b64encode(raw).decode("ascii") != value:
        raise AttestError
    return raw


def approval_fingerprint(producer: ApprovalKeyProducer | None) -> str:
    """Read the real SI4 pair; never create/import a key or trust a reported hash alone."""
    if type(producer) is not ApprovalKeyProducer:
        raise AttestError("HELD_APPROVAL_KEY")
    try:
        public = producer.public_key()
        pem = public.public_key_pem.encode("ascii")
        header, footer = b"-----BEGIN PUBLIC KEY-----\n", b"-----END PUBLIC KEY-----\n"
        if not pem.startswith(header) or not pem.endswith(footer):
            raise AttestError("HELD_APPROVAL_KEY")
        der = unbase64(
            pem[len(header) : -len(footer)].removesuffix(b"\n").decode("ascii"), _DER_BYTES
        )
        if (
            public.algorithm is not KeyAlgorithm.ED25519
            or len(der) != _DER_BYTES
            or not der.startswith(_SPKI)
            or pem != header + base64.b64encode(der) + b"\n" + footer
            or digest(der) != public.fingerprint_sha256
        ):
            raise AttestError("HELD_APPROVAL_KEY")
        return hash_text(public.fingerprint_sha256)
    except (ValueError, OSError, RuntimeError, UnicodeError, VaultError):
        raise AttestError("HELD_APPROVAL_KEY") from None


def checked_frame(raw: bytes) -> wire.NativeAttestFrame:
    if type(raw) is not bytes or not 0 < len(raw) <= MAX_CALL_BYTES:
        raise AttestError
    try:
        frame = wire.decode_attest(raw)
        for value in (
            frame.provider_id,
            frame.call_id,
            frame.role,
            frame.model,
            frame.cli_version,
        ):
            token(value)
        if isinstance(frame, wire.ArmingAttestFrame):
            hash_text(frame.arming_operation_record_hash)
        else:
            token(frame.episode_id)
        for value in (
            frame.charter_core_sha256,
            frame.system_sha256,
            frame.prompt_sha256,
            frame.answer_sha256,
        ):
            hash_text(value)
        integer(frame.t_start_ns, 0, _MAX_NS)
        integer(frame.t_end_ns, frame.t_start_ns, _MAX_NS)
        if digest(frame.answer_bytes.encode("utf-8")) != frame.answer_sha256:
            raise AttestError
    except (ValueError, TypeError, UnicodeError, RecursionError):
        raise AttestError from None
    else:
        return frame


@dataclass(frozen=True, slots=True)
class StoredAttestation:
    frame: bytes
    frame_sha256: str
    recv_ns: int
    approval_sha256: str

    def ack(self) -> dict[str, object]:
        frame = checked_frame(self.frame)
        answer = {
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
            "frame_bytes": len(self.frame),
            "frame_sha256": self.frame_sha256,
            "recv_ns": self.recv_ns,
            "approval_sha256": self.approval_sha256,
        }

        if isinstance(frame, wire.ArmingAttestFrame):
            answer["arming_operation_record_hash"] = frame.arming_operation_record_hash
        return answer


def seed_initial_schema(transaction: LedgerTransaction) -> None:
    """Create the evidence table in the original first-init transaction only."""
    if transaction.rows("SELECT 1 FROM sqlite_master WHERE name = 'attest_v1'"):
        raise AttestError("STORE_FAILED")
    transaction.change(_SCHEMA)


class AttestStore:
    """Only an EXISTING sbox.db, WAL+FULL. This never initialises the SafeBox state.

    Composition must already have passed SI5's bound-state startup checks. The
    supplied path is trusted local composition, never a field from an attest frame.
    Own 0700 parent and regular single-link owned db fence pathname replacement.
    """

    def __init__(self, path: Path, *, clock: Clock, approval: ApprovalKeyProducer | None) -> None:
        # Existing DATA/test composition retains the historical expand-only operation.
        self._open(path, clock=clock, approval=approval, require_existing=False)

    @classmethod
    def from_bound(cls, bound: BoundState, path: Path, *, clock: Clock) -> AttestStore:
        """Production opens actual bound history only; it never recreates a lost table."""
        from trader_safebox.vault.init_owner import BoundState  # noqa: PLC0415 -- Real bound startup only.
        from trader_safebox.vault.keys import KeyManager  # noqa: PLC0415 -- Product-owned key manager.

        if type(bound) is not BoundState:
            raise AttestError("STORE_FAILED")
        result = cls.__new__(cls)
        result._open(  # noqa: SLF001 -- Construct the same owner with existing-history-only semantics.
            path,
            clock=clock,
            approval=ApprovalKeyProducer(KeyManager(bound.vault, clock)),
            require_existing=True,
        )
        return result

    def _open(
        self,
        path: Path,
        *,
        clock: Clock,
        approval: ApprovalKeyProducer | None,
        require_existing: bool,
    ) -> None:
        self._clock, self._approval = clock, approval
        self._condition = threading.Condition()
        self._active = False
        self._closing = False
        self._retiring = False
        self._closed = False
        self._close_error: BaseException | None = None
        self._db: sqlite3.Connection
        opened_db: sqlite3.Connection | None = None
        try:
            parent, before = path.parent.lstat(), path.lstat()
            if (
                not path.is_absolute()
                or path.name != "sbox.db"
                or not stat.S_ISDIR(parent.st_mode)
                or parent.st_uid != os.geteuid()
                or stat.S_IMODE(parent.st_mode) != _STATE_MODE
                or not stat.S_ISREG(before.st_mode)
                or before.st_uid != os.geteuid()
                or before.st_nlink != 1
                or before.st_mode & 0o022
            ):
                raise AttestError("STORE_FAILED")
            descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
            try:
                opened = os.fstat(descriptor)
                if (before.st_dev, before.st_ino) != (opened.st_dev, opened.st_ino) or os.read(
                    descriptor, len(_SQLITE_HEADER)
                ) != _SQLITE_HEADER:
                    raise AttestError("STORE_FAILED")
            finally:
                os.close(descriptor)
            opened_db = sqlite3.connect(
                path.as_uri() + "?mode=rw",
                uri=True,
                timeout=0,
                check_same_thread=False,
                isolation_level=None,
            )
            after = path.lstat()
            if (before.st_dev, before.st_ino) != (after.st_dev, after.st_ino):
                raise AttestError("STORE_FAILED")
        except (OSError, sqlite3.Error, ValueError):
            if opened_db is not None:
                opened_db.close()
            raise AttestError("STORE_FAILED") from None
        self._db = opened_db
        try:
            self._schema(require_existing=require_existing)
        except (sqlite3.Error, AttestError):
            self._db.close()
            raise AttestError("STORE_FAILED") from None

    def _schema(self, *, require_existing: bool) -> None:
        if self._db.execute("PRAGMA journal_mode=WAL").fetchone() != ("wal",):
            raise AttestError("STORE_FAILED")
        self._db.execute("PRAGMA synchronous=FULL")
        self._db.execute("PRAGMA trusted_schema=OFF")
        self._durability()
        self._db.execute("BEGIN IMMEDIATE")
        found = self._db.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name='attest_v1'"
        ).fetchone()
        if found is None:
            if require_existing:
                raise AttestError("STORE_FAILED")
            self._db.execute(_SCHEMA)
        elif found != (_SCHEMA,):
            raise AttestError("STORE_FAILED")
        if (
            self._db.execute(
                "SELECT 1 FROM sqlite_master WHERE type='trigger' AND tbl_name='attest_v1'"
            ).fetchone()
            is not None
        ):
            raise AttestError("STORE_FAILED")
        self._db.execute("COMMIT")

    def _durability(self) -> None:
        if (
            self._closed
            or self._db.execute("PRAGMA journal_mode").fetchone() != ("wal",)
            or self._db.execute("PRAGMA synchronous").fetchone() != (2,)
        ):
            raise AttestError("STORE_FAILED")

    def fingerprint(self) -> str:
        return approval_fingerprint(self._approval)

    def _lookup(self, call_id: str) -> StoredAttestation | None:
        row = self._db.execute(
            "SELECT frame, frame_sha256, recv_ns, approval_sha256 FROM attest_v1 WHERE call_id=?",
            (token(call_id),),
        ).fetchone()
        if row is None:
            return None
        raw, sha, received, approval = row
        frame = checked_frame(raw)
        if frame.call_id != call_id or digest(raw) != hash_text(sha):
            raise AttestError("STORE_FAILED")
        return StoredAttestation(raw, sha, integer(received, 0, _MAX_NS), hash_text(approval))

    def _wake(self) -> None:
        with self._condition:
            self._condition.notify_all()

    @contextmanager
    def _job(  # noqa: C901 -- Own one admitted frame, its wait, operation and retirement.
        self, lease: AcceptedConnection | None
    ) -> Iterator[Callable[[], None]]:
        """Use existing lease threads only; never hold the ownership mutex over I/O."""
        timing = None if lease is None else lease._frame_timing()  # noqa: SLF001 -- Original frame metadata, never caller DATA.
        previous = -1 if lease is None or timing is None else lease._frame_last()  # noqa: SLF001 -- Preserve the original frame clock observation.

        def check() -> None:
            nonlocal previous
            if lease is not None:
                lease.require_verb("attest")
            if timing is not None:
                now = timing[0].monotonic_ns()
                if type(now) is not int or now < 0 or now < previous or now >= timing[1]:
                    raise AttestError("STORE_FAILED")
                previous = now

        wake = nullcontext() if lease is None else lease._wake_on_shutdown(self._wake)  # noqa: SLF001 -- Bounded wake owned by the real lease.
        with wake:
            with self._condition:
                while self._active:
                    if self._closing or self._closed:
                        raise AttestError("STORE_FAILED")
                    check()
                    if timing is None:
                        raise AttestError("STORE_FAILED")
                    self._condition.wait((timing[1] - previous) / 1_000_000_000)
                if self._closing or self._closed:
                    raise AttestError("STORE_FAILED")
                check()
                self._active = True
            primary: BaseException | None = None
            try:
                yield check
            except BaseException as error:
                primary = error
                raise
            finally:
                with self._condition:
                    self._active = False
                    retire = self._retirement_due()
                    if retire:
                        self._retiring = True
                    self._condition.notify_all()
                if retire:
                    cleanup = self._retire(primary)
                    if primary is not None and cleanup is not None:
                        raise cleanup from None
                    if cleanup is not None and not isinstance(cleanup, Exception):
                        raise cleanup

    def _retirement_due(self) -> bool:
        """Read mutable owner state after the operation relinquishes its lease."""
        return self._closing and not self._retiring and not self._closed

    def _retire(self, primary: BaseException | None = None) -> BaseException | None:
        failure: BaseException | None = None
        try:
            self._db.close()
        except BaseException as error:  # noqa: BLE001 -- Preserve original close debt for the owner.
            failure = (
                error
                if primary is None
                else BaseExceptionGroup("attestation operation and retirement", [primary, error])
            )
        with self._condition:
            self._close_error = failure
            self._closed = True
            self._retiring = False
            self._condition.notify_all()
        return failure

    def retirement_status(self) -> Mapping[str, str]:
        with self._condition:
            if self._close_error is not None:
                return {"state": "HELD", "reason": "RETIREMENT_FAILED"}
            if self._closed:
                return {"state": "HELD", "reason": "RETIRED"}
            if self._closing:
                return {"state": "HELD", "reason": "RETIRING"}
            return {"state": "AVAILABLE", "reason": "STORE_OPEN"}

    def lookup(
        self,
        call_id: str,
        *,
        lease: AcceptedConnection | None = None,
        approval_sha256: str | None = None,
    ) -> StoredAttestation | None:
        try:
            with self._job(lease) as check:
                if approval_sha256 is not None and self.fingerprint() != approval_sha256:
                    raise AttestError("APPROVAL_MISMATCH")
                check()
                self._durability()
                return self._lookup(call_id)
        except sqlite3.Error:
            raise AttestError("STORE_FAILED") from None

    def record(
        self, raw: bytes, *, approval_sha256: str, lease: AcceptedConnection | None = None
    ) -> StoredAttestation:
        frame = checked_frame(raw)
        with self._job(lease) as check:
            fingerprint = self.fingerprint()
            if hash_text(approval_sha256) != fingerprint:
                raise AttestError("APPROVAL_MISMATCH")
            check()
            try:
                self._durability()
                self._db.execute("BEGIN IMMEDIATE")
                prior = self._lookup(frame.call_id)
                if prior is not None:
                    if prior.frame != raw or prior.approval_sha256 != fingerprint:
                        raise AttestError("CALL_CONFLICT")  # noqa: TRY301 - rollback the immutable row transaction
                    result = prior
                else:
                    received = integer(self._clock.now_utc_ns(), 0, _MAX_NS)
                    result = StoredAttestation(raw, digest(raw), received, fingerprint)
                    self._db.execute(
                        "INSERT INTO attest_v1 VALUES (?, ?, ?, ?, ?)",
                        (frame.call_id, raw, result.frame_sha256, received, fingerprint),
                    )
                self._db.execute("COMMIT")
            except (sqlite3.Error, AttestError, OSError, RuntimeError) as error:
                try:
                    if self._db.in_transaction:
                        self._db.execute("ROLLBACK")
                except sqlite3.Error:
                    raise AttestError("STORE_FAILED") from None
                if isinstance(error, AttestError):
                    raise
                raise AttestError("STORE_FAILED") from None
            else:
                return result  # no ACK can escape before COMMIT completed

    def close(self) -> None:
        with self._condition:
            self._closing = True
            self._condition.notify_all()
            if self._active or self._retiring:
                raise AttestError("STORE_FAILED")
            if self._closed:
                failure = self._close_error
                retire = False
            else:
                self._retiring = True
                failure = None
                retire = True
        if retire:
            failure = self._retire()
        if failure is not None:
            raise failure


@dataclass(slots=True)
class _Upload:
    call_id: str
    size: int
    sha: str
    data: bytearray = field(default_factory=bytearray)


@dataclass(slots=True)
class _Session:
    fingerprint: str
    upload: _Upload | None = None


TableHandler = Callable[[AcceptedConnection, Mapping[str, object]], Mapping[str, object] | None]


class Receiver:
    """The real SI5 TableHandler pair; lease identity is never taken from JSON."""

    def __init__(self, store: AttestStore, *, charter: CharterSource | None = None) -> None:
        if type(store) is not AttestStore:
            raise AttestError("STORE_FAILED")
        self._store, self._charter = store, charter
        self._lock = threading.Lock()
        self._sessions: weakref.WeakKeyDictionary[AcceptedConnection, _Session] = (
            weakref.WeakKeyDictionary()
        )

    def handlers(self) -> Mapping[str, TableHandler]:
        return MappingProxyType({"attest": self.attest, "charter.get": self.charter_get})

    def _lease(self, lease: AcceptedConnection, verb: str) -> None:
        if type(lease) is not AcceptedConnection or lease.uid != ATTESTD_UID:
            raise AttestError
        lease.require_verb(verb)
        if lease.max_frame_bytes != FRAME_CAP or lease.frame_deadline_ms != FRAME_DEADLINE_MS:
            raise AttestError
        with self._lock:
            for old in list(self._sessions):
                if old.closed:
                    del self._sessions[old]

    def _session(self, lease: AcceptedConnection) -> _Session:
        with self._lock:
            current = self._sessions.get(lease)
        if current is None:
            raise AttestError
        if current.fingerprint != self._store.fingerprint():
            raise AttestError("APPROVAL_MISMATCH")
        return current

    @staticmethod
    def _progress(upload: _Upload) -> dict[str, object]:
        return {
            "type": "attest.progress",
            "format": 1,
            "call_id": upload.call_id,
            "frame_bytes": upload.size,
            "frame_sha256": upload.sha,
            "next_offset": len(upload.data),
        }

    def attest(
        self, lease: AcceptedConnection, payload: Mapping[str, object]
    ) -> Mapping[str, object]:
        try:
            self._lease(lease, "attest")
            return self._attest(lease, payload)
        except (AttestError, AdmissionError) as error:
            if type(lease) is AcceptedConnection:
                with self._lock:
                    self._sessions.pop(lease, None)
            code = error.code if isinstance(error, AttestError) else "INVALID_PAYLOAD"
            return {"type": "attest.refused", "format": 1, "code": code}

    def _attest(
        self, lease: AcceptedConnection, payload: Mapping[str, object]
    ) -> Mapping[str, object]:
        if payload.get("op") == "hello":
            return self._hello(lease, payload)
        session = self._session(lease)
        common = {"op", "call_id", "frame_bytes", "frame_sha256"}
        op = payload.get("op")
        expected = common if op == "begin" else common | {"offset", "data_b64"}
        if type(op) is not str or op not in {"begin", "chunk"} or set(payload) != expected:
            raise AttestError
        call_id = token(payload["call_id"])
        size = integer(payload["frame_bytes"], 1, MAX_CALL_BYTES)
        sha = hash_text(payload["frame_sha256"])
        if op == "begin":
            return self._begin(lease, session, call_id, size, sha)
        upload = session.upload
        if upload is None or (call_id, size, sha) != (upload.call_id, upload.size, upload.sha):
            raise AttestError
        offset = integer(payload["offset"], 0, size - 1)
        chunk = unbase64(payload["data_b64"], CHUNK_BYTES)
        if offset != len(upload.data) or len(chunk) != min(CHUNK_BYTES, size - offset):
            raise AttestError
        upload.data.extend(chunk)
        if len(upload.data) < size:
            return self._progress(upload)
        raw = bytes(upload.data)
        if digest(raw) != sha or checked_frame(raw).call_id != call_id:
            raise AttestError
        committed = self._store.record(raw, approval_sha256=session.fingerprint, lease=lease)
        session.upload = None
        return committed.ack()

    def _hello(
        self, lease: AcceptedConnection, payload: Mapping[str, object]
    ) -> Mapping[str, object]:
        if set(payload) != {"op", "format", "approval_sha256", "transfer"}:
            raise AttestError
        integer(payload["format"], 1, 1)
        if payload["transfer"] != "chunks-v1":
            raise AttestError
        fingerprint = self._store.fingerprint()
        if hash_text(payload["approval_sha256"]) != fingerprint:
            raise AttestError("APPROVAL_MISMATCH")
        with self._lock:
            if lease not in self._sessions and len(self._sessions) >= MAX_CONNECTIONS:
                raise AttestError
            if lease in self._sessions and self._sessions[lease].upload is not None:
                raise AttestError
            self._sessions[lease] = _Session(fingerprint)
        return {
            "type": "attest.hello",
            "format": 1,
            "approval_sha256": fingerprint,
            "transfer": "chunks-v1",
            "chunk_bytes": CHUNK_BYTES,
            "max_call_bytes": MAX_CALL_BYTES,
        }

    def _begin(
        self, lease: AcceptedConnection, session: _Session, call_id: str, size: int, sha: str
    ) -> Mapping[str, object]:
        if session.upload is not None:
            raise AttestError
        prior = self._store.lookup(call_id, lease=lease, approval_sha256=session.fingerprint)
        if prior is not None:
            if (
                prior.frame_sha256 != sha
                or len(prior.frame) != size
                or prior.approval_sha256 != session.fingerprint
            ):
                raise AttestError("CALL_CONFLICT")
            return prior.ack()
        session.upload = _Upload(call_id, size, sha)
        return self._progress(session.upload)

    def charter_get(
        self, lease: AcceptedConnection, payload: Mapping[str, object]
    ) -> Mapping[str, object]:
        try:
            self._lease(lease, "charter.get")
            return self._charter_reply(lease, payload)
        except (ValueError, AdmissionError, OSError, RuntimeError, UnicodeError) as error:
            code = error.code if isinstance(error, AttestError) else "CHARTER_UNAVAILABLE"
            return {"type": "attest.refused", "format": 1, "code": code}

    def _charter_reply(
        self, lease: AcceptedConnection, payload: Mapping[str, object]
    ) -> Mapping[str, object]:
        session = self._session(lease)
        if set(payload) != {"op", "format", "approval_sha256"} or payload["op"] != "get":
            raise AttestError
        integer(payload["format"], 1, 1)
        if hash_text(payload["approval_sha256"]) != session.fingerprint:
            raise AttestError("APPROVAL_MISMATCH")
        if self._charter is None:
            raise AttestError("CHARTER_UNAVAILABLE")
        raw = self._charter.read_core()
        if type(raw) is not bytes or not 0 < len(raw) <= MAX_CHARTER_BYTES:
            raise AttestError("CHARTER_UNAVAILABLE")
        raw.decode("utf-8")
        return {
            "type": "charter.core",
            "format": 1,
            "approval_sha256": session.fingerprint,
            "core_bytes": len(raw),
            "core_sha256": digest(raw),
            "core_b64": base64.b64encode(raw).decode("ascii"),
        }
