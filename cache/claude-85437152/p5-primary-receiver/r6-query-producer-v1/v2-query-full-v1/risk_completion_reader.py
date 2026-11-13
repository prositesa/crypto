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
                "FROM audit_log WHERE seq=?", (actual.audit_sequence,),
            )
            anchor = anchors[0] if len(anchors) == 1 else None
            value = _check_primary_effect_completion_version(
                actual, debt, anchor, audit.payload(actual.audit_sequence),
                queries=queries, head_sequence=head.sequence,
            )
            if value.publication_id in completed:
                raise AuditIntegrityError("PAPER_PRIMARY_EFFECT_COMPLETION_DUPLICATED")
            writer.check_read_budget()
            completed[value.publication_id] = actual, value
        writer.check_read_budget()
        return completed

