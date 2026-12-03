"""Strict core.sock admin schemas (P5 PLAN 4.3 as amended by AMENDMENT 5, task E17); pure L0.

The ADMIN half of AR-R-01-IND: the schemas ctl and the dashboard share with core's AdminApi. The
framing is health_wire's (a four-byte big-endian size, then canonical JSON); the L8 read verbs
health, market.snapshot and market.subscribe stay in health_wire and keep their own replies.

``VERB_RULES`` is the pinned Phase 5 list: each verb's kind, its SO_PEERCRED peers and its
confirmation. The trader uid 1000 is never a peer (C-15). AMENDMENT 5 removed live.go (the GO
LIVE press happens on the safe-box page) and moves limits.set of the P4 AMENDMENT 8 M1 keys and
risk.resume of HUMAN-only trips to that page; core's AdminApi refuses them with
``EDIT_ON_SAFE_BOX_PAGE``. No verb exists for margin type, leverage, position or asset mode,
transfers, credentials, configuration other than limits, or any AI path; no verb returns secret
material, a signature, signed bytes or a listenKey (AMENDMENT 5 section 8). The MV22 venue.*
verbs join this table with MV22. Phase 17 FN0 pins its own verbs at the end of this module
(``PORTAL_VERB_SPECS``, P17 PLAN 4.4), among them the portal's settings.set, and the strict
request and reply schemas of the verbs whose payload the plan fixes (``PortalRequest``,
``PortalReply`` and their own codecs). They are not in ``VERB_RULES``, ``decode_request``
refuses every one of them, and core.sock serves none of them until its handler task lands.

Read replies carry ``rows``: each row an ordered tuple of (field, value) pairs whose values are
closed scalars (text, integer, boolean or null; decimals travel as text). AdminApi maps the
engine's ExecutionReport, the ReconReport and the risk and authority states onto them; a raw
venue code or text never reaches a row (M5-84: ``code`` fields hold RiskCode names only).
"""

import re
from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType
from typing import Annotated, Final, Literal, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    TypeAdapter,
    ValidationError,
    field_validator,
    model_validator,
)

from trader_domain.candles import Timeframe
from trader_domain.canonical_json import CanonicalJsonError, canonical_bytes, loads_strict
from trader_domain.health_wire import FRAME_HEADER_BYTES, MAX_FRAME_BYTES, WireError, frame_length
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_intent import ReferenceSymbol, RiskBook
from trader_domain.risk_state import TripKind
from trader_domain.venues import VenueId

ROOT_UID: Final = 0
PORTAL_UID: Final = 1002
DEPLOY_UID: Final = 1003
TRADER_UID: Final = 1000
"""Never a core.sock peer (C-15)."""
MAX_ROWS: Final = 500
MAX_FIELDS: Final = 64
MAX_TEXT: Final = 512
REASON_MIN: Final = 8
REASON_MAX: Final = 280


class VerbKind(StrEnum):
    READ = "READ"
    REDUCING = "REDUCING"
    AUTHORITY = "AUTHORITY"


class Confirmation(StrEnum):
    """What the caller shows before the effect (4.3 Confirmation column)."""

    NONE = "NONE"
    ONE_CLICK = "ONE_CLICK"
    ONE_CONFIRMATION = "ONE_CONFIRMATION"
    TYPED_REASON = "TYPED_REASON"
    TYPED_CONFIRMATION = "TYPED_CONFIRMATION"


class AdminVerb(StrEnum):
    ACCOUNT_SNAPSHOT = "account.snapshot"
    ACCOUNT_SUBSCRIBE = "account.subscribe"
    ORDERS_LIST = "orders.list"
    FILLS_LIST = "fills.list"
    PROTECTION_STATUS = "protection.status"
    RECON_REPORT = "recon.report"
    JOURNAL_TAIL = "journal.tail"
    LIVE_STATUS = "live.status"
    RISK_STATUS = "risk.status"
    SAFEBOX_STATUS = "safebox.status"
    LIVE_STOP = "live.stop"
    EMERGENCY_STOP = "emergency.stop"
    EMERGENCY_CLOSE_ALL = "emergency.close_all"
    EMERGENCY_CANCEL_ENTRIES = "emergency.cancel_entries"
    RISK_RESUME = "risk.resume"
    LIMITS_SET = "limits.set"
    RECON_RESOLVE = "recon.resolve"
    RELEASE_SCHEMAS = "release.schemas"


@dataclass(frozen=True, slots=True)
class VerbRule:
    kind: VerbKind
    peers: frozenset[int]
    confirmation: Confirmation


_HUMAN: Final = frozenset({ROOT_UID, PORTAL_UID})
_WITH_DEPLOY: Final = frozenset({ROOT_UID, PORTAL_UID, DEPLOY_UID})
_READ: Final = VerbRule(VerbKind.READ, _HUMAN, Confirmation.NONE)
_RELEASE_READ: Final = VerbRule(VerbKind.READ, frozenset({ROOT_UID}), Confirmation.NONE)

VERB_RULES: Final = MappingProxyType(
    {
        AdminVerb.RELEASE_SCHEMAS: _RELEASE_READ,
        AdminVerb.ACCOUNT_SNAPSHOT: _READ,
        AdminVerb.ACCOUNT_SUBSCRIBE: _READ,
        AdminVerb.ORDERS_LIST: _READ,
        AdminVerb.FILLS_LIST: _READ,
        AdminVerb.PROTECTION_STATUS: _READ,
        AdminVerb.RECON_REPORT: _READ,
        AdminVerb.JOURNAL_TAIL: _READ,
        AdminVerb.LIVE_STATUS: _READ,
        AdminVerb.RISK_STATUS: _READ,
        AdminVerb.SAFEBOX_STATUS: _READ,
        AdminVerb.LIVE_STOP: VerbRule(VerbKind.REDUCING, _WITH_DEPLOY, Confirmation.ONE_CLICK),
        AdminVerb.EMERGENCY_STOP: VerbRule(
            VerbKind.REDUCING, _WITH_DEPLOY, Confirmation.ONE_CONFIRMATION
        ),
        AdminVerb.EMERGENCY_CLOSE_ALL: VerbRule(
            VerbKind.REDUCING, _HUMAN, Confirmation.ONE_CONFIRMATION
        ),
        AdminVerb.EMERGENCY_CANCEL_ENTRIES: VerbRule(
            VerbKind.REDUCING, _HUMAN, Confirmation.ONE_CONFIRMATION
        ),
        AdminVerb.RISK_RESUME: VerbRule(VerbKind.AUTHORITY, _HUMAN, Confirmation.TYPED_REASON),
        AdminVerb.LIMITS_SET: VerbRule(VerbKind.AUTHORITY, _HUMAN, Confirmation.TYPED_CONFIRMATION),
        AdminVerb.RECON_RESOLVE: VerbRule(VerbKind.AUTHORITY, _HUMAN, Confirmation.TYPED_REASON),
    }
)
"""The pinned Phase 5 admin verbs (4.3 with AMENDMENT 5); the L8 reads live in health_wire."""


class RefusalCode(StrEnum):
    """Every refusal AdminApi answers; a closed set, never peer, venue or exception text."""

    BAD_REQUEST = "BAD_REQUEST"
    PEER_REFUSED = "PEER_REFUSED"
    UNAVAILABLE = "UNAVAILABLE"
    LIMIT = "LIMIT"
    EDIT_ON_SAFE_BOX_PAGE = "EDIT_ON_SAFE_BOX_PAGE"
    CONDITION_HOLDS = "CONDITION_HOLDS"
    AUDIT_FAILED = "AUDIT_FAILED"
    REFUSED = "REFUSED"


_Nat = Annotated[int, Field(strict=True, ge=0, le=2**63 - 1)]
_RequestId = Annotated[
    str, StringConstraints(strict=True, pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")
]
_FieldName = Annotated[str, StringConstraints(strict=True, pattern=r"^[a-z][a-z0-9_]{0,63}$")]
_Text = Annotated[str, StringConstraints(strict=True, max_length=MAX_TEXT)]
_Reason = Annotated[
    str, StringConstraints(strict=True, min_length=REASON_MIN, max_length=REASON_MAX)
]
_KeyName = Annotated[str, StringConstraints(strict=True, pattern=r"^[a-z][a-z0-9_.]{0,127}$")]
_TripId = Annotated[
    str, StringConstraints(strict=True, pattern=r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}$")
]
_Limit = Annotated[int, Field(strict=True, ge=1, le=MAX_ROWS)]
Scalar = _Text | Annotated[int, Field(strict=True)] | bool | None
Row = Annotated[tuple[tuple[_FieldName, Scalar], ...], Field(min_length=1, max_length=MAX_FIELDS)]


_RELEASE_DATABASES: Final = ("core.db", "market.db")
_RELEASE_SCHEMA_FIELDS: Final = (
    "database_name",
    "version",
    "migration_name",
    "checksum",
    "schema_sha256",
    "observed_utc_ns",
)


def _schema_integer(value: Scalar, minimum: int) -> bool:
    return type(value) is int and minimum <= value <= 2**63 - 1


def _schema_hash(value: Scalar) -> bool:
    return type(value) is str and re.fullmatch(r"[0-9a-f]{64}", value) is not None


def _schema_migration(value: Scalar, version: Scalar) -> bool:
    if type(value) is not str or type(version) is not int:
        return False
    return (
        value.startswith(f"{version:04d}_")
        and re.fullmatch(r"[0-9]{4}_[a-z][a-z0-9_]*\.sql", value) is not None
    )


def _release_schema_row(row: Row, database_name: str) -> None:
    if tuple(field for field, _ in row) != _RELEASE_SCHEMA_FIELDS:
        raise ValueError("release schema fields differ")
    database, version, migration, checksum, schema_hash, observed = (value for _, value in row)
    if type(database) is not str or database != database_name:
        raise ValueError("release schema database differs")
    if not _schema_integer(version, 1):
        raise ValueError("release schema version must be a native positive integer")
    if not _schema_migration(migration, version):
        raise ValueError("release schema migration name differs")
    if not _schema_hash(checksum) or not _schema_hash(schema_hash):
        raise ValueError("release schema digest differs")
    if not _schema_integer(observed, 0):
        raise ValueError("release schema time must be a native nonnegative integer")


class _Wire(BaseModel):
    model_config = ConfigDict(
        frozen=True, strict=True, extra="forbid", revalidate_instances="always", allow_inf_nan=False
    )

    @field_validator("v", mode="before", check_fields=False)
    @classmethod
    def native_version(cls, value: object) -> object:
        if type(value) is not int or value != 1:
            raise ValueError("version must be native integer one")
        return value


class _Request(_Wire):
    v: Literal[1]
    request_id: _RequestId


class AccountSnapshotRequest(_Request):
    verb: Literal["account.snapshot"]


class AccountSubscribeRequest(_Request):
    verb: Literal["account.subscribe"]


class OrdersListRequest(_Request):
    verb: Literal["orders.list"]
    book: RiskBook
    limit: _Limit


class FillsListRequest(_Request):
    verb: Literal["fills.list"]
    book: RiskBook
    limit: _Limit


class ProtectionStatusRequest(_Request):
    verb: Literal["protection.status"]


class ReconReportRequest(_Request):
    verb: Literal["recon.report"]
    venue: VenueId


class JournalTailRequest(_Request):
    verb: Literal["journal.tail"]
    limit: _Limit


class LiveStatusRequest(_Request):
    verb: Literal["live.status"]


class RiskStatusRequest(_Request):
    verb: Literal["risk.status"]


class SafeboxStatusRequest(_Request):
    verb: Literal["safebox.status"]


class ReleaseSchemasRequest(_Request):
    """L10 metadata read: the current Core owns the fixed database pair and Clock."""

    verb: Literal["release.schemas"]


class LiveStopRequest(_Request):
    """One click: the press itself is the confirmation."""

    verb: Literal["live.stop"]


class _Confirmed(_Request):
    confirmed: Literal[True]


class EmergencyStopRequest(_Confirmed):
    verb: Literal["emergency.stop"]


class EmergencyCloseOutRequest(_Confirmed):
    verb: Literal["emergency.close_all"]


class EmergencyCancelEntriesRequest(_Confirmed):
    verb: Literal["emergency.cancel_entries"]


class RiskResumeRequest(_Request):
    """``trip`` is the trip's kind as the caller saw it: a HUMAN-only kind is refused at once
    (its resume is on the safe-box page); the resume itself judges the stored trip by id."""

    verb: Literal["risk.resume"]
    book: RiskBook
    trip_id: _TripId
    trip: TripKind
    reason: _Reason


class LimitsSetRequest(_Request):
    """``typed`` repeats the key name: the typed confirmation of 4.3."""

    verb: Literal["limits.set"]
    key: _KeyName
    value: _Text
    typed: _KeyName

    @model_validator(mode="after")
    def typed_matches(self) -> Self:
        if self.typed != self.key:
            raise ValueError("the typed confirmation repeats the key")
        return self


class ReconResolveRequest(_Request):
    verb: Literal["recon.resolve"]
    book: RiskBook
    venue: VenueId
    reason: _Reason


class ReadReply(_Wire):
    v: Literal[1]
    request_id: _RequestId
    verb: Literal[
        "account.snapshot",
        "orders.list",
        "fills.list",
        "protection.status",
        "recon.report",
        "journal.tail",
        "live.status",
        "risk.status",
        "safebox.status",
        "release.schemas",
    ]
    as_of_utc_ns: _Nat
    rows: Annotated[tuple[Row, ...], Field(max_length=MAX_ROWS)]

    @model_validator(mode="after")
    def unique_fields(self) -> Self:
        for row in self.rows:
            names = [name for name, _ in row]
            if len(set(names)) != len(names):
                raise ValueError("duplicate field in a row")
        return self

    @model_validator(mode="after")
    def release_schema_rows(self) -> Self:
        if self.verb != "release.schemas":
            return self
        if len(self.rows) != len(_RELEASE_DATABASES):
            raise ValueError("release schemas needs the exact database pair")
        for row, name in zip(self.rows, _RELEASE_DATABASES, strict=True):
            _release_schema_row(row, name)
        return self


class AccountUpdate(_Wire):
    """account.subscribe: the acknowledgement (``seq`` 0) and then every pushed account change."""

    v: Literal[1]
    request_id: _RequestId
    verb: Literal["account.update"]
    seq: _Nat
    as_of_utc_ns: _Nat
    rows: Annotated[tuple[Row, ...], Field(max_length=MAX_ROWS)]


class DoneReply(_Wire):
    """A reducing or authority verb took effect; ``audit_id`` names its audit row (written first
    for an authority verb), ``code`` is the RiskCode outcome when one applies."""

    v: Literal[1]
    request_id: _RequestId
    verb: Literal["done"]
    of: AdminVerb
    audit_id: _Text | None
    code: RiskCode | None


class RefusedReply(_Wire):
    v: Literal[1]
    request_id: _RequestId | None
    verb: Literal["refused"]
    code: RefusalCode


AdminRequest = (
    AccountSnapshotRequest
    | AccountSubscribeRequest
    | OrdersListRequest
    | FillsListRequest
    | ProtectionStatusRequest
    | ReconReportRequest
    | JournalTailRequest
    | LiveStatusRequest
    | RiskStatusRequest
    | SafeboxStatusRequest
    | ReleaseSchemasRequest
    | LiveStopRequest
    | EmergencyStopRequest
    | EmergencyCloseOutRequest
    | EmergencyCancelEntriesRequest
    | RiskResumeRequest
    | LimitsSetRequest
    | ReconResolveRequest
)
AdminReply = ReadReply | AccountUpdate | DoneReply | RefusedReply
_REQUEST: Final[TypeAdapter[AdminRequest]] = TypeAdapter(
    Annotated[AdminRequest, Field(discriminator="verb")]
)
_REPLY: Final[TypeAdapter[AdminReply]] = TypeAdapter(
    Annotated[AdminReply, Field(discriminator="verb")]
)


def _pack(value: _Wire) -> bytes:
    try:
        payload = canonical_bytes(value.model_dump(mode="python"))
    except (CanonicalJsonError, ValueError, TypeError):
        raise WireError("message cannot be encoded") from None
    if not 0 < len(payload) <= MAX_FRAME_BYTES:
        raise WireError("frame size refused")
    return len(payload).to_bytes(FRAME_HEADER_BYTES, "big") + payload


def _decode[T](frame: bytes, adapter: TypeAdapter[T]) -> T:
    size = frame_length(frame[:FRAME_HEADER_BYTES])
    payload = frame[FRAME_HEADER_BYTES:]
    if len(payload) != size:
        raise WireError("frame length differs")
    try:
        if canonical_bytes(loads_strict(payload)) != payload:
            raise WireError("noncanonical frame")
        value = adapter.validate_json(payload, strict=True)
        if not isinstance(value, _Wire) or _pack(value) != frame:
            raise WireError("noncanonical model fields")
    except (CanonicalJsonError, ValidationError, ValueError, TypeError):
        raise WireError("invalid message") from None
    return value


def encode_request(value: AdminRequest) -> bytes:
    try:
        return _pack(_REQUEST.validate_python(value, strict=True))
    except ValidationError:
        raise WireError("invalid request") from None


def decode_request(frame: bytes) -> AdminRequest:
    return _decode(frame, _REQUEST)


def encode_reply(value: AdminReply) -> bytes:
    try:
        return _pack(_REPLY.validate_python(value, strict=True))
    except ValidationError:
        raise WireError("invalid reply") from None


def decode_reply(frame: bytes) -> AdminReply:
    return _decode(frame, _REPLY)


def rule_of(verb: str) -> VerbRule | None:
    """The pinned rule of ``verb``, or None for a verb that does not exist on core.sock."""
    try:
        return VERB_RULES.get(AdminVerb(verb))
    except ValueError:
        return None


def peer_may(verb: AdminVerb, uid: int) -> bool:
    """The 4.3 peer matrix by SO_PEERCRED uid; the trader uid 1000 is never a peer."""
    rule = VERB_RULES.get(verb)
    return type(uid) is int and rule is not None and uid != TRADER_UID and uid in rule.peers


# Phase 17 FN0 (P17 PLAN 4.4): declarative permission pins of the portal verbs, then (below the
# pins) the request and reply schemas of the verbs whose payload the plan fixes; no handlers.
# Complex manual-order payload schemas need their own producer contracts and are not invented
# here (``PORTAL_DEFERRED_VERBS``). These verbs are disjoint from AdminVerb, so rule_of, peer_may
# and decode_request refuse them.


class PortalVerb(StrEnum):
    MARKET_WATCH = "market.watch"
    MARKET_UNWATCH = "market.unwatch"
    MARKET_CANDLES = "market.candles"
    ACCOUNT_INCOME = "account.income"
    ACCOUNT_EQUITY_SERIES = "account.equity_series"
    LEARN_STATUS = "learn.status"
    RECOVERY_OBSERVATIONS = "recovery.observations"
    PROMOTION_CATALOGUE = "promotion.catalogue"
    SETTINGS_VIEW = "settings.view"
    ARCHIVE_STATUS = "archive.status"
    TAPE_STATUS = "tape.status"
    LIVE_LADDER_FREEZE = "live.ladder.freeze"
    LIVE_LADDER_STEP_DOWN = "live.ladder.step_down"
    LIVE_LADDER_UNFREEZE = "live.ladder.unfreeze"
    ORDERS_MANUAL_PREVIEW = "orders.manual.preview"
    ORDERS_MANUAL_SUBMIT = "orders.manual.submit"
    ORDERS_MANUAL_AMEND = "orders.manual.amend"
    ORDERS_MANUAL_CANCEL = "orders.manual.cancel"
    ORDERS_MANUAL_CLOSE = "orders.manual.close"
    ORDERS_MANUAL_PROTECT = "orders.manual.protect"
    FASTPATH_OFF = "fastpath.off"
    FASTPATH_ON = "fastpath.on"
    NOTIFY_LIST = "notify.list"
    NOTIFY_ACK = "notify.ack"
    NOTIFY_TEST = "notify.test"
    SETTINGS_SET = "settings.set"
    SECURITY_STATUS = "security.status"
    AUDIT_TAIL = "audit.tail"
    AUDIT_VERIFY = "audit.verify"
    RELEASE_STATUS = "release.status"
    GUARD_STATUS = "guard.status"
    OUTAGE_LIST = "outage.list"
    DRILLS_STATUS = "drills.status"
    SYSTEM_RELEASE_ACTIVATE = "system.release.activate"
    SYSTEM_RELEASE_ROLLBACK = "system.release.rollback"
    BACKUP_EXPORT = "backup.export"
    WIZARD_STATUS = "wizard.status"


class PortalConfirmation(StrEnum):
    NONE = "none"
    ONE_CLICK = "one click"
    ONE = "one"
    TYPED = "typed"
    CONFIRMATION_SHEET = "confirmation sheet"
    TIGHTEN_ONE_LOOSEN_TYPED = "tighten one; loosen typed"
    TYPED_VERSION = "typed version string"


PORTAL_PEERS: Final = frozenset({ROOT_UID, PORTAL_UID, DEPLOY_UID})
PORTAL_KINDS: Final = frozenset(
    {
        "lease (at most 2 symbols, 60 s)",
        "read, DATA lane, capped",
        "read",
        "read (dry_run, no reservation)",
        "read (sealed)",
        "risk-reducing",
        "authority",
        "manual trade (full chain)",
        "ack",
        "admin",
    }
)


@dataclass(frozen=True, slots=True)
class PortalVerbSpec:
    kind: str
    peers: frozenset[int]
    confirmation: PortalConfirmation

    def __post_init__(self) -> None:
        if type(self.kind) is not str or self.kind not in PORTAL_KINDS:
            raise ValueError("an exact plan verb kind is required")
        if type(self.peers) is not frozenset or not self.peers:
            raise TypeError("a non-empty frozenset of peer UIDs is required")
        if any(type(peer) is not int or peer not in PORTAL_PEERS for peer in self.peers):
            raise ValueError("only the plan's root, portal and deploy peer UIDs are admitted")
        if type(self.confirmation) is not PortalConfirmation:
            raise TypeError("a native confirmation kind is required")


def _portal_row(
    kind: str, peers: tuple[int, ...], confirmation: PortalConfirmation
) -> PortalVerbSpec:
    return PortalVerbSpec(kind, frozenset(peers), confirmation)


PORTAL_VERB_SPECS: Final = MappingProxyType(
    {
        PortalVerb.MARKET_WATCH: _portal_row(
            "lease (at most 2 symbols, 60 s)", (1002,), PortalConfirmation.NONE
        ),
        PortalVerb.MARKET_UNWATCH: _portal_row(
            "lease (at most 2 symbols, 60 s)", (1002,), PortalConfirmation.NONE
        ),
        PortalVerb.MARKET_CANDLES: _portal_row(
            "read, DATA lane, capped", (1002,), PortalConfirmation.NONE
        ),
        PortalVerb.ACCOUNT_INCOME: _portal_row("read", (0, 1002), PortalConfirmation.NONE),
        PortalVerb.ACCOUNT_EQUITY_SERIES: _portal_row("read", (0, 1002), PortalConfirmation.NONE),
        PortalVerb.LEARN_STATUS: _portal_row("read", (0, 1002), PortalConfirmation.NONE),
        PortalVerb.RECOVERY_OBSERVATIONS: _portal_row("read", (0, 1002), PortalConfirmation.NONE),
        PortalVerb.PROMOTION_CATALOGUE: _portal_row("read", (0, 1002), PortalConfirmation.NONE),
        PortalVerb.SETTINGS_VIEW: _portal_row("read", (0, 1002), PortalConfirmation.NONE),
        PortalVerb.ARCHIVE_STATUS: _portal_row("read", (0, 1002, 1003), PortalConfirmation.NONE),
        PortalVerb.TAPE_STATUS: _portal_row("read", (0, 1002, 1003), PortalConfirmation.NONE),
        PortalVerb.LIVE_LADDER_FREEZE: _portal_row(
            "risk-reducing", (0, 1002, 1003), PortalConfirmation.ONE_CLICK
        ),
        PortalVerb.LIVE_LADDER_STEP_DOWN: _portal_row(
            "risk-reducing", (0, 1002), PortalConfirmation.ONE
        ),
        PortalVerb.LIVE_LADDER_UNFREEZE: _portal_row(
            "authority", (0, 1002), PortalConfirmation.TYPED
        ),
        PortalVerb.ORDERS_MANUAL_PREVIEW: _portal_row(
            "read (dry_run, no reservation)", (1002,), PortalConfirmation.NONE
        ),
        PortalVerb.ORDERS_MANUAL_SUBMIT: _portal_row(
            "manual trade (full chain)", (1002,), PortalConfirmation.CONFIRMATION_SHEET
        ),
        PortalVerb.ORDERS_MANUAL_AMEND: _portal_row(
            "manual trade (full chain)", (1002,), PortalConfirmation.CONFIRMATION_SHEET
        ),
        PortalVerb.ORDERS_MANUAL_CANCEL: _portal_row(
            "risk-reducing", (1002,), PortalConfirmation.ONE
        ),
        PortalVerb.ORDERS_MANUAL_CLOSE: _portal_row(
            "risk-reducing", (0, 1002), PortalConfirmation.ONE
        ),
        PortalVerb.ORDERS_MANUAL_PROTECT: _portal_row(
            "risk-reducing", (1002,), PortalConfirmation.ONE
        ),
        PortalVerb.FASTPATH_OFF: _portal_row(
            "risk-reducing", (0, 1002, 1003), PortalConfirmation.ONE_CLICK
        ),
        PortalVerb.FASTPATH_ON: _portal_row("authority", (0, 1002), PortalConfirmation.TYPED),
        PortalVerb.NOTIFY_LIST: _portal_row("read", (1002,), PortalConfirmation.NONE),
        PortalVerb.NOTIFY_ACK: _portal_row("ack", (1002,), PortalConfirmation.NONE),
        PortalVerb.NOTIFY_TEST: _portal_row("admin", (1002,), PortalConfirmation.ONE),
        PortalVerb.SETTINGS_SET: _portal_row(
            "admin", (0, 1002), PortalConfirmation.TIGHTEN_ONE_LOOSEN_TYPED
        ),
        PortalVerb.SECURITY_STATUS: _portal_row("read", (0, 1002), PortalConfirmation.NONE),
        PortalVerb.AUDIT_TAIL: _portal_row("read", (0, 1002), PortalConfirmation.NONE),
        PortalVerb.AUDIT_VERIFY: _portal_row("read", (0, 1002), PortalConfirmation.NONE),
        PortalVerb.RELEASE_STATUS: _portal_row("read", (0, 1002, 1003), PortalConfirmation.NONE),
        PortalVerb.GUARD_STATUS: _portal_row("read", (0, 1002, 1003), PortalConfirmation.NONE),
        PortalVerb.OUTAGE_LIST: _portal_row("read", (0, 1002, 1003), PortalConfirmation.NONE),
        PortalVerb.DRILLS_STATUS: _portal_row("read", (0, 1002, 1003), PortalConfirmation.NONE),
        PortalVerb.SYSTEM_RELEASE_ACTIVATE: _portal_row(
            "authority", (1002,), PortalConfirmation.TYPED_VERSION
        ),
        PortalVerb.SYSTEM_RELEASE_ROLLBACK: _portal_row(
            "authority", (1002,), PortalConfirmation.TYPED_VERSION
        ),
        PortalVerb.BACKUP_EXPORT: _portal_row("read (sealed)", (1002,), PortalConfirmation.ONE),
        PortalVerb.WIZARD_STATUS: _portal_row("read", (0, 1002), PortalConfirmation.NONE),
    }
)

SETTINGS_SET_NAMESPACES: Final = frozenset(
    {"notify.", "ui.", "bench.", "runtime.dash.sse.", "runtime.dash.stale_ms."}
)
FORBIDDEN_SETTINGS_NAMESPACES: Final = frozenset(
    {"risk.limits.", "learn.", "brain.", "phase.", "sec.", "exec.", "protect.", "promo."}
)


def require_settings_namespace(namespace: str) -> str:
    """Return an allowed settings prefix, never a broader write authority."""
    if type(namespace) is not str or namespace not in SETTINGS_SET_NAMESPACES:
        raise ValueError("settings namespace is outside the FN0 pin")
    return namespace


# --- Phase 17 FN0: schemas of the portal verbs whose payload the plan fixes ---------------------
#
# A separate union with its own codecs: AdminRequest, AdminReply, VERB_RULES and RefusalCode stay
# the pinned Phase 5 contract. A schema is a wire shape only; the peer, the rate cap, the lease
# and the tighten/loosen judgement are the handler's (FN1, FN4, FN8, FN12, FN13, FN28, FN32, FN34).

PORTAL_CANDLES_MAX: Final = 1000
"""market.candles ``limit`` (P17 PLAN FN1: limit <= 1000)."""
PORTAL_MAX_ROWS: Final = PORTAL_CANDLES_MAX
"""The row bound of a portal read reply; the frame bound MAX_FRAME_BYTES still applies."""
FASTPATH_ON_TYPED: Final = "FAST ON"
"""What the human types to switch the fast path on (P17 PLAN FN8)."""
SBOX_MAIL_SETTINGS_KEYS: Final = frozenset({"notify.email.to", "notify.email.from"})
SBOX_MAIL_SETTINGS_NAMESPACES: Final = frozenset({"notify.smtp."})
"""P17 AMENDMENT 3: the mail identity lives in the safe box, outside the settings.set pin."""

_CandleLimit = Annotated[int, Field(strict=True, ge=1, le=PORTAL_CANDLES_MAX)]
_EventId = Annotated[
    str, StringConstraints(strict=True, pattern=r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}$")
]
"""The bounded identity grammar of trader_domain.notify_model (its event_id field)."""


def require_settings_set_key(key: str) -> str:
    """Return ``key`` when settings.set may carry it: a key strictly inside one pinned namespace,
    in no forbidden namespace and not a safe-box mail identity key; never a namespace itself."""
    if type(key) is not str or key.endswith(".") or ".." in key:
        raise ValueError("a complete settings key is required")
    if any(key.startswith(prefix) for prefix in FORBIDDEN_SETTINGS_NAMESPACES):
        raise ValueError("settings key is in a forbidden namespace")
    if not any(key.startswith(prefix) for prefix in SETTINGS_SET_NAMESPACES):
        raise ValueError("settings key is outside the FN0 pin")
    if key in SBOX_MAIL_SETTINGS_KEYS or any(
        key.startswith(prefix) for prefix in SBOX_MAIL_SETTINGS_NAMESPACES
    ):
        raise ValueError("settings key belongs to the safe-box mail identity")
    return key


class MarketWatchRequest(_Request):
    verb: Literal["market.watch"]
    symbol: ReferenceSymbol


class MarketUnwatchRequest(_Request):
    verb: Literal["market.unwatch"]
    symbol: ReferenceSymbol


class MarketCandlesRequest(_Request):
    """``before_ms`` null asks for the newest page."""

    verb: Literal["market.candles"]
    symbol: ReferenceSymbol
    tf: Timeframe
    before_ms: _Nat | None
    limit: _CandleLimit


class AccountIncomeRequest(_Request):
    """The exchange-time window from ``from_ms`` to ``to_ms``."""

    verb: Literal["account.income"]
    from_ms: _Nat
    to_ms: _Nat

    @model_validator(mode="after")
    def window_is_ordered(self) -> Self:
        if self.from_ms >= self.to_ms:
            raise ValueError("the income window starts before it ends")
        return self


class AccountEquitySeriesRequest(_Request):
    verb: Literal["account.equity_series"]


class SettingsViewRequest(_Request):
    verb: Literal["settings.view"]


class ArchiveStatusRequest(_Request):
    verb: Literal["archive.status"]


class TapeStatusRequest(_Request):
    verb: Literal["tape.status"]


class SecurityStatusRequest(_Request):
    verb: Literal["security.status"]


class AuditVerifyRequest(_Request):
    verb: Literal["audit.verify"]


class ReleaseStatusRequest(_Request):
    verb: Literal["release.status"]


class GuardStatusRequest(_Request):
    verb: Literal["guard.status"]


class DrillsStatusRequest(_Request):
    verb: Literal["drills.status"]


class WizardStatusRequest(_Request):
    verb: Literal["wizard.status"]


class OutageListRequest(_Request):
    verb: Literal["outage.list"]
    limit: _Limit


class NotifyListRequest(_Request):
    verb: Literal["notify.list"]
    limit: _Limit


class NotifyAckRequest(_Request):
    verb: Literal["notify.ack"]
    event_id: _EventId


class NotifyTestRequest(_Confirmed):
    verb: Literal["notify.test"]


class BackupExportRequest(_Confirmed):
    """The sealed .tbk1 stream that answers it is FN32's; no reply schema is pinned here."""

    verb: Literal["backup.export"]


class LadderFreezeRequest(_Request):
    """One click: the press itself is the confirmation."""

    verb: Literal["live.ladder.freeze"]


class FastpathOffRequest(_Request):
    """One click: the press itself is the confirmation."""

    verb: Literal["fastpath.off"]


class LadderStepDownRequest(_Confirmed):
    verb: Literal["live.ladder.step_down"]


class FastpathOnRequest(_Request):
    verb: Literal["fastpath.on"]
    typed: Literal["FAST ON"]


class SettingsSetRequest(_Confirmed):
    """One confirmation always; ``typed`` (null, or the key repeated) is the typed confirmation
    of a loosening. Whether a change loosens is the handler's judgement (FN13), which refuses a
    loosening whose ``typed`` is null."""

    verb: Literal["settings.set"]
    key: _KeyName
    value: _Text
    typed: _KeyName | None

    @model_validator(mode="after")
    def key_is_pinned_and_typed_matches(self) -> Self:
        require_settings_set_key(self.key)
        if self.typed is not None and self.typed != self.key:
            raise ValueError("the typed confirmation repeats the key")
        return self


PortalRequest = (
    MarketWatchRequest
    | MarketUnwatchRequest
    | MarketCandlesRequest
    | AccountIncomeRequest
    | AccountEquitySeriesRequest
    | SettingsViewRequest
    | ArchiveStatusRequest
    | TapeStatusRequest
    | SecurityStatusRequest
    | AuditVerifyRequest
    | ReleaseStatusRequest
    | GuardStatusRequest
    | DrillsStatusRequest
    | WizardStatusRequest
    | OutageListRequest
    | NotifyListRequest
    | NotifyAckRequest
    | NotifyTestRequest
    | BackupExportRequest
    | LadderFreezeRequest
    | FastpathOffRequest
    | LadderStepDownRequest
    | FastpathOnRequest
    | SettingsSetRequest
)

PORTAL_READ_VERBS: Final = frozenset(
    {
        PortalVerb.MARKET_CANDLES,
        PortalVerb.ACCOUNT_INCOME,
        PortalVerb.ACCOUNT_EQUITY_SERIES,
        PortalVerb.SETTINGS_VIEW,
        PortalVerb.ARCHIVE_STATUS,
        PortalVerb.TAPE_STATUS,
        PortalVerb.SECURITY_STATUS,
        PortalVerb.AUDIT_VERIFY,
        PortalVerb.RELEASE_STATUS,
        PortalVerb.GUARD_STATUS,
        PortalVerb.DRILLS_STATUS,
        PortalVerb.WIZARD_STATUS,
        PortalVerb.OUTAGE_LIST,
        PortalVerb.NOTIFY_LIST,
    }
)
"""Answered by ``PortalReadReply``."""
PORTAL_DONE_VERBS: Final = frozenset(
    {
        PortalVerb.MARKET_WATCH,
        PortalVerb.MARKET_UNWATCH,
        PortalVerb.NOTIFY_ACK,
        PortalVerb.NOTIFY_TEST,
        PortalVerb.LIVE_LADDER_FREEZE,
        PortalVerb.LIVE_LADDER_STEP_DOWN,
        PortalVerb.FASTPATH_OFF,
        PortalVerb.FASTPATH_ON,
        PortalVerb.SETTINGS_SET,
    }
)
"""Answered by ``PortalDoneReply``."""
PORTAL_STREAM_VERBS: Final = frozenset({PortalVerb.BACKUP_EXPORT})
"""Answered by a sealed stream whose framing its own task owns (FN32)."""
PORTAL_SCHEMA_VERBS: Final = PORTAL_READ_VERBS | PORTAL_DONE_VERBS | PORTAL_STREAM_VERBS
"""The verbs ``PortalRequest`` carries."""
PORTAL_LEARNING_VERBS: Final = frozenset({PortalVerb.LEARN_STATUS})
"""Read through the closed V2 codec in portal_learning_wire, outside PortalRequest V1."""
PORTAL_RECOVERY_VERBS: Final = frozenset({PortalVerb.RECOVERY_OBSERVATIONS})
"""Read through the closed V2 recovery codec, outside the original V1 union."""
PORTAL_PROMOTION_VERBS: Final = frozenset({PortalVerb.PROMOTION_CATALOGUE})
"""Read through the closed V2 promotion codec, outside the original V1 union."""
PORTAL_DEFERRED_VERBS: Final = MappingProxyType(
    {
        PortalVerb.ORDERS_MANUAL_PREVIEW: "FN6",
        PortalVerb.ORDERS_MANUAL_SUBMIT: "FN6",
        PortalVerb.ORDERS_MANUAL_AMEND: "FN6",
        PortalVerb.ORDERS_MANUAL_CANCEL: "FN6",
        PortalVerb.ORDERS_MANUAL_CLOSE: "FN6",
        PortalVerb.ORDERS_MANUAL_PROTECT: "FN6",
        PortalVerb.LIVE_LADDER_UNFREEZE: "FN4",
        PortalVerb.SYSTEM_RELEASE_ACTIVATE: "FN31",
        PortalVerb.SYSTEM_RELEASE_ROLLBACK: "FN31",
        PortalVerb.AUDIT_TAIL: "FN13",
    }
)
"""Verbs with no schema yet, by the task that owns their payload contract; neither portal codec
carries them."""


class PortalRefusalCode(StrEnum):
    """Every RefusalCode value plus RATE_CAPPED (FN1: a cap breach never queues unbounded)."""

    BAD_REQUEST = "BAD_REQUEST"
    PEER_REFUSED = "PEER_REFUSED"
    UNAVAILABLE = "UNAVAILABLE"
    LIMIT = "LIMIT"
    EDIT_ON_SAFE_BOX_PAGE = "EDIT_ON_SAFE_BOX_PAGE"
    CONDITION_HOLDS = "CONDITION_HOLDS"
    AUDIT_FAILED = "AUDIT_FAILED"
    REFUSED = "REFUSED"
    RATE_CAPPED = "RATE_CAPPED"


class PortalReadReply(_Wire):
    v: Literal[1]
    request_id: _RequestId
    verb: Literal[
        "market.candles",
        "account.income",
        "account.equity_series",
        "settings.view",
        "archive.status",
        "tape.status",
        "security.status",
        "audit.verify",
        "release.status",
        "guard.status",
        "drills.status",
        "wizard.status",
        "outage.list",
        "notify.list",
    ]
    as_of_utc_ns: _Nat
    rows: Annotated[tuple[Row, ...], Field(max_length=PORTAL_MAX_ROWS)]

    @model_validator(mode="after")
    def unique_fields(self) -> Self:
        for row in self.rows:
            names = [name for name, _ in row]
            if len(set(names)) != len(names):
                raise ValueError("duplicate field in a row")
        return self


class PortalDoneReply(_Wire):
    """A lease, ack, admin, reducing or authority portal verb took effect; ``audit_id`` names its
    audit row (written before the effect), ``code`` is the RiskCode outcome when one applies."""

    v: Literal[1]
    request_id: _RequestId
    verb: Literal["done"]
    of: PortalVerb
    audit_id: _Text | None
    code: RiskCode | None

    @model_validator(mode="after")
    def of_a_done_verb(self) -> Self:
        if self.of not in PORTAL_DONE_VERBS:
            raise ValueError("not a portal verb answered by done")
        return self


class PortalRefusedReply(_Wire):
    v: Literal[1]
    request_id: _RequestId | None
    verb: Literal["refused"]
    code: PortalRefusalCode


PortalReply = PortalReadReply | PortalDoneReply | PortalRefusedReply
_PORTAL_REQUEST: Final[TypeAdapter[PortalRequest]] = TypeAdapter(
    Annotated[PortalRequest, Field(discriminator="verb")]
)
_PORTAL_REPLY: Final[TypeAdapter[PortalReply]] = TypeAdapter(
    Annotated[PortalReply, Field(discriminator="verb")]
)


def encode_portal_request(value: PortalRequest) -> bytes:
    try:
        return _pack(_PORTAL_REQUEST.validate_python(value, strict=True))
    except ValidationError:
        raise WireError("invalid request") from None


def decode_portal_request(frame: bytes) -> PortalRequest:
    return _decode(frame, _PORTAL_REQUEST)


def encode_portal_reply(value: PortalReply) -> bytes:
    try:
        return _pack(_PORTAL_REPLY.validate_python(value, strict=True))
    except ValidationError:
        raise WireError("invalid reply") from None


def decode_portal_reply(frame: bytes) -> PortalReply:
    return _decode(frame, _PORTAL_REPLY)
