"""Core-owned logical work and dispatch identity (B1/B7, BR-REF-20261026-1..3).

These append-only Python data contracts preserve wire/journal v1 unchanged.
``wrk1_`` identifies a declared logical task; ``req2_`` identifies its call.
Neither is an execution capability, authenticated receipt, vote or readiness.
Only a future Core owner may declare/admit work and bind authenticated delivery.
No scheduler, budget policy/default, runner, tool, account switch or authority is
implemented here. Existing account max_parallel1, quotas, family aggregation and
native CLI isolation remain mandatory at their existing/future owners.

A graph is one finite, predeclared rooted tree within one immutable scope. All
parents must be present; order has no meaning. Separate graph scopes may link
through future journal references, never by grafting a foreign parent here.
Specialty is an opaque data tag, not a role, provider alias or admission rule.
Hashes bind supplied facts; they do not prove who supplied them. Core must still
compare the graph to its trusted declaration, current context and budget before
any call. The v2 request is deliberately not accepted by wire/AiCallRecord v1.
"""

from typing import Annotated, Final, Literal, Self, TypeVar

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    ModelWrapValidatorHandler,
    StrictInt,
    StrictStr,
    model_validator,
)

from trader_domain.brain_catalog import ProviderId, Role
from trader_domain.brain_ids import (
    MAX_ATTEMPT,
    MAX_INT64,
    MAX_ROUND,
    AccountId,
    CycleId,
    EpisodeId,
    ModelId,
    PackRef,
    Sha256Hex,
    episode_id_of,
    pack_ref_of,
)
from trader_domain.brain_wire import CallPurpose, SchemaId, UtcNs
from trader_domain.canonical_json import MAX_NESTING, canonical_sha256, content_id
from trader_domain.exchange_models import Symbol

WORK_VERSION: Final = 1
DISPATCH_VERSION: Final = 2
WORK_PREFIX: Final = "wrk1_"
DISPATCH_PREFIX: Final = "req2_"
_BODY: Final = r"[0-9A-HJKMNP-TV-Z]{26}$"
WorkId = Annotated[StrictStr, Field(pattern="^" + WORK_PREFIX + _BODY)]
DispatchId = Annotated[StrictStr, Field(pattern="^" + DISPATCH_PREFIX + _BODY)]
# Same opaque context shape as IdentityBinding; no portal/credential dependency.
ContextRef = Annotated[StrictStr, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,63}$")]
Specialty = Annotated[StrictStr, Field(pattern=r"^[a-z][a-z0-9_]{0,63}$")]
Generation = Annotated[StrictInt, Field(ge=0, le=MAX_INT64)]
RoundNo = Annotated[StrictInt, Field(ge=0, le=MAX_ROUND)]
AttemptNo = Annotated[StrictInt, Field(ge=0, le=MAX_ATTEMPT)]
_DISCUSSION_ROLES: Final = frozenset({Role.BULL, Role.BEAR, Role.RISK, Role.PORTFOLIO, Role.FINAL})


class WorkModel(BaseModel):
    """Fresh, frozen native validation, including unchecked nested model inputs."""

    model_config = ConfigDict(
        frozen=True,
        strict=True,
        extra="forbid",
        revalidate_instances="always",
        hide_input_in_errors=True,
    )

    @model_validator(mode="wrap")
    @classmethod
    def _native(cls, value: object, handler: ModelWrapValidatorHandler[Self]) -> Self:
        if isinstance(value, BaseModel) and type(value) is not cls:
            raise ValueError("work model kind refused")
        tree = _tree(value)
        if type(tree) is not dict or type(tree.get("v")) is not int:
            raise ValueError("explicit integer contract version required")
        return handler(tree)


def _tree(value: object, depth: int = 0) -> object:
    """Snapshot native fields before serialization can normalize an invalid type."""
    if depth > MAX_NESTING:
        raise ValueError("work input nesting refused")
    if isinstance(value, BaseModel):
        if type(value) not in _NATIVE_MODELS:
            raise ValueError("work model kind refused")
        fields = type(value).model_fields
        raw = value.__dict__
        if (
            type(raw) is not dict
            or set(raw) != set(fields)
            or type(value.__pydantic_fields_set__) is not set
            or value.__pydantic_fields_set__ != set(fields)
            or value.__pydantic_extra__ is not None
            or value.__pydantic_private__ is not None
        ):
            raise ValueError("work model envelope refused")
        return _tree(raw, depth + 1)
    if type(value) is dict:
        if any(type(key) is not str for key in value):
            raise ValueError("work field name refused")
        return {key: _tree(item, depth + 1) for key, item in value.items()}
    if type(value) is tuple:
        return tuple(_tree(item, depth + 1) for item in value)
    if value is None or type(value) in (str, int, ProviderId, Role, CallPurpose):
        return value
    raise ValueError("work field type refused")


_T = TypeVar("_T", bound=WorkModel)


def _checked(value: _T, cls: type[_T]) -> _T:
    if type(value) is not cls:
        raise ValueError("work model kind refused")
    return cls.model_validate(_tree(value), strict=True)


class WorkScopeV1(WorkModel):
    """Core's supplied execution-context, evidence and time scope; no defaults."""

    v: Literal[1]
    provider_id: ProviderId
    account_id: AccountId
    context_ref: ContextRef
    context_generation: Generation
    context_sha256: Sha256Hex
    cycle_id: CycleId
    episode_id: EpisodeId | None
    symbol: Symbol | None
    pack_sha256: Sha256Hex | None
    pack_ref: PackRef | None
    purpose: CallPurpose
    deadline_utc_ns: UtcNs

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if (self.episode_id is None) != (self.symbol is None):
            raise ValueError("episode and symbol must be supplied together")
        if self.episode_id is not None and self.symbol is not None:
            if self.episode_id != episode_id_of(self.cycle_id, self.symbol):
                raise ValueError("episode does not bind cycle and symbol")
        if self.purpose is CallPurpose.DECISION:
            if self.pack_sha256 is None or self.pack_ref != pack_ref_of(self.pack_sha256):
                raise ValueError("decision pack binding refused")
        elif self.pack_sha256 is not None or self.pack_ref is not None:
            raise ValueError("probe carries no pack")
        return self


class WorkDefinitionV1(WorkModel):
    """One logical task, identified separately from round and repair attempt."""

    v: Literal[1]
    scope: WorkScopeV1
    parent_work_id: WorkId | None
    role: Role
    specialty: Specialty


def work_id_of(definition: WorkDefinitionV1) -> str:
    """Content id of a checked declaration, not an admission or provider claim."""
    held = _checked(definition, WorkDefinitionV1)
    return content_id(WORK_PREFIX, _tree(held))


class WorkItemV1(WorkModel):
    v: Literal[1]
    work_id: WorkId
    definition: WorkDefinitionV1

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if self.work_id != work_id_of(self.definition):
            raise ValueError("work id does not bind declaration")
        if self.work_id == self.definition.parent_work_id:
            raise ValueError("work cannot parent itself")
        return self


class WorkGraphV1(WorkModel):
    """A complete declaration, not a running queue or eligibility assertion."""

    v: Literal[1]
    coordinator_work_id: WorkId
    items: Annotated[tuple[WorkItemV1, ...], Field(min_length=1)]

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        indexed = {item.work_id: item for item in self.items}
        if len(indexed) != len(self.items):
            raise ValueError("duplicate or colliding work id")
        root = indexed.get(self.coordinator_work_id)
        if root is None or root.definition.parent_work_id is not None:
            raise ValueError("coordinator must be the declared root")
        scope = root.definition.scope
        for item in self.items:
            definition = item.definition
            if definition.scope != scope:
                raise ValueError("cross-context work refused")
            if item is not root and definition.parent_work_id is None:
                raise ValueError("multiple roots refused")
            if definition.parent_work_id is not None and definition.parent_work_id not in indexed:
                raise ValueError("missing parent refused")
        done: set[str] = set()
        for item in self.items:
            path: set[str] = set()
            current: str | None = item.work_id
            while current is not None and current not in done:
                if current in path:
                    raise ValueError("parent cycle refused")
                path.add(current)
                current = indexed[current].definition.parent_work_id
            done.update(path)
        return self


class DispatchDefinitionV2(WorkModel):
    """Per-call binding, without changing any v1 request or journal schema."""

    v: Literal[2]
    work: WorkItemV1
    model_id: ModelId
    output_schema_id: SchemaId
    prompt_sha256: Sha256Hex
    round_no: RoundNo
    attempt: AttemptNo

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        definition = self.work.definition
        in_episode = definition.scope.episode_id is not None
        if in_episode != (definition.role in _DISCUSSION_ROLES):
            raise ValueError("dispatch role and episode scope disagree")
        if (self.round_no != 0) != in_episode:
            raise ValueError("dispatch round and episode scope disagree")
        return self


def dispatch_id_of(definition: DispatchDefinitionV2) -> str:
    """Bind full worker content as well as its short id, model, schema and prompt."""
    held = _checked(definition, DispatchDefinitionV2)
    return content_id(DISPATCH_PREFIX, _tree(held))


class DispatchBindingV2(WorkModel):
    v: Literal[2]
    request_id: DispatchId
    definition: DispatchDefinitionV2

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if self.request_id != dispatch_id_of(self.definition):
            raise ValueError("dispatch id does not bind request")
        return self


_NATIVE_MODELS: Final = (
    WorkScopeV1,
    WorkDefinitionV1,
    WorkItemV1,
    WorkGraphV1,
    DispatchDefinitionV2,
    DispatchBindingV2,
)


def validate_dispatch_binding(
    graph: WorkGraphV1, dispatch: DispatchBindingV2
) -> DispatchBindingV2:
    """Fresh semantic membership check only; no budget, receipt or consume-once effect.

    The graph must come from Core's trusted declaration. A caller-created graph
    and matching hash cannot establish current context or permission to call.
    """
    declared = _checked(graph, WorkGraphV1)
    bound = _checked(dispatch, DispatchBindingV2)
    worker = bound.definition.work
    if not any(item == worker for item in declared.items):
        raise ValueError("dispatch worker is outside declared graph")
    return bound


def work_graph_sha256(graph: WorkGraphV1) -> str:
    """Order-independent complete declaration digest for a future journal binding."""
    held = _checked(graph, WorkGraphV1)
    return canonical_sha256(
        {
            "v": WORK_VERSION,
            "coordinator_work_id": held.coordinator_work_id,
            "items": [_tree(item) for item in sorted(held.items, key=lambda item: item.work_id)],
        }
    )
