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
            or not all(_discharge_row_v2(effect, row) for effect, row in zip(effects, rows, strict=True))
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
        checked = PaperPrimaryEffectCompletionV2.model_validate_json(self.model_dump_json(), strict=True)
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
        origin = _native_primary_query_origin(value, loads_strict(value.plan_origin_json.encode("ascii")))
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
            evidence = TypeAdapter(OrderEvidence).validate_json(value.order_evidence_json, strict=True)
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
                projected.state, projected.cumulative_quantity,
                projected.order_id, projected.pending_op,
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
        key = (query.snapshot_json, query.order.state, query.order.cumulative_quantity,
               query.order.order_id, query.order.pending_op)
        first = first_by_snapshot.get(key)
        if first is not None and not query.effects and query.order.state is not OrderState.UNKNOWN:
            return first, query
        first_by_snapshot.setdefault(key, query)
    return None


def _primary_effect_discharge_v2(
    event_id: str, value: PaperRiskEvent, origin: dict[str, Any], index: int,
    effect: OrderEffect, debt: OutboxEvent, checked: tuple[_CompletionQueryData, ...],
) -> dict[str, object]:
    def refused() -> PaperPrimaryEffectRefusedError:
        return PaperPrimaryEffectRefusedError(
            "PAPER_PRIMARY_EFFECT_EXECUTOR_UNAVAILABLE", event_id, index, effect.kind
        )

    if effect.kind in _RESERVATION_EFFECTS:
        # QUERY always executes the original lifecycle; observed DUPLICATE
        # retains its original refusal. Neither path borrows a different STEP.
        return _primary_effect_discharge(
            event_id, value,
            {"disposition": "APPLIED"} if _is_primary_query(value.plan_origin_json) else origin,
            index, effect
        )
    if effect.kind in {EffectKind.VERIFY_ORDER, EffectKind.FREEZE_ENTRY}:
        selected = next((query for query in checked if (
            query.row.sequence > debt.sequence
            and query.row.event_id != event_id
            and not any(item.kind in _QUERY_UNRESOLVED_EFFECTS for item in query.effects)
            and (effect.kind is not EffectKind.FREEZE_ENTRY or query.order.state is not OrderState.UNKNOWN)
        )), None)
        if selected is None:
            raise refused()
        return {
            "rule": "E2_QUERY_JOURNAL" if effect.kind is EffectKind.VERIFY_ORDER else "E2_QUERY_RESOLVED",
            "query_publication_id": selected.row.event_id,
        }
    if effect.kind in {EffectKind.ADOPT, EffectKind.TWO_STABLE_READS}:
        effects = _EFFECTS.validate_json(origin["effects_json"], strict=True)
        stable_kinds = {item.kind for item in effects} & {EffectKind.ADOPT, EffectKind.TWO_STABLE_READS}
        stable = _completion_v2_stable_pair(checked, debt)
        if stable_kinds != {EffectKind.ADOPT, EffectKind.TWO_STABLE_READS} or stable is None:
            raise refused()
        return {"rule": "E2_QUERY_STABLE", "first_query_id": stable[0].row.event_id, "second_query_id": stable[1].row.event_id}
    # Includes PROTECT_FILL even if a caller supplies protection DATA.
    # Its accepted codec is not the original same-FULL checkpoint checker.
    raise refused()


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
    del protection  # Reserved DATA is never a checkpoint verdict or a callback.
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
        else _native_primary_observed_origin(value, loads_strict(value.plan_origin_json.encode("ascii")))
    )
    record = DispatchRecord.from_body(loads_strict(value.dispatch_json.encode("ascii")))
    checked = _completion_v2_queries(queries, record)
    for query in checked:
        if (query.row.sequence == debt.sequence or query.row.event_id == debt.event_id) and query.row != debt:
            raise AuditIntegrityError("PAPER_PRIMARY_EFFECT_V2_DEBT_QUERY_CHANGED")
        if (query.row.sequence < debt.sequence and query.row.audit_sequence >= debt.audit_sequence) or (
            query.row.sequence > debt.sequence and query.row.audit_sequence <= debt.audit_sequence
        ):
            raise AuditIntegrityError("PAPER_PRIMARY_EFFECT_V2_QUERY_CHRONOLOGY_CHANGED")
    effects = pending.effects
    rows = [
        _primary_effect_discharge_v2(
            event_id, value, origin, index, effect, debt, checked,
        )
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
        or any(type(actual) is not type(expected) or actual != expected
               for actual, expected in zip(audit_anchor, _COMPLETION_V2_AUDIT_OWNER, strict=True))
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
        predecessors = tuple(query for query in queries if (
            query.event.sequence < row.sequence
            and query.event.audit_sequence < row.audit_sequence
            and query.event.sequence <= head_sequence
        ))
        expected = derive_primary_effect_completion_v2(
            debt.event_id, debt.audit_sequence, publication,
            debt=debt, queries=predecessors, protection=protection,
        )
        value = PaperPrimaryEffectCompletionV2.from_bytes(canonical_bytes(row.payload))
    except (ValueError, TypeError, InvalidCommit, PaperPrimaryEffectRefusedError) as error:
        raise AuditIntegrityError("PAPER_PRIMARY_EFFECT_COMPLETION_UNVERIFIED") from error
    if expected != value or expected.to_bytes() != canonical_bytes(row.payload):
        raise AuditIntegrityError("PAPER_PRIMARY_EFFECT_COMPLETION_CHANGED")
    return value


