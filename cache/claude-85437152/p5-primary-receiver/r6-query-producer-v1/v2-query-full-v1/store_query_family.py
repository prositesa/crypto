def _make_primary_query_completion_family() -> tuple[FunctionType, FunctionType, FunctionType]:
    """One defining producer owns opaque same-FULL deliveries; no registration API."""
    class Delivery:
        __slots__ = ("__weakref__",)

    operands_current = _make_primary_query_completion_guard()
    active: dict[weakref.ReferenceType[Delivery], tuple[Any, ...]] = {}
    keys: dict[int, weakref.ReferenceType[Delivery]] = {}
    issued: weakref.WeakKeyDictionary[NativePaperWork, weakref.ReferenceType[Delivery]] = weakref.WeakKeyDictionary()
    source_scope = globals()
    paper_kind = PaperRepository
    work_kind, query_kind = NativePaperWork, _NativePaperQueryInput
    connection_kind, data_kind = WriterConnection, _PrimaryQueryFullData
    kind_of, fields_of, own_fields, id_of = type, vars, object.__getattribute__, id
    paired, any_true, tuple_of, dict_of, list_kind = zip, any, tuple, dict, list
    error_kind = RepositoryConflictError
    active_pop, key_get, key_pop, reference = active.pop, keys.get, keys.pop, weakref.ref
    key_layout = tuple(vars(Delivery).items())
    owner_lookups = tuple((base, name, vars(base).get(name)) for base in paper_kind.__mro__
                          for name in ("__getattribute__", "__getattr__", "__dict__"))
    missing = object()
    primitive_bindings = tuple((name, source_scope.get(name, missing)) for name in (
        "type", "vars", "any", "all", "len", "tuple", "dict", "list", "set",
        "zip", "enumerate", "next", "str", "int", "bool", "bytes", "isinstance",
        "getattr", "hasattr", "range", "min", "max", "sum", "cast",
    ))
    surfaces: list[tuple[Any, ...]] = []

    def original() -> None:
        if (
            source_scope.get("PaperRepository") is not paper_kind
            or source_scope.get("_native_query_completion_inputs") is not _native_query_completion_inputs
            or fields_of(paper_kind).get("_publish_native_primary_query") is not _publish_native_primary_query
            or fields_of(paper_kind).get("_complete_primary_effects_with_query") is not _complete_primary_effects_with_query
            or any_true(fields_of(base).get(name) is not value for base, name, value in owner_lookups)
            or any_true(source_scope.get(name, missing) is not value for name, value in primitive_bindings)
            or any_true(fields_of(Delivery).get(name) is not value for name, value in key_layout)
            or any_true(name not in dict_of(key_layout) and not (
                name == "__slotnames__" and kind_of(value) is list_kind and not value
            ) for name, value in fields_of(Delivery).items())
            or any_true(
                fn.__code__ is not code or fn.__globals__ is not namespace
                or fn.__closure__ is not closure or fn.__defaults__ is not defaults
                or fn.__kwdefaults__ is not keywords
                or any_true(cell.cell_contents is not value for cell, value in paired(closure or (), cells, strict=True))
                for fn, code, namespace, closure, cells, defaults, keywords in surfaces
            )
        ):
            raise error_kind("PAPER_PRIMARY_QUERY_ORIGINAL_COMPLETION_PRODUCER_REQUIRED")
        operands_current()

    def records(writer: WriterConnection, journal: PaperRiskRepository, delivery: object | None) -> tuple[Any, ...] | None:
        original()
        if delivery is None:
            candidates = tuple_of(record for record in active.values() if record[0] is writer and record[1] is journal)
            if not candidates:
                return None
            if len(candidates) != 1:
                raise error_kind("PAPER_PRIMARY_QUERY_ONE_ORIGINAL_FULL_REQUIRED")
            record = candidates[0]
        else:
            if kind_of(delivery) is not Delivery:
                raise error_kind("PAPER_PRIMARY_QUERY_UNISSUED_COMPLETION_DELIVERY")
            key = key_get(id_of(delivery))
            record = None if key is None or key() is not delivery else active.get(key)
            if record is None or record[0] is not writer or record[1] is not journal:
                raise error_kind("PAPER_PRIMARY_QUERY_UNISSUED_COMPLETION_DELIVERY")
        return record

    def validate(record: tuple[Any, ...]) -> _PrimaryQueryFullData:
        writer, journal, paper, work, captured, disposition, data, _used = record
        if kind_of(work) is not work_kind or kind_of(captured) is not query_kind:
            raise error_kind("PAPER_PRIMARY_QUERY_ORIGINAL_COMPLETION_WORK_REQUIRED")
        work._issued()  # noqa: SLF001 -- Original registered Work, never a nominal DATA assertion.
        work.check(caller=False)
        if (
            kind_of(writer) is not connection_kind or kind_of(paper) is not paper_kind
            or kind_of(data) is not data_kind
            or work._capture.journal is not captured  # noqa: SLF001 -- Same original issued query capture.
            or work._capture.backend._source is not paper  # noqa: SLF001 -- Same registered producer/source.
            or own_fields(paper, "__dict__").get("_risk") is not journal
            or journal.owner is not paper.owner or not paper.owner.audit_connection_is_owned(writer)
            or not writer.transaction_active
            or writer._read_budget_token is None  # noqa: SLF001 -- Original sequential physical-read budget is mandatory.
            or work._physical_commit is not None or work._accounted_root is not None  # noqa: SLF001 -- Restrictive no-commit custody.
            or journal._publication is not data.current  # noqa: SLF001 -- Actual predecessor remains installed until replay.
            or data.current.event_id != captured.machine.publication_id
        ):
            raise error_kind("PAPER_PRIMARY_QUERY_COMPLETION_FULL_CUSTODY_CHANGED")
        with disposition.lock:
            if disposition.body_error is not None or disposition.markers not in {
                ("ENTERED",), ("ENTERED", "BODY_DONE"),
            }:
                raise error_kind("PAPER_PRIMARY_QUERY_COMPLETION_FULL_CUSTODY_CHANGED")
        actual = journal._event(writer, data.query.event.event_id)  # noqa: SLF001 -- Actual same-Writer row, not a prospective id.
        if actual != data.query.event or canonical_bytes(actual.payload) != data.query.payload_json:
            raise error_kind("PAPER_PRIMARY_QUERY_COMPLETION_EVENT_CHANGED")
        tail = writer.query("SELECT event_id FROM event_outbox WHERE kind=? ORDER BY seq DESC LIMIT 1", (PAPER_RISK_EVENT_KIND,))
        if tail != [(actual.event_id,)]:
            raise error_kind("PAPER_PRIMARY_QUERY_COMPLETION_PENDING_HEAD_CHANGED")
        anchors = writer.query(
            "SELECT action,book,component,database_name,actor,risk_record_hash FROM audit_log WHERE seq=?",
            (actual.audit_sequence,),
        )
        if anchors != [("PAPER_RISK_PUBLICATION", "PAPER", "paper.risk", "paper.db", "SYSTEM", None)] or (
            AuditLog(writer, paper.owner.clock).payload(actual.audit_sequence) != actual.payload
        ):
            raise error_kind("PAPER_PRIMARY_QUERY_COMPLETION_AUDIT_CHANGED")
        value = PaperRiskEvent.from_bytes(data.query.payload_json)
        if value.parent_publication_id != data.current.event_id or value.plan_origin_json != captured.origin_json:
            raise error_kind("PAPER_PRIMARY_QUERY_COMPLETION_SOURCE_CHANGED")
        if data.served is not captured.served or paper._primary_query_saved(writer, actual.payload) is not data.served:  # noqa: SLF001 -- Original last Saved identity.
            raise error_kind("PAPER_PRIMARY_QUERY_COMPLETION_SAVED_CHANGED")
        journal._check_primary_query(writer, value, data.served)  # noqa: SLF001 -- Original Q13/Saved/projection/machine/E2/H1 checker.
        writer.check_read_budget()
        return data

    def issue(
        paper: PaperRepository, writer: WriterConnection, work: NativePaperWork,
        captured: _NativePaperQueryInput, disposition: object,
        current: PaperRiskPublication, publication_id: str,
        planned: tuple[PaperPrimaryEffectDebt, ...],
    ) -> Delivery:
        original()
        work._issued()  # noqa: SLF001 -- Registry authentication before original Work members.
        if work in issued:
            raise error_kind("PAPER_PRIMARY_QUERY_COMPLETION_DELIVERY_ALREADY_ISSUED")
        journal = paper._risk  # noqa: SLF001 -- Original producer's own journal.
        if journal is None:
            raise error_kind("PAPER_PRIMARY_QUERY_COMPLETION_ORIGINAL_JOURNAL_REQUIRED")
        actual = journal._event(writer, publication_id)  # noqa: SLF001 -- Actual id returned by this original append.
        data = data_kind(current, VerifiedPrimaryQuery(actual, canonical_bytes(actual.payload), captured.record.key), captured.served, planned)
        delivery = Delivery()
        record = (writer, journal, paper, work, captured, disposition, data, False)
        validate(record)
        identity = id_of(delivery)

        def discard(key: weakref.ReferenceType[Delivery]) -> None:
            active_pop(key, None)
            if key_get(identity) is key:
                key_pop(identity, None)

        key = reference(delivery, discard)
        active[key] = record
        keys[identity] = key
        issued[work] = reference(delivery)
        return delivery

    def _native_query_completion_inputs(
        writer: WriterConnection, journal: PaperRiskRepository, delivery: object | None = None
    ) -> _PrimaryQueryFullData | None:
        record = records(writer, journal, delivery)
        if record is None:
            return None
        if not writer.transaction_active:
            if delivery is None:
                return None
            raise error_kind("PAPER_PRIMARY_QUERY_ORIGINAL_FULL_REQUIRED")
        if delivery is not None and not record[-1]:
            raise error_kind("PAPER_PRIMARY_QUERY_ORIGINAL_CONSUMER_REQUIRED")
        return validate(record)

    def _complete_primary_effects_with_query(
        self: PaperRepository, writer: WriterConnection, delivery: object
    ) -> tuple[tuple[str, str], ...]:
        original()
        if kind_of(self) is not paper_kind:
            raise error_kind("PAPER_PRIMARY_QUERY_ORIGINAL_COMPLETION_SOURCE_REQUIRED")
        journal = own_fields(self, "__dict__").get("_risk")
        record = records(writer, journal, delivery)
        if record is None or record[2] is not self or record[-1]:
            raise error_kind("PAPER_PRIMARY_QUERY_UNISSUED_OR_USED_COMPLETION_DELIVERY")
        record[3].check(caller=False)
        with writer.read_budget(self._primary_read_check(writer, record[4].deadline_ns)):
            validate(record)
            key = key_get(id_of(delivery))
            if key is None or key() is not delivery:
                raise error_kind("PAPER_PRIMARY_QUERY_UNISSUED_COMPLETION_DELIVERY")
            active[key] = (*record[:-1], True)
            return record[1]._complete_primary_effects_with_query_pending(writer, delivery)

    def release(delivery: Delivery | None) -> None:
        if delivery is not None:
            identity = id_of(delivery)
            key = key_pop(identity, None)
            if key is not None:
                active_pop(key, None)

    # ORIGINAL_QUERY_PUBLISHER_BODY

    for fn in (original, records, validate, issue, _native_query_completion_inputs, _complete_primary_effects_with_query, release, _publish_native_primary_query):
        surfaces.append((fn, fn.__code__, fn.__globals__, fn.__closure__, tuple(cell.cell_contents for cell in fn.__closure__ or ()), fn.__defaults__, fn.__kwdefaults__))
    return _publish_native_primary_query, _complete_primary_effects_with_query, _native_query_completion_inputs

