

def test_caller_snapshot_with_another_cumulative_quantity_is_stale(tmp_path: Path) -> None:
    """The OMS CAS covers cum_qty: a caller snapshot that counts a fill the Store never
    recorded cannot apply a further fill on top of it (mutation M09)."""
    with fill_rig(tmp_path) as current:
        stale = replace(current.order, cumulative_quantity=Decimal("0.2"))
        evidence = native(
            stale,
            OrderStatus.PARTIALLY_FILLED,
            Decimal("0.6"),
            source=EvidenceSource.STREAM,
            observed=12_000_000_000,
        )
        assert evidence.event is not None
        evidence = replace(
            evidence,
            event=event_copy(
                evidence.event,
                last_quantity=Decimal("0.4"),
                last_price=Decimal("100.1"),
                trade_id="trade-stale",
                order_trade_time_ms=1100,
            ),
        )
        before_revision = stored_order(current).revision
        before_audit = audit_head(current)
        before_outbox = outbox(current)
        with pytest.raises(OmsConflictError, match="OMS_STALE_OR_FOREIGN_ORDER"):
            current.oms.fill(current.dispatch.key, stale, evidence)
        assert stored_order(current).revision == before_revision
        assert stored_order(current).cum_qty == Decimal(0)
        assert audit_head(current) == before_audit
        assert outbox(current) == before_outbox
        assert evidence_count(current) == 0
        assert fill_count(current) == 0
