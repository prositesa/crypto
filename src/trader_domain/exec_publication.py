"""Pure sealed data for an actual Store-prepared OMS fill; no I/O or authority."""

from __future__ import annotations

from dataclasses import MISSING, dataclass, fields, is_dataclass, replace
from decimal import Decimal
from enum import Enum, StrEnum
from fractions import Fraction
from hashlib import sha256
from types import FunctionType, MappingProxyType
from typing import (
    Annotated,
    ClassVar,
    Final,
    NoDefault,
    TypeVar,
    get_args,
    get_origin,
    get_type_hints,
)

from pydantic import BaseModel, ConfigDict, TypeAdapter
from pydantic.fields import FieldInfo
from pydantic_core import PydanticUndefined

from trader_domain.exec_ids import DispatchKey
from trader_domain.exec_machine import (
    EvidenceSource,
    LocalAction,
    LocalEvidence,
    OrderEffect,
    OrderEvidence,
    OrderRecord,
    OrderState,
    apply_evidence,
)
from trader_domain.outcomes import ClassifiedOutcome, ClassifiedWriteOutcome
from trader_domain.recon_model import (
    ReadSet,
    ReconLocalState,
    ReconPolicy,
    ReconVerdicts,
    compare,
)
from trader_domain.risk_reservations import (
    ReservationEvent,
    ReservationEventKind,
    ReservationLedger,
)
from trader_domain.venue_models import VenueFill

_FILL_SEAL: Final = object()
_TERMINAL_STEPS: Final = 2


class FillDisposition(StrEnum):
    FRESH = "FRESH"
    RETAINED = "RETAINED"


@dataclass(frozen=True, slots=True)
class FillPublicationData:
    __pydantic_config__: ClassVar[ConfigDict] = ConfigDict(strict=True, extra="forbid")
    key: DispatchKey
    before: OrderRecord
    after: OrderRecord
    evidence: OrderEvidence
    effects: tuple[OrderEffect, ...]
    ledger_before: ReservationLedger
    ledger_after: ReservationLedger
    reservation_id: str
    order_sha256: str
    fill_sha256: str | None
    disposition: FillDisposition
    events: tuple[ReservationEvent, ...]

    def __post_init__(self) -> None:
        if type(self.disposition) is not FillDisposition:
            raise ValueError("native fill disposition required")
        if self.ledger_before.book is not self.ledger_after.book:
            raise ValueError("native fill ledger book changed")
        if self.disposition is FillDisposition.RETAINED:
            if self.events or self.ledger_before != self.ledger_after or self.fill_sha256 is None:
                raise ValueError("retained fill cannot replay lifecycle input")
        elif (
            len(self.events) != (_TERMINAL_STEPS if self.after.state is OrderState.FILLED else 1)
            or self.events[0].kind is not ReservationEventKind.FILL
            or (
                len(self.events) == _TERMINAL_STEPS
                and self.events[1].kind is not ReservationEventKind.TERMINAL
            )
            or self.fill_sha256 is not None
        ):
            raise ValueError("fresh fill needs only its actual native lifecycle steps")


def _fill_bytes(data: FillPublicationData) -> bytes:
    if type(data) is not FillPublicationData:
        raise ValueError("exact native fill publication data required")
    return TypeAdapter(FillPublicationData).dump_json(data, warnings="error")


@dataclass(frozen=True, slots=True, init=False)
class PreparedFill:
    """Audited read data from the exact OMS issuer, fenced again before any effect."""

    _writer: object
    _data: FillPublicationData
    _sha256: str
    _seal: object

    def __init__(self, writer: object, data: FillPublicationData, *, seal: object) -> None:
        if seal is not _FILL_SEAL:
            raise ValueError("native OMS preparation issuer refused")
        raw = _fill_bytes(data)
        object.__setattr__(self, "_writer", writer)
        object.__setattr__(self, "_data", data)
        object.__setattr__(self, "_sha256", sha256(raw).hexdigest())
        object.__setattr__(self, "_seal", seal)

    def check(self, writer: object) -> None:
        if (
            type(self) is not PreparedFill
            or getattr(self, "_seal", None) is not _FILL_SEAL
            or self._writer is not writer
            or sha256(_fill_bytes(self._data)).hexdigest() != self._sha256
        ):
            raise ValueError("native OMS preparation owner or payload changed")

    @property
    def data(self) -> FillPublicationData:
        self.check(self._writer)
        return TypeAdapter(FillPublicationData).validate_json(_fill_bytes(self._data), strict=True)


def _issue_prepared_fill(writer: object, data: FillPublicationData) -> PreparedFill:
    return PreparedFill(writer, data, seal=_FILL_SEAL)


_OUTCOME_SEAL: Final = object()


NEVER_SENT_ACTIONS: Final = frozenset({LocalAction.NOT_SENT, LocalAction.RESTART_NO_TX2})
"""The local facts (O2) that end a CREATED order with no byte handed to the gate."""


class OutcomeDisposition(StrEnum):
    FRESH = "FRESH"
    RETAINED = "RETAINED"


class OrderOutcomeKind(StrEnum):
    CANCELED = "ORDER_CANCELED"
    REJECTED = "ORDER_REJECTED"
    EXPIRED = "ORDER_EXPIRED"
    UNKNOWN = "ORDER_OUTCOME_UNKNOWN"


@dataclass(frozen=True, slots=True)
class OrderOutcomeData:
    __pydantic_config__: ClassVar[ConfigDict] = ConfigDict(strict=True, extra="forbid")
    key: DispatchKey
    before: OrderRecord
    after: OrderRecord
    evidence: OrderEvidence | LocalEvidence
    effects: tuple[OrderEffect, ...]
    ledger_before: ReservationLedger
    ledger_after: ReservationLedger
    reservation_id: str
    order_sha256: str
    cause_event_id: str
    kind: OrderOutcomeKind
    disposition: OutcomeDisposition
    lifecycle: ReservationEvent | None

    def __post_init__(self) -> None:
        if (
            type(self.kind) is not OrderOutcomeKind
            or type(self.disposition) is not OutcomeDisposition
        ):
            raise ValueError("exact native order outcome kind and disposition required")
        if type(self.evidence) is LocalEvidence and (
            self.evidence.action not in NEVER_SENT_ACTIONS
            or self.before.state is not OrderState.CREATED
            or self.kind is not OrderOutcomeKind.REJECTED
        ):
            raise ValueError("local order outcome is only a never-sent CREATED rejection")
        expected = {
            OrderOutcomeKind.CANCELED: OrderState.CANCELED,
            OrderOutcomeKind.REJECTED: OrderState.REJECTED,
            OrderOutcomeKind.EXPIRED: OrderState.EXPIRED,
            OrderOutcomeKind.UNKNOWN: OrderState.UNKNOWN,
        }[self.kind]
        if (
            self.after.state is not expected
            or self.ledger_before.book is not self.ledger_after.book
        ):
            raise ValueError("native order outcome state or ledger book changed")
        if self.disposition is OutcomeDisposition.RETAINED:
            if self.lifecycle is not None or self.ledger_before != self.ledger_after:
                raise ValueError("retained outcome cannot replay native lifecycle input")
        elif self.lifecycle is None or self.lifecycle.kind is not (
            ReservationEventKind.UNKNOWN
            if self.kind is OrderOutcomeKind.UNKNOWN
            else ReservationEventKind.TERMINAL
        ):
            raise ValueError("fresh order outcome needs its exact native lifecycle step")


def _outcome_bytes(data: OrderOutcomeData) -> bytes:
    if type(data) is not OrderOutcomeData:
        raise ValueError("exact native order outcome data required")
    observed = data.evidence.result if type(data.evidence) is OrderEvidence else None
    if observed is not None and type(observed.outcome) not in {
        ClassifiedOutcome,
        ClassifiedWriteOutcome,
    }:
        raise ValueError("exact native read or write outcome required")
    # Keep every declared native serializer, including exact rational units.
    # The separately typed write payload binds every subclass field as well.
    raw = TypeAdapter(OrderOutcomeData).dump_json(data, warnings="error")
    if observed is not None and type(observed.outcome) is ClassifiedWriteOutcome:
        native = TypeAdapter(ClassifiedWriteOutcome).dump_json(observed.outcome, warnings="error")
        return raw + b"\0ClassifiedWriteOutcome\0" + native
    return raw


@dataclass(frozen=True, slots=True, init=False)
class PreparedOrderOutcome:
    """Original native observations read by the exact OMS owner, never authority."""

    _writer: object
    _data: OrderOutcomeData
    _sha256: str
    _seal: object

    def __init__(self, writer: object, data: OrderOutcomeData, *, seal: object) -> None:
        if seal is not _OUTCOME_SEAL:
            raise ValueError("native OMS outcome preparation issuer refused")
        raw = _outcome_bytes(data)
        object.__setattr__(self, "_writer", writer)
        object.__setattr__(self, "_data", data)
        object.__setattr__(self, "_sha256", sha256(raw).hexdigest())
        object.__setattr__(self, "_seal", seal)

    def check(self, writer: object) -> None:
        if (
            type(self) is not PreparedOrderOutcome
            or getattr(self, "_seal", None) is not _OUTCOME_SEAL
            or self._writer is not writer
            or sha256(_outcome_bytes(self._data)).hexdigest() != self._sha256
        ):
            raise ValueError("native OMS outcome preparation owner or data changed")

    @property
    def data(self) -> OrderOutcomeData:
        self.check(self._writer)
        raw = _outcome_bytes(self._data)
        data_adapter = TypeAdapter(OrderOutcomeData)
        copied = data_adapter.validate_json(
            data_adapter.dump_json(self._data, warnings="error"), strict=True
        )
        if type(copied.evidence) is not type(self._data.evidence):
            raise ValueError("native order outcome evidence kind changed during copy")
        original = (
            self._data.evidence.result if type(self._data.evidence) is OrderEvidence else None
        )
        if original is not None and type(copied.evidence) is OrderEvidence:
            target = copied.evidence.result
            if target is None:
                raise ValueError("native order outcome disappeared during copy")
            if type(original.outcome) is ClassifiedWriteOutcome:
                adapter = TypeAdapter(ClassifiedWriteOutcome)
                classified = adapter.validate_json(
                    adapter.dump_json(original.outcome, warnings="error"), strict=True
                )
                copied = replace(
                    copied,
                    evidence=replace(copied.evidence, result=replace(target, outcome=classified)),
                )
            copied_result = (
                copied.evidence.result if type(copied.evidence) is OrderEvidence else None
            )
            if copied_result is None or type(copied_result.outcome) is not type(original.outcome):
                raise ValueError("native order outcome type changed during copy")
        if _outcome_bytes(copied) != raw:
            raise ValueError("native order outcome full payload changed during copy")
        return copied


def _issue_prepared_order_outcome(writer: object, data: OrderOutcomeData) -> PreparedOrderOutcome:
    return PreparedOrderOutcome(writer, data, seal=_OUTCOME_SEAL)


_RECON_HASH_HEX_LEN: Final = 64


@dataclass(frozen=True, slots=True)
class ReconOrderData:
    """An untrusted query transition; it grants neither adoption nor dispatch."""

    __pydantic_config__: ClassVar[ConfigDict] = ConfigDict(strict=True, extra="forbid")
    key: DispatchKey
    before: OrderRecord
    after: OrderRecord
    evidence: OrderEvidence

    def __post_init__(self) -> None:
        if (
            type(self.key) is not DispatchKey
            or type(self.before) is not OrderRecord
            or type(self.after) is not OrderRecord
            or type(self.evidence) is not OrderEvidence
            or self.evidence.source is not EvidenceSource.QUERY
        ):
            raise ValueError("native reconciliation query data required")
        observed = self.evidence.result
        if observed is None or type(observed.outcome) is not ClassifiedOutcome:
            raise ValueError("reconciliation query needs its original read classification")
        if apply_evidence(self.before, self.evidence)[0] != self.after:
            raise ValueError("reconciliation query transition changed")
        if (self.before.scope, self.before.key, self.before.client_id) != (
            self.after.scope,
            self.after.key,
            self.after.client_id,
        ):
            raise ValueError("reconciliation order identity changed")


@dataclass(frozen=True, slots=True)
class ReconLifecycleData:
    """Original reservation mathematics input, not authenticated read evidence."""

    __pydantic_config__: ClassVar[ConfigDict] = ConfigDict(strict=True, extra="forbid")
    reservation_id: str
    event: ReservationEvent

    def __post_init__(self) -> None:
        if type(self.reservation_id) is not str or not self.reservation_id:
            raise ValueError("reconciliation reservation identity required")
        if type(self.event) is not ReservationEvent or self.event.kind not in {
            ReservationEventKind.FILL,
            ReservationEventKind.TERMINAL,
            ReservationEventKind.UNKNOWN,
        }:
            raise ValueError("reconciliation cannot invent another lifecycle kind")


@dataclass(frozen=True, slots=True)
class ReconPublicationData:
    """Closed full-pass DATA. A matching hash or consistent verdict is not authority.

    The native publisher must still authenticate the genuine captured pass,
    current account/Clock/Store generation and financial predecessor before any
    FULL transaction. No field here can assert RESTORED or release entry holds.
    """

    __pydantic_config__: ClassVar[ConfigDict] = ConfigDict(strict=True, extra="forbid")
    financial_before: str
    local: ReconLocalState
    read: ReadSet
    policy: ReconPolicy
    verdicts: ReconVerdicts
    orders: tuple[ReconOrderData, ...]
    fills: tuple[VenueFill, ...]
    ledger_before: ReservationLedger
    ledger_after: ReservationLedger
    lifecycle: tuple[ReconLifecycleData, ...]

    def __post_init__(self) -> None:
        if (
            type(self.financial_before) is not str
            or len(self.financial_before) != _RECON_HASH_HEX_LEN
            or any(char not in "0123456789abcdef" for char in self.financial_before)
            or type(self.local) is not ReconLocalState
            or type(self.read) is not ReadSet
            or type(self.policy) is not ReconPolicy
            or type(self.verdicts) is not ReconVerdicts
            or type(self.ledger_before) is not ReservationLedger
            or type(self.ledger_after) is not ReservationLedger
        ):
            raise ValueError("complete reconciliation publication data required")
        scope = self.read.book, self.read.venue_id
        if (
            (self.local.book, self.local.venue_id) != scope
            or (self.verdicts.book, self.verdicts.venue_id) != scope
            or self.ledger_before.book is not self.read.book
            or self.ledger_after.book is not self.read.book
        ):
            raise ValueError("reconciliation publication scope changed")
        if compare(self.local, self.read, self.policy) != self.verdicts:
            raise ValueError("reconciliation verdict data differs from original comparison")
        self._check_rows()

    def _check_rows(self) -> None:
        if (
            type(self.orders) is not tuple
            or any(type(row) is not ReconOrderData for row in self.orders)
            or type(self.fills) is not tuple
            or any(type(row) is not VenueFill for row in self.fills)
            or type(self.lifecycle) is not tuple
            or any(type(row) is not ReconLifecycleData for row in self.lifecycle)
        ):
            raise ValueError("reconciliation batch rows must be exact immutable tuples")
        if len({row.key for row in self.orders}) != len(self.orders):
            raise ValueError("reconciliation order keys repeat")
        updates = {row.client_id: row for row in self.verdicts.order_updates}
        if {row.after.client_id: row.after for row in self.orders} != updates:
            raise ValueError("reconciliation batch omits or changes an order proposal")
        if any(
            (row.after.scope.book, row.after.scope.venue_id) != (self.read.book, self.read.venue_id)
            for row in self.orders
        ) or any(
            (row.scope.book, row.scope.venue_id) != (self.read.book, self.read.venue_id)
            for row in self.fills
        ):
            raise ValueError("reconciliation batch contains foreign scope data")
        if len({(row.key, row.trade_id) for row in self.fills}) != len(self.fills):
            raise ValueError("reconciliation fill identities repeat")


_RECON_SEAL: Final = object()


def _recon_bytes(data: ReconPublicationData) -> bytes:
    if type(data) is not ReconPublicationData:
        raise TypeError("exact closed reconciliation DATA required")
    return _recon_schema_adapter().dump_json(data, warnings="error")


@dataclass(frozen=True, slots=True, init=False)
class PreparedReconPublication:
    """Native read preparation, still not a captured-pass/adoption capability."""

    _writer: object
    _data: ReconPublicationData
    _sha256: str
    _seal: object

    def __init__(self, writer: object, data: ReconPublicationData, *, seal: object) -> None:
        if seal is not _RECON_SEAL:
            raise ValueError("native reconciliation preparation issuer refused")
        raw = _recon_bytes(data)
        object.__setattr__(self, "_writer", writer)
        object.__setattr__(self, "_data", data)
        object.__setattr__(self, "_sha256", sha256(raw).hexdigest())
        object.__setattr__(self, "_seal", seal)

    def check(self, writer: object) -> None:
        if (
            type(self) is not PreparedReconPublication
            or getattr(self, "_seal", None) is not _RECON_SEAL
            or self._writer is not writer
            or sha256(_recon_bytes(self._data)).hexdigest() != self._sha256
        ):
            raise ValueError("native reconciliation preparation owner or DATA changed")

    @property
    def data(self) -> ReconPublicationData:
        self.check(self._writer)
        raw = _recon_bytes(self._data)
        copied = _recon_schema_adapter().validate_json(raw, strict=True)
        if _recon_bytes(copied) != raw:
            raise ValueError("native reconciliation DATA changed during copy")
        return copied


def _issue_prepared_recon(writer: object, data: ReconPublicationData) -> PreparedReconPublication:
    return PreparedReconPublication(writer, data, seal=_RECON_SEAL)


@dataclass(frozen=True, eq=False)
class _ReconSchemaIdentity:
    """Identity of declaration metadata; never a model value or capability."""

    value: object

    def __eq__(self, other: object) -> bool:
        return isinstance(other, _ReconSchemaIdentity) and self.value is other.value

    def __hash__(self) -> int:
        return id(self.value)


def _recon_schema_metadata_layout(kind: type) -> object:
    return tuple(
        (
            _ReconSchemaIdentity(base),
            tuple(
                (
                    name,
                    _ReconSchemaIdentity(value),
                    _ReconSchemaIdentity(value.__code__) if type(value) is FunctionType else None,
                )
                for name, value in vars(base).items()
            ),
        )
        for base in kind.__mro__
    )


def _recon_schema_definition(value: object, depth: int = 0) -> object | None:  # noqa: C901, PLR0911, PLR0912 -- Closed, bounded declaration metadata only; unknown declarations use the original compiler.
    if depth >= _RECON_SCHEMA_METADATA_DEPTH:
        return None
    kind = type(value)
    if value is None or kind in (str, bytes, int, bool, float):
        return kind, value
    if kind is Decimal and isinstance(value, Decimal):
        return kind, value.as_tuple()
    if value is MISSING or value is PydanticUndefined or value is Ellipsis or value is NoDefault:
        return _ReconSchemaIdentity(value)
    if isinstance(value, (type, Enum)):
        return _ReconSchemaIdentity(value)
    if isinstance(value, TypeVar):
        declarations = tuple(
            _recon_schema_definition(item, depth + 1)
            for item in (
                value.__bound__,
                value.__constraints__,
                value.__covariant__,
                value.__contravariant__,
                value.__infer_variance__,
                value.__default__,
            )
        )
        return (
            None
            if any(item is None for item in declarations)
            else (_ReconSchemaIdentity(value), declarations)
        )
    if kind is FunctionType and isinstance(value, FunctionType):
        defaults = _recon_schema_definition(value.__defaults__, depth + 1)
        keywords = _recon_schema_definition(value.__kwdefaults__, depth + 1)
        if defaults is None or keywords is None:
            return None
        return (
            _ReconSchemaIdentity(value),
            _ReconSchemaIdentity(value.__code__),
            _ReconSchemaIdentity(value.__globals__),
            defaults,
            keywords,
        )
    if kind in (tuple, list, set, frozenset, dict, MappingProxyType):
        if isinstance(value, (dict, MappingProxyType)):
            pairs = tuple(
                (
                    _recon_schema_definition(key, depth + 1),
                    _recon_schema_definition(item, depth + 1),
                )
                for key, item in value.items()
            )
            return None if any(a is None or b is None for a, b in pairs) else (kind, pairs)
        if not isinstance(value, (tuple, list, set, frozenset)):
            return None
        items = tuple(_recon_schema_definition(item, depth + 1) for item in value)
        return (
            None
            if any(item is None for item in items)
            else (kind, frozenset(items) if kind in (set, frozenset) else items)
        )
    if kind in _RECON_SCHEMA_ANNOTATION_KINDS:
        args = tuple(_recon_schema_definition(item, depth + 1) for item in get_args(value))
        return (
            None
            if any(item is None for item in args)
            else (_ReconSchemaIdentity(value), _ReconSchemaIdentity(get_origin(value)), args)
        )
    for metadata_kind, _layout in _RECON_SCHEMA_METADATA_ORIGINALS:
        if kind is not metadata_kind:
            continue
        # The complete metadata class layouts are checked before all of these
        # field getters and again before returning the fixed adapter.
        if is_dataclass(value) and not isinstance(value, type):
            metadata = tuple(
                (
                    item.name,
                    _recon_schema_definition(object.__getattribute__(value, item.name), depth + 1),
                )
                for item in fields(value)
            )
        elif kind is FieldInfo and isinstance(value, FieldInfo):
            metadata = tuple(
                (
                    name,
                    _recon_schema_definition(object.__getattribute__(value, name), depth + 1),
                )
                for name in FieldInfo.__slots__
            )
        else:
            namespace = object.__getattribute__(value, "__dict__")
            if type(namespace) is not dict or any(type(name) is not str for name in namespace):
                return None
            metadata = tuple(
                (name, _recon_schema_definition(item, depth + 1))
                for name, item in namespace.items()
            )
        return (
            None
            if any(item is None for _, item in metadata)
            else (_ReconSchemaIdentity(kind), metadata)
        )
    return None


def _recon_schema_class_definition(kind: type) -> object | None:  # noqa: PLR0911 -- Every dependent declaration participates; rebuilt/changed/unknown uses fresh compilation.
    namespace = vars(kind)
    hooks = []
    for base in kind.__mro__:
        for name in (
            "__get_pydantic_core_schema__",
            "__get_pydantic_json_schema__",
            "__post_init__",
        ):
            slot = vars(base).get(name)
            function = slot.__func__ if isinstance(slot, (classmethod, staticmethod)) else slot
            hooks.append(
                (
                    _ReconSchemaIdentity(base),
                    name,
                    _ReconSchemaIdentity(slot),
                    _ReconSchemaIdentity(function),
                    _recon_schema_definition(function),
                )
            )
    if any(item[-1] is None for item in hooks):
        return None
    if kind is Fraction:
        return _recon_schema_metadata_layout(kind), tuple(hooks)
    if issubclass(kind, BaseModel):
        compiled = tuple(
            _ReconSchemaIdentity(namespace.get(name))
            for name in (
                "__pydantic_core_schema__",
                "__pydantic_validator__",
                "__pydantic_serializer__",
            )
        )
        declared = namespace.get("__pydantic_fields__")
        if type(declared) is not dict:
            return None
        model_fields = tuple(
            (name, _recon_schema_definition(field)) for name, field in declared.items()
        )
        configuration = _recon_schema_definition(namespace.get("model_config"))
        return (
            None
            if configuration is None or any(item is None for _, item in model_fields)
            else (compiled, model_fields, configuration, tuple(hooks))
        )
    if issubclass(kind, Enum):
        return (
            tuple(
                (name, _ReconSchemaIdentity(member)) for name, member in kind.__members__.items()
            ),
            tuple(hooks),
        )
    if is_dataclass(kind):
        declarations = tuple(
            (
                item.name,
                _recon_schema_definition(item.type),
                _recon_schema_definition(item.default),
                _recon_schema_definition(item.default_factory),
                _recon_schema_definition(item.metadata),
                item.init,
                item.kw_only,
            )
            for item in fields(kind)
        )
        if any(any(item is None for item in row[1:5]) for row in declarations):
            return None
        configuration = _recon_schema_definition(namespace.get("__pydantic_config__"))
        annotations = _recon_schema_definition(namespace.get("__annotations__"))
        return (
            None
            if configuration is None or annotations is None
            else (declarations, configuration, annotations, tuple(hooks))
        )
    return None


def _recon_schema_dependencies(schema: object) -> tuple[type, ...]:  # noqa: C901 -- One fixed root's transitive declarations; never caller registration.
    pending = [schema]
    seen: set[int] = set()
    declarations: set[type] = set()
    while pending:
        value = pending.pop()
        if type(value) not in (dict, list, tuple) or id(value) in seen:
            continue
        seen.add(id(value))
        if type(value) is dict and isinstance(value, dict):
            kind = value.get("cls")
            if isinstance(kind, type):
                declarations.add(kind)
            pending.extend(value.values())
        elif isinstance(value, (tuple, list)):
            pending.extend(value)
    targets: list[object] = [ReconPublicationData, *declarations]
    seen.clear()
    while targets:
        value = targets.pop()
        if id(value) in seen:
            continue
        seen.add(id(value))
        origin = get_origin(value)
        if origin is not None:
            targets.extend(get_args(value))
            if isinstance(origin, type):
                targets.append(origin)
            continue
        if not isinstance(value, type) or value.__module__ in {
            "builtins",
            "typing",
            "types",
            "decimal",
            "fractions",
            "datetime",
        }:
            continue
        declarations.add(value)
        if issubclass(value, BaseModel):
            targets.extend(field.rebuild_annotation() for field in value.model_fields.values())
        elif is_dataclass(value):
            hints = get_type_hints(value, include_extras=True)
            targets.extend(hints[item.name] for item in fields(value))
    return tuple(sorted(declarations, key=lambda kind: (kind.__module__, kind.__qualname__)))


def _recon_schema_entry() -> tuple[
    TypeAdapter[ReconPublicationData],
    tuple[type, ...],
    frozenset[type],
    tuple[tuple[type, object], ...],
]:
    adapter = TypeAdapter(ReconPublicationData)
    dependencies = _recon_schema_dependencies(adapter.core_schema)
    annotation_kinds: set[type] = set()
    metadata_kinds: set[type] = {FieldInfo}

    def declaration(annotation: object) -> None:
        origin = get_origin(annotation)
        if origin is Annotated:
            metadata_kinds.update(type(item) for item in get_args(annotation)[1:])
        if origin is not None:
            annotation_kinds.add(type(annotation))
            for item in get_args(annotation):
                declaration(item)

    for kind in dependencies:
        if issubclass(kind, BaseModel):
            for item in kind.model_fields.values():
                declaration(item.rebuild_annotation())
                metadata_kinds.update(type(value) for value in item.metadata)
        elif is_dataclass(kind):
            for dataclass_field in fields(kind):
                declaration(dataclass_field.type)
    return (
        adapter,
        dependencies,
        frozenset(annotation_kinds),
        tuple((kind, _recon_schema_metadata_layout(kind)) for kind in metadata_kinds),
    )


def _recon_schema_metadata_intact() -> bool:
    return all(
        _recon_schema_metadata_layout(kind) == original
        for kind, original in _RECON_SCHEMA_METADATA_ORIGINALS
    )


def _recon_schema_adapter() -> TypeAdapter[ReconPublicationData]:
    try:
        if (
            ReconPublicationData is _RECON_SCHEMA_ROOT
            and TypeAdapter is _RECON_SCHEMA_FACTORY
            and _recon_schema_metadata_layout(TypeAdapter) == _RECON_SCHEMA_FACTORY_LAYOUT
            and tuple(
                (name, _ReconSchemaIdentity(value))
                for name, value in vars(_RECON_SCHEMA_ADAPTER).items()
            )
            == _RECON_SCHEMA_ADAPTER_LAYOUT
            and _RECON_SCHEMA_DECLARATIONS is not None
            and _recon_schema_metadata_intact()
            and all(
                _recon_schema_class_definition(kind) == before
                for kind, before in _RECON_SCHEMA_DECLARATIONS
            )
            and _recon_schema_metadata_intact()
        ):
            return _RECON_SCHEMA_ADAPTER
    except (AttributeError, TypeError, ValueError, RecursionError):
        # Catch declaration inspection only. Every value check below remains
        # outside this handler, using precisely the original fresh compiler.
        pass
    return TypeAdapter(ReconPublicationData)


_RECON_SCHEMA_ROOT = ReconPublicationData
_RECON_SCHEMA_FACTORY = TypeAdapter
_RECON_SCHEMA_METADATA_DEPTH = 64
(
    _RECON_SCHEMA_ADAPTER,
    _RECON_SCHEMA_DEPENDENCIES,
    _RECON_SCHEMA_ANNOTATION_KINDS,
    _RECON_SCHEMA_METADATA_ORIGINALS,
) = _recon_schema_entry()
_RECON_SCHEMA_FACTORY_LAYOUT = _recon_schema_metadata_layout(TypeAdapter)
_RECON_SCHEMA_ADAPTER_LAYOUT = tuple(
    (name, _ReconSchemaIdentity(value)) for name, value in vars(_RECON_SCHEMA_ADAPTER).items()
)
_RECON_SCHEMA_CLASS_DEFINITIONS = (
    tuple((kind, _recon_schema_class_definition(kind)) for kind in _RECON_SCHEMA_DEPENDENCIES)
    if _recon_schema_metadata_intact()
    else tuple((kind, None) for kind in _RECON_SCHEMA_DEPENDENCIES)
)
_RECON_SCHEMA_DECLARATIONS = (
    _RECON_SCHEMA_CLASS_DEFINITIONS
    if all(before is not None for _, before in _RECON_SCHEMA_CLASS_DEFINITIONS)
    else None
)
