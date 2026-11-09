
def test_actual_historical_close_refs_refuse_other_physical_intervals_without_writes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """New fault scope uses the original whole physical Source as its real fixture."""
    from contextlib import contextmanager
    from dataclasses import replace
    from tests.unit.service import test_native_system_query_receiver as receiver_cases
    from trader.store.repos import recon_runtime as native_protocol

    original_receiver = receiver_cases._historical_system_receiver

    @contextmanager
    def observed_receiver(directory: Path, fixture_patch: pytest.MonkeyPatch):
        with original_receiver(directory, fixture_patch) as actual:
            yield actual
            world, _history = actual
            store = world.risk.runtime
            owner = store.core_writer

            def controls(writer: WriterConnection) -> None:
                assert writer is owner._writer
                assert owner.audit_connection_is_owned(writer)
                with writer.transaction():
                    audit = AuditLog(writer, store.clock)
                    audit.verify_new()
                    rows = writer.query(
                        "SELECT seq FROM audit_log WHERE action=? ORDER BY seq",
                        ("execution.native.trade_close.pending",),
                    )
                    selected = [(sequence, audit.payload(sequence)) for (sequence,) in rows]
                    selected = [(sequence, body) for sequence, body in selected
                                if body.get("format") == "trader.native-trade-fill-close.history.v1"]
                    assert len(selected) == 1
                    sequence, payload = selected[0]
                    assert type(sequence) is int
                    pending = native_protocol._native_trade_fill_history_rows_pending(
                        writer, audit, sequence, payload
                    )
                    data = pending.data
                    assert type(data) is native_protocol.NativeTradeFillHistoryCloseData
                    assert len(data.historical_references) == 1
                    reference = data.historical_references[0]
                    assert reference.first_full_marker_sequence < pending.source_sequence
                    marker_hash = writer.query("SELECT row_hash FROM audit_log WHERE seq=?", (
                        pending.marker_sequence,
                    ))[0][0]
                    assert type(marker_hash) is str
                    earlier = writer.query(
                        "SELECT seq FROM audit_log WHERE action=? AND seq<? ORDER BY seq LIMIT 1",
                        ("reconciliation.native.query-fill", reference.reception_sequence),
                    )
                    assert len(earlier) == 1
                    other_reception = earlier[0][0]
                    assert type(other_reception) is int
                    assert 0 < other_reception < reference.reception_sequence < reference.event_sequence
                    assert audit.payload(other_reception) != audit.payload(reference.reception_sequence)
                    changes = (
                        (replace(reference, first_full_marker_sequence=pending.marker_sequence),
                         "RECON_HISTORY_CLOSE_PRIOR_INTERVAL_CHANGED"),
                        (replace(reference, first_full_marker_row_hash=marker_hash),
                         "RECON_HISTORY_CLOSE_PRIOR_INTERVAL_CHANGED"),
                        (replace(reference, history=replace(reference.history, query_row_hash=marker_hash)),
                         "RECON_HISTORY_CLOSE_PHYSICAL_FILL_CHANGED"),
                        (replace(reference, reception_sequence=other_reception),
                         "RECON_HISTORY_CLOSE_FIRST_RECEPTION_CHANGED"),
                    )

                    def physical():
                        return (
                            audit.head(),
                            tuple(writer.query('SELECT * FROM "order" ORDER BY client_id')),
                            tuple(writer.query("SELECT * FROM fill ORDER BY trade_id")),
                            tuple(writer.query("SELECT * FROM risk_publication ORDER BY seq")),
                            tuple(writer.query("SELECT * FROM event_outbox ORDER BY seq")),
                            tuple(writer.query("SELECT total_changes()")),
                        )

                    baseline = physical()
                    native_protocol._native_trade_fill_history_reference_binding(
                        writer, audit, data, pending.source_sequence
                    )
                    for damaged, message in changes:
                        with pytest.raises(RepositoryConflictError, match="^" + message + "$"):
                            native_protocol._native_trade_fill_history_reference_binding(
                                writer, audit, replace(data, historical_references=(damaged,)),
                                pending.source_sequence,
                            )
                        assert physical() == baseline
                    native_protocol._native_trade_fill_history_reference_binding(
                        writer, audit, data, pending.source_sequence
                    )
                    assert physical() == baseline

            owner.call(controls, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)

    with monkeypatch.context() as patch:
        patch.setattr(receiver_cases, "_historical_system_receiver", observed_receiver)
        receiver_cases.test_actual_source_close_adopts_system_fills_from_two_physical_full_intervals_once(
            tmp_path, monkeypatch
        )
