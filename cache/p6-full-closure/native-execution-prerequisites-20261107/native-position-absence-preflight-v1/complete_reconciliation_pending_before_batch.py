def complete_reconciliation_pending(
        self,
        writer: WriterConnection,
        before: str,
        candidates: tuple[bytes, ...],
        data: ReconPublicationData,
    ) -> None:
        """Verify every original lifecycle step in the SAME native FULL transaction."""
        require_full(writer)
        if (
            type(data) is not ReconPublicationData
            or data.financial_before != before
            or len(candidates) != len(data.lifecycle)
        ):
            raise AuditWriteError("DB_FINANCIAL_RECON_DATA_CHANGED")
        current = self._history(writer)
        if (
            current is None
            or current.row.sha256 != before
            or current.head.ledger != data.ledger_before
        ):
            raise AuditWriteError("DB_FINANCIAL_RECON_PARENT_CHANGED")
        ledger = data.ledger_before
        cursor = before
        for raw, item in zip(candidates, data.lifecycle, strict=True):
            event = item.event
            if event.kind is ReservationEventKind.FILL:
                step = native_apply_fill(ledger, item.reservation_id, event)
            elif event.kind is ReservationEventKind.TERMINAL:
                step = confirm_terminal(ledger, item.reservation_id, event)
            elif event.kind is ReservationEventKind.UNKNOWN:
                step = native_mark_unknown(ledger, item.reservation_id, event)
            else:
                raise AuditWriteError("DB_FINANCIAL_RECON_LIFECYCLE_REFUSED")
            self._lifecycle_pending(
                writer,
                cursor,
                (raw,),
                (event,),
                reservation_id=item.reservation_id,
                ledgers=(ledger, step.ledger),
                fresh=event.kind,
                prefix="DB_FINANCIAL_RECON",
            )
            ledger, cursor = step.ledger, _digest(raw)
        if ledger != data.ledger_after:
            raise AuditWriteError("DB_FINANCIAL_RECON_FINAL_LEDGER_CHANGED")
        # An ACK/position adoption with no financial event keeps the complete
        # existing ledger and original cash holds; it never fabricates a release.
        actual = self._read(writer)
        if actual is None or actual.sha256 != cursor:
            raise AuditWriteError("DB_FINANCIAL_RECON_FINAL_HEAD_CHANGED")
        completed = self._history(writer)
        if completed is None or completed.row.sha256 != cursor:
            raise AuditWriteError("DB_FINANCIAL_RECON_FINAL_HEAD_CHANGED")
        _observed_head(writer, completed.head, "DB_FINANCIAL_RECON_FINAL_LEDGER_CHANGED")
