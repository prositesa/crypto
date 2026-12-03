"""Pure E2 dispatch journal values, SC9.2 chain verification and EX18 replay.

The synchronous JournalSink is a storage PORT, not a storage implementation.
Only future trusted Guard/Sys composition assigns safety_exit; these data records
never grant a fallback or permission to send. No function reads time, files or DB.
Canonical request bytes contain no signing/credential or volatile signing fields.

An EJ digest covers the complete canonical row body (metadata plus payload),
preceded by the 32 decoded bytes of prev_hash. Genesis is 32 zero bytes. Metadata
is therefore tamper-evident too. E5's physical writer must use this exact codec;
fsync, allocation, locks, durable checkpoints and archival remain its obligations.
Replay describes recorded stages only: exchange queries establish execution,
fills/positions/protection. No replay result may authorize a resend (EX17/18).
"""

import hashlib
import re
from collections.abc import Iterable
from dataclasses import dataclass, fields, replace
from decimal import Decimal
from enum import Enum, StrEnum
from typing import Literal, Protocol, Self, cast

from trader_domain.canonical_json import (
    MAX_NESTING,
    CanonicalJsonError,
    canonical_bytes,
    loads_strict,
)
from trader_domain.contract_family import ContractFamily, ContractVenue
from trader_domain.exchange_models import OrderKind, Side
from trader_domain.exec_ids import OWN_CLIENT_ID_RE, DispatchKey, DispatchPurpose
from trader_domain.exec_machine import (
    AbsenceFacts,
    AlgoEngineEvidence,
    AlgoEvidence,
    AlgoEvidenceInput,
    AlgoPositionEvidence,
    Evidence,
    LocalEvidence,
    OrderEvidence,
    ReadObservation,
    TimerEvidence,
)
from trader_domain.guard_wire import GateOrigin, WireError, WriteRequest
from trader_domain.guard_wire import decode as decode_gate
from trader_domain.outcomes import ClassifiedOutcome, ClassifiedWriteOutcome
from trader_domain.risk_intent import RiskBook
from trader_domain.user_events import AlgoEvent, EventStamp, OrderEvent
from trader_domain.venue_models import (
    VenueAlgo,
    VenueFill,
    VenueOrder,
    VenuePosition,
    VenueResult,
    VenueScope,
)
from trader_domain.venues import InstrumentKey, venue_of

JournalSource = Literal["DB", "EMERGENCY", "VOLATILE"]
JournalEvidence = Evidence | AlgoEvidenceInput
GENESIS_HASH = "0" * 64
_HASH = re.compile(r"[0-9a-f]{64}")
_TOKEN = re.compile(r"[A-Za-z0-9_.:-]+")
_SECRET_FIELDS = frozenset(
    {
        "timestamp",
        "recvwindow",
        "signature",
        "apikey",
        "secret",
        "apisecret",
        "authorization",
        "authent",
        "password",
        "token",
        "listenkey",
        "xmbxapikey",
    }
)
_CONTROL_START = 32
_DELETE_CONTROL = 127
_HIGH_SURROGATE_START = 0xD800
_HIGH_SURROGATE_END = 0xDBFF
_LOW_SURROGATE_START = 0xDC00
_LOW_SURROGATE_END = 0xDFFF
_MERGE_FIELDS = frozenset({"ej_file", "ej_seq", "ej_row_hash", "original_ts_utc_ns"})


class JournalModelError(ValueError):
    """A fixed local refusal; no request/evidence text is echoed."""


class SinkFailureError(RuntimeError):
    """A backend cannot write; duplicate-key conflicts must NEVER become fallback."""


class JournalConflictError(JournalModelError):
    """A key, client id or immutable replay identity disagrees."""


def _uint(value: object) -> None:
    if type(value) is not int or value < 0:
        raise JournalModelError("JOURNAL_INVALID_INTEGER")


def _text(value: object) -> None:
    if (
        type(value) is not str
        or not value
        or any(ord(c) < _CONTROL_START or ord(c) == _DELETE_CONTROL for c in value)
    ):
        raise JournalModelError("JOURNAL_INVALID_TEXT")


def _hash(value: object) -> None:
    if type(value) is not str or _HASH.fullmatch(value) is None:
        raise JournalModelError("JOURNAL_INVALID_HASH")


def _key(key: DispatchKey) -> DispatchKey:
    if type(key) is not DispatchKey:
        raise JournalModelError("JOURNAL_INVALID_KEY")
    return DispatchKey(key.intent_id, key.purpose, key.attempt, key.slice)


def _key_data(key: DispatchKey) -> dict[str, object]:
    key = _key(key)
    return {
        "intent_id": key.intent_id,
        "purpose": key.purpose.value,
        "attempt": key.attempt,
        "slice": key.slice,
    }


def _mapping(value: object, names: set[str] | None = None) -> dict[str, object]:
    if type(value) is not dict or any(type(k) is not str for k in value):
        raise JournalModelError("JOURNAL_INVALID_OBJECT")
    row = cast("dict[str, object]", value)
    if names is not None and set(row) != names:
        raise JournalModelError("JOURNAL_INVALID_FIELDS")
    return row


def _decode_key(value: object) -> DispatchKey:
    row = _mapping(value, {"intent_id", "purpose", "attempt", "slice"})
    if type(row["intent_id"]) is not str or type(row["purpose"]) is not str:
        raise JournalModelError("JOURNAL_INVALID_KEY")
    _uint(row["attempt"])
    _uint(row["slice"])
    return DispatchKey(
        row["intent_id"],
        DispatchPurpose(row["purpose"]),
        cast("int", row["attempt"]),
        cast("int", row["slice"]),
    )


def _safe(value: object) -> None:
    if isinstance(value, dict):
        for key, item in value.items():
            if type(key) is not str or re.sub(r"[^a-z0-9]", "", key.casefold()) in _SECRET_FIELDS:
                raise JournalModelError("JOURNAL_SENSITIVE_FIELD")
            _safe(item)
    elif isinstance(value, list):
        for item in value:
            _safe(item)


def _payload(data: bytes) -> dict[str, object]:
    if type(data) is not bytes:
        raise JournalModelError("JOURNAL_INVALID_PAYLOAD")
    try:
        row = _mapping(loads_strict(data))
        _safe(row)
        if canonical_bytes(row) != data:
            raise JournalModelError("JOURNAL_NONCANONICAL")
    except CanonicalJsonError:
        raise JournalModelError("JOURNAL_INVALID_PAYLOAD") from None
    return row


def _client_id(value: object, book: RiskBook, attempt: int) -> None:
    if value is not None and (
        type(value) is not str
        or OWN_CLIENT_ID_RE.fullmatch(value) is None
        or value[3] != book.value[0]
        or value[4:6] != f"{attempt:02d}"
    ):
        raise JournalModelError("JOURNAL_INVALID_CLIENT_ID")


def _flags(reduce_only: object, safety_exit: object) -> None:
    if type(reduce_only) is not bool or type(safety_exit) is not bool:
        raise JournalModelError("JOURNAL_INVALID_FLAG")


def _source(origin: object, source: object) -> None:
    if (
        type(origin) is not GateOrigin
        or type(source) is not str
        or source not in {"DB", "EMERGENCY", "VOLATILE"}
    ):
        raise JournalModelError("JOURNAL_INVALID_SOURCE")


def _request_binding(
    data: bytes, scope: VenueScope, key: DispatchKey, client_id: str | None
) -> None:
    _payload(data)
    try:
        request = decode_gate(WriteRequest, data)
    except WireError:
        raise JournalModelError("JOURNAL_INVALID_REQUEST") from None
    if (
        request.venue is not scope.venue_id
        or request.segment != scope.segment.value
        or (request.intent_id is not None and request.intent_id != key.intent_id)
        or (client_id is not None and request.client_id != client_id)
    ):
        raise JournalModelError("JOURNAL_REQUEST_BINDING_MISMATCH")


@dataclass(frozen=True, slots=True)
class DispatchRecord:
    """Immutable dispatch metadata, never a replacement request or send authority.

    client_id is the new placement id; a cancel/amend target stays in the request.
    sign_ts_ms may be None until the gate returns its actual SENT signing time.
    tx2_boot_id and horizon are explicitly supplied by the trusted native owner.
    """

    key: DispatchKey
    scope: VenueScope
    instrument: InstrumentKey
    family: ContractFamily
    kind: OrderKind | None
    client_id: str | None
    canonical_request: bytes
    request_hash: str
    side: Side | None
    quantity: Decimal | None
    reduce_only: bool
    origin: GateOrigin
    trade_id: str | None
    safety_exit: bool
    journal_source: JournalSource
    recv_window_ms: int
    horizon_local_ns: int
    gate_request_sha256: str
    tx2_boot_id: str
    sign_ts_ms: int | None

    def __post_init__(self) -> None:
        object.__setattr__(self, "key", _key(self.key))
        if type(self.scope) is not VenueScope or type(self.instrument) is not InstrumentKey:
            raise JournalModelError("JOURNAL_INVALID_SCOPE")
        own_scope = VenueScope.model_validate(self.scope, strict=True)
        if (
            own_scope.segment is not self.instrument.segment
            or type(self.family) is not ContractFamily
        ):
            raise JournalModelError("JOURNAL_INVALID_SCOPE")
        object.__setattr__(self, "scope", own_scope)
        object.__setattr__(
            self, "instrument", InstrumentKey(self.instrument.segment, self.instrument.symbol)
        )
        if self.kind is not None and type(self.kind) is not OrderKind:
            raise JournalModelError("JOURNAL_INVALID_KIND")
        _client_id(self.client_id, self.scope.book, self.key.attempt)
        _request_binding(self.canonical_request, self.scope, self.key, self.client_id)
        _hash(self.request_hash)
        _hash(self.gate_request_sha256)
        if hashlib.sha256(self.canonical_request).hexdigest() != self.request_hash:
            raise JournalModelError("JOURNAL_REQUEST_HASH_MISMATCH")
        if self.side is not None and (type(self.side) is not Side or self.side is Side.UNKNOWN):
            raise JournalModelError("JOURNAL_INVALID_SIDE")
        if self.quantity is not None and (
            type(self.quantity) is not Decimal or not self.quantity.is_finite() or self.quantity < 0
        ):
            raise JournalModelError("JOURNAL_INVALID_QUANTITY")
        _flags(self.reduce_only, self.safety_exit)
        _source(self.origin, self.journal_source)
        _uint(self.recv_window_ms)
        _uint(self.horizon_local_ns)
        if self.recv_window_ms == 0:
            raise JournalModelError("JOURNAL_INVALID_WINDOW")
        if self.sign_ts_ms is not None:
            _uint(self.sign_ts_ms)
        _text(self.tx2_boot_id)
        if self.trade_id is not None:
            _text(self.trade_id)

    def body(self) -> dict[str, object]:
        """Snapshot the native values as canonical data, with no ambient state."""
        checked = replace(self)
        return {
            "key": _key_data(checked.key),
            "book": checked.scope.book.value,
            "venue_id": checked.scope.venue_id.value,
            "segment": checked.scope.segment.value,
            "symbol": checked.instrument.symbol,
            "family": checked.family.value,
            "kind": None if checked.kind is None else checked.kind.value,
            "client_id": checked.client_id,
            "request": _payload(checked.canonical_request),
            "request_hash": checked.request_hash,
            "side": None if checked.side is None else checked.side.value,
            "quantity": None if checked.quantity is None else str(checked.quantity),
            "reduce_only": checked.reduce_only,
            "origin": checked.origin.value,
            "trade_id": checked.trade_id,
            "safety_exit": checked.safety_exit,
            "journal_source": checked.journal_source,
            "recv_window_ms": checked.recv_window_ms,
            "horizon_local_ns": checked.horizon_local_ns,
            "gate_request_sha256": checked.gate_request_sha256,
            "tx2_boot_id": checked.tx2_boot_id,
            "sign_ts_ms": checked.sign_ts_ms,
        }

    @classmethod
    def from_body(cls, value: object) -> Self:
        """Strict read-back of this model, not an adapter/native-state parser."""
        row = _mapping(
            value,
            {field.name for field in fields(cls)} - {"scope", "instrument", "canonical_request"}
            | {"book", "venue_id", "segment", "symbol", "request"},
        )
        # Enum constructors do not coerce raw scalar types; all canonical strings are explicit.
        for name in (
            "book",
            "venue_id",
            "segment",
            "symbol",
            "family",
            "origin",
            "request_hash",
            "gate_request_sha256",
            "tx2_boot_id",
            "journal_source",
        ):
            _text(row[name])
        segment = ContractVenue(cast("str", row["segment"]))
        own_scope = VenueScope(
            book=RiskBook(cast("str", row["book"])), venue_id=venue_of(segment), segment=segment
        )
        if row["venue_id"] != own_scope.venue_id.value:
            raise JournalModelError("JOURNAL_INVALID_SCOPE")
        for name in ("kind", "client_id", "side", "trade_id"):
            if row[name] is not None:
                _text(row[name])
        number = row["quantity"]
        if number is not None and type(number) is not str:
            raise JournalModelError("JOURNAL_INVALID_QUANTITY")
        return cls(
            _decode_key(row["key"]),
            own_scope,
            InstrumentKey(segment, cast("str", row["symbol"])),
            ContractFamily(cast("str", row["family"])),
            None if row["kind"] is None else OrderKind(cast("str", row["kind"])),
            cast("str | None", row["client_id"]),
            canonical_bytes(row["request"]),
            cast("str", row["request_hash"]),
            None if row["side"] is None else Side(cast("str", row["side"])),
            None if number is None else Decimal(number),
            cast("bool", row["reduce_only"]),
            GateOrigin(cast("str", row["origin"])),
            cast("str | None", row["trade_id"]),
            cast("bool", row["safety_exit"]),
            cast("JournalSource", row["journal_source"]),
            cast("int", row["recv_window_ms"]),
            cast("int", row["horizon_local_ns"]),
            cast("str", row["gate_request_sha256"]),
            cast("str", row["tx2_boot_id"]),
            cast("int | None", row["sign_ts_ms"]),
        )


class JournalSink(Protocol):
    """EX15: reserve/mark_sent return only after their owner committed durability.

    This Protocol proves no fsync. E4/E5 owners must pass the same contract suite
    plus their actual crash/fsync tests. note is the best-effort evidence trail.
    """

    name: JournalSource

    def reserve(self, rec: DispatchRecord) -> None: ...
    def mark_sent(self, key: DispatchKey) -> None: ...
    def note(self, key: DispatchKey, ev: JournalEvidence) -> None: ...
    def load_keys(self) -> Iterable[DispatchKey]: ...


class EjKind(StrEnum):
    INTENT = "INTENT"
    DISPATCH = "DISPATCH"
    OUTCOME = "OUTCOME"
    STEP = "STEP"
    STATE = "STATE"


def _identity_tree(value: InstrumentKey | DispatchKey) -> object:
    if type(value) is InstrumentKey:
        return {"segment": value.segment.value, "symbol": value.symbol}
    if type(value) is DispatchKey:
        return _key_data(value)
    raise JournalModelError("JOURNAL_INVALID_EVIDENCE")


def _tree(value: object, depth: int = 0) -> object:
    """Canonicalize existing domain evidence without importing its validator library."""
    if depth > MAX_NESTING:
        raise JournalModelError("JOURNAL_EVIDENCE_DEPTH")
    if value is None or type(value) in {bool, int, str, Decimal}:
        return value
    if isinstance(value, Enum):
        return _tree(value.value, depth + 1)
    if isinstance(value, InstrumentKey | DispatchKey):
        return _identity_tree(value)
    if isinstance(
        value,
        VenueScope
        | VenueOrder
        | VenuePosition
        | VenueFill
        | EventStamp
        | OrderEvent
        | AlgoEvent
        | VenueAlgo
        | LocalEvidence
        | OrderEvidence
        | AlgoEvidence
        | AlgoEngineEvidence
        | AlgoPositionEvidence
        | AbsenceFacts
        | TimerEvidence
        | ReadObservation
        | ClassifiedOutcome
        | ClassifiedWriteOutcome
        | VenueResult,
    ):
        return _record_tree(value, depth)
    if isinstance(value, tuple | list):
        return [_tree(item, depth + 1) for item in value]
    if type(value) is dict:
        return {key: _tree(item, depth + 1) for key, item in _mapping(value).items()}
    raise JournalModelError("JOURNAL_INVALID_EVIDENCE")


def _record_tree(
    value: VenueScope
    | VenueOrder
    | VenuePosition
    | VenueFill
    | EventStamp
    | OrderEvent
    | AlgoEvent
    | VenueAlgo
    | LocalEvidence
    | OrderEvidence
    | AlgoEvidence
    | AlgoEngineEvidence
    | AlgoPositionEvidence
    | AbsenceFacts
    | TimerEvidence
    | ReadObservation[object]
    | ClassifiedOutcome
    | ClassifiedWriteOutcome
    | VenueResult[object],
    depth: int,
) -> object:
    if isinstance(
        value,
        VenueScope
        | VenueOrder
        | VenueAlgo
        | VenuePosition
        | VenueFill
        | EventStamp
        | OrderEvent
        | AlgoEvent,
    ):
        checked = type(value).model_validate(value, strict=True)
        return {
            name: _tree(getattr(checked, name), depth + 1) for name in type(checked).model_fields
        }
    return {
        field.name: _tree(getattr(value, field.name), depth + 1)
        for field in fields(value)
        if not (
            isinstance(value, VenueResult)
            and field.name in {"liquidation_status", "clock_receipts"}
        )
    }


def note_payload(key: DispatchKey, ev: JournalEvidence) -> bytes:
    if type(ev) not in {
        LocalEvidence,
        OrderEvidence,
        AlgoEvidence,
        AlgoEngineEvidence,
        AlgoPositionEvidence,
        AbsenceFacts,
        TimerEvidence,
    }:
        raise JournalModelError("JOURNAL_INVALID_EVIDENCE")
    return canonical_bytes({"key": _key_data(key), "evidence": _tree(ev)})


@dataclass(frozen=True, slots=True)
class EjRow:
    ej_seq: int
    ts_utc_ns: int
    kind: EjKind
    actor: str
    ref: str
    payload: bytes
    prev_hash: str
    row_hash: str

    def __post_init__(self) -> None:
        _uint(self.ej_seq)
        _uint(self.ts_utc_ns)
        if self.ej_seq == 0 or type(self.kind) is not EjKind:
            raise JournalModelError("JOURNAL_INVALID_ROW")
        _text(self.actor)
        _text(self.ref)
        _payload(self.payload)
        _hash(self.prev_hash)
        _hash(self.row_hash)

    def body(self) -> dict[str, object]:
        self.__post_init__()
        return {
            "ej_seq": self.ej_seq,
            "ts_utc_ns": self.ts_utc_ns,
            "kind": self.kind.value,
            "actor": self.actor,
            "ref": self.ref,
            "payload": _payload(self.payload),
        }

    def encode(self) -> bytes:
        return canonical_bytes(
            {**self.body(), "prev_hash": self.prev_hash, "row_hash": self.row_hash}
        )

    @classmethod
    def seal(
        cls,
        *,
        ej_seq: int,
        ts_utc_ns: int,
        kind: EjKind,
        actor: str,
        ref: str,
        payload: bytes,
        prev_hash: str,
    ) -> Self:
        provisional = cls(ej_seq, ts_utc_ns, kind, actor, ref, payload, prev_hash, GENESIS_HASH)
        digest = hashlib.sha256(
            bytes.fromhex(prev_hash) + canonical_bytes(provisional.body())
        ).hexdigest()
        return replace(provisional, row_hash=digest)

    @classmethod
    def decode(cls, data: bytes) -> Self:
        row = _mapping(
            loads_strict(data),
            {"ej_seq", "ts_utc_ns", "kind", "actor", "ref", "payload", "prev_hash", "row_hash"},
        )
        _text(row["kind"])
        result = cls(
            cast("int", row["ej_seq"]),
            cast("int", row["ts_utc_ns"]),
            EjKind(cast("str", row["kind"])),
            cast("str", row["actor"]),
            cast("str", row["ref"]),
            canonical_bytes(row["payload"]),
            cast("str", row["prev_hash"]),
            cast("str", row["row_hash"]),
        )
        if result.encode() != data:
            raise JournalModelError("JOURNAL_NONCANONICAL")
        return result


def record_payload(record: DispatchRecord) -> bytes:
    return canonical_bytes({"key": _key_data(record.key), "record": record.body()})


@dataclass(frozen=True, slots=True)
class EjVerification:
    rows: tuple[EjRow, ...]
    readable_keys: frozenset[DispatchKey]
    readable_client_ids: frozenset[str]
    verified: bool
    torn_tail: bool
    problems: tuple[str, ...]


def _own_client_ids(value: object) -> set[str]:
    if type(value) is str and OWN_CLIENT_ID_RE.fullmatch(value) is not None:
        return {value}
    return set()


def _snapshot_client_ids(value: object) -> set[str]:
    found: set[str] = set()
    rows = value if type(value) is list else [value]
    for row in rows:
        if type(row) is dict:
            found.update(_own_client_ids(row.get("client_id")))
    return found


def _result_client_ids(value: object) -> set[str]:
    if type(value) is dict:
        return _snapshot_client_ids(value.get("snapshot"))
    return set()


def _observation_client_ids(value: object) -> set[str]:
    if type(value) is dict:
        return _own_client_ids(value.get("client_id")) | _result_client_ids(value.get("result"))
    return set()


def _structured_note_client_ids(value: object) -> set[str]:
    """EX17: native identity fields, never arbitrary text or a key-derived guess."""
    if type(value) is not dict:
        return set()
    found = _own_client_ids(value.get("client_id"))
    event = value.get("event")
    if type(event) is dict:
        found.update(_own_client_ids(event.get("client_id")))
        found.update(_own_client_ids(event.get("client_algo_id")))
    found.update(_result_client_ids(value.get("result")))
    for field in (
        "observation",
        "position",
        "cover_fills",
        "not_found_first",
        "not_found_second",
        "open_orders",
        "all_orders",
        "trades",
    ):
        found.update(_observation_client_ids(value.get(field)))
    return found


def _readable_identities(data: bytes) -> tuple[set[DispatchKey], set[str]]:
    keys: set[DispatchKey] = set()
    clients: set[str] = set()
    try:
        payload = _mapping(_mapping(loads_strict(data))["payload"])
    except (ValueError, KeyError, TypeError, AttributeError):
        return keys, clients
    values = [payload.get("key")]
    client_values = [payload.get("client_id")]
    clients.update(_structured_note_client_ids(payload.get("evidence")))
    record = payload.get("record")
    if type(record) is dict:
        values.append(record.get("key"))
        client_values.append(record.get("client_id"))
    for value in values:
        try:
            keys.add(_decode_key(value))
        except (ValueError, KeyError, TypeError, AttributeError):
            continue
    for value in client_values:
        if type(value) is str and OWN_CLIENT_ID_RE.fullmatch(value) is not None:
            clients.add(value)
    return keys, clients


class _PrefixEndError(ValueError):
    """A valid canonical JSON prefix needs more bytes."""


class _PrefixInvalidError(ValueError):
    """Already-seen bytes cannot belong to a canonical JSON value."""


class _CanonicalPrefix:
    """Bounded JSON prefix grammar, independent of decoder error wording.

    Actual canonical bytes are ASCII without insignificant whitespace, fractions
    or exponents. Complete string tokens are checked by the same canonical format;
    incomplete tokens are admitted only while a valid continuation remains.
    """

    def __init__(self, text: str) -> None:
        self.text = text
        self.offset = 0

    def _take(self) -> str:
        if self.offset == len(self.text):
            raise _PrefixEndError
        char = self.text[self.offset]
        self.offset += 1
        return char

    def _peek(self) -> str:
        if self.offset == len(self.text):
            raise _PrefixEndError
        return self.text[self.offset]

    def _expect(self, expected: str) -> None:
        if self._take() != expected:
            raise _PrefixInvalidError

    def value(self, depth: int) -> None:
        if depth > MAX_NESTING:
            raise _PrefixInvalidError
        char = self._peek()
        if char == "{":
            self._object(depth)
        elif char == "[":
            self._array(depth)
        elif char == '"':
            self._string()
        elif char in "-0123456789":
            self._integer()
        elif char == "t":
            self._literal("true")
        elif char == "f":
            self._literal("false")
        elif char == "n":
            self._literal("null")
        else:
            raise _PrefixInvalidError

    def _literal(self, token: str) -> None:
        for expected in token:
            self._expect(expected)

    def _integer(self) -> None:
        negative = self._peek() == "-"
        if negative:
            self._take()
        first = self._take()
        if first == "0":
            if negative:  # Canonical integer zero is 0, never -0.
                raise _PrefixInvalidError
            return
        if first not in "123456789":
            raise _PrefixInvalidError
        while self.offset < len(self.text) and self.text[self.offset] in "0123456789":
            self.offset += 1

    def _hex_unit(self) -> int:
        digits = ""
        for _ in range(4):
            char = self._take()
            if char not in "0123456789abcdef":
                raise _PrefixInvalidError
            digits += char
        return int(digits, 16)

    def _unicode(self) -> None:
        codepoint = self._hex_unit()
        if _HIGH_SURROGATE_START <= codepoint <= _HIGH_SURROGATE_END:
            self._expect("\\")
            self._expect("u")
            low = self._hex_unit()
            if not _LOW_SURROGATE_START <= low <= _LOW_SURROGATE_END:
                raise _PrefixInvalidError
        elif (
            _LOW_SURROGATE_START <= codepoint <= _LOW_SURROGATE_END
            or _CONTROL_START <= codepoint < _DELETE_CONTROL
            or codepoint in {8, 9, 10, 12, 13}
        ):  # Native JSON uses the short escapes.
            raise _PrefixInvalidError

    def _string(self) -> str:
        start = self.offset
        self._expect('"')
        while True:
            char = self._take()
            if char == '"':
                token = self.text[start : self.offset].encode("utf-8")
                try:
                    value = loads_strict(token)
                    if type(value) is not str or canonical_bytes(value) != token:
                        raise _PrefixInvalidError
                except CanonicalJsonError:
                    raise _PrefixInvalidError from None
                return value
            if char == "\\":
                escape = self._take()
                if escape == "u":
                    self._unicode()
                elif escape not in '"\\bfnrt':
                    raise _PrefixInvalidError
            elif ord(char) < _CONTROL_START or ord(char) >= _DELETE_CONTROL:
                raise _PrefixInvalidError

    def _object(self, depth: int) -> None:
        self._expect("{")
        if self._peek() == "}":
            self._take()
            return
        previous: str | None = None
        while True:
            key = self._string()
            if previous is not None and key <= previous:
                raise _PrefixInvalidError
            previous = key
            self._expect(":")
            self.value(depth + 1)
            delimiter = self._take()
            if delimiter == "}":
                return
            if delimiter != ",":
                raise _PrefixInvalidError

    def _array(self, depth: int) -> None:
        self._expect("[")
        if self._peek() == "]":
            self._take()
            return
        while True:
            self.value(depth + 1)
            delimiter = self._take()
            if delimiter == "]":
                return
            if delimiter != ",":
                raise _PrefixInvalidError


def _incomplete_json(raw: bytes) -> bool:
    try:
        parser = _CanonicalPrefix(raw.decode("utf-8"))
        parser.value(0)
    except _PrefixEndError:
        return True
    except (UnicodeError, _PrefixInvalidError):
        return False
    # A complete value, even one with a bad row schema, is never a torn append.
    return False


def ej_chain_verify(data: bytes) -> EjVerification:
    """Read every complete row, even after a break; only an incomplete final tail is dropped.

    A zero-filled spare tail is accepted only when ALL bytes after its first zero
    are zero. A parseable but wrong hash/sequence is always a break, never a tail.
    Caller E5 owns physical bounded reads; this function performs no I/O or repair.
    """
    if type(data) is not bytes:
        raise JournalModelError("JOURNAL_INVALID_BYTES")
    rows: list[EjRow] = []
    keys: set[DispatchKey] = set()
    clients: set[str] = set()
    problems: list[str] = []
    torn = False
    if b"\x00" in data:
        first = data.index(b"\x00")
        if any(data[first:]):
            problems.append("EJ_NONZERO_AFTER_SPARE_TAIL")
            data = b"\n".join(part for part in data.split(b"\x00") if part)
        else:
            data = data[:first]
    lines = data.splitlines(keepends=True)
    previous = GENESIS_HASH
    sequence = 1
    for index, line in enumerate(lines):
        raw = line.removesuffix(b"\n")
        row_keys, row_clients = _readable_identities(raw)
        keys.update(row_keys)
        clients.update(row_clients)
        try:
            row = EjRow.decode(raw)
        except (ValueError, TypeError, KeyError, AttributeError):
            # Only syntactically incomplete final JSON without a line terminator
            # can be a torn append. Complete invalid JSON/rows remain a break.
            if (
                index == len(lines) - 1
                and not line.endswith(b"\n")
                and raw.lstrip().startswith(b"{")
                and _incomplete_json(raw)
            ):
                torn = True
                continue
            problems.append("EJ_INVALID_ROW")
            continue
        rows.append(row)
        if row.kind in {EjKind.INTENT, EjKind.DISPATCH}:
            try:
                payload = _payload(row.payload)
                record = DispatchRecord.from_body(payload["record"])
                if _decode_key(payload["key"]) != record.key:
                    raise JournalConflictError("EJ_DISPATCH_CONFLICT")
            except (ValueError, KeyError, TypeError, AttributeError):
                problems.append("EJ_INVALID_DISPATCH_PAYLOAD")
        digest = hashlib.sha256(
            bytes.fromhex(row.prev_hash) + canonical_bytes(row.body())
        ).hexdigest()
        if row.ej_seq != sequence or row.prev_hash != previous or row.row_hash != digest:
            problems.append("EJ_CHAIN_BREAK")
        sequence = row.ej_seq + 1
        previous = row.row_hash
    return EjVerification(
        tuple(rows), frozenset(keys), frozenset(clients), not problems, torn, tuple(problems)
    )


@dataclass(frozen=True, slots=True)
class EjReplayRow:
    """Data for a future Audit transaction; timestamps are explicit, not clock reads."""

    ej_file: str
    ej_seq: int
    ts_utc_ns: int
    original_ts_utc_ns: int
    ej_row_hash: str
    verified: bool
    payload: bytes

    def __post_init__(self) -> None:
        _text(self.ej_file)
        _uint(self.ej_seq)
        _uint(self.ts_utc_ns)
        _uint(self.original_ts_utc_ns)
        _hash(self.ej_row_hash)
        if self.ej_seq == 0 or type(self.verified) is not bool:
            raise JournalModelError("JOURNAL_INVALID_MERGE")
        payload = _payload(self.payload)
        if (
            payload.get("ej_file"),
            payload.get("ej_seq"),
            payload.get("ej_row_hash"),
            payload.get("original_ts_utc_ns"),
        ) != (self.ej_file, self.ej_seq, self.ej_row_hash, self.original_ts_utc_ns):
            raise JournalModelError("JOURNAL_INVALID_MERGE")

    @property
    def kind(self) -> Literal["EJ_REPLAY"]:
        return "EJ_REPLAY"


def ej_merge(
    ej_file: str, data: bytes, existing: tuple[EjReplayRow, ...], *, merge_ts_utc_ns: int
) -> tuple[EjReplayRow, ...]:
    """Idempotent on (file,seq), including already-written ordinary audit rows.

    Immutable-identity disagreement is a conflict, not an overwrite or duplicate.
    Existing verified flags describe their earlier merge; a newly broken file is
    still signalled by ej_chain_verify and every new replay row is UNVERIFIED.
    """
    _text(ej_file)
    if _TOKEN.fullmatch(ej_file) is None or "/" in ej_file or ".." in ej_file:
        raise JournalModelError("JOURNAL_INVALID_FILE_ID")
    _uint(merge_ts_utc_ns)
    if type(existing) is not tuple or any(type(row) is not EjReplayRow for row in existing):
        raise JournalModelError("JOURNAL_INVALID_MERGE")
    by_id: dict[tuple[str, int], EjReplayRow] = {}
    last_time = 0
    for entry in existing:
        entry.__post_init__()
        identity = (entry.ej_file, entry.ej_seq)
        if identity in by_id:
            raise JournalConflictError("JOURNAL_DUPLICATE_REPLAY_ID")
        by_id[identity] = entry
        _uint(entry.ts_utc_ns)
        last_time = max(last_time, entry.ts_utc_ns)
    if merge_ts_utc_ns < last_time:
        raise JournalModelError("JOURNAL_MERGE_TIME_REGRESSION")
    checked = ej_chain_verify(data)
    for row in sorted(checked.rows, key=lambda item: item.ej_seq):
        payload = _payload(row.payload)
        if set(payload) & _MERGE_FIELDS:
            raise JournalConflictError("JOURNAL_RESERVED_REPLAY_FIELDS")
        enriched = canonical_bytes(
            {
                **payload,
                "ej_file": ej_file,
                "ej_seq": row.ej_seq,
                "ej_row_hash": row.row_hash,
                "original_ts_utc_ns": row.ts_utc_ns,
            }
        )
        identity = (ej_file, row.ej_seq)
        old = by_id.get(identity)
        if old is not None:
            if old.payload != enriched or old.ej_row_hash != row.row_hash:
                raise JournalConflictError("JOURNAL_REPLAY_ID_CONFLICT")
            continue
        by_id[identity] = EjReplayRow(
            ej_file,
            row.ej_seq,
            merge_ts_utc_ns,
            row.ts_utc_ns,
            row.row_hash,
            checked.verified,
            enriched,
        )
    return tuple(by_id.values())


@dataclass(frozen=True, slots=True)
class ReplayDispatch:
    key: DispatchKey
    record: DispatchRecord | None
    marked_sent: bool
    notes: tuple[bytes, ...]
    sources: frozenset[JournalSource]


@dataclass(frozen=True, slots=True)
class JournalReplay:
    dispatches: tuple[ReplayDispatch, ...]
    keys: frozenset[DispatchKey]
    client_ids: frozenset[str]
    halted: bool
    problems: tuple[str, ...]


def _same_record(left: DispatchRecord, right: DispatchRecord) -> bool:
    a, b = left.body(), right.body()
    a.pop("journal_source")
    b.pop("journal_source")
    return a == b


def _install_replay(
    rec: DispatchRecord,
    items: dict[DispatchKey, ReplayDispatch],
    clients: dict[str, DispatchKey],
    problems: list[str],
) -> None:
    rec = DispatchRecord.from_body(rec.body())
    previous = items.get(rec.key)
    if (
        previous is not None
        and previous.record is not None
        and not _same_record(previous.record, rec)
    ):
        problems.append("EJ_DISPATCH_CONFLICT")
        return
    if rec.client_id is not None and rec.client_id in clients and clients[rec.client_id] != rec.key:
        problems.append("EJ_CLIENT_ID_CONFLICT")
    if rec.client_id is not None:
        clients[rec.client_id] = rec.key
    items[rec.key] = ReplayDispatch(
        rec.key,
        rec if previous is None else previous.record or rec,
        False if previous is None else previous.marked_sent,
        () if previous is None else previous.notes,
        frozenset({rec.journal_source}) | (frozenset() if previous is None else previous.sources),
    )


def ej_replay(data: bytes, existing: tuple[DispatchRecord, ...] = ()) -> JournalReplay:
    """Coalesce late DB commits with EJ stages. Never replay sends or native state.

    RESERVED versus MARK_SENT is recorded, not guessed. Whether a complete CREATED
    row is NOT_SENT (N7) or must be queried (EX18/broken source) belongs to recovery.
    Every readable key remains fenced even if its chain or payload is malformed.
    """
    checked = ej_chain_verify(data)
    items: dict[DispatchKey, ReplayDispatch] = {}
    clients: dict[str, DispatchKey] = {}
    problems = list(checked.problems)

    for rec in existing:
        _install_replay(rec, items, clients, problems)
    for row in checked.rows:
        try:
            payload = _payload(row.payload)
            if "key" not in payload and row.kind not in {EjKind.INTENT, EjKind.DISPATCH}:
                continue
            key = _decode_key(payload["key"])
            if row.kind in {EjKind.INTENT, EjKind.DISPATCH}:
                rec = DispatchRecord.from_body(payload["record"])
                if rec.key != key:
                    raise JournalConflictError("EJ_DISPATCH_CONFLICT")
                _install_replay(rec, items, clients, problems)
            previous = items.get(
                key,
                ReplayDispatch(
                    key=key, record=None, marked_sent=False, notes=(), sources=frozenset()
                ),
            )
            if row.kind is EjKind.DISPATCH:
                previous = replace(previous, marked_sent=True)
            elif row.kind in {EjKind.OUTCOME, EjKind.STEP, EjKind.STATE}:
                previous = replace(previous, notes=(*previous.notes, row.payload))
            items[key] = previous
        except (ValueError, TypeError, KeyError, AttributeError):
            problems.append("EJ_INVALID_DISPATCH_PAYLOAD")
    keys = checked.readable_keys | frozenset(items)
    return JournalReplay(
        tuple(items.values()),
        keys,
        frozenset(clients) | checked.readable_client_ids,
        bool(problems),
        tuple(problems),
    )
