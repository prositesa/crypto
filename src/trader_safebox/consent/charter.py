"""SI7 stored charter, human decisions and a durable PENDING receipt outbox.

The initial approved/confirmed artifact producer does not exist here. There is
deliberately NO baseline initializer, initial text, approval boolean or first-Save
requirement. Missing/lost history stays HELD. prepare_schema is an explicit
expand-only migration for the confirmed-release owner, never a start-health test.

stage() stores proposal DATA only, with no socket verb or permission. The actual
global approval producer must enforce the cross-kind five-open budget before it
exposes this local store; that composition and SMTP delivery remain unavailable.
The local one-charter-proposal/week and 30-day expiry come from SI4.8/4.17.

Existing charter.approve/reject args are CLOSED here to {request_id, approval_id,
content_sha256, expected_revision, expected_sha256}. Only an actual admitted sbweb
lease and a device row checked inside the same transaction can decide a pending
item. The original bytes, CAS history, existing ledger chain, request replay and
metadata-only receipt are committed together, before any reply is returned.
"""

import hashlib
import json
import re
import sqlite3
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from types import MappingProxyType
from typing import Final, Protocol, cast

from trader_safebox.consent.ceilings import CeilingError, CeilingStore
from trader_safebox.gate.admission import AcceptedConnection
from trader_safebox.gate.web import Devices, LeaseWebHandler, require_web_lease
from trader_safebox.ledger import Ledger, LedgerError, LedgerKind, LedgerTransaction
from trader_safebox.vault.clock import Clock

MIN_CORE_BYTES: Final = 1_024
MAX_CORE_BYTES: Final = 16 * 1_024
DEFAULT_CORE_BYTES: Final = 3 * 1_024
PROPOSAL_PERIOD_NS: Final = 7 * 24 * 60 * 60 * 1_000_000_000
PROPOSAL_LIFETIME_NS: Final = 30 * 24 * 60 * 60 * 1_000_000_000
_MAX_STAMP: Final = (1 << 63) - 1
_LOCAL_OPEN_CAP: Final = 5
_ZERO: Final = "0" * 64
_HASH: Final = re.compile(r"[0-9a-f]{64}\Z")
_ID: Final = re.compile(r"[A-Za-z0-9_-]{1,64}\Z")
_CODES: Final = frozenset({"HELD", "INVALID", "CONFLICT", "EXPIRED", "CONSUMED", "BUDGET", "CLOCK"})
_ARGS: Final = frozenset(
    {"request_id", "approval_id", "content_sha256", "expected_revision", "expected_sha256"}
)
_SCHEMA: Final = {
    "charter_core": "CREATE TABLE charter_core (revision INTEGER PRIMARY KEY, core BLOB NOT NULL, "
    "sha256 TEXT NOT NULL, parent_sha256 TEXT NOT NULL, approval_id TEXT NOT NULL UNIQUE, "
    "device_sha256 TEXT NOT NULL, at_ns INTEGER NOT NULL, ledger_seq INTEGER NOT NULL UNIQUE, "
    "origin TEXT NOT NULL, bundle_sha256 TEXT NOT NULL)",
    "charter_proposal": "CREATE TABLE charter_proposal (approval_id TEXT PRIMARY KEY, "
    "expected_revision INTEGER NOT NULL, expected_sha256 TEXT NOT NULL, core BLOB NOT NULL, "
    "core_sha256 TEXT NOT NULL, content_sha256 TEXT NOT NULL, created_ns INTEGER NOT NULL, "
    "expires_ns INTEGER NOT NULL, state TEXT NOT NULL)",
    "charter_request": "CREATE TABLE charter_request (request_id TEXT PRIMARY KEY, "
    "request_sha256 TEXT NOT NULL, device_sha256 TEXT NOT NULL, created_ns INTEGER NOT NULL, "
    "receipt_id TEXT NOT NULL UNIQUE, response TEXT NOT NULL)",
    "charter_receipt": "CREATE TABLE charter_receipt (receipt_id TEXT PRIMARY KEY, "
    "request_id TEXT NOT NULL UNIQUE, payload TEXT NOT NULL, delivery TEXT NOT NULL "
    "CHECK (delivery = 'PENDING'))",
}


class CharterError(RuntimeError):
    """Closed, data-free refusal; never return text, cookies or foreign errors."""

    def __init__(self, code: str = "HELD") -> None:
        self.code = code if code in _CODES else "HELD"
        super().__init__(self.code)


def _json(value: object) -> str:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False
    )


def _digest(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _text(value: object, pattern: re.Pattern[str]) -> str:
    if type(value) is not str or pattern.fullmatch(value) is None:
        raise CharterError("INVALID")
    return value


def _integer(value: object, *, minimum: int = 0) -> int:
    if type(value) is not int or not minimum <= value <= _MAX_STAMP:
        raise CharterError("INVALID")
    return value


def _document(value: object) -> dict[str, object]:
    if type(value) is not str:
        raise CharterError
    try:
        result: object = json.loads(value)
        if not isinstance(result, dict) or _json(result) != value:
            raise CharterError
    except (ValueError, TypeError):
        raise CharterError from None
    return cast("dict[str, object]", result)


@dataclass(frozen=True, slots=True)
class CharterRevision:
    revision: int
    core: bytes
    sha256: str
    parent_sha256: str
    approval_id: str
    device_sha256: str
    at_ns: int
    ledger_seq: int
    origin: str
    bundle_sha256: str


@dataclass(frozen=True, slots=True)
class CharterProposal:
    approval_id: str
    expected_revision: int
    expected_sha256: str
    core: bytes
    core_sha256: str
    content_sha256: str
    created_ns: int
    expires_ns: int
    state: str


@dataclass(frozen=True, slots=True)
class _Decision:
    request_sha256: str
    device_sha256: str
    head: CharterRevision
    proposal: CharterProposal
    now_ns: int


def _proposal_content(proposal: CharterProposal) -> dict[str, str | int]:
    return {
        "kind": "CHARTER",
        "approval_id": proposal.approval_id,
        "expected_revision": proposal.expected_revision,
        "expected_sha256": proposal.expected_sha256,
        "core_sha256": proposal.core_sha256,
        "core_bytes": len(proposal.core),
        "created_ns": proposal.created_ns,
        "expires_ns": proposal.expires_ns,
    }


def _proposal_fingerprint(proposal: CharterProposal) -> str:
    return _digest(_json(_proposal_content(proposal)).encode("ascii"))


def _seed_initial_in(
    transaction: LedgerTransaction, core: bytes, *, basis_sha256: str, at_ns: int
) -> None:
    """The original IMAGE init transaction only; this does not confirm a release."""
    if (
        type(core) is not bytes
        or not 0 < len(core) <= DEFAULT_CORE_BYTES
        or b"\x00" in core
        or _text(basis_sha256, _HASH) == _ZERO
    ):
        raise CharterError
    try:
        core.decode("utf-8")
    except UnicodeError:
        raise CharterError from None
    _integer(at_ns)
    CharterStore._prepare_schema_in(transaction)  # noqa: SLF001 -- One original init transaction.
    if transaction.rows("SELECT revision FROM charter_core LIMIT 1"):
        raise CharterError
    genesis = transaction.rows("SELECT kind, fields FROM ledger WHERE seq = 1")
    if (
        len(genesis) != 1
        or genesis[0][0] != LedgerKind.SBOX_INIT.value
        or _document(genesis[0][1]).get("basis_sha256") != basis_sha256
        or transaction.rows(
            "SELECT seq FROM ledger WHERE kind = ?", (LedgerKind.CHARTER_BASELINE.value,)
        )
    ):
        raise CharterError
    digest = _digest(core)
    fields: dict[str, str | int | bool] = {
        "revision": 1,
        "sha256": digest,
        "parent_sha256": _ZERO,
        "approval_id": "initial_image",
        "device_sha256": "",
        "origin": "INITIAL_IMAGE",
        "bundle_sha256": basis_sha256,
    }
    seq = transaction.record(LedgerKind.CHARTER_BASELINE, fields)
    transaction.change(
        "INSERT INTO charter_core VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (1, core, digest, _ZERO, "initial_image", "", at_ns, seq, "INITIAL_IMAGE", basis_sha256),
    )


class CharterStore:
    """Existing sbox.db history only; max_core_bytes needs a real HUMAN owner.

    This module never raises the HUMAN limit, supplies an approved baseline or
    makes an empty/restored database usable by reinitializing its lost state.
    """

    def __init__(
        self,
        ledger: Ledger,
        devices: Devices,
        clock: Clock,
        *,
        max_core_bytes: int | None = None,
        ceilings: CeilingStore | None = None,
    ) -> None:
        if type(ledger) is not Ledger or type(devices) is not Devices:
            raise CharterError
        if ceilings is not None:
            if type(ceilings) is not CeilingStore or ceilings._ledger is not ledger:  # noqa: SLF001 -- Same original SafeBox ledger owner.
                raise CharterError
            if max_core_bytes is not None:
                raise CharterError
        elif type(max_core_bytes) is not int or not (
            MIN_CORE_BYTES <= max_core_bytes <= MAX_CORE_BYTES
        ):
            raise CharterError
        self._ledger, self._devices, self._clock = ledger, devices, clock
        self._max_core_bytes = max_core_bytes
        self._ceilings = ceilings

    @staticmethod
    def prepare_schema(ledger: Ledger) -> None:
        """Explicit expand-only migration; caller's confirmed-release hook is still missing."""
        if type(ledger) is not Ledger:
            raise CharterError
        with ledger.transaction() as transaction:
            CharterStore._prepare_schema_in(transaction)

    @staticmethod
    def _prepare_schema_in(transaction: LedgerTransaction) -> None:
        for statement in _SCHEMA.values():
            transaction.change(statement.replace("CREATE TABLE ", "CREATE TABLE IF NOT EXISTS ", 1))
        CharterStore._check_schema(transaction)

    @staticmethod
    def _check_schema(transaction: LedgerTransaction) -> None:
        for name, statement in _SCHEMA.items():
            rows = transaction.rows(
                "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = ?", (name,)
            )
            if rows != ((statement,),):
                raise CharterError

    @contextmanager
    def _transaction(self) -> Iterator[LedgerTransaction]:
        try:
            with self._ledger.transaction() as transaction:
                self._check_schema(transaction)
                self._ledger.verify()
                yield transaction
        except (sqlite3.Error, LedgerError, CeilingError, TypeError):
            raise CharterError from None

    def _core(self, value: object) -> bytes:
        if type(value) is not bytes or not 0 < len(value) <= MAX_CORE_BYTES:
            raise CharterError("INVALID")
        try:
            text = value.decode("utf-8")
        except UnicodeError:
            raise CharterError("INVALID") from None
        if "\x00" in text:
            raise CharterError("INVALID")
        return value

    def _limit(self, transaction: LedgerTransaction) -> int:
        if self._ceilings is not None:
            return self._ceilings.charter_max_bytes_in(transaction)
        if type(self._max_core_bytes) is not int:
            raise CharterError
        return self._max_core_bytes

    def _now(self, transaction: LedgerTransaction) -> int:
        now = _integer(self._clock.now_utc_ns())
        rows = transaction.rows(
            "SELECT MAX(stamp) FROM (SELECT at_ns AS stamp FROM charter_core UNION ALL "
            "SELECT created_ns FROM charter_proposal UNION ALL "
            "SELECT created_ns FROM charter_request UNION ALL SELECT at_ns FROM ledger)"
        )
        floor = rows[0][0]
        if floor is not None and now < _integer(floor):
            raise CharterError("CLOCK")
        return now

    def _history(self, transaction: LedgerTransaction) -> tuple[CharterRevision, ...]:
        rows = transaction.rows("SELECT * FROM charter_core ORDER BY revision")
        if not rows:
            raise CharterError  # No initial artifact producer and no reinitialization.
        history: list[CharterRevision] = []
        parent = _ZERO
        for index, row in enumerate(rows, start=1):
            revision = CharterRevision(
                *cast("tuple[int, bytes, str, str, str, str, int, int, str, str]", row)
            )
            self._check_revision(transaction, revision, index, parent)
            history.append(revision)
            parent = revision.sha256
        return tuple(history)

    def _check_revision(
        self, transaction: LedgerTransaction, revision: CharterRevision, index: int, parent: str
    ) -> None:
        if (
            _integer(revision.revision, minimum=1) != index
            or self._core(revision.core) != revision.core
            or _text(revision.sha256, _HASH) != _digest(revision.core)
            or _text(revision.parent_sha256, _HASH) != parent
            or _text(revision.bundle_sha256, _HASH) == _ZERO
        ):
            raise CharterError
        _integer(revision.at_ns)
        _text(revision.approval_id, _ID)
        kind = LedgerKind.CHARTER_BASELINE if index == 1 else LedgerKind.CHARTER_APPROVED
        origin = revision.origin if index == 1 else "HUMAN_SAFEBOX"
        origins = {"INITIAL_IMAGE", "CONFIRMED_RELEASE"} if index == 1 else {"HUMAN_SAFEBOX"}
        if (
            origin not in origins
            or revision.origin != origin
            or (index > 1 and _HASH.fullmatch(revision.device_sha256) is None)
        ):
            raise CharterError
        if index == 1 and origin == "INITIAL_IMAGE":
            genesis = transaction.rows("SELECT kind, fields FROM ledger WHERE seq = 1")
            if (
                len(genesis) != 1
                or genesis[0][0] != LedgerKind.SBOX_INIT.value
                or _document(genesis[0][1]).get("basis_sha256") != revision.bundle_sha256
            ):
                raise CharterError
        rows = transaction.rows(
            "SELECT kind, fields FROM ledger WHERE seq = ?",
            (_integer(revision.ledger_seq, minimum=1),),
        )
        if len(rows) != 1 or rows[0][0] != kind.value:
            raise CharterError
        fields = _document(rows[0][1])
        expected = {
            "revision": index,
            "sha256": revision.sha256,
            "parent_sha256": parent,
            "approval_id": revision.approval_id,
            "device_sha256": revision.device_sha256,
            "origin": origin,
            "bundle_sha256": revision.bundle_sha256,
        }
        if any(fields.get(key) != value for key, value in expected.items()):
            raise CharterError

    def history(self) -> tuple[CharterRevision, ...]:
        with self._transaction() as transaction:
            return self._history(transaction)

    def read_core(self) -> bytes:
        """Exact genuine stored bytes for SI6A CharterSource, or a fixed HELD error."""
        return self.history()[-1].core

    def _proposal(self, transaction: LedgerTransaction, approval_id: str) -> CharterProposal:
        rows = transaction.rows(
            "SELECT * FROM charter_proposal WHERE approval_id = ?", (approval_id,)
        )
        if len(rows) != 1:
            raise CharterError
        found = CharterProposal(
            *cast("tuple[str, int, str, bytes, str, str, int, int, str]", rows[0])
        )
        _text(found.approval_id, _ID)
        _integer(found.expected_revision, minimum=1)
        _text(found.expected_sha256, _HASH)
        if (
            _text(found.core_sha256, _HASH) != _digest(self._core(found.core))
            or _text(found.content_sha256, _HASH) != _proposal_fingerprint(found)
            or _integer(found.expires_ns) - _integer(found.created_ns) != PROPOSAL_LIFETIME_NS
            or found.state not in {"PENDING", "APPROVED", "REJECTED"}
        ):
            raise CharterError
        return found

    def stage(
        self, core: bytes, *, approval_id: str, expected_revision: int, expected_sha256: str
    ) -> CharterProposal:
        """Internal proposal DATA only; no global approval admission or baseline authority."""
        core = self._core(core)
        approval_id = _text(approval_id, _ID)
        expected_revision = _integer(expected_revision, minimum=1)
        expected_sha256 = _text(expected_sha256, _HASH)
        with self._transaction() as transaction:
            if len(core) > self._limit(transaction):
                raise CharterError("INVALID")
            head = self._history(transaction)[-1]
            if (head.revision, head.sha256) != (expected_revision, expected_sha256):
                raise CharterError("CONFLICT")
            now = self._now(transaction)
            if transaction.rows(
                "SELECT approval_id FROM charter_proposal WHERE approval_id = ?", (approval_id,)
            ):
                existing = self._proposal(transaction, approval_id)
                if (existing.core, existing.expected_revision, existing.expected_sha256) != (
                    core,
                    expected_revision,
                    expected_sha256,
                ):
                    raise CharterError("CONFLICT")
                return existing
            self._proposal_budget(transaction, now)
            proposal = CharterProposal(
                approval_id,
                expected_revision,
                expected_sha256,
                core,
                _digest(core),
                "",
                now,
                _integer(now + PROPOSAL_LIFETIME_NS),
                "PENDING",
            )
            proposal = CharterProposal(
                proposal.approval_id,
                proposal.expected_revision,
                proposal.expected_sha256,
                proposal.core,
                proposal.core_sha256,
                _proposal_fingerprint(proposal),
                proposal.created_ns,
                proposal.expires_ns,
                proposal.state,
            )
            transaction.change(
                "INSERT INTO charter_proposal VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    proposal.approval_id,
                    proposal.expected_revision,
                    proposal.expected_sha256,
                    proposal.core,
                    proposal.core_sha256,
                    proposal.content_sha256,
                    proposal.created_ns,
                    proposal.expires_ns,
                    proposal.state,
                ),
            )
            transaction.record(
                LedgerKind.CHARTER_PROPOSED,
                {
                    "approval_id": approval_id,
                    "content_sha256": proposal.content_sha256,
                    "core_sha256": proposal.core_sha256,
                    "expected_revision": expected_revision,
                    "expected_sha256": expected_sha256,
                },
            )
            return proposal

    @staticmethod
    def _proposal_budget(transaction: LedgerTransaction, now: int) -> None:
        recent = transaction.rows(
            "SELECT 1 FROM charter_proposal WHERE created_ns > ? LIMIT 1",
            (now - PROPOSAL_PERIOD_NS,),
        )
        opened = transaction.rows(
            "SELECT COUNT(*) FROM charter_proposal WHERE state = 'PENDING' AND expires_ns > ?",
            (now,),
        )
        if recent or _integer(opened[0][0]) >= _LOCAL_OPEN_CAP:
            raise CharterError("BUDGET")

    def handlers(self) -> Mapping[str, LeaseWebHandler]:
        return MappingProxyType({"charter.approve": self.approve, "charter.reject": self.reject})

    def approve(
        self, lease: AcceptedConnection, cookie: str, args: Mapping[str, object]
    ) -> Mapping[str, object]:
        return self._answer("charter.approve", lease, cookie, args)

    def reject(
        self, lease: AcceptedConnection, cookie: str, args: Mapping[str, object]
    ) -> Mapping[str, object]:
        return self._answer("charter.reject", lease, cookie, args)

    def _answer(
        self, verb: str, lease: AcceptedConnection, cookie: str, args: Mapping[str, object]
    ) -> Mapping[str, object]:
        require_web_lease(lease, verb)
        try:
            return self._decide(verb, lease, cookie, args)
        except CharterError as error:
            return {"type": "charter.refused", "format": 1, "code": error.code}

    def _decide(
        self, verb: str, lease: AcceptedConnection, cookie: str, args: Mapping[str, object]
    ) -> Mapping[str, object]:
        if set(args) != _ARGS:
            raise CharterError("INVALID")
        request_id = _text(args["request_id"], _ID)
        approval_id = _text(args["approval_id"], _ID)
        _text(args["content_sha256"], _HASH)
        _text(args["expected_sha256"], _HASH)
        _integer(args["expected_revision"], minimum=1)
        request_sha = _digest(_json({"verb": verb, "args": dict(args)}).encode("ascii"))
        with self._transaction() as transaction:
            now = self._now(transaction)
            device = self._devices.require_in(transaction, cookie, now)
            replay = transaction.rows(
                "SELECT request_sha256, device_sha256, response, receipt_id "
                "FROM charter_request WHERE request_id = ?",
                (request_id,),
            )
            proposal: CharterProposal | None = None
            if replay:
                answer = self._replay(transaction, replay[0], request_sha, device.sha256)
            else:
                head = self._history(transaction)[-1]
                proposal = self._proposal(transaction, approval_id)
                self._admit_decision(proposal, head, args, now)
                if verb == "charter.approve" and len(proposal.core) > self._limit(transaction):
                    raise CharterError("INVALID")
                answer = self._apply(
                    transaction,
                    verb,
                    args,
                    _Decision(request_sha, device.sha256, head, proposal, now),
                )
            final_now = self._now(transaction)
            self._devices.require_in(transaction, cookie, final_now)
            require_web_lease(lease, verb)
            if proposal is not None and not proposal.created_ns <= final_now < proposal.expires_ns:
                raise CharterError("EXPIRED")
            return answer

    @staticmethod
    def _replay(
        transaction: LedgerTransaction, row: tuple[object, ...], request_sha: str, device_sha: str
    ) -> dict[str, object]:
        if row[0] != request_sha or row[1] != device_sha:
            raise CharterError("CONFLICT")
        stored = transaction.rows(
            "SELECT payload, delivery FROM charter_receipt WHERE receipt_id = ?", (row[3],)
        )
        if stored != ((row[2], "PENDING"),):
            raise CharterError
        answer = _document(row[2])
        if (
            type(answer.get("format")) is not int
            or set(answer)
            != {
                "type",
                "format",
                "receipt_id",
                "request_id",
                "approval_id",
                "action",
                "revision",
                "core_sha256",
                "content_sha256",
                "ledger_seq",
                "delivery",
            }
            or (answer["type"], answer["format"], answer["delivery"])
            != (
                "charter.receipt",
                1,
                "PENDING",
            )
        ):
            raise CharterError
        kind = {
            "APPROVED": LedgerKind.CHARTER_APPROVED,
            "REJECTED": LedgerKind.CHARTER_REJECTED,
        }.get(cast("str", answer["action"]))
        event = transaction.rows(
            "SELECT kind, fields FROM ledger WHERE seq = ?",
            (_integer(answer["ledger_seq"], minimum=1),),
        )
        if kind is None or len(event) != 1 or event[0][0] != kind.value:
            raise CharterError
        fields = _document(event[0][1])
        expected = {
            "request_id": _text(answer["request_id"], _ID),
            "approval_id": _text(answer["approval_id"], _ID),
            "receipt_id": _text(answer["receipt_id"], _HASH),
            "revision": _integer(answer["revision"], minimum=1),
            "sha256": _text(answer["core_sha256"], _HASH),
            "content_sha256": _text(answer["content_sha256"], _HASH),
            "device_sha256": device_sha,
            "request_sha256": request_sha,
        }
        if answer["receipt_id"] != row[3] or any(fields.get(k) != v for k, v in expected.items()):
            raise CharterError
        return answer

    @staticmethod
    def _admit_decision(
        proposal: CharterProposal, head: CharterRevision, args: Mapping[str, object], now: int
    ) -> None:
        if proposal.state != "PENDING":
            raise CharterError("CONSUMED")
        if not proposal.created_ns <= now < proposal.expires_ns:
            raise CharterError("EXPIRED")
        if (
            proposal.content_sha256 != args["content_sha256"]
            or (proposal.expected_revision, proposal.expected_sha256)
            != (head.revision, head.sha256)
            or (args["expected_revision"], args["expected_sha256"]) != (head.revision, head.sha256)
        ):
            raise CharterError("CONFLICT")

    @staticmethod
    def _apply(
        transaction: LedgerTransaction,
        verb: str,
        args: Mapping[str, object],
        decision: _Decision,
    ) -> dict[str, object]:
        request_sha, device_sha = decision.request_sha256, decision.device_sha256
        head, proposal, now = decision.head, decision.proposal, decision.now_ns
        approved = verb == "charter.approve"
        action = "APPROVED" if approved else "REJECTED"
        revision = head.revision + 1 if approved else head.revision
        core_sha = proposal.core_sha256 if approved else head.sha256
        receipt_id = _digest(
            b"charter.receipt.v1\x00"
            + device_sha.encode("ascii")
            + b"\x00"
            + request_sha.encode("ascii")
        )
        fields: dict[str, str | int | bool] = {
            "request_id": cast("str", args["request_id"]),
            "request_sha256": request_sha,
            "approval_id": proposal.approval_id,
            "device_sha256": device_sha,
            "revision": revision,
            "sha256": core_sha,
            "parent_sha256": head.sha256,
            "origin": "HUMAN_SAFEBOX",
            "bundle_sha256": head.bundle_sha256,
            "content_sha256": proposal.content_sha256,
            "receipt_id": receipt_id,
        }
        seq = transaction.record(
            LedgerKind.CHARTER_APPROVED if approved else LedgerKind.CHARTER_REJECTED, fields
        )
        if approved:
            transaction.change(
                "INSERT INTO charter_core VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    revision,
                    proposal.core,
                    core_sha,
                    head.sha256,
                    proposal.approval_id,
                    device_sha,
                    now,
                    seq,
                    "HUMAN_SAFEBOX",
                    head.bundle_sha256,
                ),
            )
        if (
            transaction.change(
                "UPDATE charter_proposal SET state = ? WHERE approval_id = ? AND state = 'PENDING'",
                (action, proposal.approval_id),
            )
            != 1
        ):
            raise CharterError("CONFLICT")
        answer: dict[str, object] = {
            "type": "charter.receipt",
            "format": 1,
            "receipt_id": receipt_id,
            "request_id": args["request_id"],
            "approval_id": proposal.approval_id,
            "action": action,
            "revision": revision,
            "core_sha256": core_sha,
            "content_sha256": proposal.content_sha256,
            "ledger_seq": seq,
            "delivery": "PENDING",
        }
        text = _json(answer)
        transaction.change(
            "INSERT INTO charter_receipt VALUES (?, ?, ?, 'PENDING')",
            (receipt_id, args["request_id"], text),
        )
        transaction.change(
            "INSERT INTO charter_request VALUES (?, ?, ?, ?, ?, ?)",
            (args["request_id"], request_sha, device_sha, now, receipt_id, text),
        )
        return answer

    def pending_receipts(self) -> tuple[Mapping[str, object], ...]:
        """Durable metadata awaiting a real SI7 sender; no SMTP/sent claim or ACK API."""
        with self._transaction() as transaction:
            rows = transaction.rows(
                "SELECT r.request_sha256, r.device_sha256, r.response, r.receipt_id "
                "FROM charter_request AS r JOIN charter_receipt AS c "
                "ON c.receipt_id = r.receipt_id WHERE c.delivery = 'PENDING' ORDER BY c.rowid"
            )
            count = transaction.rows(
                "SELECT COUNT(*) FROM charter_receipt WHERE delivery = 'PENDING'"
            )
            if len(rows) != _integer(count[0][0]):
                raise CharterError
            return tuple(
                self._replay(transaction, row, _text(row[0], _HASH), _text(row[1], _HASH))
                for row in rows
            )


class CharterHistory(Protocol):
    def history(self) -> tuple[CharterRevision, ...]: ...


class CharterGet:
    """Core/portal read-only digest from the actual verified SafeBox history."""

    def __init__(self, store: CharterHistory | None) -> None:
        self._store = store

    def __call__(
        self, lease: AcceptedConnection, payload: Mapping[str, object]
    ) -> Mapping[str, object] | None:
        lease.require_verb("charter.get")
        if payload:
            return None
        if self._store is None:
            return {"refused": "CHARTER_UNAVAILABLE"}
        try:
            head = self._store.history()[-1]
        except (CharterError, IndexError):
            return {"refused": "CHARTER_UNAVAILABLE"}
        return {
            "type": "charter.digest",
            "format": 1,
            "revision": head.revision,
            "core_sha256": head.sha256,
        }
