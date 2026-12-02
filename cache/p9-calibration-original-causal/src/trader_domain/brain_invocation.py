"""Explicit Core invocation intent and identities (P6 R8, brain AMENDMENT6).

This pure vocabulary grants no authentication or trading authority. A call id
names an actual durable dispatch, independently of its legacy request id. A
forecast has no discussion episode; an attested discussion must have a real one.
"""

import re
from collections.abc import Mapping
from dataclasses import asdict, dataclass
from enum import StrEnum
from types import MappingProxyType
from typing import Final, Self, cast

from trader_domain.brain_catalog import Role
from trader_domain.canonical_json import canonical_bytes, content_id, loads_strict

_SHA256: Final = re.compile(r"[0-9a-f]{64}")

_CALL_ID: Final = re.compile(r"cal_[0-9A-HJKMNP-TV-Z]{26}")
_ACCOUNT_ID: Final = re.compile(r"acc_[0-9A-HJKMNP-TV-Z]{26}")
_EPISODE_ID: Final = re.compile(r"epi_[0-9A-HJKMNP-TV-Z]{26}")
_BOOT_ID: Final = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")
_TIME_NAMESPACE: Final = re.compile(r"(?:time:\[[1-9][0-9]{0,19}\]|kernel-global)")
_START_NONCE: Final = re.compile(r"[0-9a-f]{32}")
CALL_EXPORT_MAX_BYTES: Final = 8192
CALL_EXPORT_MAX_LIFETIME_NS: Final = 300000 * 1_000_000
_MAX_NS: Final = 2**63 - 1
_CALL_EXPORT_FIELDS: Final = frozenset(
    {
        "format",
        "call_id",
        "call_payload_sha256",
        "provider_id",
        "runner_uid",
        "account_id",
        "kind",
        "model",
        "episode_id",
        "boot_id",
        "time_namespace",
        "issued_mono_ns",
        "expires_mono_ns",
        "start_nonce",
        "request_sha256",
        "dispatch_record_hash",
        "invocation_record_hash",
    }
)


@dataclass(frozen=True, slots=True)
class InvocationPublication:
    """Original export DATA; no execution or completion authority."""

    context_ref: str
    context_sha256: str
    call_payload_sha256: str
    dispatch_record_hash: str
    invocation_record_hash: str
    issued_mono_ns: int
    expires_mono_ns: int
    boot_id: str
    time_namespace: str


def publication_data(value: object) -> InvocationPublication:
    """Validate external publication DATA without conferring filesystem custody."""
    fields = {
        "context_ref",
        "context_sha256",
        "call_payload_sha256",
        "dispatch_record_hash",
        "invocation_record_hash",
        "issued_mono_ns",
        "expires_mono_ns",
        "boot_id",
        "time_namespace",
    }
    original = value if isinstance(value, InvocationPublication) else None
    row = asdict(original) if original is not None else value
    if type(row) is not dict or set(row) != fields:
        raise ValueError("CALL_PUBLICATION_REFUSED")
    data = cast("dict[str, object]", row)
    for name in (
        "context_sha256",
        "call_payload_sha256",
        "dispatch_record_hash",
        "invocation_record_hash",
    ):
        if type(data[name]) is not str or _SHA256.fullmatch(cast("str", data[name])) is None:
            raise ValueError("CALL_PUBLICATION_REFUSED")
    issued, expires = data["issued_mono_ns"], data["expires_mono_ns"]
    if not (
        type(issued) is int
        and type(expires) is int
        and 0 <= issued < expires <= _MAX_NS
        and expires - issued <= CALL_EXPORT_MAX_LIFETIME_NS
        and type(data["context_ref"]) is str
        and re.fullmatch(
            r"calls/cal_[0-9A-HJKMNP-TV-Z]{26}\.[0-9a-f]{64}\.json",
            data["context_ref"],
        )
        and data["context_ref"].endswith(f".{data['call_payload_sha256']}.json")
        and type(data["boot_id"]) is str
        and _BOOT_ID.fullmatch(data["boot_id"])
        and type(data["time_namespace"]) is str
        and _TIME_NAMESPACE.fullmatch(data["time_namespace"])
    ):
        raise ValueError("CALL_PUBLICATION_REFUSED")
    return (
        original
        if original is not None
        else InvocationPublication(
            context_ref=data["context_ref"],
            context_sha256=cast("str", data["context_sha256"]),
            call_payload_sha256=cast("str", data["call_payload_sha256"]),
            dispatch_record_hash=cast("str", data["dispatch_record_hash"]),
            invocation_record_hash=cast("str", data["invocation_record_hash"]),
            issued_mono_ns=issued,
            expires_mono_ns=expires,
            boot_id=data["boot_id"],
            time_namespace=data["time_namespace"],
        )
    )


def call_export_bytes(document: Mapping[str, object]) -> bytes:
    """The existing Core export spelling, including its original final newline."""
    return canonical_bytes(document) + b"\n"


def read_call_export(data: bytes) -> dict[str, object]:
    """Closed Core audit DATA only; custody, lineage and native admission live elsewhere."""
    if type(data) is not bytes or not 0 < len(data) <= CALL_EXPORT_MAX_BYTES:
        raise ValueError("CALL_EXPORT_REFUSED")
    value = loads_strict(data)
    if (
        type(value) is not dict
        or set(value) != _CALL_EXPORT_FIELDS
        or call_export_bytes(value) != data
        or value["format"] != "brain.account-call-context.v1"
    ):
        raise ValueError("CALL_EXPORT_REFUSED")
    row = cast("dict[str, object]", value)
    for field, pattern in (
        ("call_id", _CALL_ID),
        ("account_id", _ACCOUNT_ID),
        ("boot_id", _BOOT_ID),
        ("time_namespace", _TIME_NAMESPACE),
        ("start_nonce", _START_NONCE),
        ("call_payload_sha256", _SHA256),
        ("request_sha256", _SHA256),
        ("dispatch_record_hash", _SHA256),
        ("invocation_record_hash", _SHA256),
    ):
        item = row[field]
        if type(item) is not str or pattern.fullmatch(item) is None:
            raise ValueError("CALL_EXPORT_REFUSED")
    episode = row["episode_id"]
    if episode is not None and (type(episode) is not str or _EPISODE_ID.fullmatch(episode) is None):
        raise ValueError("CALL_EXPORT_REFUSED")
    if any(type(row[key]) is not str or not row[key] for key in ("provider_id", "kind", "model")):
        raise ValueError("CALL_EXPORT_REFUSED")
    issued, expires, uid = row["issued_mono_ns"], row["expires_mono_ns"], row["runner_uid"]
    if (
        type(issued) is not int
        or type(expires) is not int
        or type(uid) is not int
        or not 0 <= issued < expires <= _MAX_NS
        or not 0 < expires - issued <= CALL_EXPORT_MAX_LIFETIME_NS
        or not 0 <= uid <= _MAX_NS
    ):
        raise ValueError("CALL_EXPORT_REFUSED")
    return row


class InvocationKind(StrEnum):
    """Only kinds with an existing native Core request/schema producer.

    ARMING, DRILL_CONSENT and CODE_REVIEW need their own real lifecycle/schema
    producers; a FINAL role is never silently reinterpreted as one of them.
    """

    FORECASTER = "FORECASTER"
    ADVISOR = "ADVISOR"
    BULL = "BULL"
    BEAR = "BEAR"
    RISK = "RISK"
    FINAL = "FINAL"
    PROBE = "PROBE"
    STATUS = "STATUS"
    VERSION = "VERSION"


ATTESTED_INVOCATION_KINDS: Final = frozenset(
    {InvocationKind.BULL, InvocationKind.BEAR, InvocationKind.RISK, InvocationKind.FINAL}
)
PROBE_INVOCATION_KINDS: Final = frozenset(
    {InvocationKind.PROBE, InvocationKind.STATUS, InvocationKind.VERSION}
)
INVOCATION_ROLES: Final = MappingProxyType(
    {
        InvocationKind.FORECASTER: frozenset({Role.FORECASTER, Role.SCREENER}),
        InvocationKind.ADVISOR: frozenset({Role.PORTFOLIO}),
        InvocationKind.BULL: frozenset({Role.BULL}),
        InvocationKind.BEAR: frozenset({Role.BEAR}),
        InvocationKind.RISK: frozenset({Role.RISK}),
        InvocationKind.FINAL: frozenset({Role.FINAL}),
        InvocationKind.PROBE: frozenset({Role.FORECASTER}),
        InvocationKind.STATUS: frozenset({Role.FORECASTER}),
        InvocationKind.VERSION: frozenset({Role.FORECASTER}),
    }
)
INVOCATION_SCHEMAS: Final = MappingProxyType(
    {
        InvocationKind.FORECASTER: "brain.forecast.v1",
        InvocationKind.ADVISOR: "brain.advisor.v1",
        InvocationKind.BULL: "brain.advisor.v1",
        InvocationKind.BEAR: "brain.advisor.v1",
        InvocationKind.RISK: "brain.advisor.v1",
        InvocationKind.FINAL: "brain.decision.v1",
        InvocationKind.PROBE: "brain.canary.v1",
        InvocationKind.STATUS: "brain.status.v1",
        InvocationKind.VERSION: "brain.version.v1",
    }
)


@dataclass(frozen=True, slots=True)
class InvocationIntent:
    """Intent supplied explicitly by the trusted Core producer, never the runner."""

    kind: InvocationKind
    probe_only: bool

    def __post_init__(self) -> None:
        if type(self.kind) is not InvocationKind or type(self.probe_only) is not bool:
            raise ValueError("native invocation intent required")
        if self.probe_only != (self.kind in PROBE_INVOCATION_KINDS):
            raise ValueError("probe kinds require explicit probe_only")

    @classmethod
    def forecast(cls) -> Self:
        return cls(InvocationKind.FORECASTER, probe_only=False)

    @classmethod
    def probe(cls) -> Self:
        return cls(InvocationKind.PROBE, probe_only=True)


def invocation_id_of(dispatch_record_hash: str, request_sha256: str, kind: InvocationKind) -> str:
    """Identity of one fsynced native debit, never an alias for a request or episode."""
    if (
        type(dispatch_record_hash) is not str
        or _SHA256.fullmatch(dispatch_record_hash) is None
        or type(request_sha256) is not str
        or _SHA256.fullmatch(request_sha256) is None
        or type(kind) is not InvocationKind
    ):
        raise ValueError("native invocation identity inputs required")
    return content_id(
        "cal_",
        {
            "v": 1,
            "dispatch_record_hash": dispatch_record_hash,
            "request_sha256": request_sha256,
            "kind": kind,
        },
    )


def invocation_schema_allowed(kind: InvocationKind, schema_id: str) -> bool:
    """V2 is an explicit non-LIVE FINAL, never a reinterpretation of the legacy schema."""
    return schema_id == INVOCATION_SCHEMAS[kind] or (
        kind is InvocationKind.FINAL and schema_id in {"brain.decision.v2", "review.v2"}
    )
