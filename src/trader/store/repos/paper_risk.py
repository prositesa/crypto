"""Closed combined PAPER publication event over the original paper.db audit.

The codec is DATA only. The actual one-writer publisher/replayer must verify its
native predecessor, risk records and original economic publication independently.
No venue transition, approval or durability is inferred from a parsed payload.
"""

import re
from collections.abc import Callable, Iterator
from contextlib import contextmanager, nullcontext
from copy import deepcopy
from dataclasses import dataclass, replace
from fractions import Fraction
from hashlib import sha256
from typing import Annotated, Any, Literal, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictInt,
    StrictStr,
    TypeAdapter,
    model_validator,
)

from trader.risk.durable_state import _audit_record
from trader.risk.memory_store import InvalidCommit
from trader.risk.native_paper import (
    PaperPrimaryEffectDebt,
    PaperRiskGraph,
    _primary_observed_data,
    _primary_query_data,
    decode_paper_step,
    native_entry_cancel_data,
)
from trader.store.audit_db import AuditContext, AuditIntegrityError, AuditLog
from trader.store.connection import WriterConnection
from trader.store.migrate import require_full
from trader.store.repos.base import RepositoryConflictError, RepositoryError, outbox_pending
from trader.store.repos.events import OutboxEvent, read_events
from trader.store.repos.paper_financial import FINANCIAL_EVENT_KIND
from trader.store.repos.risk import _head, checked_record
from trader.store.writer_thread import WriterThread
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.exchange_models import MarginType
from trader_domain.exchange_models import OrderKind as JournalOrderKind
from trader_domain.exec_ids import DispatchKey, DispatchPurpose
from trader_domain.exec_journal import DispatchRecord, note_payload
from trader_domain.exec_machine import (
    EffectKind,
    Evidence,
    EvidenceSource,
    LocalAction,
    LocalEvidence,
    OrderEffect,
    OrderEvidence,
    OrderRecord,
    OrderState,
    TradeRecord,
    apply_evidence,
)
from trader_domain.exec_plan import PlanFacts
from trader_domain.exec_plan import PlanFacts as EntryPlanFacts
from trader_domain.financial_job_scope import once_by_bytes_detached
from trader_domain.guard_wire import GateEffect, WriteRequest, decode
from trader_domain.outcomes import ClassifiedOutcome, OutcomeClass
from trader_domain.paper_config import (
    NativePaperConfigActivation,
    NativePaperConfigOrigins,
    native_paper_configuration_bytes,
    native_paper_configuration_from_bytes,
)
from trader_domain.paper_financial import (
    PaperFinancialCut,
    PaperFinancialPolicy,
    decode_financial,
    encode_financial,
)
from trader_domain.paper_ports import PaperDelivery, PaperSaved, encode_transition
from trader_domain.plan_fire import (
    ORIGIN_V3,
    financial_plan_origin,
    split_plan_origin,
    validate_plan_fire,
)
from trader_domain.risk_evaluate import (
    check_setting_change,
)
from trader_domain.risk_inputs import (
    InstrumentRiskSpec,
    NativePaperSource,
    NativePaperSourceV2,
    RiskInputs,
)
from trader_domain.risk_intent import RiskBook, TradeIntent
from trader_domain.risk_limits import RiskLimitSet
from trader_domain.risk_ports import GateAnswer
from trader_domain.risk_records import GENESIS_HASH, canonical_json, content_hash, plain_object
from trader_domain.risk_reservations import ReservationEvent, ReservationEventKind, ReservationItem
from trader_domain.risk_verdict import ApprovedOrderIntent
from trader_domain.user_events import AccountEvent, OrderEvent, UserEvent
from trader_domain.venue_models import (
    ConfigKind,
    OrderRequest,
    SettingRequest,
    VenueConfig,
    VenueOrder,
    VenueResult,
)
from trader_domain.venues import InstrumentKey

_EVIDENCE: TypeAdapter[Evidence] = TypeAdapter(Evidence)
_ORDER: TypeAdapter[OrderRecord] = TypeAdapter(OrderRecord)

PAPER_RISK_EVENT_KIND = "PAPER_RISK_PUBLICATION_V2"
PAPER_CONFIGURATION_EVENT_KIND = "PAPER_CONFIGURATION_ACTIVATION_V1"
Digest = Annotated[StrictStr, Field(pattern=r"^[0-9a-f]{64}$")]
SequenceNumber = Annotated[StrictInt, Field(ge=1)]


class PaperConfigurationEvent(BaseModel):
    """Separate native activation DATA; never a risk STEP or venue transition."""

    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)
    format: Literal["trader.paper-configuration-activation.v1"]
    parent_configuration_id: Digest | None
    activation_json: StrictStr

    @model_validator(mode="after")
    def closed_activation(self) -> Self:
        activation = native_paper_configuration_from_bytes(self.activation_json.encode("ascii"))
        if activation.origins.prior_configuration_id != self.parent_configuration_id:
            raise ValueError("PAPER_CONFIGURATION_PARENT_CHANGED")
        return self

    def activation(self) -> NativePaperConfigActivation:
        return native_paper_configuration_from_bytes(self.activation_json.encode("ascii"))

    def to_bytes(self) -> bytes:
        return canonical_bytes(self.model_dump())

    @classmethod
    def from_bytes(cls, raw: bytes) -> "PaperConfigurationEvent":
        value = cls.model_validate_json(raw, strict=True)
        if value.to_bytes() != raw:
            raise ValueError("PAPER_CONFIGURATION_CANONICAL_BYTES_REQUIRED")
        return value


@dataclass(frozen=True, slots=True)
class PaperConfigurationPublication:
    """Original audited coordinates, not an ACTIVE configuration capability."""

    event_id: str
    audit_sequence: int
    value: PaperConfigurationEvent

    def activation(self) -> NativePaperConfigActivation:
        original = self.value.activation()
        return native_paper_configuration_from_bytes(native_paper_configuration_bytes(original))


def _canonical_text(value: str) -> bytes:
    encoded = value.encode("ascii")
    if canonical_bytes(loads_strict(encoded)) != encoded:
        raise ValueError("PAPER_RISK_CANONICAL_BYTES_REQUIRED")
    return encoded


def _canonical_plan_field(name: str, value: str) -> None:
    encoded = _canonical_text(value)
    if name == "management_entry_json" and type(loads_strict(encoded)) is not dict:
        raise ValueError("PAPER_RISK_ORIGINAL_MANAGEMENT_ENTRY_REQUIRED")


def _dispatch_record_from_json(data: bytes) -> DispatchRecord:
    """Decode supplied dispatch DATA; no currentness or physical authority."""

    def parse() -> DispatchRecord:
        return DispatchRecord.from_body(loads_strict(data))

    return once_by_bytes_detached("paper_risk.DispatchRecord.from_json", data, parse, deepcopy)


class PaperRiskEvent(BaseModel):
    """Exact original native publication references; never runtime authority."""

    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)
    format: Literal["trader.paper-risk-publication.v2"]
    operation: Literal["GENESIS", "RISK", "ENTRY", "LIFECYCLE", "JOURNAL", "ECONOMIC"]
    parent_publication_id: Digest | None
    policy_sha256: Digest
    economic_event_id: Digest
    economic_audit_sequence: SequenceNumber
    economic_cut_sha256: Digest
    risk_codec: Literal["ROOT", "STEP", "UNCHANGED"]
    risk_json: StrictStr | None
    risk_payload_sha256: Digest | None
    risk_audit_sequences: tuple[SequenceNumber, ...]
    dispatch_previous_sha256: Digest | None
    dispatch_json: StrictStr | None
    effects: dict[StrictStr, object] = Field(max_length=0)
    order_previous_sha256: Digest | None
    order_json: StrictStr | None
    order_evidence_json: StrictStr | None
    plan_origin_json: StrictStr | None

    @model_validator(mode="after")
    def closed_bindings(self) -> Self:
        genesis = self.operation == "GENESIS"
        if genesis != (self.parent_publication_id is None):
            raise ValueError("PAPER_RISK_PARENT_BINDING_REQUIRED")
        if genesis != (self.risk_codec == "ROOT"):
            raise ValueError("PAPER_RISK_GENESIS_CODEC_REQUIRED")
        if self.risk_codec == "UNCHANGED":
            if (
                self.risk_json is not None
                or self.risk_payload_sha256 is not None
                or self.risk_audit_sequences
            ):
                raise ValueError("PAPER_RISK_UNCHANGED_CANNOT_CARRY_MUTATION")
        elif (
            self.risk_json is None
            or sha256(_canonical_text(self.risk_json)).hexdigest() != self.risk_payload_sha256
        ):
            raise ValueError("PAPER_RISK_PAYLOAD_HASH_CHANGED")
        if tuple(sorted(set(self.risk_audit_sequences))) != self.risk_audit_sequences:
            raise ValueError("PAPER_RISK_RECORD_SEQUENCE_CHANGED")
        if self.dispatch_json is None:
            if self.dispatch_previous_sha256 is not None:
                raise ValueError("PAPER_RISK_DISPATCH_PREDECESSOR_WITHOUT_RECORD")
            if self.operation == "ENTRY":
                raise ValueError("PAPER_RISK_ENTRY_RECORD_REQUIRED")
        else:
            raw = _canonical_text(self.dispatch_json)
            record = _dispatch_record_from_json(raw)
            if record.scope.book is not RiskBook.PAPER or canonical_bytes(record.body()) != raw:
                raise ValueError("PAPER_RISK_ORIGINAL_PAPER_DISPATCH_REQUIRED")
            if genesis:
                raise ValueError("PAPER_RISK_GENESIS_CANNOT_DISPATCH")
        return self

    @model_validator(mode="after")
    def order_bindings(self) -> Self:
        if self.order_json is None:
            if self.order_previous_sha256 is not None:
                raise ValueError("PAPER_RISK_ORDER_PREDECESSOR_WITHOUT_RECORD")
        else:
            raw_order = _canonical_text(self.order_json)
            order = _ORDER.validate_json(raw_order, strict=True)
            if (
                canonical_bytes(loads_strict(_ORDER.dump_json(order))) != raw_order
                or order.scope.book is not RiskBook.PAPER
            ):
                raise ValueError("PAPER_RISK_ORIGINAL_PAPER_ORDER_REQUIRED")
            if self.dispatch_json is None:
                raise ValueError("PAPER_RISK_ORDER_DISPATCH_REQUIRED")
            dispatch = _dispatch_record_from_json(self.dispatch_json.encode("ascii"))
            if (order.scope, order.key, order.family, order.client_id) != (
                dispatch.scope,
                dispatch.instrument,
                dispatch.family,
                dispatch.client_id,
            ):
                raise ValueError("PAPER_RISK_ORDER_DISPATCH_BINDING_CHANGED")
        return self

    @model_validator(mode="after")
    def evidence_bindings(self) -> Self:
        if self.order_evidence_json is not None:
            raw_evidence = _canonical_text(self.order_evidence_json)
            evidence: Evidence = _EVIDENCE.validate_json(raw_evidence, strict=True)
            if canonical_bytes(loads_strict(_EVIDENCE.dump_json(evidence))) != raw_evidence:
                raise ValueError("PAPER_RISK_ORIGINAL_EVIDENCE_REQUIRED")
            if self.dispatch_json is None:
                raise ValueError("PAPER_RISK_EVIDENCE_DISPATCH_REQUIRED")
            dispatch = _dispatch_record_from_json(self.dispatch_json.encode("ascii"))
            original_note = loads_strict(note_payload(dispatch.key, evidence))
            if (
                not isinstance(original_note, dict)
                or canonical_bytes(original_note["evidence"]) != raw_evidence
            ):
                raise ValueError("PAPER_RISK_ORIGINAL_JOURNAL_EVIDENCE_REQUIRED")
        return self

    @model_validator(mode="after")
    def origin_bindings(self) -> Self:  # noqa: C901 -- Preserve each original closed schema plus the distinct zero-fill cancel schema.
        if self.operation == "GENESIS" and any(
            value is not None
            for value in (self.order_json, self.order_evidence_json, self.plan_origin_json)
        ):
            raise ValueError("PAPER_RISK_GENESIS_CANNOT_CARRY_ORDER")
        if self.dispatch_json is not None:
            dispatch = _dispatch_record_from_json(self.dispatch_json.encode("ascii"))
            new_primary = (
                dispatch.key.purpose is DispatchPurpose.PRIMARY
                and self.dispatch_previous_sha256 is None
            )
            if new_primary and self.plan_origin_json is None:
                raise ValueError("PAPER_RISK_NEW_PRIMARY_ORIGIN_REQUIRED")
        elif self.plan_origin_json is not None:
            raise ValueError("PAPER_RISK_ORIGIN_WITHOUT_DISPATCH")
        if self.plan_origin_json is not None:
            origin = loads_strict(_canonical_text(self.plan_origin_json))
            if (
                isinstance(origin, dict)
                and origin.get("format") == "trader.native-setting-origin.v1"
            ):
                _native_setting_origin(self, origin)
                return self
            if (
                isinstance(origin, dict)
                and origin.get("format") == "trader.native-paper-primary-observed.v1"
            ):
                _native_primary_observed_origin(self, origin)
                return self
            if isinstance(origin, dict) and origin.get("format") in {
                "trader.native-paper-protection-origin.v1",
                "trader.native-paper-protection-origin.v2",
            }:
                from trader.store.repos.paper_protection import validate_protection_event  # noqa: PLC0415 -- Recursive defining event schema completes before its helper import.

                validate_protection_event(self)
                return self
            if (
                isinstance(origin, dict)
                and origin.get("format") == "trader.native-paper-primary-query.v1"
            ):
                _native_primary_query_origin(self, origin)
                return self
            if isinstance(origin, dict) and origin.get("format") in {
                "trader.native-paper-entry-cancel-origin.v1",
                "trader.native-paper-entry-cancel-origin.v2",
            }:
                _validate_entry_cancel_event(self)
                return self
            origin = self.financial_origin_projection(origin)
            expected = {
                "format",
                "approval_json",
                "spec_json",
                "facts_json",
                "request_json",
                "record_json",
            }
            expected.update(
                {"management_entry_json"}
                if isinstance(origin, dict)
                and origin.get("format") == "trader.native-plan-origin.v2"
                else set()
            )
            if (
                not isinstance(origin, dict)
                or set(origin) != expected
                or any(type(value) is not str for value in origin.values())
                or origin["format"]
                not in {"trader.native-plan-origin.v1", "trader.native-plan-origin.v2"}
                or origin["record_json"] != self.dispatch_json
            ):
                raise ValueError("PAPER_RISK_ORIGINAL_PLAN_BINDING_REQUIRED")
            for name in expected - {"format"}:
                _canonical_plan_field(name, origin[name])
            self._original_plan_models(origin)
        return self

    @staticmethod
    def financial_origin_projection(origin: object) -> object:
        if not isinstance(origin, dict) or origin.get("format") != ORIGIN_V3:
            return origin
        raw = canonical_bytes(origin)
        _legacy, pending = split_plan_origin(raw)
        management = origin.get("management_entry_json")
        if isinstance(management, str):
            _canonical_plan_field("management_entry_json", management)
        base = loads_strict(financial_plan_origin(raw))
        if not isinstance(base, dict) or pending is None:
            raise ValueError("PAPER_CONDITIONAL_ORIGIN_REQUIRED")
        record = base.get("record_json")
        if not isinstance(record, str):
            raise TypeError("PAPER_CONDITIONAL_DISPATCH_REQUIRED")
        dispatch = DispatchRecord.from_body(loads_strict(record.encode("ascii")))
        validate_plan_fire(pending, pending.intent, dispatch)
        return base

    def _original_plan_models(self, origin: dict[str, object]) -> None:
        # These original models/seals establish DATA agreement, never native custody.
        def text(name: str) -> str:
            value = origin[name]
            if type(value) is not str:
                raise ValueError("PAPER_RISK_ORIGINAL_PLAN_MODEL_REQUIRED")
            return value

        approval = TypeAdapter(ApprovedOrderIntent).validate_json(
            text("approval_json"), strict=True
        )
        spec = TypeAdapter(InstrumentRiskSpec).validate_json(text("spec_json"), strict=True)
        facts = TypeAdapter(PlanFacts).validate_json(text("facts_json"), strict=True)
        request = TypeAdapter(OrderRequest).validate_json(text("request_json"), strict=True)
        approval.verify()
        for model, name in (
            (approval, "approval_json"),
            (spec, "spec_json"),
            (facts, "facts_json"),
            (request, "request_json"),
        ):
            if canonical_bytes(loads_strict(TypeAdapter(type(model)).dump_json(model))) != text(
                name
            ).encode("ascii"):
                raise ValueError("PAPER_RISK_PLAN_MODEL_NONCANONICAL")
        record = DispatchRecord.from_body(loads_strict(text("record_json").encode("ascii")))
        wire = decode(WriteRequest, record.canonical_request)
        if (
            (
                approval.intent_id,
                approval.book,
                approval.venue,
                approval.symbol,
                approval.family,
                approval.side,
            )
            != (
                record.key.intent_id,
                record.scope.book,
                record.instrument.segment,
                record.instrument.symbol,
                record.family,
                record.side,
            )
            or (spec.key, spec.family) != (record.instrument, record.family)
            or (facts.scope, facts.dispatch_key, facts.capabilities.scope)
            != (record.scope, record.key, record.scope)
            or (
                request.scope,
                request.key,
                request.dispatch_key,
                request.client_id,
                request.quantity,
                request.side,
                request.reduce_only,
            )
            != (
                record.scope,
                record.instrument,
                record.key,
                record.client_id,
                record.quantity,
                record.side,
                record.reduce_only,
            )
            or wire.envelope is None
            or wire.envelope != request.envelope
            or wire.client_id != record.client_id
            or wire.intent_id != approval.intent_id
        ):
            raise ValueError("PAPER_RISK_PLAN_MODELS_DISAGREE")

    def to_bytes(self) -> bytes:
        data = canonical_bytes(self.model_dump(mode="json"))
        if type(self) is PaperRiskEvent:
            # Reuse only constructed DATA in this same job; physical replay checks still run.
            once_by_bytes_detached(
                "paper_risk.PaperRiskEvent.from_bytes",
                data,
                lambda: self.model_copy(deep=True),
                lambda value: value.model_copy(deep=True),
            )
        return data

    @classmethod
    def from_bytes(cls, data: bytes) -> Self:
        # Preserve normal subclass decoding; the cache is for this base DATA codec only.
        if cls is not PaperRiskEvent:
            return _paper_risk_event_from_bytes_full(cls, data)

        def parse(kind: type[Self] = cls) -> Self:
            return _paper_risk_event_from_bytes_full(kind, data)

        def detach(value: Self) -> Self:
            return value.model_copy(deep=True)

        return once_by_bytes_detached(
            "paper_risk.PaperRiskEvent.from_bytes",
            data,
            parse,
            detach,
        )


def _paper_risk_event_from_bytes_full[T: PaperRiskEvent](cls: type[T], data: bytes) -> T:
    value = cls.model_validate_json(data, strict=True)
    # The strict boundary already ran every semantic check; retain its exact canonical form.
    if canonical_bytes(value.model_dump(mode="json")) != data:
        raise ValueError("PAPER_RISK_EVENT_CANONICAL_BYTES_REQUIRED")
    return value


class _SettingAuditData(BaseModel):
    """Exact persisted original SettingAuditEntry fields; DATA, not audit custody."""

    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)
    key: InstrumentKey
    operation: Literal["LEVERAGE"]
    leverage: StrictInt = Field(ge=1)
    margin_type: None
    status: Literal["RECORDED"]
    exchange_code: StrictInt | None


class _SettingOutcomeData(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)
    format: Literal["trader.native-setting-outcome.v1"]
    setting_publication_id: Digest
    economic_event_id: Digest
    economic_audit_sequence: SequenceNumber
    economic_cut_sha256: Digest
    result_json: StrictStr
    readback_json: StrictStr
    audit_json: StrictStr


def _native_setting_outcome(
    text: str, request: SettingRequest
) -> tuple[_SettingOutcomeData, VenueResult[VenueConfig]]:
    raw = _canonical_text(text)
    outcome = _SettingOutcomeData.model_validate_json(raw, strict=True)
    if canonical_bytes(outcome.model_dump(mode="json")) != raw:
        raise ValueError("PAPER_NATIVE_SETTING_OUTCOME_NONCANONICAL")
    adapter = TypeAdapter(VenueResult[VenueConfig])
    result = adapter.validate_json(_canonical_text(outcome.result_json), strict=True)
    readback = adapter.validate_json(_canonical_text(outcome.readback_json), strict=True)
    for original, encoded in ((result, outcome.result_json), (readback, outcome.readback_json)):
        if canonical_bytes(loads_strict(adapter.dump_json(original))) != encoded.encode("ascii"):
            raise ValueError("PAPER_NATIVE_SETTING_RESULT_NONCANONICAL")
        snapshot = original.snapshot
        if (
            not original.outcome.data_trustworthy
            or original.outcome.outcome_class is not OutcomeClass.ACCEPTED
            or type(snapshot) is not VenueConfig
            or snapshot.scope != request.scope
            or snapshot.key != request.key
            or snapshot.kind is not ConfigKind.SYMBOL_CONFIG
            or snapshot.margin_type is not MarginType.ISOLATED
            or snapshot.leverage != request.leverage
        ):
            raise ValueError("PAPER_NATIVE_SETTING_ORIGINAL_RESULT_READBACK_REQUIRED")
    audit = _SettingAuditData.model_validate_json(_canonical_text(outcome.audit_json), strict=True)
    if (
        canonical_bytes(plain_object(audit)) != outcome.audit_json.encode("ascii")
        or audit.key != request.key
        or audit.leverage != request.leverage
        or audit.exchange_code != result.outcome.exchange_code
    ):
        raise ValueError("PAPER_NATIVE_SETTING_ORIGINAL_AUDIT_CHANGED")
    return outcome, result


def _native_setting_h5(inputs: RiskInputs, limits: RiskLimitSet, request: SettingRequest) -> None:
    leverage = request.leverage
    if leverage is None or check_setting_change(
        inputs, limits, key=request.key, leverage=leverage, margin_type=MarginType.ISOLATED
    ):
        raise ValueError("PAPER_NATIVE_SETTING_ORIGINAL_H5_REFUSED")


def _native_primary_observed_origin(value: PaperRiskEvent, origin: object) -> dict[str, Any]:
    checked = _primary_observed_data(canonical_bytes(origin).decode("ascii"))
    if (
        value.operation != "JOURNAL"
        or value.dispatch_json is None
        or value.dispatch_previous_sha256 is None
        or value.order_json is None
        or value.order_previous_sha256 is None
        or value.order_evidence_json is None
        or value.risk_codec not in {"UNCHANGED", "STEP"}
        or checked["dispatch_json"] != value.dispatch_json
        or checked["evidence_json"] != value.order_evidence_json
    ):
        raise ValueError("PAPER_PRIMARY_OBSERVED_OUTER_BINDING_CHANGED")
    record = _dispatch_record_from_json(value.dispatch_json.encode("ascii"))
    evidence = TypeAdapter(OrderEvidence).validate_json(value.order_evidence_json, strict=True)
    if (
        record.key.purpose is not DispatchPurpose.PRIMARY
        or record.scope.book is not RiskBook.PAPER
        or record.kind is not JournalOrderKind.ORDER
        or record.reduce_only
        or record.safety_exit
        or evidence.scope != record.scope
        or evidence.key != record.instrument
        or evidence.client_id != record.client_id
        or type(evidence.event) is not OrderEvent
    ):
        raise ValueError("PAPER_PRIMARY_ORIGINAL_SCOPED_EVIDENCE_REQUIRED")
    return checked


def _is_primary_observed(text: str | None) -> bool:
    if text is None:
        return False
    value = loads_strict(text.encode("ascii"))
    return type(value) is dict and value.get("format") == "trader.native-paper-primary-observed.v1"


def _native_primary_query_origin(value: PaperRiskEvent, origin: object) -> dict[str, Any]:
    checked = _primary_query_data(canonical_bytes(origin).decode("ascii"))
    if (
        value.operation != "JOURNAL"
        or value.risk_codec not in {"UNCHANGED", "STEP"}
        or value.dispatch_json is None
        or value.dispatch_previous_sha256 is None
        or value.order_json is None
        or value.order_previous_sha256 is None
        or value.order_evidence_json is None
        or checked["head_publication_id"] != value.parent_publication_id
        or checked["dispatch_json"] != value.dispatch_json
        or checked["evidence_json"] != value.order_evidence_json
    ):
        raise ValueError("PAPER_PRIMARY_QUERY_OUTER_BINDING_CHANGED")
    record = DispatchRecord.from_body(loads_strict(value.dispatch_json.encode("ascii")))
    evidence = TypeAdapter(OrderEvidence).validate_json(value.order_evidence_json, strict=True)
    if (
        record.key.purpose is not DispatchPurpose.PRIMARY
        or record.kind is not JournalOrderKind.ORDER
        or record.scope.book is not RiskBook.PAPER
        or record.reduce_only
        or record.safety_exit
        or evidence.source is not EvidenceSource.QUERY
        or evidence.event is not None
        or type(evidence.result) is not VenueResult
        or type(evidence.result.snapshot) is not VenueOrder
        or evidence.scope != record.scope
        or evidence.key != record.instrument
        or evidence.family is not record.family
        or evidence.client_id != record.client_id
    ):
        raise ValueError("PAPER_PRIMARY_QUERY_ORIGINAL_SCOPED_EVIDENCE_REQUIRED")
    return checked


def _is_primary_query(text: str | None) -> bool:
    if text is None:
        return False
    value = loads_strict(text.encode("ascii"))
    return type(value) is dict and value.get("format") == "trader.native-paper-primary-query.v1"


@dataclass(frozen=True, slots=True)
class VerifiedPrimaryQuery:
    """Replayed immutable QUERY DATA, never a Source loan, capture or permission."""

    event: OutboxEvent
    payload_json: bytes
    dispatch_key: DispatchKey


def _primary_event_data(event: UserEvent) -> bytes:
    # The normal evidence codec may change Decimal scale. Canonicalize its
    # typed values, preserving every actual amount and all non-receiver fields.
    value = TypeAdapter[UserEvent](UserEvent).dump_python(event, mode="python")
    if type(value) is not dict or type(value.get("stamp")) is not dict:
        raise AuditIntegrityError("PAPER_PRIMARY_ORIGINAL_EVENT_DATA_REQUIRED")
    stamp = value["stamp"]
    stamp.pop("received_mono_ns")
    stamp.pop("received_utc_ns")
    return canonical_bytes(value)


def _native_setting_origin(value: PaperRiskEvent, origin: dict[str, object]) -> SettingRequest:
    """Closed persisted setting DATA, not original actor or physical permission."""
    fields = {
        "format",
        "phase",
        "intent_json",
        "answer_json",
        "inputs_json",
        "limits_json",
        "request_json",
        "record_json",
        "outcome_json",
    }
    if (
        set(origin) != fields
        or origin["phase"] not in {"TX1", "TX2", "O2", "SETTING_OUTCOME"}
        or any(type(origin[name]) is not str for name in fields - {"outcome_json"})
        or (origin["outcome_json"] is not None and type(origin["outcome_json"]) is not str)
        or value.operation != "JOURNAL"
        or value.risk_codec != "UNCHANGED"
        or value.order_json is not None
        or value.order_previous_sha256 is not None
        or origin["record_json"] != value.dispatch_json
    ):
        raise ValueError("PAPER_NATIVE_SETTING_ORIGIN_FIELDS_CHANGED")

    def model[T: BaseModel](name: str, kind: type[T]) -> T:
        text = origin[name]
        if type(text) is not str:
            raise ValueError("PAPER_NATIVE_SETTING_MODEL_REQUIRED")

        def parse() -> T:
            raw = _canonical_text(text)
            result = TypeAdapter(kind).validate_json(raw, strict=True)
            if canonical_bytes(plain_object(result)) != raw:
                raise ValueError("PAPER_NATIVE_SETTING_MODEL_NONCANONICAL")
            return result

        def detach(value: T) -> T:
            return value.model_copy(deep=True)

        return once_by_bytes_detached(
            f"paper_risk.native_setting_origin.{name}", text, parse, detach
        )

    intent = model("intent_json", TradeIntent)
    answer = model("answer_json", GateAnswer)
    inputs = model("inputs_json", RiskInputs)
    limits = model("limits_json", RiskLimitSet)
    request = model("request_json", SettingRequest)
    record = DispatchRecord.from_body(loads_strict(_canonical_text(str(origin["record_json"]))))
    approval = answer.approval
    if (
        approval is None
        or record.key.purpose is not DispatchPurpose.SETTING_LEVERAGE
        or record.scope.book is not RiskBook.PAPER
        or record.kind is not None
        or record.client_id is not None
        or record.side is not None
        or record.quantity is not None
        or record.reduce_only
        or record.safety_exit
        or (request.scope, request.key, request.dispatch_key)
        != (record.scope, record.instrument, record.key)
        or (intent.intent_id, intent.book, intent.venue, intent.symbol)
        != (
            record.key.intent_id,
            RiskBook.PAPER,
            record.instrument.segment,
            record.instrument.symbol,
        )
        or (approval.intent_id, approval.book, approval.venue, approval.symbol, approval.family)
        != (intent.intent_id, intent.book, intent.venue, intent.symbol, record.family)
        or inputs.book is not RiskBook.PAPER
        or record.origin.value != intent.origin.value
        or request.leverage is None
        or request.margin_type is not None
        or request.leverage > approval.target_leverage
    ):
        raise ValueError("PAPER_NATIVE_SETTING_PARENT_REQUEST_CHANGED")
    approval.verify()
    _native_setting_h5(inputs, limits, request)
    wire = decode(WriteRequest, record.canonical_request)
    if (
        wire.client_id != wire.request_id
        or record.gate_request_sha256 != record.request_hash
        or wire.intent_id != intent.intent_id
        or wire.venue is not record.scope.venue_id
        or wire.segment != record.instrument.segment.value
        or wire.params.get("symbol") != record.instrument.symbol
        or wire.params.get("leverage") != str(request.leverage)
        or wire.envelope is None
        or wire.envelope.effect is not GateEffect.SETTING
        or wire.envelope.origin is not record.origin
    ):
        raise ValueError("PAPER_NATIVE_SETTING_ORIGINAL_FRAME_CHANGED")
    phase = origin["phase"]
    evidence = (
        None
        if value.order_evidence_json is None
        else _EVIDENCE.validate_json(value.order_evidence_json, strict=True)
    )
    if (
        (phase == "TX1" and evidence is not None)
        or (
            phase == "TX2"
            and (
                type(evidence) is not LocalEvidence
                or evidence.action is not LocalAction.TX2_COMMITTED
            )
        )
        or (
            phase == "O2"
            and (
                type(evidence) is not LocalEvidence
                or evidence.action not in {LocalAction.NOT_SENT, LocalAction.RESTART_NO_TX2}
            )
        )
        or (phase == "SETTING_OUTCOME" and evidence is not None)
        or ((phase == "SETTING_OUTCOME") != (origin["outcome_json"] is not None))
    ):
        raise ValueError("PAPER_NATIVE_SETTING_PHASE_EVIDENCE_CHANGED")
    outcome_text = origin["outcome_json"]
    if type(outcome_text) is str:
        _native_setting_outcome(outcome_text, request)
    return request


def _entry_cancel_origin(value: PaperRiskEvent) -> bool:
    if value.plan_origin_json is None:
        return False
    origin = loads_strict(value.plan_origin_json.encode("ascii"))
    return isinstance(origin, dict) and origin.get("format") in {
        "trader.native-paper-entry-cancel-origin.v1",
        "trader.native-paper-entry-cancel-origin.v2",
    }


def _validate_entry_cancel_event(value: PaperRiskEvent) -> None:
    if value.plan_origin_json is None:
        raise AuditIntegrityError("PAPER_ENTRY_CANCEL_ORIGIN_REQUIRED")
    data, _primary, _initial, _current, _request, record = native_entry_cancel_data(
        value.plan_origin_json
    )
    if (
        value.operation != "JOURNAL"
        or value.risk_codec != "UNCHANGED"
        or value.dispatch_json != data["record_json"]
        or value.order_json is not None
        or value.order_previous_sha256 is not None
        or value.effects
    ):
        raise AuditIntegrityError("PAPER_ENTRY_CANCEL_CLOSED_JOURNAL_REQUIRED")
    evidence = (
        None
        if value.order_evidence_json is None
        else _EVIDENCE.validate_json(value.order_evidence_json, strict=True)
    )
    phase = data["phase"]
    if (
        (phase in {"TX1", "PROTECTION_OUTCOME"} and evidence is not None)
        or (
            phase == "TX2"
            and (
                type(evidence) is not LocalEvidence
                or evidence.action is not LocalAction.TX2_COMMITTED
            )
        )
        or (
            phase == "O2"
            and (
                type(evidence) is not LocalEvidence
                or evidence.action not in {LocalAction.NOT_SENT, LocalAction.RESTART_NO_TX2}
            )
        )
        or record.key.purpose is not DispatchPurpose.CANCEL_ENTRY
    ):
        raise AuditIntegrityError("PAPER_ENTRY_CANCEL_ORIGINAL_PHASE_EVIDENCE_REQUIRED")


def _check_entry_cancel_economic(value: PaperRiskEvent, saved: PaperSaved | None) -> None:
    if value.plan_origin_json is None:
        raise AuditIntegrityError("PAPER_ENTRY_CANCEL_ORIGIN_REQUIRED")
    data, _primary, _initial, current, request, _record = native_entry_cancel_data(
        value.plan_origin_json
    )
    if data["phase"] != "PROTECTION_OUTCOME":
        return
    if saved is None:
        raise AuditIntegrityError("PAPER_ENTRY_CANCEL_ACTUAL_SAVED_OUTCOME_REQUIRED")
    outcome = loads_strict(data["outcome_json"].encode("ascii"))
    if not isinstance(outcome, dict):
        raise AuditIntegrityError("PAPER_ENTRY_CANCEL_OUTCOME_OBJECT_REQUIRED")
    transition = saved.transition
    actual = VenueOrder.model_validate_json(transition.reply_json, strict=True)
    if (
        outcome["saved_event_id"] != saved.event_id
        or outcome["saved_sequence"] != saved.sequence
        or outcome["transition_sha256"] != sha256(encode_transition(transition)).hexdigest()
        or transition.operation != "CANCEL_ORDER"
        or transition.reply_kind != "ORDER"
        or transition.scope != request.scope
        or actual.scope != current.scope
        or actual.key != current.key
        or actual.client_id != current.client_id
        or actual.order_id != current.order_id
        or actual.executed_quantity != current.cumulative_quantity
        or actual.status.value != "CANCELED"
    ):
        raise AuditIntegrityError("PAPER_ENTRY_CANCEL_SAVED_TARGET_OUTCOME_CHANGED")


@dataclass(frozen=True, slots=True)
class _PaperMachineState:
    """Verified replay DATA under the existing journal owner, not a second ledger."""

    dispatches: tuple[tuple[DispatchKey, str], ...] = ()
    orders: tuple[tuple[DispatchKey, str], ...] = ()
    dispatch_states: tuple[tuple[DispatchKey, str], ...] = ()


def _next_machine(value: PaperRiskEvent, before: _PaperMachineState) -> _PaperMachineState:
    if value.dispatch_json is None:
        return before
    record = DispatchRecord.from_body(loads_strict(value.dispatch_json.encode("ascii")))
    dispatches, orders, states = (
        dict(before.dispatches),
        dict(before.orders),
        dict(before.dispatch_states),
    )
    old_dispatch = dispatches.get(record.key)
    expected_dispatch = (
        None if old_dispatch is None else sha256(old_dispatch.encode("ascii")).hexdigest()
    )
    if value.dispatch_previous_sha256 != expected_dispatch:
        raise AuditIntegrityError("PAPER_NATIVE_DISPATCH_PREDECESSOR_CHANGED")
    if old_dispatch is not None:
        original = DispatchRecord.from_body(loads_strict(old_dispatch.encode("ascii")))
        if replace(record, sign_ts_ms=original.sign_ts_ms) != original:
            raise AuditIntegrityError("PAPER_NATIVE_DISPATCH_IMMUTABLE_FIELDS_CHANGED")
    if (
        old_dispatch is None
        and record.key.purpose is DispatchPurpose.PRIMARY
        and value.order_json is None
    ):
        raise AuditIntegrityError("PAPER_NATIVE_PRIMARY_CREATED_ORDER_REQUIRED")
    cancel_text = value.plan_origin_json
    if cancel_text is not None and _entry_cancel_origin(value):
        data, primary, _initial, _current, _request, _record = native_entry_cancel_data(cancel_text)
        if (
            dispatches.get(primary.key) != data["primary_json"]
            or orders.get(primary.key) != data["current_order_json"]
        ):
            raise AuditIntegrityError("PAPER_ENTRY_CANCEL_ACTUAL_PREDECESSOR_CHANGED")
    old_order = orders.get(record.key)
    expected_order = None if old_order is None else sha256(old_order.encode("ascii")).hexdigest()
    if value.order_previous_sha256 != expected_order:
        raise AuditIntegrityError("PAPER_NATIVE_ORDER_PREDECESSOR_CHANGED")
    _next_order(value, old_order)
    if not _setting_dispatch_outcome(value, old_dispatch, states, record):
        _next_dispatch_state(value, old_dispatch, states, record)
    dispatches[record.key] = value.dispatch_json
    if value.order_json is not None:
        orders[record.key] = value.order_json
    return _PaperMachineState(
        tuple(dispatches.items()), tuple(orders.items()), tuple(states.items())
    )


def _next_order(value: PaperRiskEvent, old_order: str | None) -> None:
    if value.order_json is None:
        if old_order is not None:
            raise AuditIntegrityError("PAPER_NATIVE_EXISTING_ORDER_REQUIRED")
        return
    order = _ORDER.validate_json(value.order_json, strict=True)
    if old_order is None:
        seed = OrderRecord(
            scope=order.scope,
            key=order.key,
            family=order.family,
            client_id=order.client_id,
            quantity=order.quantity,
            settle_window_ns=order.settle_window_ns,
            fills_cursor=order.fills_cursor,
            pre_dispatch_position=order.pre_dispatch_position,
            state=OrderState.CREATED,
        )
        if order != seed or value.order_evidence_json is not None:
            raise AuditIntegrityError("PAPER_NATIVE_ORIGINAL_CREATED_SEED_REQUIRED")
    else:
        before = _ORDER.validate_json(old_order, strict=True)
        if value.order_evidence_json is None:
            expected = before
        else:
            evidence = _EVIDENCE.validate_json(value.order_evidence_json, strict=True)
            expected, _ = apply_evidence(before, evidence)
        if expected != order:
            raise AuditIntegrityError("PAPER_NATIVE_ORIGINAL_ORDER_REPLAY_CHANGED")


def _setting_dispatch_outcome(
    value: PaperRiskEvent,
    old_dispatch: str | None,
    states: dict[DispatchKey, str],
    record: DispatchRecord,
) -> bool:
    if value.operation != "JOURNAL" or value.plan_origin_json is None:
        return False
    origin = loads_strict(_canonical_text(value.plan_origin_json))
    if (
        isinstance(origin, dict)
        and _entry_cancel_origin(value)
        and origin.get("phase") == "PROTECTION_OUTCOME"
    ):
        _validate_entry_cancel_event(value)
        if old_dispatch is None or states.get(record.key) != "SENT":
            raise AuditIntegrityError("PAPER_ENTRY_CANCEL_OUTCOME_FROM_STATE_REFUSED")
        states[record.key] = "OUTCOME"
        return True
    if (
        isinstance(origin, dict)
        and origin.get("format")
        in {"trader.native-paper-protection-origin.v1", "trader.native-paper-protection-origin.v2"}
        and origin.get("phase") == "PROTECTION_OUTCOME"
    ):
        from trader.store.repos.paper_protection import validate_protection_event  # noqa: PLC0415 -- Recursive defining event schema completes before its helper import.

        validate_protection_event(value)
        if old_dispatch is None or states.get(record.key) != "SENT":
            raise AuditIntegrityError("PAPER_PROTECTION_OUTCOME_FROM_STATE_REFUSED")
        states[record.key] = "OUTCOME"
        return True
    if (
        not isinstance(origin, dict)
        or origin.get("format") != "trader.native-setting-origin.v1"
        or origin.get("phase") != "SETTING_OUTCOME"
    ):
        return False
    _native_setting_origin(value, origin)
    if old_dispatch is None or states[record.key] != "SENT":
        raise AuditIntegrityError("PAPER_NATIVE_SETTING_OUTCOME_FROM_STATE_REFUSED")
    states[record.key] = "OUTCOME"
    return True


def _next_dispatch_state(
    value: PaperRiskEvent,
    old_dispatch: str | None,
    states: dict[DispatchKey, str],
    record: DispatchRecord,
) -> None:
    if old_dispatch is None:
        states[record.key] = "CREATED"
    if value.order_evidence_json is None:
        return
    evidence = _EVIDENCE.validate_json(value.order_evidence_json, strict=True)
    if type(evidence) is not LocalEvidence:
        if value.order_json is None:
            raise AuditIntegrityError("PAPER_NATIVE_SYSTEM_LOCAL_EVIDENCE_REQUIRED")
        return
    if evidence.observed_mono_ns < 0:
        raise AuditIntegrityError("PAPER_NATIVE_LOCAL_TIME_REFUSED")
    current = states[record.key]
    if evidence.action is LocalAction.TX2_COMMITTED:
        if (
            current != "CREATED"
            or evidence.sent_exchange_ms is None
            or evidence.acceptance_horizon_mono_ns is None
        ):
            raise AuditIntegrityError("PAPER_NATIVE_TX2_FROM_STATE_REFUSED")
        if (
            evidence.sent_exchange_ms < 0
            or evidence.acceptance_horizon_mono_ns < evidence.observed_mono_ns
        ):
            raise AuditIntegrityError("PAPER_NATIVE_TX2_TIMING_REFUSED")
        states[record.key] = "SENT"
    elif evidence.action in {LocalAction.NOT_SENT, LocalAction.RESTART_NO_TX2}:
        if current not in {"CREATED", "NOT_SENT"}:
            raise AuditIntegrityError("PAPER_NATIVE_O2_FROM_STATE_REFUSED")
        states[record.key] = "NOT_SENT"
    elif value.order_json is None:
        raise AuditIntegrityError("PAPER_NATIVE_SYSTEM_ACTION_REFUSED")


@dataclass(frozen=True, slots=True)
class PaperRiskPublication:
    """Actual audited coordinates; financial/risk replay is independently required."""

    event_id: str
    audit_sequence: int
    value: PaperRiskEvent
    machine: _PaperMachineState


def _native_system_journal_value(
    current: PaperRiskPublication,
    cut: PaperFinancialCut,
    record: DispatchRecord,
    evidence: LocalEvidence | None,
    *,
    origin_json: str | None,
) -> PaperRiskEvent:
    """Original no-order SYSTEM journal DATA; never an actor or FULL witness."""
    if type(origin_json) is str:
        protection_origin = loads_strict(origin_json.encode("ascii"))
        if type(protection_origin) is dict and protection_origin.get("format") in {
            "trader.native-paper-protection-origin.v1",
            "trader.native-paper-protection-origin.v2",
        }:
            from trader.store.repos.paper_protection import protection_journal_value  # noqa: PLC0415 -- Recursive defining event schema completes before its helper import.

            value = protection_journal_value(
                current, cut, record, evidence, origin_json=origin_json
            )
            _next_machine(value, current.machine)
            return value
    is_entry_cancel = False
    if type(origin_json) is str:
        document = loads_strict(origin_json.encode("ascii"))
        is_entry_cancel = isinstance(document, dict) and document.get("format") in {
            "trader.native-paper-entry-cancel-origin.v1",
            "trader.native-paper-entry-cancel-origin.v2",
        }
        if is_entry_cancel:
            native_entry_cancel_data(origin_json)
    if not is_entry_cancel and (
        type(current) is not PaperRiskPublication
        or type(origin_json) is not str
        or type(record) is not DispatchRecord
        or record.scope.book is not RiskBook.PAPER
        or record.key.purpose is not DispatchPurpose.SETTING_LEVERAGE
        or record.kind is not None
        or record.client_id is not None
        or record.side is not None
        or record.quantity is not None
        or record.reduce_only
        or record.safety_exit
    ):
        raise RepositoryConflictError("PAPER_SYSTEM_ORIGINAL_NO_ORDER_REQUIRED")
    if evidence is not None and (
        type(evidence) is not LocalEvidence
        or evidence.action
        not in {LocalAction.TX2_COMMITTED, LocalAction.NOT_SENT, LocalAction.RESTART_NO_TX2}
    ):
        raise RepositoryConflictError("PAPER_SYSTEM_ORIGINAL_LOCAL_EVIDENCE_REQUIRED")
    old_dispatch = dict(current.machine.dispatches).get(record.key)
    if dict(current.machine.orders).get(record.key) is not None:
        raise RepositoryConflictError("PAPER_SYSTEM_CANNOT_BORROW_PRIMARY_ORDER")
    if evidence is not None and old_dispatch is None:
        raise RepositoryConflictError("PAPER_SYSTEM_EXISTING_TX1_REQUIRED")
    note = None if evidence is None else loads_strict(note_payload(record.key, evidence))
    if note is not None and not isinstance(note, dict):
        raise RepositoryError("PAPER_SYSTEM_ORIGINAL_NOTE_REQUIRED")
    value = PaperRiskEvent(
        format="trader.paper-risk-publication.v2",
        operation="JOURNAL",
        parent_publication_id=current.event_id,
        policy_sha256=cut.policy_sha256,
        economic_event_id=current.value.economic_event_id,
        economic_audit_sequence=current.value.economic_audit_sequence,
        economic_cut_sha256=sha256(encode_financial(cut)).hexdigest(),
        risk_codec="UNCHANGED",
        risk_json=None,
        risk_payload_sha256=None,
        risk_audit_sequences=(),
        dispatch_previous_sha256=(
            None if old_dispatch is None else sha256(old_dispatch.encode("ascii")).hexdigest()
        ),
        dispatch_json=canonical_bytes(record.body()).decode("ascii"),
        effects={},
        order_previous_sha256=None,
        order_json=None,
        order_evidence_json=None
        if note is None
        else canonical_bytes(note["evidence"]).decode("ascii"),
        plan_origin_json=origin_json,
    )
    _next_machine(value, current.machine)
    return value


def _check_primary_observed_fill(
    origin: dict[str, Any], observed_saved: PaperSaved, event: OrderEvent
) -> None:
    fills = TypeAdapter(tuple[str, ...]).validate_json(origin["fill_ids_json"], strict=True)
    if fills:
        matching = tuple(
            f.fill for f in observed_saved.transition.fills if f.fill.trade_id in fills
        )
        if len(matching) != 1 or fills != (event.trade_id,):
            raise AuditIntegrityError("PAPER_PRIMARY_ORIGINAL_FILL_ANCESTRY_REQUIRED")
        fill = matching[0]
        if (
            fill.order_id != event.order_id
            or fill.client_id != event.client_id
            or fill.key != event.key
            or fill.scope != event.stamp.scope
            or fill.side != event.side
            or fill.quantity != event.last_quantity
            or fill.price != event.last_price
            or fill.commission != event.commission
            or fill.commission_asset != event.commission_asset
            or fill.realized_pnl != event.realized_pnl
            or fill.event_time_ms != event.order_trade_time_ms
        ):
            raise AuditIntegrityError("PAPER_PRIMARY_ORIGINAL_FILL_FACTS_CHANGED")


PAPER_PRIMARY_EFFECT_COMPLETION_KIND = "PAPER_PRIMARY_EFFECT_COMPLETION_V1"
PAPER_PRIMARY_EFFECT_COMPLETION_ACTION = "PAPER_PRIMARY_EFFECT_COMPLETION"
_EFFECTS: TypeAdapter[tuple[OrderEffect, ...]] = TypeAdapter(tuple[OrderEffect, ...])
# The closed discharge table. A reservation kind is discharged ONLY by the H1 lifecycle the
# debt publication itself committed. Every other kind has no native PAPER executor: it is
# refused and its debt stays (an in-Writer comparison is never an executed effect).
_RESERVATION_EFFECTS = frozenset(
    {EffectKind.RELEASE_UNFILLED, EffectKind.KEEP_RESERVATION, EffectKind.RELEASE_RESERVATION}
)
_UNAVAILABLE_EFFECTS = frozenset(
    {
        EffectKind.VERIFY_ORDER,
        EffectKind.PROTECT_FILL,
        EffectKind.ADOPT,
        EffectKind.TWO_STABLE_READS,
        EffectKind.INCIDENT,
        EffectKind.CHECK_EXCESS,
        EffectKind.FREEZE_ENTRY,
        EffectKind.QUARANTINE_ENTRY,
        EffectKind.CLOCK_RESYNC,
        EffectKind.INTENT_FAILED,
        EffectKind.HOLD_SYMBOL_LOCK,
    }
)
# The kinds a durable completion row may name (the closed codec). Product value: exactly the
# discharge table above; kept as its own name so the codec never borrows the rule dispatch.
_COMPLETION_ROW_KINDS = _RESERVATION_EFFECTS
# The ONE audit anchor a completion row may have: (action, book, component, database_name,
# actor, risk_record_hash), as PaperRiskRepository's own context appends it.
_COMPLETION_AUDIT_OWNER: tuple[object, ...] = (
    PAPER_PRIMARY_EFFECT_COMPLETION_ACTION,
    RiskBook.PAPER.value,
    "paper.risk",
    "paper.db",
    "SYSTEM",
    None,
)
# One replay entry: (completion row, debt row, audit anchor, audit payload).
_COMPLETION_ENTRY_FIELDS = 4
_RELEASED_ORDER_STATES = frozenset({OrderState.CANCELED, OrderState.EXPIRED, OrderState.REJECTED})
_DISCHARGE_FIELDS = frozenset({"rule", "reservation_id", "reservation_event_id", "units"})
_DISCHARGE_RULES = frozenset({"H1_TERMINAL_IN_PUBLICATION", "H1_UNKNOWN_IN_PUBLICATION"})
_DIGEST_TEXT = re.compile(r"[0-9a-f]{64}")
_UNITS_TEXT = re.compile(r"(0|[1-9][0-9]*)/[1-9][0-9]*")


class NativePaperPrimaryReadDeadlineError(RepositoryConflictError):
    """The original physical Writer history read exceeded its absolute horizon."""


class PaperPrimaryEffectRefusedError(RepositoryConflictError):
    """Typed refusal of ONE effect; nothing was written and the whole debt stays pending."""

    def __init__(self, code: str, publication_id: str, effect_index: int, kind: EffectKind) -> None:
        super().__init__(code)
        self.code = code
        self.publication_id = publication_id
        self.effect_index = effect_index
        self.kind = kind


def _discharge_row(row: object) -> bool:
    if type(row) is not dict or set(row) != _DISCHARGE_FIELDS:
        return False
    rule, reservation, event, units = (
        row["rule"],
        row["reservation_id"],
        row["reservation_event_id"],
        row["units"],
    )
    return (
        type(rule) is str
        and rule in _DISCHARGE_RULES
        and type(reservation) is str
        and bool(reservation)
        and type(event) is str
        and _DIGEST_TEXT.fullmatch(event) is not None
        and (units is None or (type(units) is str and _UNITS_TEXT.fullmatch(units) is not None))
    )


class PaperPrimaryEffectCompletion(BaseModel):
    """Writer-derived discharge DATA of ONE debt; never a caller verdict, witness or approval.

    Every field is re-derived from the debt publication's own durable bytes at write AND at
    each read. Chain or head coordinates are deliberately absent: the debt identity alone is
    the idempotence key, so a later retry derives byte-identical content.
    """

    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)
    format: Literal["trader.native-paper-primary-effect-completion.v1"]
    publication_id: Digest
    publication_audit_sequence: SequenceNumber
    dispatch_key: tuple[StrictStr, StrictStr, StrictInt, StrictInt]
    saved_sequence: Annotated[StrictInt, Field(ge=0)]
    event_ordinal: Annotated[StrictInt, Field(ge=0)]
    effects_json: StrictStr
    discharges_json: StrictStr

    @model_validator(mode="after")
    def closed_rows(self) -> Self:
        self.key()
        effects = _EFFECTS.validate_json(_canonical_text(self.effects_json), strict=True)
        rows = loads_strict(_canonical_text(self.discharges_json))
        if (
            not effects
            or type(rows) is not list
            or len(rows) != len(effects)
            or not all(_discharge_row(row) for row in rows)
            or any(effect.kind not in _COMPLETION_ROW_KINDS for effect in effects)
        ):
            raise ValueError("PAPER_PRIMARY_EFFECT_COMPLETION_ROWS_CHANGED")
        return self

    def key(self) -> DispatchKey:
        intent_id, purpose, attempt, part = self.dispatch_key
        return DispatchKey(intent_id, DispatchPurpose(purpose), attempt, part)

    def to_bytes(self) -> bytes:
        if type(self) is not PaperPrimaryEffectCompletion:
            raise TypeError("PAPER_PRIMARY_EFFECT_EXACT_COMPLETION_REQUIRED")
        checked = PaperPrimaryEffectCompletion.model_validate_json(
            self.model_dump_json(), strict=True
        )
        return canonical_bytes(checked.model_dump(mode="json"))

    @classmethod
    def from_bytes(cls, raw: bytes) -> "PaperPrimaryEffectCompletion":
        value = cls.model_validate_json(raw, strict=True)
        if value.to_bytes() != raw:
            raise ValueError("PAPER_PRIMARY_EFFECT_COMPLETION_CANONICAL_BYTES_REQUIRED")
        return value


def _step_reservation(
    value: PaperRiskEvent, record: DispatchRecord, order: OrderRecord
) -> ReservationItem | None:
    """The ONE original reservation item this publication's own STEP replaced, or None."""
    if value.risk_codec != "STEP" or value.risk_json is None:
        return None
    step = decode_paper_step(value.risk_json.encode("ascii"))
    matches = tuple(
        item
        for _index, item in step.ledger_items
        if (
            item.spec.original.intent_id == record.key.intent_id
            and item.spec.original.key == order.key
            and item.spec.original.quantity == Fraction(order.quantity)
            and item.binding is not None
            and item.binding.book is RiskBook.PAPER
            and item.binding.key == order.key
            and item.binding.client_order_id == order.client_id
            and item.binding.trade_ref == item.spec.original.trade_ref
        )
    )
    if len(matches) != 1 or matches[0].conflicts:
        return None
    return matches[0]


@dataclass(frozen=True, slots=True)
class _CommittedLifecycle:
    """The H1 facts ONE publication's own evidence committed into its own STEP item."""

    cause: str
    terminal: tuple[ReservationEvent, ...]
    unknown: tuple[ReservationEvent, ...]


def _committed_lifecycle(
    value: PaperRiskEvent, record: DispatchRecord, item: ReservationItem
) -> _CommittedLifecycle:
    if value.order_evidence_json is None:
        raise AuditIntegrityError("PAPER_PRIMARY_EFFECT_DEBT_PUBLICATION_REQUIRED")
    evidence = TypeAdapter(OrderEvidence).validate_json(value.order_evidence_json, strict=True)
    note = loads_strict(note_payload(record.key, evidence))
    if type(note) is not dict:
        raise AuditIntegrityError("PAPER_PRIMARY_EFFECT_DEBT_PUBLICATION_REQUIRED")
    cause = content_hash({"dk": canonical_bytes(note["key"]).decode("ascii"), "evidence": note})
    mine = tuple(event for event in item.events if event.event_id == cause)
    return _CommittedLifecycle(
        cause,
        tuple(event for event in mine if event.kind is ReservationEventKind.TERMINAL),
        tuple(event for event in mine if event.kind is ReservationEventKind.UNKNOWN),
    )


def _keep_discharge(
    effect: OrderEffect, order: OrderRecord, item: ReservationItem, facts: _CommittedLifecycle
) -> tuple[str, Fraction | None] | str:
    if any(event.kind is ReservationEventKind.TERMINAL for event in item.events):
        # Measured (native_paper.py, _primary_observed_terminal): a terminal STREAM event
        # without a native quantity emits KEEP_RESERVATION while H1 commits TERMINAL. The
        # ledger did the opposite of the effect, so this is refused and reported, never ACKed.
        return "PAPER_PRIMARY_EFFECT_KEEP_RESERVATION_TERMINAL_COMMITTED"
    if (
        len(facts.unknown) != 1
        or order.state is not OrderState.UNKNOWN
        or effect.quantity is not None
    ):
        return "PAPER_PRIMARY_EFFECT_KEEP_RESERVATION_NOT_COMMITTED"
    return "H1_UNKNOWN_IN_PUBLICATION", None


def _reservation_discharge(
    effect: OrderEffect, order: OrderRecord, item: ReservationItem, facts: _CommittedLifecycle
) -> tuple[str, Fraction | None] | str:
    """(rule, units) when the committed H1 fact discharges ``effect``; else a refusal code."""
    if effect.kind is EffectKind.KEEP_RESERVATION:
        return _keep_discharge(effect, order, item, facts)
    cumulative = Fraction(order.cumulative_quantity)
    released = (
        len(facts.terminal) == 1
        and facts.terminal[0].units == cumulative
        and item.unfilled_units == 0
    )
    if effect.kind is EffectKind.RELEASE_UNFILLED:
        if (
            not released
            or order.state not in _RELEASED_ORDER_STATES
            or effect.quantity is None
            or Fraction(effect.quantity) != Fraction(order.quantity) - cumulative
        ):
            return "PAPER_PRIMARY_EFFECT_RELEASE_UNFILLED_NOT_COMMITTED"
        return "H1_TERMINAL_IN_PUBLICATION", cumulative
    if effect.kind is not EffectKind.RELEASE_RESERVATION:
        return "PAPER_PRIMARY_EFFECT_KIND_UNSUPPORTED"
    if not released or cumulative != 0 or effect.quantity is not None:
        return "PAPER_PRIMARY_EFFECT_RELEASE_RESERVATION_NOT_COMMITTED"
    return "H1_TERMINAL_IN_PUBLICATION", cumulative


def _primary_effect_discharge(
    event_id: str, value: PaperRiskEvent, origin: dict[str, Any], index: int, effect: OrderEffect
) -> dict[str, object]:
    def refused(code: str) -> PaperPrimaryEffectRefusedError:
        return PaperPrimaryEffectRefusedError(code, event_id, index, effect.kind)

    if effect.kind in _UNAVAILABLE_EFFECTS:
        raise refused("PAPER_PRIMARY_EFFECT_EXECUTOR_UNAVAILABLE")
    if effect.kind not in _RESERVATION_EFFECTS:
        raise refused("PAPER_PRIMARY_EFFECT_KIND_UNSUPPORTED")
    if origin["disposition"] != "APPLIED":
        # A DUPLICATE delivery runs no lifecycle; it never borrows its twin's discharge.
        raise refused("PAPER_PRIMARY_EFFECT_DUPLICATE_COMMITTED_NO_LIFECYCLE")
    if value.order_json is None or value.dispatch_json is None:
        raise AuditIntegrityError("PAPER_PRIMARY_EFFECT_DEBT_PUBLICATION_REQUIRED")
    record = DispatchRecord.from_body(loads_strict(value.dispatch_json.encode("ascii")))
    order = _ORDER.validate_json(value.order_json, strict=True)
    item = _step_reservation(value, record, order)
    if item is None:
        raise refused("PAPER_PRIMARY_EFFECT_RESERVATION_STEP_REQUIRED")
    facts = _committed_lifecycle(value, record, item)
    result = _reservation_discharge(effect, order, item, facts)
    if isinstance(result, str):
        raise refused(result)
    rule, units = result
    return {
        "rule": rule,
        "reservation_id": item.spec.original.reservation_id,
        "reservation_event_id": facts.cause,
        "units": None if units is None else f"{units.numerator}/{units.denominator}",
    }


def primary_effect_debt(event_id: str, value: PaperRiskEvent) -> PaperPrimaryEffectDebt | None:
    """The debt identity one publication's own bytes define; None when it carries no effect."""
    text = value.plan_origin_json
    if text is not None and _is_primary_query(text):
        origin = _native_primary_query_origin(value, loads_strict(text.encode("ascii")))
        effects = _EFFECTS.validate_json(origin["effects_json"], strict=True)
        if not effects:
            return None
        record = DispatchRecord.from_body(loads_strict(origin["dispatch_json"].encode("ascii")))
        return PaperPrimaryEffectDebt(event_id, record.key, origin["served_sequence"], 0, effects)
    if text is None or not _is_primary_observed(text):
        return None
    origin = _native_primary_observed_origin(value, loads_strict(text.encode("ascii")))
    effects = _EFFECTS.validate_json(origin["effects_json"], strict=True)
    if not effects:
        return None
    record = DispatchRecord.from_body(loads_strict(origin["dispatch_json"].encode("ascii")))
    return PaperPrimaryEffectDebt(
        event_id, record.key, origin["saved_sequence"], origin["event_ordinal"], effects
    )


def derive_primary_effect_completion(
    event_id: str, audit_sequence: int, value: PaperRiskEvent
) -> PaperPrimaryEffectCompletion:
    """Re-derive the WHOLE completion of one debt from its publication's durable bytes.

    Pure DATA calculation: no caller result, verdict or witness exists as an input. Raises
    PaperPrimaryEffectRefusedError for the first effect that is not discharged, so a debt
    is completed only when EVERY effect of it is discharged.
    """
    debt = primary_effect_debt(event_id, value)
    if debt is None or value.plan_origin_json is None:
        raise AuditIntegrityError("PAPER_PRIMARY_EFFECT_DEBT_PUBLICATION_REQUIRED")
    origin = _native_primary_observed_origin(
        value, loads_strict(value.plan_origin_json.encode("ascii"))
    )
    rows = [
        _primary_effect_discharge(event_id, value, origin, index, effect)
        for index, effect in enumerate(debt.effects)
    ]
    key = debt.dispatch_key
    return PaperPrimaryEffectCompletion(
        format="trader.native-paper-primary-effect-completion.v1",
        publication_id=event_id,
        publication_audit_sequence=audit_sequence,
        dispatch_key=(key.intent_id, key.purpose.value, key.attempt, key.slice),
        saved_sequence=debt.saved_sequence,
        event_ordinal=debt.event_ordinal,
        effects_json=origin["effects_json"],
        discharges_json=canonical_bytes(rows).decode("ascii"),
    )


def check_primary_effect_completion(
    row: OutboxEvent,
    debt: OutboxEvent,
    audit_anchor: object,
    audit_payload: object,
    *,
    head_sequence: int,
) -> PaperPrimaryEffectCompletion:
    """Pure replay check of ONE completion row against its debt publication row.

    The caller supplies only DATA it read from the SAME verified outbox and audit:
    ``audit_anchor`` is the (action, book, component, database_name, actor,
    risk_record_hash) tuple of the audit row at ``row.audit_sequence``, ``audit_payload``
    that row's payload, ``head_sequence`` the replay-verified head publication's outbox
    sequence. The check is exactly as strong as the write: the exact audit owner, the
    payload join, the order, the head bound and the whole re-derived completion.
    """
    if (
        type(audit_anchor) is not tuple
        or len(audit_anchor) != len(_COMPLETION_AUDIT_OWNER)
        or any(
            type(actual) is not type(expected) or actual != expected
            for actual, expected in zip(audit_anchor, _COMPLETION_AUDIT_OWNER, strict=True)
        )
    ):
        raise AuditIntegrityError("PAPER_PRIMARY_EFFECT_COMPLETION_AUDIT_OWNER_CHANGED")
    if (
        type(row) is not OutboxEvent
        or type(debt) is not OutboxEvent
        or row.kind != PAPER_PRIMARY_EFFECT_COMPLETION_KIND
        or debt.kind != PAPER_RISK_EVENT_KIND
        or audit_payload != row.payload
    ):
        raise AuditIntegrityError("PAPER_PRIMARY_EFFECT_COMPLETION_OUTBOX_CHANGED")
    if debt.sequence >= row.sequence or debt.audit_sequence >= row.audit_sequence:
        raise AuditIntegrityError("PAPER_PRIMARY_EFFECT_COMPLETION_ORDER_CHANGED")
    if type(head_sequence) is not int or debt.sequence > head_sequence:
        raise AuditIntegrityError("PAPER_PRIMARY_EFFECT_COMPLETION_BEYOND_VERIFIED_HEAD")
    try:
        value = PaperPrimaryEffectCompletion.from_bytes(canonical_bytes(row.payload))
        expected = derive_primary_effect_completion(
            debt.event_id,
            debt.audit_sequence,
            PaperRiskEvent.from_bytes(canonical_bytes(debt.payload)),
        )
    except (ValueError, TypeError, InvalidCommit) as error:
        raise AuditIntegrityError("PAPER_PRIMARY_EFFECT_COMPLETION_UNVERIFIED") from error
    if expected != value or expected.to_bytes() != canonical_bytes(row.payload):
        raise AuditIntegrityError("PAPER_PRIMARY_EFFECT_COMPLETION_CHANGED")
    return value


def check_primary_effect_completions(
    entries: tuple[tuple[OutboxEvent, OutboxEvent, object, object], ...],
    *,
    head_sequence: int,
) -> dict[str, tuple[OutboxEvent, PaperPrimaryEffectCompletion]]:
    """Pure replay check of EVERY completion row of one journal, in outbox order.

    Each entry is (completion row, its debt publication row, audit anchor, audit payload)
    as ``check_primary_effect_completion`` takes them. Every row must verify; a second row
    for one publication raises. The write path and any later replay share this function.
    """
    if type(entries) is not tuple:
        raise AuditIntegrityError("PAPER_PRIMARY_EFFECT_COMPLETION_OUTBOX_CHANGED")
    completed: dict[str, tuple[OutboxEvent, PaperPrimaryEffectCompletion]] = {}
    for entry in entries:
        if type(entry) is not tuple or len(entry) != _COMPLETION_ENTRY_FIELDS:
            raise AuditIntegrityError("PAPER_PRIMARY_EFFECT_COMPLETION_OUTBOX_CHANGED")
        row, debt, anchor, payload = entry
        value = check_primary_effect_completion(
            row, debt, anchor, payload, head_sequence=head_sequence
        )
        if value.publication_id in completed:
            raise AuditIntegrityError("PAPER_PRIMARY_EFFECT_COMPLETION_DUPLICATED")
        completed[value.publication_id] = (row, value)
    return completed


# R6 section 3.7 completion DATA. These functions are deliberately not connected
# to the Writer, pending-debt index or receiver. VerifiedPrimaryQuery is replayed
# DATA supplied by the original journal, not a caller-issued completion authority.
PAPER_PRIMARY_EFFECT_COMPLETION_V2_KIND = "PAPER_PRIMARY_EFFECT_COMPLETION_V2"
PAPER_PRIMARY_EFFECT_COMPLETION_V2_ACTION = "PAPER_PRIMARY_EFFECT_COMPLETION_V2"
_COMPLETION_V2_AUDIT_OWNER: tuple[object, ...] = (
    PAPER_PRIMARY_EFFECT_COMPLETION_V2_ACTION,
    RiskBook.PAPER.value,
    "paper.risk",
    "paper.db",
    "SYSTEM",
    None,
)
_QUERY_UNRESOLVED_EFFECTS = frozenset(
    {
        EffectKind.VERIFY_ORDER,
        EffectKind.FREEZE_ENTRY,
        EffectKind.INCIDENT,
        EffectKind.ADOPT,
        EffectKind.TWO_STABLE_READS,
        EffectKind.CHECK_EXCESS,
    }
)
_COMPLETION_V2_ROWS = {
    EffectKind.VERIFY_ORDER: ("E2_QUERY_JOURNAL", frozenset({"rule", "query_publication_id"})),
    EffectKind.FREEZE_ENTRY: ("E2_QUERY_RESOLVED", frozenset({"rule", "query_publication_id"})),
    EffectKind.ADOPT: ("E2_QUERY_STABLE", frozenset({"rule", "first_query_id", "second_query_id"})),
    EffectKind.TWO_STABLE_READS: (
        "E2_QUERY_STABLE",
        frozenset({"rule", "first_query_id", "second_query_id"}),
    ),
    EffectKind.PROTECT_FILL: (
        "PROTECTION_CHECKPOINT",
        frozenset({"rule", "checkpoint_event_id", "saved_event_id"}),
    ),
}
_COMPLETION_V2_STABLE_COUNT = 2


def _reservation_row_v2(effect: OrderEffect, row: object) -> bool:
    if not _discharge_row(row) or type(row) is not dict:
        return False
    if effect.kind is EffectKind.KEEP_RESERVATION:
        return row["rule"] == "H1_UNKNOWN_IN_PUBLICATION" and row["units"] is None
    units = row["units"]
    return (
        row["rule"] == "H1_TERMINAL_IN_PUBLICATION"
        and type(units) is str
        and f"{Fraction(units).numerator}/{Fraction(units).denominator}" == units
    )


def _discharge_row_v2(effect: OrderEffect, row: object) -> bool:
    if effect.kind in _RESERVATION_EFFECTS:
        return _reservation_row_v2(effect, row)
    spec = _COMPLETION_V2_ROWS.get(effect.kind)
    if spec is None or type(row) is not dict or set(row) != spec[1]:
        return False
    rule = row["rule"]
    if type(rule) is not str:
        return False
    if effect.kind is EffectKind.PROTECT_FILL:
        if rule not in {"PROTECTION_CHECKPOINT_VERIFIED", "PROTECTION_CHECKPOINT_FLAT"}:
            return False
    elif rule != spec[0]:
        return False
    return all(
        type(value) is str and _DIGEST_TEXT.fullmatch(value) is not None
        for name, value in row.items()
        if name != "rule"
    )


class PaperPrimaryEffectCompletionV2(BaseModel):
    """Closed discharge DATA; parsing never completes a debt or checks a checkpoint."""

    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)
    format: Literal["trader.native-paper-primary-effect-completion.v2"]
    publication_id: Digest
    publication_audit_sequence: SequenceNumber
    dispatch_key: tuple[StrictStr, StrictStr, StrictInt, StrictInt]
    saved_sequence: Annotated[StrictInt, Field(ge=0)]
    event_ordinal: Annotated[StrictInt, Field(ge=0)]
    effects_json: StrictStr
    discharges_json: StrictStr

    @model_validator(mode="after")
    def closed_rows(self) -> Self:
        self.key()
        effects = _EFFECTS.validate_json(_canonical_text(self.effects_json), strict=True)
        rows = loads_strict(_canonical_text(self.discharges_json))
        if (
            not effects
            or type(rows) is not list
            or len(rows) != len(effects)
            or not all(
                _discharge_row_v2(effect, row) for effect, row in zip(effects, rows, strict=True)
            )
        ):
            raise ValueError("PAPER_PRIMARY_EFFECT_COMPLETION_V2_ROWS_CHANGED")
        stable = [
            (effect.kind, row)
            for effect, row in zip(effects, rows, strict=True)
            if effect.kind in {EffectKind.ADOPT, EffectKind.TWO_STABLE_READS}
        ]
        if stable and (
            len(stable) != _COMPLETION_V2_STABLE_COUNT
            or {kind for kind, _row in stable} != {EffectKind.ADOPT, EffectKind.TWO_STABLE_READS}
            or stable[0][1] != stable[1][1]
            or stable[0][1]["first_query_id"] == stable[0][1]["second_query_id"]
        ):
            raise ValueError("PAPER_PRIMARY_EFFECT_COMPLETION_V2_STABLE_PAIR_REQUIRED")
        return self

    def key(self) -> DispatchKey:
        intent_id, purpose, attempt, part = self.dispatch_key
        key = DispatchKey(intent_id, DispatchPurpose(purpose), attempt, part)
        if key.purpose is not DispatchPurpose.PRIMARY:
            raise ValueError("PAPER_PRIMARY_EFFECT_COMPLETION_V2_PRIMARY_REQUIRED")
        return key

    def to_bytes(self) -> bytes:
        if type(self) is not PaperPrimaryEffectCompletionV2:
            raise TypeError("PAPER_PRIMARY_EFFECT_EXACT_COMPLETION_V2_REQUIRED")
        checked = PaperPrimaryEffectCompletionV2.model_validate_json(
            self.model_dump_json(), strict=True
        )
        return canonical_bytes(checked.model_dump(mode="json"))

    @classmethod
    def from_bytes(cls, raw: bytes) -> "PaperPrimaryEffectCompletionV2":
        if type(raw) is not bytes:
            raise TypeError("PAPER_PRIMARY_EFFECT_COMPLETION_V2_BYTES_REQUIRED")
        value = cls.model_validate_json(raw, strict=True)
        if value.to_bytes() != raw:
            raise ValueError("PAPER_PRIMARY_EFFECT_COMPLETION_V2_CANONICAL_BYTES_REQUIRED")
        return value


def _completion_v2_publication(row: OutboxEvent) -> PaperRiskEvent:
    if (
        type(row) is not OutboxEvent
        or row.kind != PAPER_RISK_EVENT_KIND
        or type(row.sequence) is not int
        or row.sequence <= 0
        or type(row.audit_sequence) is not int
        or row.audit_sequence <= 0
        or type(row.event_id) is not str
        or _DIGEST_TEXT.fullmatch(row.event_id) is None
        or type(row.payload) is not dict
    ):
        raise AuditIntegrityError("PAPER_PRIMARY_EFFECT_V2_PUBLICATION_REQUIRED")
    return PaperRiskEvent.from_bytes(canonical_bytes(row.payload))


@dataclass(frozen=True, slots=True)
class _CompletionQueryData:
    """Validated source-row joins, still DATA without any Source/Writer authority."""

    row: OutboxEvent
    snapshot_json: bytes
    order: OrderRecord
    effects: tuple[OrderEffect, ...]


def _completion_v2_queries(
    queries: tuple[VerifiedPrimaryQuery, ...], record: DispatchRecord
) -> tuple[_CompletionQueryData, ...]:
    if type(queries) is not tuple:
        raise AuditIntegrityError("PAPER_PRIMARY_EFFECT_V2_VERIFIED_QUERIES_REQUIRED")
    result: list[_CompletionQueryData] = []
    identities: set[str] = set()
    sequence = audit_sequence = 0
    for query in queries:
        if type(query) is not VerifiedPrimaryQuery or type(query.payload_json) is not bytes:
            raise AuditIntegrityError("PAPER_PRIMARY_EFFECT_V2_VERIFIED_QUERIES_REQUIRED")
        value = _completion_v2_publication(query.event)
        if (
            query.payload_json != canonical_bytes(query.event.payload)
            or query.event.sequence <= sequence
            or query.event.audit_sequence <= audit_sequence
            or query.event.event_id in identities
            or not _is_primary_query(value.plan_origin_json)
            or value.plan_origin_json is None
        ):
            raise AuditIntegrityError("PAPER_PRIMARY_EFFECT_V2_QUERY_SOURCE_CHANGED")
        origin = _native_primary_query_origin(
            value, loads_strict(value.plan_origin_json.encode("ascii"))
        )
        candidate = DispatchRecord.from_body(loads_strict(origin["dispatch_json"].encode("ascii")))
        if (
            type(query.dispatch_key) is not DispatchKey
            or query.dispatch_key != candidate.key
            or origin["served_sequence"] >= query.event.sequence
            or origin["served_audit_sequence"] >= query.event.audit_sequence
        ):
            raise AuditIntegrityError("PAPER_PRIMARY_EFFECT_V2_QUERY_KEY_CHANGED")
        # The original verified index can contain other keys. They cannot discharge
        # this debt, but every supplied row must still be an original canonical Q.
        if candidate.key == record.key:
            if candidate.body() != record.body():
                raise AuditIntegrityError("PAPER_PRIMARY_EFFECT_V2_QUERY_DISPATCH_CHANGED")
            if value.order_json is None or value.order_evidence_json is None:
                raise AuditIntegrityError("PAPER_PRIMARY_EFFECT_V2_QUERY_PROJECTION_CHANGED")
            order = _ORDER.validate_json(value.order_json, strict=True)
            evidence = TypeAdapter(OrderEvidence).validate_json(
                value.order_evidence_json, strict=True
            )
            native = evidence.result.snapshot if type(evidence.result) is VenueResult else None
            if (
                type(native) is not VenueOrder
                or native.scope != record.scope
                or native.key != record.instrument
                or native.family is not record.family
                or native.client_id != record.client_id
                or native.side is not record.side
                or native.quantity != record.quantity
                or order.scope != record.scope
                or order.key != record.instrument
                or order.family is not record.family
                or order.client_id != record.client_id
                or order.quantity != record.quantity
                or order.order_id != native.order_id
                or order.cumulative_quantity != native.executed_quantity
            ):
                raise AuditIntegrityError("PAPER_PRIMARY_EFFECT_V2_QUERY_PROJECTION_CHANGED")
            projected, _projection_effects = apply_evidence(order, evidence)
            if (
                projected.state,
                projected.cumulative_quantity,
                projected.order_id,
                projected.pending_op,
            ) != (order.state, order.cumulative_quantity, order.order_id, order.pending_op):
                raise AuditIntegrityError("PAPER_PRIMARY_EFFECT_V2_QUERY_PROJECTION_CHANGED")
            result.append(
                _CompletionQueryData(
                    query.event,
                    canonical_bytes(native.model_dump(mode="json")),
                    order,
                    _EFFECTS.validate_json(origin["effects_json"], strict=True),
                )
            )
        sequence, audit_sequence = query.event.sequence, query.event.audit_sequence
        identities.add(query.event.event_id)
    return tuple(result)


def _completion_v2_stable_pair(
    queries: tuple[_CompletionQueryData, ...], debt: OutboxEvent
) -> tuple[_CompletionQueryData, _CompletionQueryData] | None:
    first_by_snapshot: dict[tuple[object, ...], _CompletionQueryData] = {}
    for query in queries:
        if query.row.sequence < debt.sequence:
            continue
        key = (
            query.snapshot_json,
            query.order.state,
            query.order.cumulative_quantity,
            query.order.order_id,
            query.order.pending_op,
        )
        first = first_by_snapshot.get(key)
        if first is not None and not query.effects and query.order.state is not OrderState.UNKNOWN:
            return first, query
        first_by_snapshot.setdefault(key, query)
    return None


def _primary_effect_discharge_v2(
    event_id: str,
    value: PaperRiskEvent,
    origin: dict[str, Any],
    index: int,
    effect: OrderEffect,
    debt: OutboxEvent,
    checked: tuple[_CompletionQueryData, ...],
) -> dict[str, object]:
    def refused() -> PaperPrimaryEffectRefusedError:
        return PaperPrimaryEffectRefusedError(
            "PAPER_PRIMARY_EFFECT_EXECUTOR_UNAVAILABLE", event_id, index, effect.kind
        )

    if effect.kind in _RESERVATION_EFFECTS:
        # QUERY always executes the original lifecycle; observed DUPLICATE
        # retains its original refusal. Neither path borrows a different STEP.
        return _primary_effect_discharge(
            event_id,
            value,
            {"disposition": "APPLIED"} if _is_primary_query(value.plan_origin_json) else origin,
            index,
            effect,
        )
    if effect.kind in {EffectKind.VERIFY_ORDER, EffectKind.FREEZE_ENTRY}:
        selected = next(
            (
                query
                for query in checked
                if (
                    query.row.sequence > debt.sequence
                    and query.row.event_id != event_id
                    and not any(item.kind in _QUERY_UNRESOLVED_EFFECTS for item in query.effects)
                    and (
                        effect.kind is not EffectKind.FREEZE_ENTRY
                        or query.order.state is not OrderState.UNKNOWN
                    )
                )
            ),
            None,
        )
        if selected is None:
            raise refused()
        return {
            "rule": "E2_QUERY_JOURNAL"
            if effect.kind is EffectKind.VERIFY_ORDER
            else "E2_QUERY_RESOLVED",
            "query_publication_id": selected.row.event_id,
        }
    if effect.kind in {EffectKind.ADOPT, EffectKind.TWO_STABLE_READS}:
        effects = _EFFECTS.validate_json(origin["effects_json"], strict=True)
        stable_kinds = {item.kind for item in effects} & {
            EffectKind.ADOPT,
            EffectKind.TWO_STABLE_READS,
        }
        stable = _completion_v2_stable_pair(checked, debt)
        if stable_kinds != {EffectKind.ADOPT, EffectKind.TWO_STABLE_READS} or stable is None:
            raise refused()
        return {
            "rule": "E2_QUERY_STABLE",
            "first_query_id": stable[0].row.event_id,
            "second_query_id": stable[1].row.event_id,
        }
    # Includes PROTECT_FILL even if a caller supplies protection DATA.
    # Its accepted codec is not the original same-FULL checkpoint checker.
    raise refused()


@dataclass(frozen=True, slots=True)
class ProtectionEffectProof:
    """Durable checkpoint DATA; the Store rechecks closure before supplying it."""

    checkpoint: OutboxEvent
    saved_event_id: str
    rule: str


def _protection_discharge(
    proof: object, debt: OutboxEvent, origin: dict[str, Any]
) -> dict[str, object]:
    if not isinstance(proof, ProtectionEffectProof):
        raise PaperPrimaryEffectRefusedError(
            "PAPER_PRIMARY_EFFECT_EXECUTOR_UNAVAILABLE", debt.event_id, 0, EffectKind.PROTECT_FILL
        )
    row = proof.checkpoint
    if (
        row.kind != "PAPER_PROTECTION_CHECKPOINT_V1"
        or row.sequence <= debt.sequence
        or row.audit_sequence <= debt.audit_sequence
        or row.payload.get("primary_publication_id") != debt.event_id
        or row.payload.get("event_ordinal") != origin["event_ordinal"]
        or proof.rule not in {"PROTECTION_CHECKPOINT_VERIFIED", "PROTECTION_CHECKPOINT_FLAT"}
        or _DIGEST_TEXT.fullmatch(proof.saved_event_id) is None
    ):
        raise AuditIntegrityError("PAPER_PROTECTION_EFFECT_CAUSAL_COORDINATES_CHANGED")
    return {
        "rule": proof.rule,
        "checkpoint_event_id": row.event_id,
        "saved_event_id": proof.saved_event_id,
    }


def derive_primary_effect_completion_v2(
    event_id: str,
    audit_sequence: int,
    value: PaperRiskEvent,
    *,
    debt: OutboxEvent,
    queries: tuple[VerifiedPrimaryQuery, ...],
    protection: object,
) -> PaperPrimaryEffectCompletionV2:
    """Pure R6 E2/H1 calculation from joined durable DATA, with no physical effect.

    ``debt`` is mandatory because audit/Saved coordinates cannot stand in for its
    outbox sequence. PROTECT_FILL remains typed EXECUTOR_UNAVAILABLE until the
    original same-FULL checkpoint checker and publisher exist. ``protection`` is
    reserved DATA: no boolean, token, callback or foreign getter is consumed here.
    """
    publication = _completion_v2_publication(debt)
    if (
        type(value) is not PaperRiskEvent
        or type(event_id) is not str
        or type(audit_sequence) is not int
        or debt.event_id != event_id
        or debt.audit_sequence != audit_sequence
        or publication.to_bytes() != value.to_bytes()
    ):
        raise AuditIntegrityError("PAPER_PRIMARY_EFFECT_V2_DEBT_JOIN_CHANGED")
    pending = primary_effect_debt(event_id, value)
    if pending is None or value.plan_origin_json is None or value.dispatch_json is None:
        raise AuditIntegrityError("PAPER_PRIMARY_EFFECT_DEBT_PUBLICATION_REQUIRED")
    query_origin = _is_primary_query(value.plan_origin_json)
    if not query_origin and all(effect.kind in _RESERVATION_EFFECTS for effect in pending.effects):
        raise AuditIntegrityError("PAPER_PRIMARY_EFFECT_OBSERVED_V1_REQUIRED")
    origin = (
        _native_primary_query_origin(value, loads_strict(value.plan_origin_json.encode("ascii")))
        if query_origin
        else _native_primary_observed_origin(
            value, loads_strict(value.plan_origin_json.encode("ascii"))
        )
    )
    record = DispatchRecord.from_body(loads_strict(value.dispatch_json.encode("ascii")))
    checked = _completion_v2_queries(queries, record)
    for query in checked:
        if (
            query.row.sequence == debt.sequence or query.row.event_id == debt.event_id
        ) and query.row != debt:
            raise AuditIntegrityError("PAPER_PRIMARY_EFFECT_V2_DEBT_QUERY_CHANGED")
        if (
            query.row.sequence < debt.sequence and query.row.audit_sequence >= debt.audit_sequence
        ) or (
            query.row.sequence > debt.sequence and query.row.audit_sequence <= debt.audit_sequence
        ):
            raise AuditIntegrityError("PAPER_PRIMARY_EFFECT_V2_QUERY_CHRONOLOGY_CHANGED")
    effects = pending.effects
    rows = [
        _protection_discharge(protection, debt, origin)
        if effect.kind is EffectKind.PROTECT_FILL
        else _primary_effect_discharge_v2(event_id, value, origin, index, effect, debt, checked)
        for index, effect in enumerate(effects)
    ]
    key = pending.dispatch_key
    return PaperPrimaryEffectCompletionV2(
        format="trader.native-paper-primary-effect-completion.v2",
        publication_id=event_id,
        publication_audit_sequence=audit_sequence,
        dispatch_key=(key.intent_id, key.purpose.value, key.attempt, key.slice),
        saved_sequence=pending.saved_sequence,
        event_ordinal=pending.event_ordinal,
        effects_json=origin["effects_json"],
        discharges_json=canonical_bytes(rows).decode("ascii"),
    )


def check_primary_effect_completion_v2(
    row: OutboxEvent,
    debt: OutboxEvent,
    audit_anchor: object,
    audit_payload: object,
    *,
    queries: tuple[VerifiedPrimaryQuery, ...],
    protection: object,
    head_sequence: int,
) -> PaperPrimaryEffectCompletionV2:
    """Pure DATA replay check; no index, pending debt or Source state is changed."""
    if (
        type(audit_anchor) is not tuple
        or len(audit_anchor) != len(_COMPLETION_V2_AUDIT_OWNER)
        or any(
            type(actual) is not type(expected) or actual != expected
            for actual, expected in zip(audit_anchor, _COMPLETION_V2_AUDIT_OWNER, strict=True)
        )
    ):
        raise AuditIntegrityError("PAPER_PRIMARY_EFFECT_COMPLETION_AUDIT_OWNER_CHANGED")
    if (
        type(row) is not OutboxEvent
        or row.kind != PAPER_PRIMARY_EFFECT_COMPLETION_V2_KIND
        or type(row.sequence) is not int
        or type(row.audit_sequence) is not int
        or type(row.event_id) is not str
        or _DIGEST_TEXT.fullmatch(row.event_id) is None
        or type(row.payload) is not dict
        or audit_payload != row.payload
        or type(debt) is not OutboxEvent
    ):
        raise AuditIntegrityError("PAPER_PRIMARY_EFFECT_COMPLETION_OUTBOX_CHANGED")
    if debt.sequence >= row.sequence or debt.audit_sequence >= row.audit_sequence:
        raise AuditIntegrityError("PAPER_PRIMARY_EFFECT_COMPLETION_ORDER_CHANGED")
    if type(head_sequence) is not int or debt.sequence > head_sequence:
        raise AuditIntegrityError("PAPER_PRIMARY_EFFECT_COMPLETION_BEYOND_VERIFIED_HEAD")
    publication = _completion_v2_publication(debt)
    if publication.dispatch_json is None:
        raise AuditIntegrityError("PAPER_PRIMARY_EFFECT_DEBT_PUBLICATION_REQUIRED")
    try:
        # Validate the whole supplied index before applying the historical head.
        # Later verified Q rows are not predecessors of this completion.
        record = DispatchRecord.from_body(loads_strict(publication.dispatch_json.encode("ascii")))
        _completion_v2_queries(queries, record)
        predecessors = tuple(
            query
            for query in queries
            if (
                query.event.sequence < row.sequence
                and query.event.audit_sequence < row.audit_sequence
                and query.event.sequence <= head_sequence
            )
        )
        expected = derive_primary_effect_completion_v2(
            debt.event_id,
            debt.audit_sequence,
            publication,
            debt=debt,
            queries=predecessors,
            protection=protection,
        )
        value = PaperPrimaryEffectCompletionV2.from_bytes(canonical_bytes(row.payload))
    except (ValueError, TypeError, InvalidCommit, PaperPrimaryEffectRefusedError) as error:
        raise AuditIntegrityError("PAPER_PRIMARY_EFFECT_COMPLETION_UNVERIFIED") from error
    if expected != value or expected.to_bytes() != canonical_bytes(row.payload):
        raise AuditIntegrityError("PAPER_PRIMARY_EFFECT_COMPLETION_CHANGED")
    return value


type _PrimaryEffectCompletionValue = PaperPrimaryEffectCompletion | PaperPrimaryEffectCompletionV2


def _check_primary_effect_completion_version(
    row: OutboxEvent,
    debt: OutboxEvent,
    anchor: object,
    payload: object,
    *,
    queries: tuple[VerifiedPrimaryQuery, ...],
    head_sequence: int,
    protection: object = None,
) -> _PrimaryEffectCompletionValue:
    if type(row) is not OutboxEvent:
        raise AuditIntegrityError("PAPER_PRIMARY_EFFECT_COMPLETION_OUTBOX_CHANGED")
    if row.kind == PAPER_PRIMARY_EFFECT_COMPLETION_KIND:
        return check_primary_effect_completion(
            row, debt, anchor, payload, head_sequence=head_sequence
        )
    if row.kind == PAPER_PRIMARY_EFFECT_COMPLETION_V2_KIND:
        return check_primary_effect_completion_v2(
            row,
            debt,
            anchor,
            payload,
            queries=queries,
            protection=protection,
            head_sequence=head_sequence,
        )
    raise AuditIntegrityError("PAPER_PRIMARY_EFFECT_COMPLETION_KIND_CHANGED")


type _PrimaryEffectReplayEntry = tuple[
    int, PaperPrimaryEffectDebt, tuple[OutboxEvent, _PrimaryEffectCompletionValue] | None
]


@dataclass(frozen=True, slots=True)
class _PrimaryQueryFullData:
    """Actual original producer records; DATA alone cannot issue its opaque delivery."""

    current: PaperRiskPublication
    query: VerifiedPrimaryQuery
    served: PaperSaved
    planned: tuple[PaperPrimaryEffectDebt, ...]


class PaperRiskRepository:
    """Pending writes on the original FULL owner, without an independent commit."""

    def __init__(self, owner: WriterThread) -> None:
        if type(owner) is not WriterThread or owner.settings.path.name != "paper.db":
            raise RepositoryError("PAPER_RISK_ORIGINAL_WRITER_REQUIRED")
        self.owner = self._owner = owner
        self._clock = owner.clock
        self._publication: PaperRiskPublication | None = None
        self._risk_graph: PaperRiskGraph | None = None
        self._effect_index: dict[str, _PrimaryEffectReplayEntry] = {}
        self._effect_index_state: Literal["EMPTY", "REPLAYING", "COMPLETE", "UNTRUSTED"] = "EMPTY"
        self._effect_index_after = 0
        self._consuming_sequence: int | None = None
        self._consuming_event: OutboxEvent | None = None
        self._query_full: tuple[WriterConnection, _PrimaryQueryFullData] | None = None
        self._verified_queries: dict[str, VerifiedPrimaryQuery] = {}
        self._protection_completion: (
            Callable[[WriterConnection, OutboxEvent, OutboxEvent], object] | None
        ) = None
        self._owned_trade_records: (
            Callable[[WriterConnection, PaperFinancialCut], tuple[TradeRecord, ...]] | None
        ) = None
        self.context = self._context = AuditContext("SYSTEM", "paper.risk", RiskBook.PAPER)

    def _home(self, writer: WriterConnection) -> None:
        if (
            self.context is not self._context
            or self.owner is not self._owner
            or self.owner.clock is not self._clock
            or not self.owner.audit_connection_is_owned(writer)
        ):
            raise RepositoryError("PAPER_RISK_NATIVE_WRITER_REQUIRED")
        require_full(writer)
        if writer.settings.path.name != "paper.db":
            raise RepositoryError("PAPER_RISK_DATABASE_HOME_REFUSED")

    def _configuration_origins(
        self,
        writer: WriterConnection,
        activation: NativePaperConfigActivation,
        cut: PaperFinancialCut,
        policy: PaperFinancialPolicy,
    ) -> None:
        """Bind DATA to the already verified current native financial/risk graph."""
        self._home(writer)
        current, graph = self._publication, self._risk_graph
        if current is None or graph is None:
            raise AuditIntegrityError("PAPER_CONFIGURATION_NATIVE_GENESIS_REQUIRED")
        economic = self._economic(writer, current.value, cut)
        origins = activation.origins
        policy_bytes = encode_financial(policy)
        if (
            origins.risk_publication_id != current.event_id
            or origins.risk_audit_sequence != current.audit_sequence
            or origins.risk_payload_sha256 != graph.digest
            or origins.economic_event_id != economic.event_id
            or origins.economic_audit_sequence != economic.audit_sequence
            or origins.economic_cut_sha256 != sha256(encode_financial(cut)).hexdigest()
            or origins.policy_sha256 != cut.policy_sha256
            or sha256(policy_bytes).hexdigest() != cut.policy_sha256
            or economic.payload.get("policy_json") != policy_bytes.decode("ascii")
        ):
            raise AuditIntegrityError("PAPER_CONFIGURATION_CURRENT_ORIGINS_CHANGED")
        rows = writer.query(
            "SELECT event_id FROM event_outbox WHERE kind=? ORDER BY seq LIMIT 1",
            (PAPER_RISK_EVENT_KIND,),
        )
        if len(rows) != 1 or len(rows[0]) != 1 or type(rows[0][0]) is not str:
            raise AuditIntegrityError("PAPER_CONFIGURATION_ORIGINAL_GENESIS_MISSING")
        genesis_id = rows[0][0]
        if not isinstance(genesis_id, str):
            raise AuditIntegrityError("PAPER_CONFIGURATION_ORIGINAL_GENESIS_MISSING")
        genesis = self._event(writer, genesis_id)
        original = PaperRiskEvent.from_bytes(canonical_bytes(genesis.payload))
        if (
            original.operation != "GENESIS"
            or original.risk_codec != "ROOT"
            or origins.risk_genesis_id != genesis.event_id
            or origins.economic_genesis_id != original.economic_event_id
            or original.policy_sha256 != origins.policy_sha256
        ):
            raise AuditIntegrityError("PAPER_CONFIGURATION_ORIGINAL_GENESIS_CHANGED")
        selected = activation.selection
        if any(
            instrument.profile.maker_fee != selected.maker_rate
            or instrument.profile.taker_fee != selected.taker_rate
            for instrument in policy.instruments
        ):
            raise RepositoryConflictError("PAPER_CONFIGURATION_FINANCIAL_FEES_MISMATCH")

    def configuration_origins(
        self,
        writer: WriterConnection,
        cut: PaperFinancialCut,
        *,
        core_sequence: int,
        core_head: str,
    ) -> NativePaperConfigOrigins:
        """Original current native coordinates; Core provenance is checked by its own owner."""
        self._home(writer)
        current, graph = self._publication, self._risk_graph
        if current is None or graph is None:
            raise AuditIntegrityError("PAPER_CONFIGURATION_NATIVE_GENESIS_REQUIRED")
        rows = writer.query(
            "SELECT event_id FROM event_outbox WHERE kind=? ORDER BY seq LIMIT 1",
            (PAPER_RISK_EVENT_KIND,),
        )
        if len(rows) != 1 or len(rows[0]) != 1 or not isinstance(rows[0][0], str):
            raise AuditIntegrityError("PAPER_CONFIGURATION_ORIGINAL_GENESIS_MISSING")
        genesis = self._event(writer, rows[0][0])
        original = PaperRiskEvent.from_bytes(canonical_bytes(genesis.payload))
        economic = self._economic(writer, current.value, cut)
        return NativePaperConfigOrigins(
            economic_genesis_id=original.economic_event_id,
            risk_genesis_id=genesis.event_id,
            risk_publication_id=current.event_id,
            risk_audit_sequence=current.audit_sequence,
            risk_payload_sha256=graph.digest,
            economic_event_id=economic.event_id,
            economic_audit_sequence=economic.audit_sequence,
            economic_cut_sha256=sha256(encode_financial(cut)).hexdigest(),
            policy_sha256=cut.policy_sha256,
            configuration_audit_sequence=core_sequence,
            configuration_audit_head=core_head,
            prior_configuration_id=None,
        )

    def verify_configuration(
        self,
        writer: WriterConnection,
        event: OutboxEvent,
        cut: PaperFinancialCut,
        policy: PaperFinancialPolicy,
        previous: PaperConfigurationPublication | None,
    ) -> PaperConfigurationPublication:
        """Replay one actual activation at its original point in the SAME outbox."""
        self._home(writer)
        actual = self._event(writer, event.event_id)
        if actual != event or actual.kind != PAPER_CONFIGURATION_EVENT_KIND:
            raise AuditIntegrityError("PAPER_CONFIGURATION_OUTBOX_CHANGED")
        value = PaperConfigurationEvent.from_bytes(canonical_bytes(actual.payload))
        # Initial-only activation. A previous publication cannot authorize a
        # reload, replacement, or another initial attempt.
        if previous is not None or value.parent_configuration_id is not None:
            raise AuditIntegrityError("PAPER_CONFIGURATION_RELOAD_UNSUPPORTED")
        activation = value.activation()
        self._configuration_origins(writer, activation, cut, policy)
        if (
            max(activation.origins.risk_audit_sequence, activation.origins.economic_audit_sequence)
            >= actual.audit_sequence
            or AuditLog(writer, self.owner.clock).payload(actual.audit_sequence) != actual.payload
        ):
            raise AuditIntegrityError("PAPER_CONFIGURATION_AUDIT_ORDER_CHANGED")
        return PaperConfigurationPublication(actual.event_id, actual.audit_sequence, value)

    def publish_configuration_pending(
        self,
        writer: WriterConnection,
        value: PaperConfigurationEvent,
        cut: PaperFinancialCut,
        policy: PaperFinancialPolicy,
    ) -> str:
        """Caller-owned FULL only; no risk STEP, financial transition or root install."""
        self._home(writer)
        if not writer.transaction_active:
            raise RepositoryError("PAPER_CONFIGURATION_CALLER_FULL_REQUIRED")
        self.check_complete(writer)
        checked = PaperConfigurationEvent.from_bytes(value.to_bytes())
        rows = writer.query(
            "SELECT event_id FROM event_outbox WHERE kind=? ORDER BY seq DESC LIMIT 1",
            (PAPER_CONFIGURATION_EVENT_KIND,),
        )
        if rows or checked.parent_configuration_id is not None:
            raise RepositoryConflictError("PAPER_CONFIGURATION_ALREADY_PUBLISHED")
        self._configuration_origins(writer, checked.activation(), cut, policy)
        payload = loads_strict(checked.to_bytes())
        audit = AuditLog(writer, self.owner.clock).append_pending(
            "PAPER_CONFIGURATION_ACTIVATION", payload, self.context
        )
        return outbox_pending(
            writer,
            self.owner.clock,
            self.context,
            PAPER_CONFIGURATION_EVENT_KIND,
            payload,
            audit.sequence,
        )

    def reset_replay(self, writer: WriterConnection) -> None:
        """Discard only verified replay pointers before the original full audit scan."""
        self._home(writer)
        self._publication = None
        self._risk_graph = None
        self._effect_index = {}
        self._effect_index_state = "EMPTY"
        self._effect_index_after = 0
        self._consuming_sequence = None
        self._consuming_event = None
        self._verified_queries = {}

    def invalidate_primary_effect_index(self) -> None:
        """Cleanup-only refusal state; never grants access or discards a durable debt."""
        self._effect_index_state = "UNTRUSTED"
        self._consuming_sequence = None
        self._consuming_event = None
        self._verified_queries = {}

    @contextmanager
    def replay_primary_effects(self, writer: WriterConnection, after: int) -> Iterator[None]:
        """The original Store owns this whole replay frame, including terminal checks."""

        try:
            self._begin_effect_replay(writer, after)
            yield
            self._complete_effect_replay(writer, self._effect_index_after)
        except BaseException:
            self.invalidate_primary_effect_index()
            raise
        finally:
            self._consuming_sequence = None
            self._consuming_event = None

    @contextmanager
    def replay_primary_effect_event(
        self, writer: WriterConnection, event: OutboxEvent
    ) -> Iterator[None]:
        """The index exposes only predecessors while the original row is being replayed."""

        try:
            self._enter_effect_event(writer, event)
            yield
            self._finish_effect_event(writer, event)
        except BaseException:
            self.invalidate_primary_effect_index()
            raise
        finally:
            self._consuming_sequence = None
            self._consuming_event = None

    def _begin_effect_replay(self, writer: WriterConnection, after: int) -> None:
        """Only the original Store replay enters this read-only position scope."""

        self._home(writer)
        if (
            self._effect_index_state not in {"EMPTY", "COMPLETE"}
            or self._consuming_sequence is not None
            or type(after) is not int
            or after != self._effect_index_after
        ):
            raise RepositoryConflictError("PAPER_PRIMARY_EFFECT_INDEX_UNTRUSTED")
        writer.check_read_budget()
        self._effect_index_state = "REPLAYING"

    def _enter_effect_event(self, writer: WriterConnection, event: OutboxEvent) -> None:
        sequence = event.sequence

        self._home(writer)
        if (
            self._effect_index_state != "REPLAYING"
            or self._consuming_sequence is not None
            or type(sequence) is not int
            or sequence <= self._effect_index_after
        ):
            raise RepositoryConflictError("PAPER_PRIMARY_EFFECT_INDEX_UNTRUSTED")
        writer.check_read_budget()
        self._consuming_sequence = sequence
        self._consuming_event = event

    def _effect_publication_entry(
        self, event: OutboxEvent
    ) -> tuple[str, _PrimaryEffectReplayEntry] | None:
        current = self._publication
        if (
            current is None
            or current.event_id != event.event_id
            or current.audit_sequence != event.audit_sequence
            or current.value.to_bytes() != canonical_bytes(event.payload)
        ):
            raise AuditIntegrityError("PAPER_PRIMARY_EFFECT_INDEX_PUBLICATION_CHANGED")
        debt = primary_effect_debt(event.event_id, current.value)
        if debt is None:
            return None
        if event.event_id in self._effect_index:
            raise AuditIntegrityError("PAPER_PRIMARY_EFFECT_INDEX_PUBLICATION_DUPLICATED")
        return event.event_id, (event.sequence, debt, None)

    def _effect_completion_entry(
        self, writer: WriterConnection, event: OutboxEvent
    ) -> tuple[str, _PrimaryEffectReplayEntry]:
        if (
            self.context.actor,
            self.context.component,
            self.context.book,
        ) != (_COMPLETION_AUDIT_OWNER[4], _COMPLETION_AUDIT_OWNER[2], RiskBook.PAPER):
            raise RepositoryError("PAPER_RISK_NATIVE_WRITER_REQUIRED")
        actual = self._event(writer, event.event_id)
        if actual != event:
            raise AuditIntegrityError("PAPER_PRIMARY_EFFECT_COMPLETION_OUTBOX_CHANGED")
        publication_id = actual.payload.get("publication_id")
        if type(publication_id) is not str or _DIGEST_TEXT.fullmatch(publication_id) is None:
            raise AuditIntegrityError("PAPER_PRIMARY_EFFECT_COMPLETION_UNVERIFIED")
        origin = self._event(writer, publication_id)
        current = self._publication
        if current is None:
            raise AuditIntegrityError("PAPER_PRIMARY_EFFECT_COMPLETION_ORPHANED")
        head = self._event(writer, current.event_id)
        anchors = writer.query(
            "SELECT action,book,component,database_name,actor,risk_record_hash "
            "FROM audit_log WHERE seq=?",
            (actual.audit_sequence,),
        )
        anchor = anchors[0] if len(anchors) == 1 else None
        expected = primary_effect_debt(
            origin.event_id, PaperRiskEvent.from_bytes(canonical_bytes(origin.payload))
        )
        if expected is None:
            raise AuditIntegrityError("PAPER_PRIMARY_EFFECT_COMPLETION_ORPHANED")
        queries = (
            self._completion_queries(writer, expected.dispatch_key, head)
            if actual.kind == PAPER_PRIMARY_EFFECT_COMPLETION_V2_KIND
            else ()
        )
        completed = _check_primary_effect_completion_version(
            actual,
            origin,
            anchor,
            AuditLog(writer, self.owner.clock).payload(actual.audit_sequence),
            queries=queries,
            head_sequence=head.sequence,
            protection=None
            if self._protection_completion is None
            else self._protection_completion(writer, actual, origin),
        )
        prior = self._effect_index.get(publication_id)
        if prior is None or prior[0] != origin.sequence or prior[1] != expected:
            raise AuditIntegrityError("PAPER_PRIMARY_EFFECT_COMPLETION_ORPHANED")
        if prior[2] is not None:
            raise AuditIntegrityError("PAPER_PRIMARY_EFFECT_COMPLETION_DUPLICATED")
        return publication_id, (origin.sequence, expected, (actual, completed))

    def _effect_query_entry(self, event: OutboxEvent) -> VerifiedPrimaryQuery | None:
        current = self._publication
        if (
            current is None
            or current.event_id != event.event_id
            or current.audit_sequence != event.audit_sequence
            or current.value.to_bytes() != canonical_bytes(event.payload)
        ):
            raise AuditIntegrityError("PAPER_PRIMARY_QUERY_INDEX_PUBLICATION_CHANGED")
        text = current.value.plan_origin_json
        if not _is_primary_query(text):
            return None
        if text is None:
            raise AuditIntegrityError("PAPER_PRIMARY_QUERY_INDEX_PUBLICATION_CHANGED")
        origin = _native_primary_query_origin(current.value, loads_strict(text.encode("ascii")))
        record = DispatchRecord.from_body(loads_strict(origin["dispatch_json"].encode("ascii")))
        if event.event_id in self._verified_queries:
            raise AuditIntegrityError("PAPER_PRIMARY_QUERY_INDEX_PUBLICATION_DUPLICATED")
        return VerifiedPrimaryQuery(event, canonical_bytes(event.payload), record.key)

    def _finish_effect_event(self, writer: WriterConnection, event: OutboxEvent) -> None:
        """Validate in locals, then replace one index entry after the final checkpoint."""

        self._home(writer)
        if (
            self._effect_index_state != "REPLAYING"
            or self._consuming_sequence != event.sequence
            or event.sequence <= self._effect_index_after
        ):
            raise RepositoryConflictError("PAPER_PRIMARY_EFFECT_INDEX_UNTRUSTED")
        entry = None
        query_entry = None
        if event.kind == PAPER_RISK_EVENT_KIND:
            entry = self._effect_publication_entry(event)
            query_entry = self._effect_query_entry(event)
        elif event.kind in {
            PAPER_PRIMARY_EFFECT_COMPLETION_KIND,
            PAPER_PRIMARY_EFFECT_COMPLETION_V2_KIND,
        }:
            entry = self._effect_completion_entry(writer, event)
        writer.check_read_budget()
        if entry is not None:
            self._effect_index[entry[0]] = entry[1]
        if query_entry is not None:
            self._verified_queries[event.event_id] = query_entry
        self._effect_index_after = event.sequence

    def _complete_effect_replay(self, writer: WriterConnection, after: int) -> None:

        self._home(writer)
        if (
            self._effect_index_state != "REPLAYING"
            or self._consuming_sequence is not None
            or after != self._effect_index_after
        ):
            raise RepositoryConflictError("PAPER_PRIMARY_EFFECT_INDEX_UNTRUSTED")
        writer.check_read_budget()
        self._effect_index_state = "COMPLETE"

    def _replaying_effects_pending(
        self, writer: WriterConnection
    ) -> tuple[PaperPrimaryEffectDebt, ...]:
        """Only verified predecessor rows, never an outside-replay cache."""
        sequence = self._consuming_sequence
        event = self._consuming_event
        if (
            type(event) is not OutboxEvent
            or event.sequence != sequence
            or self._effect_index_state != "REPLAYING"
            or type(sequence) is not int
            or sequence <= self._effect_index_after
        ):
            raise RepositoryConflictError("PAPER_PRIMARY_EFFECT_INDEX_UNTRUSTED")
        pending = []
        for publication_id, (at, debt, done) in self._effect_index.items():
            writer.check_read_budget()
            if (
                debt.publication_id != publication_id
                or at >= sequence
                or at > self._effect_index_after
                or (done is not None and done[0].sequence >= sequence)
            ):
                raise AuditIntegrityError("PAPER_PRIMARY_EFFECT_INDEX_POSITION_CHANGED")
            if done is None:
                pending.append(debt)
        writer.check_read_budget()
        return tuple(pending)

    @staticmethod
    def _event(writer: WriterConnection, event_id: str) -> OutboxEvent:
        rows = writer.query("SELECT seq FROM event_outbox WHERE event_id=?", (event_id,))
        if len(rows) != 1 or type(rows[0][0]) is not int:
            raise AuditIntegrityError("PAPER_RISK_REFERENCED_EVENT_MISSING")
        events = read_events(writer, after=rows[0][0] - 1, limit=1)
        if len(events) != 1 or events[0].event_id != event_id:
            raise AuditIntegrityError("PAPER_RISK_REFERENCED_EVENT_CHANGED")
        return events[0]

    def _economic(
        self, writer: WriterConnection, value: PaperRiskEvent, cut: PaperFinancialCut
    ) -> OutboxEvent:
        event = self._event(writer, value.economic_event_id)
        raw = encode_financial(cut)
        if (
            event.kind != FINANCIAL_EVENT_KIND
            or event.audit_sequence != value.economic_audit_sequence
            or event.payload.get("cut_json") != raw.decode("ascii")
            or event.payload.get("cut_sha256") != value.economic_cut_sha256
            or sha256(raw).hexdigest() != value.economic_cut_sha256
            or event.payload.get("policy_sha256") != value.policy_sha256
            or cut.policy_sha256 != value.policy_sha256
        ):
            raise AuditIntegrityError("PAPER_RISK_ORIGINAL_ECONOMIC_EVENT_CHANGED")
        return event

    def verify(
        self,
        writer: WriterConnection,
        event: OutboxEvent,
        cut: PaperFinancialCut,
        previous: PaperRiskPublication | None,
        *,
        economic_saved: PaperSaved | None = None,
        observed_saved: PaperSaved | None = None,
        query_served: PaperSaved | None = None,
    ) -> PaperRiskPublication:
        """Bind one actual outbox row; the native owner must replay its risk body."""
        self._home(writer)
        if previous is not self._publication:
            raise AuditIntegrityError("PAPER_NATIVE_REPLAY_OWNER_CHANGED")
        actual = self._event(writer, event.event_id)
        if actual != event or actual.kind != PAPER_RISK_EVENT_KIND:
            raise AuditIntegrityError("PAPER_RISK_OUTBOX_EVENT_CHANGED")
        value = PaperRiskEvent.from_bytes(canonical_bytes(actual.payload))
        parent = None if previous is None else previous.event_id
        if value.parent_publication_id != parent:
            raise AuditIntegrityError("PAPER_RISK_PUBLICATION_PARENT_CHANGED")
        previous_rows = writer.query(
            "SELECT event_id FROM event_outbox WHERE kind=? AND seq<? ORDER BY seq DESC LIMIT 1",
            (PAPER_RISK_EVENT_KIND, actual.sequence),
        )
        previous_id = None if not previous_rows else previous_rows[0][0]
        if parent != previous_id:
            raise AuditIntegrityError("PAPER_RISK_PUBLICATION_HISTORY_SKIPPED")
        if previous is not None:
            prior_event = self._event(writer, previous.event_id)
            if (
                prior_event.kind != PAPER_RISK_EVENT_KIND
                or prior_event.audit_sequence != previous.audit_sequence
                or PaperRiskEvent.from_bytes(canonical_bytes(prior_event.payload)) != previous.value
            ):
                raise AuditIntegrityError("PAPER_RISK_PUBLICATION_PREDECESSOR_CHANGED")
        economic = self._economic(writer, value, cut)
        if economic.sequence >= actual.sequence or any(
            sequence >= actual.audit_sequence for sequence in value.risk_audit_sequences
        ):
            raise AuditIntegrityError("PAPER_RISK_PUBLICATION_ORDER_CHANGED")
        if AuditLog(writer, self.owner.clock).payload(actual.audit_sequence) != actual.payload:
            raise AuditIntegrityError("PAPER_RISK_AUDIT_PAYLOAD_CHANGED")
        if _entry_cancel_origin(value):
            _check_entry_cancel_economic(value, economic_saved)
        self._check_setting_economic(writer, value, cut, economic_saved)
        self._check_primary_observed_economic(writer, value, cut, economic_saved, observed_saved)
        self._check_primary_query(writer, value, query_served)
        before = _PaperMachineState() if previous is None else previous.machine
        machine = _next_machine(value, before)
        self._check_audited_records(writer, value)
        self._advance_risk(value, query_served=query_served)
        publication = PaperRiskPublication(actual.event_id, actual.audit_sequence, value, machine)
        self._publication = publication
        return publication

    def publish_pending(
        self,
        writer: WriterConnection,
        value: PaperRiskEvent,
        cut: PaperFinancialCut,
        *,
        economic_saved: PaperSaved | None = None,
        observed_saved: PaperSaved | None = None,
        query_served: PaperSaved | None = None,
        read_check: Callable[[], None] | None = None,
    ) -> str:
        """Append in the caller's original transaction; never install a runtime root."""
        self._home(writer)
        if not writer.transaction_active:
            raise RepositoryError("PAPER_RISK_CALLER_FULL_TRANSACTION_REQUIRED")
        with nullcontext() if read_check is None else writer.read_budget(read_check):
            # Constructors validate event DATA. Encode those values without repeating their
            # validators; the physical joins below remain current for this FULL transaction.
            # Durable input is still strictly decoded and checked for canonical bytes on replay.
            raw, checked = value.to_bytes(), value
            rows = writer.query(
                "SELECT event_id FROM event_outbox WHERE kind=? ORDER BY seq DESC LIMIT 1",
                (PAPER_RISK_EVENT_KIND,),
            )
            parent = None if not rows else rows[0][0]
            if checked.parent_publication_id != parent:
                raise RepositoryConflictError("PAPER_RISK_PUBLICATION_CAS_CHANGED")
            self._economic(writer, checked, cut)
            self._check_setting_economic(writer, checked, cut, economic_saved)
            self._check_primary_observed_economic(
                writer, checked, cut, economic_saved, observed_saved
            )
            self._check_primary_query(writer, checked, query_served)
            current = self._publication
            if parent != (None if current is None else current.event_id):
                raise RepositoryConflictError("PAPER_NATIVE_VERIFIED_HEAD_REQUIRED")
            _next_machine(checked, _PaperMachineState() if current is None else current.machine)
            self._check_risk(checked, query_served=query_served)
            self._check_audited_records(writer, checked)
            if _head(writer) != self._successor_audit_head(checked):
                raise AuditIntegrityError("PAPER_NATIVE_UNPUBLISHED_RISK_HISTORY")
        payload = loads_strict(raw)
        audit = AuditLog(writer, self.owner.clock).append_pending(
            "PAPER_RISK_PUBLICATION", payload, self.context
        )
        if any(sequence >= audit.sequence for sequence in checked.risk_audit_sequences):
            raise AuditIntegrityError("PAPER_RISK_RECORD_ORDER_CHANGED")
        return outbox_pending(
            writer, self.owner.clock, self.context, PAPER_RISK_EVENT_KIND, payload, audit.sequence
        )

    def _check_setting_economic(
        self,
        writer: WriterConnection,
        value: PaperRiskEvent,
        cut: PaperFinancialCut,
        saved: PaperSaved | None,
    ) -> None:
        if value.operation != "JOURNAL" or value.plan_origin_json is None:
            return
        origin = loads_strict(_canonical_text(value.plan_origin_json))
        if (
            not isinstance(origin, dict)
            or origin.get("format") != "trader.native-setting-origin.v1"
            or origin.get("phase") != "SETTING_OUTCOME"
        ):
            return
        request = _native_setting_origin(value, origin)
        text = origin["outcome_json"]
        if type(text) is not str:
            raise AuditIntegrityError("PAPER_NATIVE_SETTING_OUTCOME_REQUIRED")
        outcome, result = _native_setting_outcome(text, request)
        setting_event = self._event(writer, outcome.setting_publication_id)
        if setting_event.kind != PAPER_RISK_EVENT_KIND:
            raise AuditIntegrityError("PAPER_NATIVE_SETTING_ECONOMIC_PUBLICATION_REQUIRED")
        setting = PaperRiskEvent.from_bytes(canonical_bytes(setting_event.payload))
        economic = self._economic(writer, setting, cut)
        if (
            setting.operation != "ECONOMIC"
            or setting_event.event_id != value.parent_publication_id
            or outcome.economic_event_id != economic.event_id
            or outcome.economic_audit_sequence != economic.audit_sequence
            or outcome.economic_cut_sha256 != value.economic_cut_sha256
            or setting.economic_cut_sha256 != outcome.economic_cut_sha256
            or type(saved) is not PaperSaved
        ):
            raise AuditIntegrityError("PAPER_NATIVE_SETTING_ACTUAL_ECONOMIC_FULL_REQUIRED")
        transition = saved.transition
        digest = sha256(encode_transition(transition)).hexdigest()
        operation_id = sha256(
            canonical_json(
                (
                    "PAPER_DISPATCH_V1",
                    request.dispatch_key.intent_id,
                    request.dispatch_key.purpose.value,
                    request.dispatch_key.attempt,
                    request.dispatch_key.slice,
                )
            ).encode("ascii")
        ).hexdigest()
        request_json = canonical_json(
            plain_object(loads_strict(request.model_dump_json(warnings="error").encode("utf-8")))
        )
        request_digest = sha256(
            canonical_json(("LEVERAGE", request_json)).encode("ascii")
        ).hexdigest()
        snapshot = result.snapshot
        if snapshot is None:
            raise AuditIntegrityError("PAPER_NATIVE_SETTING_ACTUAL_REPLY_REQUIRED")
        reply = canonical_json(
            plain_object(loads_strict(snapshot.model_dump_json(warnings="error").encode("utf-8")))
        )
        if (
            transition.operation != "LEVERAGE"
            or transition.operation_id != operation_id
            or transition.scope != request.scope
            or transition.input_digest != request_digest
            or transition.reply_kind != "CONFIG"
            or transition.reply_json != reply
            or digest != cut.transition_sha256
            or economic.payload.get("transition_sha256") != digest
            or economic.payload.get("transition_audit_sequence") != saved.audit_sequence
            or saved.audit_sequence >= economic.audit_sequence
            or economic.sequence >= setting_event.sequence
        ):
            raise AuditIntegrityError("PAPER_NATIVE_SETTING_ORIGINAL_OPERATION_RESULT_CHANGED")

    def original_primary_plan(
        self, writer: WriterConnection, primary: DispatchRecord
    ) -> tuple[str, EntryPlanFacts, OrderRequest] | None:
        """Original ENTRY provenance DATA from the same already-synced Writer."""
        if primary.key.purpose is not DispatchPurpose.PRIMARY:
            raise AuditIntegrityError("PAPER_ENTRY_TTL_ORIGINAL_PRIMARY_REQUIRED")
        body = canonical_bytes(primary.body()).decode("ascii")
        rows = writer.query(
            "SELECT event_id FROM event_outbox WHERE kind=? "
            "AND json_extract(payload_json,'$.operation')='ENTRY' "
            "AND json_extract(payload_json,'$.dispatch_json')=? ORDER BY seq DESC LIMIT 1",
            (PAPER_RISK_EVENT_KIND, body),
        )
        writer.check_read_budget()
        if not rows:
            return None
        if len(rows) != 1 or len(rows[0]) != 1 or type(rows[0][0]) is not str:
            raise AuditIntegrityError("PAPER_ENTRY_TTL_ORIGINAL_ENTRY_REQUIRED")
        event = self._event(writer, rows[0][0])
        value = PaperRiskEvent.from_bytes(canonical_bytes(event.payload))
        text = value.plan_origin_json
        if text is None:
            raise AuditIntegrityError("PAPER_ENTRY_TTL_ORIGINAL_PLAN_REQUIRED")
        origin = PaperRiskEvent.financial_origin_projection(loads_strict(text.encode("ascii")))
        if (
            type(origin) is not dict
            or origin.get("record_json") != body
            or type(origin.get("facts_json")) is not str
            or type(origin.get("request_json")) is not str
        ):
            raise AuditIntegrityError("PAPER_ENTRY_TTL_ORIGINAL_PLAN_CHANGED")
        facts = TypeAdapter(EntryPlanFacts).validate_json(origin["facts_json"], strict=True)
        request = TypeAdapter(OrderRequest).validate_json(origin["request_json"], strict=True)
        if (
            facts.dispatch_key != primary.key
            or request.dispatch_key != primary.key
            or request.scope != primary.scope
            or request.key != primary.instrument
            or request.client_id != primary.client_id
        ):
            raise AuditIntegrityError("PAPER_ENTRY_TTL_ORIGINAL_REQUEST_CHANGED")
        return text, facts, request

    def check_primary_core_projection(self, writer: WriterConnection, saved: PaperSaved) -> None:
        """Replay the exact Core DATA/full ENTRY wire join, never issue a send."""
        current = self._publication
        if current is None:
            raise AuditIntegrityError("PAPER_PRIMARY_ORIGINAL_PLAN_PUBLICATION_REQUIRED")
        for engine in saved.transition.state.engines:
            writer.check_read_budget()
            for order in engine.orders:
                body = dict(current.machine.dispatches).get(order.request.dispatch_key)
                if body is None:
                    raise AuditIntegrityError("PAPER_PRIMARY_CORE_ORIGINAL_DISPATCH_REQUIRED")
                rows = writer.query(
                    "SELECT event_id FROM event_outbox WHERE kind=? "
                    "AND json_extract(payload_json,'$.operation')='ENTRY' "
                    "AND json_extract(payload_json,'$.dispatch_json')=? ORDER BY seq DESC LIMIT 1",
                    (PAPER_RISK_EVENT_KIND, body),
                )
                if len(rows) != 1 or type(rows[0][0]) is not str:
                    raise AuditIntegrityError("PAPER_PRIMARY_CORE_ORIGINAL_ENTRY_REQUIRED")
                event = self._event(writer, rows[0][0])
                value = PaperRiskEvent.from_bytes(canonical_bytes(event.payload))
                text = value.plan_origin_json
                origin = None if text is None else loads_strict(text.encode("ascii"))
                origin = PaperRiskEvent.financial_origin_projection(origin)
                if type(origin) is not dict or origin.get("format") not in {
                    "trader.native-plan-origin.v1",
                    "trader.native-plan-origin.v2",
                }:
                    raise AuditIntegrityError("PAPER_PRIMARY_CORE_ORIGINAL_PLAN_REQUIRED")
                full = TypeAdapter(OrderRequest).validate_json(origin["request_json"], strict=True)
                expected = {name: getattr(full, name) for name in OrderRequest.model_fields}
                expected["envelope"] = None
                projected = OrderRequest.model_validate(expected, strict=True)
                if (
                    full.envelope is None
                    or origin["record_json"] != body
                    or order.request != projected
                    or canonical_bytes(order.request.model_dump(mode="json"))
                    != canonical_bytes(projected.model_dump(mode="json"))
                ):
                    raise AuditIntegrityError("PAPER_PRIMARY_CORE_EXACT_PROJECTION_CHANGED")

    def _check_primary_observed_economic(
        self,
        writer: WriterConnection,
        value: PaperRiskEvent,
        cut: PaperFinancialCut,
        economic_saved: PaperSaved | None,
        observed_saved: PaperSaved | None,
    ) -> None:
        text = value.plan_origin_json
        if text is None or not _is_primary_observed(text):
            return
        origin = _native_primary_observed_origin(value, loads_strict(text.encode("ascii")))
        if type(economic_saved) is not PaperSaved or type(observed_saved) is not PaperSaved:
            raise AuditIntegrityError("PAPER_PRIMARY_ACTUAL_VERIFIED_SAVED_REQUIRED")
        self.check_primary_core_projection(writer, economic_saved)
        self.check_primary_core_projection(writer, observed_saved)
        parent_event = self._event(writer, origin["economic_publication_id"])
        parent = PaperRiskEvent.from_bytes(canonical_bytes(parent_event.payload))
        original_financial = self._event(writer, parent.economic_event_id)
        cut_json = original_financial.payload.get("cut_json")
        if type(cut_json) is not str:
            raise AuditIntegrityError("PAPER_PRIMARY_ORIGINAL_ECONOMIC_CUT_REQUIRED")
        original_cut = decode_financial(cut_json.encode("ascii"))
        economic = self._economic(writer, parent, original_cut)
        if (
            parent.operation != "ECONOMIC"
            or original_cut.policy_sha256 != cut.policy_sha256
            or economic_saved.transition.operation not in {"SUBMIT_ORDER", "MARKET", "CANCEL_ORDER"}
            or economic_saved.transition.scope != observed_saved.transition.scope
            or origin["economic_event_id"] != economic.event_id
            or origin["economic_audit_sequence"] != economic.audit_sequence
            or origin["economic_cut_sha256"] != parent.economic_cut_sha256
            or sha256(encode_transition(economic_saved.transition)).hexdigest()
            != original_cut.transition_sha256
            or origin["transition_event_id"] != observed_saved.event_id
            or origin["transition_audit_sequence"] != observed_saved.audit_sequence
            or origin["saved_sequence"] != observed_saved.sequence
            or origin["transition_sha256"]
            != sha256(encode_transition(observed_saved.transition)).hexdigest()
            or origin["event_count"] != len(observed_saved.transition.events)
        ):
            raise AuditIntegrityError("PAPER_PRIMARY_ACTUAL_ECONOMIC_SAVED_JOIN_CHANGED")
        deliveries = observed_saved.transition.events
        if (
            origin["events_sha256"]
            != sha256(
                canonical_bytes(
                    loads_strict(TypeAdapter(tuple[PaperDelivery, ...]).dump_json(deliveries))
                )
            ).hexdigest()
        ):
            raise AuditIntegrityError("PAPER_PRIMARY_COMPLETE_EVENT_SEQUENCE_CHANGED")
        ordinal = origin["event_ordinal"]
        delivery = deliveries[ordinal]
        evidence = TypeAdapter(OrderEvidence).validate_json(origin["evidence_json"], strict=True)
        event = evidence.event
        if (
            type(event) is not OrderEvent
            or type(delivery.event) is not OrderEvent
            or _primary_event_data(event) != _primary_event_data(delivery.event)
            or event.stamp.received_utc_ns < delivery.due_utc_ns
            or evidence.observed_mono_ns != event.stamp.received_mono_ns
        ):
            raise AuditIntegrityError("PAPER_PRIMARY_ORIGINAL_RECEIVED_EVENT_CHANGED")
        self._check_primary_observed_prefix(writer, value, origin, observed_saved)
        _check_primary_observed_fill(origin, observed_saved, event)

    def _check_primary_observed_prefix(
        self,
        writer: WriterConnection,
        value: PaperRiskEvent,
        origin: dict[str, Any],
        observed_saved: PaperSaved,
    ) -> None:
        record = DispatchRecord.from_body(loads_strict(origin["dispatch_json"].encode("ascii")))
        deliveries = observed_saved.transition.events
        ordinal = origin["event_ordinal"]
        delivery = deliveries[ordinal]
        previous_id = origin["previous_observation_id"]
        if previous_id is None and any(
            type(item.event) is not AccountEvent
            and not self._system_delivery_consumed(writer, observed_saved, index)
            for index, item in enumerate(deliveries[:ordinal])
        ):
            raise AuditIntegrityError("PAPER_PRIMARY_UNACCOUNTED_INITIAL_EVENT_SKIPPED")
        duplicate = False
        visited: set[str] = set()
        expected_parent = value.parent_publication_id
        while previous_id is not None:
            expected_parent = self._protection_prefix_parent(
                writer, expected_parent, previous_id, visited, record
            )
            if previous_id != expected_parent or previous_id in visited:
                raise AuditIntegrityError("PAPER_PRIMARY_OBSERVATION_PREFIX_CHANGED")
            visited.add(previous_id)
            prior_event = self._event(writer, previous_id)
            prior = PaperRiskEvent.from_bytes(canonical_bytes(prior_event.payload))
            if prior.plan_origin_json is None:
                raise AuditIntegrityError("PAPER_PRIMARY_ORIGINAL_PREFIX_REQUIRED")
            prior_origin = _primary_observed_data(prior.plan_origin_json)
            if prior_origin["economic_publication_id"] != origin["economic_publication_id"]:
                raise AuditIntegrityError("PAPER_PRIMARY_ECONOMIC_PREFIX_CHANGED")
            if prior_origin["transition_event_id"] == observed_saved.event_id:
                prior_ordinal = prior_origin["event_ordinal"]
                if prior_ordinal >= ordinal:
                    raise AuditIntegrityError("PAPER_PRIMARY_DELIVERY_PROGRESS_REGRESSED")
                duplicate = duplicate or (
                    _primary_event_data(deliveries[prior_ordinal].event)
                    == _primary_event_data(delivery.event)
                )
                if expected_parent == value.parent_publication_id and any(
                    type(item.event) is not AccountEvent
                    and not self._system_delivery_consumed(writer, observed_saved, index)
                    for index, item in enumerate(
                        deliveries[prior_ordinal + 1 : ordinal], start=prior_ordinal + 1
                    )
                ):
                    raise AuditIntegrityError("PAPER_PRIMARY_UNACCOUNTED_EVENT_SKIPPED")
            expected_parent = prior.parent_publication_id
            previous_id = prior_origin["previous_observation_id"]
        expected_parent = self._protection_prefix_parent(
            writer, expected_parent, origin["economic_publication_id"], visited, record
        )
        if expected_parent != origin["economic_publication_id"]:
            raise AuditIntegrityError("PAPER_PRIMARY_ORIGINAL_ECONOMIC_ANCESTRY_REQUIRED")
        if (origin["disposition"] == "DUPLICATE") != duplicate:
            raise AuditIntegrityError("PAPER_PRIMARY_DUPLICATE_DISPOSITION_CHANGED")

    def _protection_prefix_parent(  # noqa: C901, PLR0912 -- Preserve original ordered replay and its distinct canonical entry-cancel prefix.
        self,
        writer: WriterConnection,
        expected_parent: str | None,
        previous_id: str,
        visited: set[str],
        record: DispatchRecord,
    ) -> str:
        from trader_domain.paper_protection import protection_journal_data  # noqa: PLC0415 -- Protection DATA codec completes before replay.

        economic: set[str] = set()
        while expected_parent != previous_id:
            if expected_parent is None or expected_parent in visited:
                raise AuditIntegrityError("PAPER_PRIMARY_OBSERVATION_PREFIX_CHANGED")
            intervening = self._event(writer, expected_parent)
            item = PaperRiskEvent.from_bytes(canonical_bytes(intervening.payload))
            if expected_parent in economic and item.operation == "ECONOMIC":
                economic.remove(expected_parent)
            else:
                if item.plan_origin_json is None:
                    raise AuditIntegrityError("PAPER_PRIMARY_OBSERVATION_PREFIX_CHANGED")
                if _entry_cancel_origin(item):
                    cancel, primary, _initial, _current, _request, _cancel_record = (
                        native_entry_cancel_data(item.plan_origin_json)
                    )
                    if primary.key != record.key or primary.scope != record.scope:
                        raise AuditIntegrityError("PAPER_PRIMARY_ENTRY_CANCEL_PREFIX_CHANGED")
                    if cancel["outcome_json"] is not None:
                        outcome = loads_strict(cancel["outcome_json"].encode("ascii"))
                        if (
                            not isinstance(outcome, dict)
                            or type(outcome.get("publication_id")) is not str
                        ):
                            raise AuditIntegrityError(
                                "PAPER_ENTRY_CANCEL_OUTCOME_PUBLICATION_REQUIRED"
                            )
                        economic.add(outcome["publication_id"])
                    visited.add(expected_parent)
                    expected_parent = item.parent_publication_id
                    continue
                data = protection_journal_data(item.plan_origin_json)
                if data.record.scope != record.scope:
                    raise AuditIntegrityError("PAPER_PRIMARY_OBSERVATION_PREFIX_CHANGED")
                if data.outcome_json is not None:
                    outcome = loads_strict(data.outcome_json.encode("ascii"))
                    if (
                        not isinstance(outcome, dict)
                        or type(outcome.get("publication_id")) is not str
                    ):
                        raise AuditIntegrityError("PAPER_PRIMARY_OBSERVATION_PREFIX_CHANGED")
                    economic.add(outcome["publication_id"])
            visited.add(expected_parent)
            expected_parent = item.parent_publication_id
        if economic:
            raise AuditIntegrityError("PAPER_PRIMARY_PROTECTION_ECONOMIC_PREFIX_CHANGED")
        return expected_parent

    def _system_delivery_consumed(
        self, writer: WriterConnection, saved: PaperSaved, ordinal: int
    ) -> bool:
        limit = (
            self._effect_index_after + 1
            if self._consuming_sequence is None
            else self._consuming_sequence
        )
        rows = writer.query(
            "SELECT seq FROM event_outbox WHERE kind=? AND seq<? AND "
            "json_extract(payload_json,'$.transition_event_id')=? AND "
            "json_extract(payload_json,'$.event_ordinal')=?",
            ("PAPER_PROTECTION_DELIVERY_V1", limit, saved.event_id, ordinal),
        )
        return len(rows) == 1

    def preview_machine(self, value: PaperRiskEvent) -> _PaperMachineState:
        """Original pre-FULL replay calculation; DATA, never a commit witness."""
        before = _PaperMachineState() if self._publication is None else self._publication.machine
        return _next_machine(value, before)

    def _check_primary_query(
        self,
        writer: WriterConnection,
        value: PaperRiskEvent,
        served: PaperSaved | None,
    ) -> None:
        text = value.plan_origin_json
        if not _is_primary_query(text):
            return
        if text is None:
            raise AuditIntegrityError("PAPER_PRIMARY_QUERY_ORIGINAL_ORIGIN_REQUIRED")
        origin = _native_primary_query_origin(value, loads_strict(text.encode("ascii")))
        current = self._publication
        if (
            type(served) is not PaperSaved
            or current is None
            or value.parent_publication_id != current.event_id
            or origin["served_event_id"] != served.event_id
            or origin["served_sequence"] != served.sequence
            or origin["served_audit_sequence"] != served.audit_sequence
            or origin["served_revision"] != served.revision
            or origin["served_transition_sha256"]
            != sha256(encode_transition(served.transition)).hexdigest()
            or value.dispatch_json is None
            or value.order_evidence_json is None
        ):
            raise AuditIntegrityError("PAPER_PRIMARY_QUERY_CURRENT_SAVED_REQUIRED")
        record = DispatchRecord.from_body(loads_strict(value.dispatch_json.encode("ascii")))
        if (
            served.transition.scope != record.scope
            or dict(current.machine.dispatch_states).get(record.key) != "SENT"
            or dict(current.machine.dispatches).get(record.key) != value.dispatch_json
        ):
            raise AuditIntegrityError("PAPER_PRIMARY_QUERY_ORIGINAL_SENT_REQUIRED")
        self.check_primary_core_projection(writer, served)
        selected = None
        for row in served.transition.orders:
            writer.check_read_budget()
            native = row.normal
            if (
                native is not None
                and native.key == record.instrument
                and native.client_id == record.client_id
            ):
                selected = native
        if selected is None:
            raise AuditIntegrityError("PAPER_PRIMARY_QUERY_LAST_OWN_ORDER_REQUIRED")
        expected = VenueResult(
            ClassifiedOutcome(OutcomeClass.ACCEPTED, "paper:committed_read"), selected
        )
        evidence = TypeAdapter(OrderEvidence).validate_json(value.order_evidence_json, strict=True)
        result = evidence.result
        if result is None:
            raise AuditIntegrityError("PAPER_PRIMARY_QUERY_WHOLE_RESULT_CHANGED")
        if result != expected:
            raise AuditIntegrityError("PAPER_PRIMARY_QUERY_WHOLE_RESULT_CHANGED")
        old = dict(current.machine.orders).get(record.key)
        graph = self._risk_graph
        if old is None or graph is None:
            raise AuditIntegrityError("PAPER_PRIMARY_QUERY_ORIGINAL_GRAPH_REQUIRED")
        graph.check_primary_query_step(
            record,
            _ORDER.validate_json(old, strict=True),
            evidence,
            text,
            served,
            None if value.risk_json is None else value.risk_json.encode("ascii"),
        )
        writer.check_read_budget()

    def verified_queries(
        self,
        writer: WriterConnection,
        key: DispatchKey,
    ) -> tuple[VerifiedPrimaryQuery, ...]:
        """Original replayed Q rows only; compare stored native rows on every call.

        A pending Q from its own FULL is a distinct caller-verified input to the
        completion writer. It is never fabricated by this committed-row reader.
        """
        self._home(writer)
        if type(key) is not DispatchKey or self._effect_index_state not in {
            "COMPLETE",
            "REPLAYING",
        }:
            raise RepositoryConflictError("PAPER_PRIMARY_QUERY_VERIFIED_HISTORY_REQUIRED")
        limit = self._consuming_sequence
        if self._effect_index_state == "REPLAYING":
            if type(limit) is not int:
                raise RepositoryConflictError("PAPER_PRIMARY_EFFECT_INDEX_UNTRUSTED")
        elif limit is not None:
            raise RepositoryConflictError("PAPER_PRIMARY_EFFECT_INDEX_UNTRUSTED")
        result = []
        for event_id, query in self._verified_queries.items():
            writer.check_read_budget()
            if type(query) is not VerifiedPrimaryQuery or query.event.event_id != event_id:
                raise AuditIntegrityError("PAPER_PRIMARY_QUERY_VERIFIED_HISTORY_CHANGED")
            if limit is not None and query.event.sequence >= limit:
                raise AuditIntegrityError("PAPER_PRIMARY_QUERY_FUTURE_HISTORY_REFUSED")
            if query.dispatch_key != key:
                continue
            actual = self._event(writer, event_id)
            if actual != query.event or canonical_bytes(actual.payload) != query.payload_json:
                raise AuditIntegrityError("PAPER_PRIMARY_QUERY_VERIFIED_HISTORY_CHANGED")
            if AuditLog(writer, self.owner.clock).payload(actual.audit_sequence) != actual.payload:
                raise AuditIntegrityError("PAPER_PRIMARY_QUERY_AUDIT_CHANGED")
            value = PaperRiskEvent.from_bytes(query.payload_json)
            if value.plan_origin_json is None:
                raise AuditIntegrityError("PAPER_PRIMARY_QUERY_VERIFIED_HISTORY_CHANGED")
            _native_primary_query_origin(
                value, loads_strict(value.plan_origin_json.encode("ascii"))
            )
            result.append(query)
        writer.check_read_budget()
        return tuple(result)

    def _check_journal_binding(
        self, value: PaperRiskEvent, *, query_served: PaperSaved | None = None
    ) -> None:
        if (
            value.operation != "JOURNAL"
            or value.dispatch_json is None
            or value.order_evidence_json is None
        ):
            return
        dispatch = DispatchRecord.from_body(loads_strict(value.dispatch_json.encode("ascii")))
        evidence = _EVIDENCE.validate_json(value.order_evidence_json, strict=True)
        if (
            type(evidence) is OrderEvidence
            and value.plan_origin_json is not None
            and _is_primary_observed(value.plan_origin_json)
        ):
            publication, graph = self._publication, self._risk_graph
            old = (
                None if publication is None else dict(publication.machine.orders).get(dispatch.key)
            )
            if graph is None or old is None:
                raise AuditIntegrityError("PAPER_PRIMARY_ORIGINAL_ORDER_GRAPH_REQUIRED")
            graph.check_primary_observed_step(
                dispatch,
                _ORDER.validate_json(old, strict=True),
                evidence,
                value.plan_origin_json,
                None if value.risk_json is None else value.risk_json.encode("ascii"),
            )
            return
        if (
            type(evidence) is OrderEvidence
            and dispatch.key.purpose is DispatchPurpose.PRIMARY
            and dispatch.scope.book is RiskBook.PAPER
            and evidence.source is EvidenceSource.QUERY
        ):
            if value.plan_origin_json is None or not _is_primary_query(value.plan_origin_json):
                raise AuditIntegrityError("PAPER_PRIMARY_QUERY_ORIGINAL_ORIGIN_REQUIRED")
            _native_primary_query_origin(
                value, loads_strict(value.plan_origin_json.encode("ascii"))
            )
            publication, graph = self._publication, self._risk_graph
            old = (
                None if publication is None else dict(publication.machine.orders).get(dispatch.key)
            )
            if (
                graph is None
                or old is None
                or query_served is None
                or value.plan_origin_json is None
            ):
                raise AuditIntegrityError("PAPER_PRIMARY_QUERY_ORIGINAL_ORDER_GRAPH_REQUIRED")
            graph.check_primary_query_step(
                dispatch,
                _ORDER.validate_json(old, strict=True),
                evidence,
                value.plan_origin_json,
                query_served,
                None if value.risk_json is None else value.risk_json.encode("ascii"),
            )
            return
        if (
            dispatch.key.purpose is not DispatchPurpose.PRIMARY
            or type(evidence) is not LocalEvidence
            or evidence.action
            not in {LocalAction.TX2_COMMITTED, LocalAction.NOT_SENT, LocalAction.RESTART_NO_TX2}
        ):
            return  # Original other-purpose/evidence codec behavior is unchanged.
        publication, graph = self._publication, self._risk_graph
        old = None if publication is None else dict(publication.machine.orders).get(dispatch.key)
        if graph is None or old is None:
            raise AuditIntegrityError("PAPER_NATIVE_JOURNAL_ORIGINAL_ORDER_REQUIRED")
        if evidence.action is LocalAction.TX2_COMMITTED:
            if value.risk_codec != "UNCHANGED":
                raise AuditIntegrityError("PAPER_NATIVE_TX2_RISK_MUST_BE_UNCHANGED")
        elif value.risk_codec != "STEP":
            raise AuditIntegrityError("PAPER_NATIVE_O2_TERMINAL_STEP_REQUIRED")
        graph.check_journal_step(
            dispatch,
            _ORDER.validate_json(old, strict=True),
            evidence,
            None if value.risk_json is None else value.risk_json.encode("ascii"),
        )

    def _check_risk(self, value: PaperRiskEvent, *, query_served: PaperSaved | None = None) -> None:
        try:
            self._check_journal_binding(value, query_served=query_served)
            if value.risk_codec == "ROOT":
                if self._risk_graph is not None or value.risk_json is None:
                    raise AuditIntegrityError("PAPER_NATIVE_GENESIS_ROOT_REQUIRED")
                PaperRiskGraph(value.risk_json.encode("ascii"))
            elif self._risk_graph is None:
                raise AuditIntegrityError("PAPER_NATIVE_RISK_GENESIS_MISSING")
            elif value.risk_codec == "STEP":
                if value.risk_json is None:
                    raise AuditIntegrityError("PAPER_NATIVE_RISK_STEP_MISSING")
                self._risk_graph.prepare(value.risk_json.encode("ascii"))
        except (ValueError, TypeError, InvalidCommit) as error:
            raise AuditIntegrityError("PAPER_NATIVE_RISK_REPLAY_REFUSED") from error

    def _advance_risk(
        self, value: PaperRiskEvent, *, query_served: PaperSaved | None = None
    ) -> None:
        self._check_risk(value, query_served=query_served)
        if value.risk_codec == "ROOT":
            if value.risk_json is None:
                raise AuditIntegrityError("PAPER_NATIVE_GENESIS_ROOT_REQUIRED")
            self._risk_graph = PaperRiskGraph(value.risk_json.encode("ascii"))
        elif value.risk_codec == "STEP":
            graph = self._risk_graph
            if graph is None or value.risk_json is None:
                raise AuditIntegrityError("PAPER_NATIVE_RISK_STEP_MISSING")
            raw = value.risk_json.encode("ascii")
            prepared = graph.prepare(raw)
            # Drop the installed replay pointer before its original mutable metadata
            # commit, so a failed commit cannot leave a reusable half-published graph.
            self._risk_graph = None
            graph.commit(prepared, raw)
            self._risk_graph = graph

    def primary_debt_format(self, writer: WriterConnection, publication_id: str) -> str:
        self._home(writer)
        event = self._event(writer, publication_id)
        if event.kind != PAPER_RISK_EVENT_KIND:
            raise RepositoryConflictError("PAPER_PRIMARY_EFFECT_DEBT_PUBLICATION_REQUIRED")
        value = PaperRiskEvent.from_bytes(canonical_bytes(event.payload))
        if primary_effect_debt(publication_id, value) is None or value.plan_origin_json is None:
            raise RepositoryConflictError("PAPER_PRIMARY_EFFECT_DEBT_PUBLICATION_REQUIRED")
        if _is_primary_query(value.plan_origin_json):
            return "trader.native-paper-primary-query.v1"
        return "trader.native-paper-primary-observed.v1"

    def primary_effect_pending(
        self, writer: WriterConnection, current: PaperRiskPublication, publication_id: str
    ) -> tuple[PaperPrimaryEffectDebt, ...]:
        """Use this Writer job's verified prefix for one exact debt, without a history scan."""
        self._home(writer)
        self.check_complete(writer)
        if current is not self._publication or self._effect_index_state not in {
            "COMPLETE",
            "REPLAYING",
        }:
            raise RepositoryConflictError("PAPER_PRIMARY_EFFECT_INDEX_UNTRUSTED")
        entry = self._effect_index.get(publication_id)
        return () if entry is None or entry[2] is not None else (entry[1],)

    def primary_effects_pending(  # noqa: C901, PLR0912 -- Keep original complete verification and its five bounded loops in the same reader.
        self, writer: WriterConnection, current: PaperRiskPublication
    ) -> tuple[PaperPrimaryEffectDebt, ...]:
        """Verified durable effect DATA without an authenticated, re-verified completion.

        A debt is omitted ONLY when a completion row of this same journal re-derives equal
        from that debt's own publication. A completion row that does not verify raises; it
        is never skipped and never shortens this tuple. Query-only: legal inside a FULL.
        """
        self._home(writer)
        if current is not self._publication:
            raise AuditIntegrityError("PAPER_PRIMARY_CURRENT_EFFECT_PUBLICATION_REQUIRED")
        if self._effect_index_state == "UNTRUSTED":
            raise RepositoryConflictError("PAPER_PRIMARY_EFFECT_INDEX_UNTRUSTED")
        if self._effect_index_state == "REPLAYING":
            return self._replaying_effects_pending(writer)
        if self._consuming_sequence is not None or self._effect_index_state != "COMPLETE":
            raise RepositoryConflictError("PAPER_PRIMARY_EFFECT_INDEX_UNTRUSTED")
        head = self._completion_head(writer, current)
        rows = writer.query(
            "SELECT event_id FROM event_outbox WHERE kind=? AND seq<=? ORDER BY seq",
            (PAPER_RISK_EVENT_KIND, head.sequence),
        )
        debts = []
        for row in rows:
            writer.check_read_budget()
            if len(row) != 1 or type(row[0]) is not str:
                raise AuditIntegrityError("PAPER_PRIMARY_ORIGINAL_EFFECT_EVENT_REQUIRED")
            event = self._event(writer, row[0])
            value = PaperRiskEvent.from_bytes(canonical_bytes(event.payload))
            text = value.plan_origin_json
            if text is not None and _is_primary_query(text):
                debt = primary_effect_debt(event.event_id, value)
                if debt is not None:
                    debts.append(debt)
                continue
            if text is None or not _is_primary_observed(text):
                continue
            origin = _native_primary_observed_origin(value, loads_strict(text.encode("ascii")))
            effects = TypeAdapter(tuple[OrderEffect, ...]).validate_json(
                origin["effects_json"], strict=True
            )
            if effects:
                record = DispatchRecord.from_body(
                    loads_strict(origin["dispatch_json"].encode("ascii"))
                )
                debts.append(
                    PaperPrimaryEffectDebt(
                        event.event_id,
                        record.key,
                        origin["saved_sequence"],
                        origin["event_ordinal"],
                        effects,
                    )
                )
        completed = self._primary_effect_completions(writer, head)
        if not completed:
            return tuple(debts)
        listed: dict[str, PaperPrimaryEffectDebt] = {}
        for listed_debt in debts:
            writer.check_read_budget()
            listed[listed_debt.publication_id] = listed_debt
        for publication_id, (_row, done) in completed.items():
            writer.check_read_budget()
            debt = listed.get(publication_id)
            if debt is None or (debt.dispatch_key, debt.saved_sequence, debt.event_ordinal) != (
                done.key(),
                done.saved_sequence,
                done.event_ordinal,
            ):
                raise AuditIntegrityError("PAPER_PRIMARY_EFFECT_COMPLETION_ORPHANED")
        pending: list[PaperPrimaryEffectDebt] = []
        for pending_debt in debts:
            writer.check_read_budget()
            if pending_debt.publication_id not in completed:
                pending.append(pending_debt)
        return tuple(pending)

    def _primary_effect_completions(
        self, writer: WriterConnection, head: OutboxEvent
    ) -> dict[str, tuple[OutboxEvent, _PrimaryEffectCompletionValue]]:
        """One SQL-visible completion domain for both versions, including pending rows.

        COMPLETE continues reading the original caller's database. REPLAYING
        remains guarded by its original per-event prefix index; neither path
        accepts a caller's completion verdict or advances the index while writing.
        """
        if (
            self.context.actor,
            self.context.component,
            self.context.book,
        ) != (_COMPLETION_AUDIT_OWNER[4], _COMPLETION_AUDIT_OWNER[2], RiskBook.PAPER):
            raise RepositoryError("PAPER_RISK_NATIVE_WRITER_REQUIRED")
        rows = writer.query(
            "SELECT event_id FROM event_outbox WHERE kind IN (?,?) ORDER BY seq",
            (PAPER_PRIMARY_EFFECT_COMPLETION_KIND, PAPER_PRIMARY_EFFECT_COMPLETION_V2_KIND),
        )
        audit = AuditLog(writer, self.owner.clock)
        completed: dict[str, tuple[OutboxEvent, _PrimaryEffectCompletionValue]] = {}
        query_cache: dict[DispatchKey, tuple[VerifiedPrimaryQuery, ...]] = {}
        for row in rows:
            writer.check_read_budget()
            if len(row) != 1 or type(row[0]) is not str:
                raise AuditIntegrityError("PAPER_PRIMARY_EFFECT_COMPLETION_OUTBOX_CHANGED")
            actual = self._event(writer, row[0])
            publication_id = actual.payload.get("publication_id")
            if type(publication_id) is not str or _DIGEST_TEXT.fullmatch(publication_id) is None:
                raise AuditIntegrityError("PAPER_PRIMARY_EFFECT_COMPLETION_UNVERIFIED")
            debt = self._event(writer, publication_id)
            if debt.kind != PAPER_RISK_EVENT_KIND:
                raise AuditIntegrityError("PAPER_PRIMARY_EFFECT_COMPLETION_OUTBOX_CHANGED")
            pending = primary_effect_debt(
                debt.event_id, PaperRiskEvent.from_bytes(canonical_bytes(debt.payload))
            )
            if pending is None:
                raise AuditIntegrityError("PAPER_PRIMARY_EFFECT_COMPLETION_ORPHANED")
            queries: tuple[VerifiedPrimaryQuery, ...] = ()
            if actual.kind == PAPER_PRIMARY_EFFECT_COMPLETION_V2_KIND:
                key = pending.dispatch_key
                if key not in query_cache:
                    query_cache[key] = self._completion_queries(writer, key, head)
                queries = query_cache[key]
            anchors = writer.query(
                "SELECT action,book,component,database_name,actor,risk_record_hash "
                "FROM audit_log WHERE seq=?",
                (actual.audit_sequence,),
            )
            anchor = anchors[0] if len(anchors) == 1 else None
            value = _check_primary_effect_completion_version(
                actual,
                debt,
                anchor,
                audit.payload(actual.audit_sequence),
                queries=queries,
                head_sequence=head.sequence,
                protection=None
                if self._protection_completion is None
                else self._protection_completion(writer, actual, debt),
            )
            if value.publication_id in completed:
                raise AuditIntegrityError("PAPER_PRIMARY_EFFECT_COMPLETION_DUPLICATED")
            writer.check_read_budget()
            completed[value.publication_id] = actual, value
        writer.check_read_budget()
        return completed

    def complete_primary_effect_pending(
        self,
        writer: WriterConnection,
        current: PaperRiskPublication,
        *,
        publication_id: str,
        dispatch_key: DispatchKey,
        saved_sequence: int,
        event_ordinal: int,
    ) -> str:
        """Caller-owned FULL only; takes the debt IDENTITY and re-derives everything else.

        No result, verdict, witness or callable is accepted. The discharge of every effect
        is recalculated here from the debt publication's own durable bytes; one refused
        effect refuses the whole debt before any row is written. Completing an already
        completed debt returns its existing row id and writes nothing. No risk STEP,
        financial transition, machine change or root install happens here.
        """
        self._home(writer)
        if not writer.transaction_active:
            raise RepositoryError("PAPER_PRIMARY_EFFECT_COMPLETION_CALLER_FULL_REQUIRED")
        if current is not self._publication or self._publication is None:
            raise AuditIntegrityError("PAPER_PRIMARY_CURRENT_EFFECT_PUBLICATION_REQUIRED")
        self.check_complete(writer)
        if (
            type(publication_id) is not str
            or _DIGEST_TEXT.fullmatch(publication_id) is None
            or type(dispatch_key) is not DispatchKey
            or type(saved_sequence) is not int
            or type(event_ordinal) is not int
        ):
            raise RepositoryError("PAPER_PRIMARY_EFFECT_DEBT_IDENTITY_REQUIRED")
        head = self._event(writer, current.event_id)
        origin = self._event(writer, publication_id)
        if origin.kind != PAPER_RISK_EVENT_KIND or origin.sequence > head.sequence:
            raise RepositoryConflictError("PAPER_PRIMARY_EFFECT_DEBT_PUBLICATION_REQUIRED")
        value = PaperRiskEvent.from_bytes(canonical_bytes(origin.payload))
        debt = primary_effect_debt(origin.event_id, value)
        if debt is None or (debt.dispatch_key, debt.saved_sequence, debt.event_ordinal) != (
            dispatch_key,
            saved_sequence,
            event_ordinal,
        ):
            raise RepositoryConflictError("PAPER_PRIMARY_EFFECT_DEBT_IDENTITY_CHANGED")
        # Every existing row is re-verified first: a conflicting row refuses this write.
        existing = self._primary_effect_completions(writer, head).get(publication_id)
        if existing is not None:
            return existing[0].event_id
        expected = derive_primary_effect_completion(origin.event_id, origin.audit_sequence, value)
        payload = loads_strict(expected.to_bytes())
        audit = AuditLog(writer, self.owner.clock).append_pending(
            PAPER_PRIMARY_EFFECT_COMPLETION_ACTION, payload, self.context
        )
        if audit.sequence <= origin.audit_sequence:
            raise AuditIntegrityError("PAPER_PRIMARY_EFFECT_COMPLETION_ORDER_CHANGED")
        return outbox_pending(
            writer,
            self.owner.clock,
            self.context,
            PAPER_PRIMARY_EFFECT_COMPLETION_KIND,
            payload,
            audit.sequence,
        )

    def _query_completion_data(self, writer: WriterConnection) -> _PrimaryQueryFullData | None:
        current = self._query_full
        if current is None or current[0] is not writer or not writer.transaction_active:
            return None
        self._home(writer)
        return current[1]

    def _completion_head(
        self, writer: WriterConnection, current: PaperRiskPublication
    ) -> OutboxEvent:
        """The original pending Q overlays only its producer's still-open FULL."""
        data = self._query_completion_data(writer)
        if data is None:
            return self._event(writer, current.event_id)
        if data.current is not current or current is not self._publication:
            raise RepositoryConflictError("PAPER_PRIMARY_QUERY_COMPLETION_CURRENT_CHANGED")
        return data.query.event

    def _completion_queries(
        self, writer: WriterConnection, key: DispatchKey, head: OutboxEvent
    ) -> tuple[VerifiedPrimaryQuery, ...]:
        queries = self.verified_queries(writer, key)
        if self._effect_index_state == "REPLAYING":
            return queries
        data = self._query_completion_data(writer)
        if data is None or data.query.dispatch_key != key:
            return queries
        query = data.query
        if query.event != head or any(
            item.event.event_id == query.event.event_id for item in queries
        ):
            raise AuditIntegrityError("PAPER_PRIMARY_QUERY_PENDING_OVERLAY_CHANGED")
        return (*queries, query)

    def _complete_primary_effects_with_query_pending(  # noqa: PLR0912, PLR0915 -- Same FULL completion with unconditional overlay retirement.
        self,
        writer: WriterConnection,
        data: _PrimaryQueryFullData,
        *,
        read_check: Callable[[], None],
    ) -> tuple[tuple[str, str], ...]:
        """Original producer-only bookkeeping over its actual Q, never a query verdict.

        The caller supplies the validated same-FULL Q and its actual Saved predecessor.
        The overlay exists only for this transaction and is cleared through every exit.
        No check_complete is legal after the Q STEP.
        """
        if self._query_full is not None:
            raise RepositoryConflictError("PAPER_PRIMARY_QUERY_ONE_ORIGINAL_FULL_REQUIRED")
        self._query_full = (writer, data)
        try:
            self._home(writer)
            with writer.read_budget(read_check):
                if data.current is not self._publication or not writer.transaction_active:
                    raise RepositoryConflictError("PAPER_PRIMARY_QUERY_ORIGINAL_FULL_REQUIRED")
                query, key = data.query, data.query.dispatch_key
                pending = self.primary_effects_pending(writer, data.current)
                original = tuple(
                    debt
                    for debt in pending
                    if debt.dispatch_key == key and debt.publication_id != query.event.event_id
                )
                if original != data.planned:
                    raise RepositoryConflictError("PAPER_PRIMARY_QUERY_COMPLETION_PLAN_CHANGED")
                queries = self._completion_queries(writer, key, query.event)
                completed = self._primary_effect_completions(writer, query.event)
            written: list[tuple[str, str]] = []
            for debt in pending:
                if debt.dispatch_key != key:
                    continue
                with writer.read_budget(read_check):
                    actual = self._event(writer, debt.publication_id)
                    value = PaperRiskEvent.from_bytes(canonical_bytes(actual.payload))
                    if primary_effect_debt(actual.event_id, value) != debt:
                        raise AuditIntegrityError("PAPER_PRIMARY_EFFECT_DEBT_IDENTITY_CHANGED")
                    if debt.publication_id in completed:
                        written.append(
                            (debt.publication_id, completed[debt.publication_id][0].event_id)
                        )
                        continue
                    protection = None
                    try:
                        expected: _PrimaryEffectCompletionValue
                        if not _is_primary_query(value.plan_origin_json) and all(
                            effect.kind in _RESERVATION_EFFECTS for effect in debt.effects
                        ):
                            expected = derive_primary_effect_completion(
                                actual.event_id, actual.audit_sequence, value
                            )
                            kind, action = (
                                PAPER_PRIMARY_EFFECT_COMPLETION_KIND,
                                PAPER_PRIMARY_EFFECT_COMPLETION_ACTION,
                            )
                        else:
                            protection = (
                                None
                                if self._protection_completion is None
                                or not any(
                                    effect.kind is EffectKind.PROTECT_FILL
                                    for effect in debt.effects
                                )
                                else self._protection_completion(writer, query.event, actual)
                            )
                            expected = derive_primary_effect_completion_v2(
                                actual.event_id,
                                actual.audit_sequence,
                                value,
                                debt=actual,
                                queries=queries,
                                protection=protection,
                            )
                            kind, action = (
                                PAPER_PRIMARY_EFFECT_COMPLETION_V2_KIND,
                                PAPER_PRIMARY_EFFECT_COMPLETION_V2_ACTION,
                            )
                    except PaperPrimaryEffectRefusedError:
                        # Whole debt remains pending, including every PROTECT_FILL debt.
                        continue
                    if self._query_completion_data(writer) is not data:
                        raise RepositoryConflictError(
                            "PAPER_PRIMARY_QUERY_COMPLETION_DELIVERY_CHANGED"
                        )
                    payload, audit = (
                        loads_strict(expected.to_bytes()),
                        AuditLog(writer, self.owner.clock),
                    )
                # Exact original V1 ordering: read budget closes before the caller's
                # same FULL appends audit/outbox; no transaction or savepoint here.
                audit_head = audit.append_pending(action, payload, self.context)
                row_id = outbox_pending(
                    writer, self.owner.clock, self.context, kind, payload, audit_head.sequence
                )
                with writer.read_budget(read_check):
                    row = self._event(writer, row_id)
                    anchors = writer.query(
                        "SELECT action,book,component,database_name,actor,risk_record_hash "
                        "FROM audit_log WHERE seq=?",
                        (row.audit_sequence,),
                    )
                    anchor = anchors[0] if len(anchors) == 1 else None
                    checked = _check_primary_effect_completion_version(
                        row,
                        actual,
                        anchor,
                        audit.payload(row.audit_sequence),
                        queries=queries,
                        head_sequence=query.event.sequence,
                        protection=protection,
                    )
                    if checked != expected:
                        raise AuditIntegrityError("PAPER_PRIMARY_EFFECT_COMPLETION_CHANGED")
                completed[debt.publication_id] = row, checked
                written.append((debt.publication_id, row_id))
            with writer.read_budget(read_check):
                self._query_completion_data(writer)
            return tuple(written)
        finally:
            self._query_full = None

    def entry_cancel_economic_event(
        self, writer: WriterConnection, saved: PaperSaved
    ) -> str | None:
        """Original audited economic FULL reference; no runtime permission."""
        self._home(writer)
        self.check_complete(writer)
        rows = writer.query(
            "SELECT event_id FROM event_outbox WHERE kind=? "
            "AND json_extract(payload_json,'$.operation')='ECONOMIC' "
            "AND json_extract(payload_json,'$.economic_event_id')=? "
            "ORDER BY seq ASC LIMIT 1",
            (PAPER_RISK_EVENT_KIND, saved.event_id),
        )
        writer.check_read_budget()
        if not rows:
            return None
        if len(rows) != 1 or len(rows[0]) != 1 or type(rows[0][0]) is not str:
            raise AuditIntegrityError("PAPER_ENTRY_CANCEL_ECONOMIC_REFERENCE_REQUIRED")
        event = self._event(writer, rows[0][0])
        value = PaperRiskEvent.from_bytes(canonical_bytes(event.payload))
        if (
            value.operation != "ECONOMIC"
            or value.economic_event_id != saved.event_id
            or value.economic_audit_sequence != saved.audit_sequence
        ):
            raise AuditIntegrityError("PAPER_ENTRY_CANCEL_ECONOMIC_REFERENCE_CHANGED")
        return event.event_id

    def system_origin_pending(
        self, writer: WriterConnection, key: DispatchKey, current: PaperRiskPublication
    ) -> tuple[DispatchRecord, str]:
        """Earliest verified SYSTEM TX1 DATA, never replayed send authority."""
        self._home(writer)
        self.check_complete(writer)
        if writer.transaction_active or self._publication is not current:
            raise RepositoryConflictError("PAPER_SYSTEM_ORIGIN_CURRENT_PUBLICATION_REQUIRED")
        body = dict(current.machine.dispatches).get(key)
        if (
            body is None
            or dict(current.machine.dispatch_states).get(key)
            not in {"CREATED", "NOT_SENT", "SENT", "OUTCOME"}
            or key in dict(current.machine.orders)
        ):
            raise RepositoryConflictError("PAPER_SYSTEM_ORIGIN_EXISTING_RECORD_REQUIRED")
        record = DispatchRecord.from_body(loads_strict(body.encode("ascii")))
        head = self._event(writer, current.event_id)
        rows = writer.query(
            "SELECT event_id FROM event_outbox WHERE kind=? AND seq<=? "
            "AND json_extract(payload_json,'$.dispatch_json')=? "
            "AND json_extract(payload_json,'$.operation')='JOURNAL' "
            "AND json_extract(payload_json,'$.order_evidence_json') IS NULL "
            "ORDER BY seq ASC LIMIT 1",
            (PAPER_RISK_EVENT_KIND, head.sequence, body),
        )
        if len(rows) != 1 or type(rows[0][0]) is not str:
            raise AuditIntegrityError("PAPER_SYSTEM_ORIGIN_AUDITED_TX1_REQUIRED")
        event = self._event(writer, rows[0][0])
        value = PaperRiskEvent.from_bytes(canonical_bytes(event.payload))
        origin = value.plan_origin_json
        if origin is None:
            raise AuditIntegrityError("PAPER_SYSTEM_ORIGIN_AUDITED_TX1_REQUIRED")
        parsed = loads_strict(origin.encode("ascii"))
        if (
            value.operation != "JOURNAL"
            or value.dispatch_json != body
            or value.order_json is not None
            or value.order_evidence_json is not None
            or type(parsed) is not dict
            or parsed.get("phase") != "TX1"
        ):
            raise AuditIntegrityError("PAPER_SYSTEM_ORIGIN_AUDITED_TX1_REQUIRED")
        if _entry_cancel_origin(value):
            _validate_entry_cancel_event(value)
        elif parsed.get("format") == "trader.native-setting-origin.v1":
            _native_setting_origin(value, parsed)
        else:
            raise AuditIntegrityError("PAPER_SYSTEM_ORIGIN_CLOSED_FAMILY_REQUIRED")
        if record.key != key:
            raise AuditIntegrityError("PAPER_SYSTEM_ORIGIN_KEY_CHANGED")
        return record, origin

    def current_digest(self, writer: WriterConnection) -> str:
        """Bounded original verified graph identity, without a ROOT serialization."""
        self._home(writer)
        self.check_complete(writer)
        if self._risk_graph is None or self._publication is None:
            raise RepositoryError("PAPER_NATIVE_RISK_GENESIS_MISSING")
        return self._risk_graph.digest

    def restore_snapshot(self, writer: WriterConnection) -> tuple[bytes, str]:
        """Complete graph only for the original owned startup/restart operation."""
        self._home(writer)
        if writer.transaction_active:
            raise RepositoryError("PAPER_NATIVE_COMMITTED_SNAPSHOT_REQUIRED")
        self.check_complete(writer)
        graph = self._risk_graph
        if graph is None or self._publication is None:
            raise RepositoryError("PAPER_NATIVE_RISK_GENESIS_MISSING")
        return graph.snapshot(), graph.digest

    def _owned_trades_json(self, writer: WriterConnection, cut: PaperFinancialCut) -> str | None:
        producer = self._owned_trade_records
        trades = () if producer is None else producer(writer, cut)
        if not trades:
            return None
        return canonical_bytes(
            loads_strict(TypeAdapter(tuple[TradeRecord, ...]).dump_json(trades))
        ).decode("ascii")

    def capture_source(
        self, writer: WriterConnection, cut: PaperFinancialCut
    ) -> NativePaperSourceV2:
        """One actual verified Writer snapshot; no fresh valuation or approval."""
        self._home(writer)
        if writer.transaction_active:
            raise RepositoryError("PAPER_NATIVE_COMMITTED_SNAPSHOT_REQUIRED")
        self.check_complete(writer)
        current, graph = self._publication, self._risk_graph
        if current is None or graph is None:
            raise RepositoryError("PAPER_NATIVE_RISK_GENESIS_MISSING")
        economic = self._economic(writer, current.value, cut)
        policy_json = economic.payload.get("policy_json")
        if type(policy_json) is not str:
            raise AuditIntegrityError("PAPER_NATIVE_ORIGINAL_POLICY_REQUIRED")
        ledger = graph.ledger()
        ledger_json = canonical_bytes(loads_strict(TypeAdapter(type(ledger)).dump_json(ledger)))
        return NativePaperSourceV2(
            version=2,
            economic_source=NativePaperSource(
                version=1, cut_json=encode_financial(cut).decode("ascii"), policy_json=policy_json
            ),
            economic_event_id=economic.event_id,
            economic_audit_sequence=economic.audit_sequence,
            risk_publication_id=current.event_id,
            risk_revision=graph.revision,
            risk_audit_head=graph.audit_head,
            risk_ledger_json=ledger_json.decode("ascii"),
            owned_trades_json=self._owned_trades_json(writer, cut),
        )

    def capture_source_after_observed(
        self,
        writer: WriterConnection,
        cut: PaperFinancialCut,
        source: NativePaperSourceV2,
        previous: PaperRiskPublication,
        publication_id: str,
    ) -> NativePaperSourceV2:
        """Reuse this job's economic DATA after its verified own JOURNAL FULL.

        A received TRADE can advance the actual risk ledger. Construct and validate
        that new ledger as before; the already validated economic originals stay exact.
        """
        current, graph = self._publication, self._risk_graph
        if current is None or graph is None:
            return self.capture_source(writer, cut)
        value, prior = current.value, previous.value
        if not (
            (
                current.event_id,
                value.parent_publication_id,
                source.risk_publication_id,
                value.operation,
            )
            == (publication_id, previous.event_id, previous.event_id, "JOURNAL")
            and value.risk_codec in {"UNCHANGED", "STEP"}
            and (
                value.economic_event_id,
                value.economic_audit_sequence,
                value.economic_cut_sha256,
                value.policy_sha256,
            )
            == (
                prior.economic_event_id,
                prior.economic_audit_sequence,
                prior.economic_cut_sha256,
                prior.policy_sha256,
            )
            and (source.economic_event_id, source.economic_audit_sequence, source.recheck)
            == (value.economic_event_id, value.economic_audit_sequence, None)
        ):
            return self.capture_source(writer, cut)
        # The caller has retained its original FULL/new-row sync and real Writer trust.
        # Hit and fallback execute the original resource/committed/complete checks once.
        self._home(writer)
        if writer.transaction_active:
            raise RepositoryError("PAPER_NATIVE_COMMITTED_SNAPSHOT_REQUIRED")
        self.check_complete(writer)
        ledger = graph.ledger()
        ledger_json = canonical_bytes(loads_strict(TypeAdapter(type(ledger)).dump_json(ledger)))
        return NativePaperSourceV2(
            version=2,
            economic_source=source.economic_source,
            economic_event_id=source.economic_event_id,
            economic_audit_sequence=source.economic_audit_sequence,
            risk_publication_id=current.event_id,
            risk_revision=graph.revision,
            risk_audit_head=graph.audit_head,
            risk_ledger_json=ledger_json.decode("ascii"),
            owned_trades_json=self._owned_trades_json(writer, cut),
        )

    def capture_source_after_system(
        self,
        writer: WriterConnection,
        cut: PaperFinancialCut,
        source: NativePaperSourceV2,
        previous: PaperRiskPublication,
        publication_id: str,
    ) -> NativePaperSourceV2:
        """Reuse this job's validated DATA after its verified unchanged SYSTEM FULL."""
        current, graph = self._publication, self._risk_graph
        if current is None or graph is None:
            return self.capture_source(writer, cut)
        value, prior = current.value, previous.value
        if (
            (
                current.event_id,
                value.parent_publication_id,
                source.risk_publication_id,
                value.risk_codec,
            )
            == (publication_id, previous.event_id, previous.event_id, "UNCHANGED")
            and (
                value.economic_event_id,
                value.economic_audit_sequence,
                value.economic_cut_sha256,
                value.policy_sha256,
            )
            == (
                prior.economic_event_id,
                prior.economic_audit_sequence,
                prior.economic_cut_sha256,
                prior.policy_sha256,
            )
            and (
                source.economic_event_id,
                source.economic_audit_sequence,
                source.risk_revision,
                source.risk_audit_head,
                source.reservation_ledger,
                source.recheck,
            )
            == (
                value.economic_event_id,
                value.economic_audit_sequence,
                graph.revision,
                graph.audit_head,
                graph.ledger(),
                None,
            )
        ):
            # Match calculation DATA first; either branch then runs the original checks once.
            self._home(writer)
            if writer.transaction_active:
                raise RepositoryError("PAPER_NATIVE_COMMITTED_SNAPSHOT_REQUIRED")
            self.check_complete(writer)
            # Every other field and its immutable validated ledger/originals remain exact.
            return source.model_copy(
                update={
                    "risk_publication_id": current.event_id,
                    "owned_trades_json": self._owned_trades_json(writer, cut),
                }
            )
        return self.capture_source(writer, cut)

    def publish_economic_pending(
        self, writer: WriterConnection, cut: PaperFinancialCut, economic_event_id: str
    ) -> str | None:
        """Pair an actual venue financial successor in its ORIGINAL FULL unit.

        A native risk genesis must already exist. Absence is not initialized here,
        and this never creates a venue transition, risk decision or approval.
        """
        self._home(writer)
        previous = self._publication
        if previous is None:
            return None
        economic = self._event(writer, economic_event_id)
        value = PaperRiskEvent(
            format="trader.paper-risk-publication.v2",
            operation="ECONOMIC",
            parent_publication_id=previous.event_id,
            policy_sha256=cut.policy_sha256,
            economic_event_id=economic.event_id,
            economic_audit_sequence=economic.audit_sequence,
            economic_cut_sha256=sha256(encode_financial(cut)).hexdigest(),
            risk_codec="UNCHANGED",
            risk_json=None,
            risk_payload_sha256=None,
            risk_audit_sequences=(),
            dispatch_previous_sha256=None,
            dispatch_json=None,
            effects={},
            order_previous_sha256=None,
            order_json=None,
            order_evidence_json=None,
            plan_origin_json=None,
        )
        return self.publish_pending(writer, value, cut)

    def _risk_records(self, value: PaperRiskEvent) -> tuple[bytes, ...]:
        if value.risk_codec == "UNCHANGED":
            return ()
        if value.risk_json is None:
            raise AuditIntegrityError("PAPER_NATIVE_RISK_BODY_REQUIRED")
        raw = value.risk_json.encode("ascii")
        if value.risk_codec == "ROOT":
            return PaperRiskGraph(raw).initial_records()
        if self._risk_graph is None:
            raise AuditIntegrityError("PAPER_NATIVE_RISK_GENESIS_MISSING")
        return self._risk_graph.prepare(raw).records

    def _check_audited_records(self, writer: WriterConnection, value: PaperRiskEvent) -> None:
        records = self._risk_records(value)
        if len(records) != len(value.risk_audit_sequences):
            raise AuditIntegrityError("PAPER_NATIVE_RISK_AUDIT_ASSOCIATION_CHANGED")
        audit = AuditLog(writer, self.owner.clock)
        for raw, sequence in zip(records, value.risk_audit_sequences, strict=True):
            record = checked_record(_audit_record(raw))
            payload = audit.payload(sequence)
            hashes = writer.query(
                "SELECT action,book,component,database_name,risk_record_hash "
                "FROM audit_log WHERE seq=?",
                (sequence,),
            )
            if payload.get("record") != loads_strict(raw) or hashes != [
                ("RISK_RECORD", "PAPER", "paper.risk", "paper.db", record.record_hash)
            ]:
                raise AuditIntegrityError("PAPER_NATIVE_INDEPENDENT_RECORD_ANCHOR_CHANGED")

    def append_records_pending(
        self,
        writer: WriterConnection,
        value: PaperRiskEvent,
        *,
        query_served: PaperSaved | None = None,
    ) -> tuple[int, ...]:
        """Append original sealed risk records without any Core-table projection.

        The enclosing native publisher must still append the matching combined
        event in this SAME transaction; no root/receipt is installed here.
        """
        self._home(writer)
        if not writer.transaction_active:
            raise RepositoryError("PAPER_RISK_CALLER_FULL_TRANSACTION_REQUIRED")
        self._check_risk(value, query_served=query_served)
        sequences = []
        for raw in self._risk_records(value):
            record = checked_record(_audit_record(raw))
            if record.prev_hash != _head(writer):
                raise RepositoryConflictError("PAPER_NATIVE_RISK_CHAIN_CHANGED")
            head = AuditLog(writer, self.owner.clock).append_pending(
                "RISK_RECORD",
                {"record": loads_strict(raw)},
                self.context,
                risk_record_hash=record.record_hash,
            )
            sequences.append(head.sequence)
        return tuple(sequences)

    def _successor_audit_head(self, value: PaperRiskEvent) -> str:
        if value.risk_codec == "ROOT":
            if value.risk_json is None:
                raise AuditIntegrityError("PAPER_NATIVE_RISK_BODY_REQUIRED")
            return PaperRiskGraph(value.risk_json.encode("ascii")).audit_head
        graph = self._risk_graph
        if graph is None:
            raise AuditIntegrityError("PAPER_NATIVE_RISK_GENESIS_MISSING")
        if value.risk_codec == "STEP":
            if value.risk_json is None:
                raise AuditIntegrityError("PAPER_NATIVE_RISK_BODY_REQUIRED")
            return graph.prepare(value.risk_json.encode("ascii")).head
        return graph.audit_head

    def check_complete(self, writer: WriterConnection) -> None:
        """Orphan native risk records never leave an apparently current old root."""
        self._home(writer)
        expected = GENESIS_HASH if self._risk_graph is None else self._risk_graph.audit_head
        if _head(writer) != expected:
            raise AuditIntegrityError("PAPER_NATIVE_UNPUBLISHED_RISK_HISTORY")
