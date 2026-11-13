    def _query_completion_data(
        self, writer: WriterConnection, delivery: object | None = None
    ) -> _PrimaryQueryFullData | None:
        return _native_primary_query_full_data(self, writer, delivery)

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
        if query.event != head or any(item.event.event_id == query.event.event_id for item in queries):
            raise AuditIntegrityError("PAPER_PRIMARY_QUERY_PENDING_OVERLAY_CHANGED")
        return (*queries, query)

    def _complete_primary_effects_with_query_pending(
        self, writer: WriterConnection, delivery: object, *, read_check: Callable[[], None]
    ) -> tuple[tuple[str, str], ...]:
        """Original producer-only bookkeeping over its actual Q, never a query verdict.

        The opaque delivery is checked by the defining read-only Store operation.
        It joins original Work/Writer/Source/Saved/actual Q and remains restrictive
        through rollback/COMMIT. No check_complete is legal after the Q STEP.
        """
        self._home(writer)
        with writer.read_budget(read_check):
            data = self._query_completion_data(writer, delivery)
            if data is None or data.current is not self._publication or not writer.transaction_active:
                raise RepositoryConflictError("PAPER_PRIMARY_QUERY_ORIGINAL_FULL_REQUIRED")
            query, key = data.query, data.query.dispatch_key
            pending = self.primary_effects_pending(writer, data.current)
            original = tuple(
                debt for debt in pending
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
                    written.append((debt.publication_id, completed[debt.publication_id][0].event_id))
                    continue
                try:
                    expected: _PrimaryEffectCompletionValue
                    if not _is_primary_query(value.plan_origin_json) and all(
                        effect.kind in _RESERVATION_EFFECTS for effect in debt.effects
                    ):
                        expected = derive_primary_effect_completion(actual.event_id, actual.audit_sequence, value)
                        kind, action = PAPER_PRIMARY_EFFECT_COMPLETION_KIND, PAPER_PRIMARY_EFFECT_COMPLETION_ACTION
                    else:
                        expected = derive_primary_effect_completion_v2(
                            actual.event_id, actual.audit_sequence, value,
                            debt=actual, queries=queries, protection=None,
                        )
                        kind, action = PAPER_PRIMARY_EFFECT_COMPLETION_V2_KIND, PAPER_PRIMARY_EFFECT_COMPLETION_V2_ACTION
                except PaperPrimaryEffectRefusedError:
                    # Whole debt remains pending, including every PROTECT_FILL debt.
                    continue
                if self._query_completion_data(writer, delivery) is not data:
                    raise RepositoryConflictError("PAPER_PRIMARY_QUERY_COMPLETION_DELIVERY_CHANGED")
                payload, audit = loads_strict(expected.to_bytes()), AuditLog(writer, self.owner.clock)
            # Exact original V1 ordering: read budget closes before the caller's
            # same FULL appends audit/outbox; no transaction or savepoint here.
            audit_head = audit.append_pending(action, payload, self.context)
            row_id = outbox_pending(writer, self.owner.clock, self.context, kind, payload, audit_head.sequence)
            with writer.read_budget(read_check):
                row = self._event(writer, row_id)
                anchors = writer.query(
                    "SELECT action,book,component,database_name,actor,risk_record_hash "
                    "FROM audit_log WHERE seq=?", (row.audit_sequence,),
                )
                anchor = anchors[0] if len(anchors) == 1 else None
                checked = _check_primary_effect_completion_version(
                    row, actual, anchor, audit.payload(row.audit_sequence),
                    queries=queries, head_sequence=query.event.sequence,
                )
                if checked != expected:
                    raise AuditIntegrityError("PAPER_PRIMARY_EFFECT_COMPLETION_CHANGED")
            completed[debt.publication_id] = row, checked
            written.append((debt.publication_id, row_id))
        with writer.read_budget(read_check):
            self._query_completion_data(writer, delivery)
        return tuple(written)

