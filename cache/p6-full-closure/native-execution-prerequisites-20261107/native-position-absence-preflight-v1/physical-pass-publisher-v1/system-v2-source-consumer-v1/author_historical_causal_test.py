from __future__ import annotations

import ast
import hashlib
import subprocess
from pathlib import Path

W = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-reconciliation-runtime')
Q = Path(__file__).parent
P = W / 'tests/unit/service/test_native_system_query_receiver.py'
head = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=W).decode().strip()
assert head == 'ed5b30d3ec386d08d2983da69ca06a0f344f9cb9', head
raw = P.read_bytes()
(Q / 'HIST_TEST_MODULE_BEFORE.bin').write_bytes(raw)
source = raw.decode('utf-8').replace('\r\n', '\n')
assert hashlib.sha256(source.encode('utf-8')).hexdigest() == '7994572d27d0d95f4ca50fe03f425d1eed77efc0df46eaf1f2f91914747ee6cc'
tree = ast.parse(source)
node = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'test_actual_source_system_trade_fill_close_physical_custody')
baseline = ast.get_source_segment(source, node)
assert baseline is not None
marker = '                def native_rows(writer: WriterConnection) -> tuple[object, ...]:\n'
assert baseline.count(marker) == 1
new = baseline[:baseline.index(marker)]
new = new.replace('test_actual_source_system_trade_fill_close_physical_custody', 'test_actual_source_close_adopts_system_fills_from_two_physical_full_intervals_once', 1)
new = new.replace('tmp_path: Path, monkeypatch: pytest.MonkeyPatch, b2_fault: str', 'tmp_path: Path, monkeypatch: pytest.MonkeyPatch', 1)
new = new.replace('Actual Source QUERY/financial FULL; current factory/LIVE remain held.', 'Actual partial financial FULL precedes a later flat close; not LIVE readiness.', 1)
for line in (
    '    from threading import Event  # noqa: PLC0415\n',
    '    from trader.store.repos.recon_runtime import NativeTradeFillCloseData  # noqa: PLC0415\n',
    '        NativeReconHeldError,\n',
    '            fault_tool: int | None = None\n',
    '            fault_code: CodeType | None = None\n',
    '            committed, release = Event(), Event()\n',
    '            rollback_failure: AuditWriteError | None = None\n',
    '            cancelled_lease: object | None = None\n',
    '            cancelled_completion: asyncio.Task[str] | None = None\n',
):
    assert new.count(line) == 1, line
    new = new.replace(line, '', 1)
unused_source_import = '    from trader.sys.service.recon_runtime import (  # noqa: PLC0415\n        NativeLocalStateSource,\n    )\n'
assert new.count(unused_source_import) == 1
new = new.replace(unused_source_import, '', 1)
new = new.replace(
    'def order_body(original: DispatchRecord, order_id: int) -> dict[str, object]:',
    'def order_body(\n                    original: DispatchRecord, order_id: int, *,\n                    cumulative: Decimal | None = None, status: str = "FILLED",\n                ) -> dict[str, object]:', 1,
)
new = new.replace('"status": "FILLED",', '"status": status,', 1)
new = new.replace('"executedQty": str(original.quantity),', '"executedQty": str(original.quantity if cumulative is None else cumulative),', 1)
new = new.replace('                    commission: str,\n', '                    commission: str,\n                    quantity: Decimal | None = None,\n', 1)
new = new.replace('"qty": str(original.quantity),', '"qty": str(original.quantity if quantity is None else quantity),', 1)
new = new.replace('"quoteQty": str(original.quantity * price),', '"quoteQty": str((original.quantity if quantity is None else quantity) * price),', 1)
new = new.replace('                        result = []\n', '                        result = [row for row in orders if row["status"] in {"NEW", "PARTIALLY_FILLED"}]\n', 1)
tail = '''                partial_quantity = quantity / 2
                remaining_quantity = quantity - partial_quantity
                assert 0 < partial_quantity < quantity
                assert remaining_quantity > 0
                system_row = order_body(
                    system, 1002, cumulative=partial_quantity, status="PARTIALLY_FILLED"
                )
                orders.append(system_row)
                original_fill = fill_body(
                    system, 1002, 2002, pnl="3.5", commission="-0.01",
                    quantity=partial_quantity,
                )
                fills.append(original_fill)
                original_fill_time = original_fill["time"]
                signed_quantity[0] = (
                    remaining_quantity if record.side is Side.BUY else -remaining_quantity
                )
                prior_pass = await recon.full(
                    "SYSTEM_SOURCE_GENUINE_PARTIAL_PRIOR_FULL", boot=True, execute=False
                )
                assert prior_pass is not None
                assert cover.trade.state is not TradeState.CLOSED
                prior_trade = cover.trade

                def partial_cause(writer: WriterConnection) -> tuple[FillRow, int, int, str]:
                    assert writer is writer_owner._writer
                    assert writer_owner.audit_connection_is_owned(writer)
                    assert not writer.transaction_active
                    audit = AuditLog(writer, clock)
                    audit.verify()
                    key = (
                        system.scope.venue_id.value, system.instrument.segment.value,
                        system.instrument.symbol, "2002",
                    )
                    row = load_row(writer, FillRow, key, clock)
                    assert row is not None
                    assert row.trade_ref == cover.trade.trade_id
                    assert row.qty == partial_quantity
                    assert row.realized_pnl == Decimal("3.5")
                    assert row.commission == Decimal("-0.01")
                    physical = writer.query(
                        "SELECT audit_seq FROM fill WHERE venue_id=? AND venue=? "
                        "AND symbol=? AND trade_id=?", key,
                    )
                    assert len(physical) == 1
                    sequence = physical[0][0]
                    assert type(sequence) is int
                    markers = writer.query(
                        "SELECT seq FROM audit_log WHERE action=? AND seq>? ORDER BY seq LIMIT 1",
                        ("reconciliation.native.full_pass", sequence),
                    )
                    assert len(markers) == 1
                    marker_sequence = markers[0][0]
                    assert type(marker_sequence) is int
                    publication = source._financial_store._read(writer)
                    assert publication is not None
                    marker = audit.payload(marker_sequence)
                    assert marker["financial_after_sha256"] == publication.sha256
                    assert publication.sha256 == inputs.financial.repository._digest
                    snapshots = system_orders_for(journal)
                    assert snapshots is not None
                    current = snapshots.current_pending(writer, system)
                    assert current.state is OrderState.PARTIALLY_FILLED
                    assert current.cumulative_quantity == partial_quantity
                    return row, sequence, marker_sequence, publication.sha256

                old_fill, old_sequence, old_marker, old_financial = await asyncio.to_thread(
                    writer_owner.call, partial_cause,
                    wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
                )
                # The next complete packet retains the original old trade facts.
                # It supplies neither prior Source membership nor a close receipt.
                system_row.update(status="FILLED", executedQty=str(quantity))
                fills.append(fill_body(
                    system, 1002, 2003, pnl="4", commission="-0.01",
                    quantity=remaining_quantity,
                ))
                signed_quantity[0] = Decimal(0)
                assert original_fill["time"] == original_fill_time
                final_pass = await recon.full(
                    "SYSTEM_SOURCE_CLOSE_WITH_GENUINE_PRIOR_FULL_FILL", boot=True, execute=False
                )
                assert final_pass is not None
                # This is the functional subject, not a guessed refusal string.
                # Either original partial adoption or later historical adoption
                # must preserve exactly-once identities and all original policy.
                assert cover.trade.state is TradeState.CLOSED
                assert cover.trade.reduced_quantity == quantity
                assert cover.trade.open_quantity == 0
                assert cover.trade.first_fill_mono_ns == original_first
                assert cover.trade.protection_deadline_mono_ns == original_deadline
                assert cover.trade.fill_ids.count(("1002", "2002")) == 1
                assert cover.trade.fill_ids.count(("1002", "2003")) == 1
                assert cover.trade.fill_ids[:len(prior_trade.fill_ids)] == prior_trade.fill_ids
                assert source._physical_pass is None
                assert source._captured_pass is None
                assert source._owned_jobs is not None
                assert not source._owned_jobs.uncollected
                assert desk._native_recon_prepared == {}
                assert not desk._locks[cover.trade.trade_id].locked()

                def final_causes(writer: WriterConnection) -> None:
                    assert writer is writer_owner._writer
                    assert writer_owner.audit_connection_is_owned(writer)
                    assert not writer.transaction_active
                    audit = AuditLog(writer, clock)
                    audit.verify()
                    rows: list[FillRow] = []
                    sequences: list[int] = []
                    for identity in ("2002", "2003"):
                        key = (
                            system.scope.venue_id.value, system.instrument.segment.value,
                            system.instrument.symbol, identity,
                        )
                        row = load_row(writer, FillRow, key, clock)
                        assert row is not None
                        assert row.trade_ref == cover.trade.trade_id
                        rows.append(row)
                        found = writer.query(
                            "SELECT audit_seq FROM fill WHERE venue_id=? AND venue=? "
                            "AND symbol=? AND trade_id=?", key,
                        )
                        assert len(found) == 1
                        sequence = found[0][0]
                        assert type(sequence) is int
                        sequences.append(sequence)
                    assert rows[0] == old_fill
                    assert sequences[0] == old_sequence
                    assert rows[1].qty == remaining_quantity
                    assert rows[1].realized_pnl == Decimal("4")
                    assert rows[1].commission == Decimal("-0.01")
                    assert sum(row.qty for row in rows) == quantity
                    first_pnl, last_pnl = rows[0].realized_pnl, rows[1].realized_pnl
                    first_fee, last_fee = rows[0].commission, rows[1].commission
                    assert first_pnl is not None and last_pnl is not None
                    assert first_fee is not None and last_fee is not None
                    assert first_pnl + last_pnl == Decimal("7.5")
                    assert first_fee + last_fee == Decimal("-0.02")
                    assert writer.query(
                        "SELECT COUNT(*) FROM fill WHERE venue_id=? AND venue=? "
                        "AND symbol=? AND client_id=?",
                        (system.scope.venue_id.value, system.instrument.segment.value,
                         system.instrument.symbol, system.client_id),
                    ) == [(2,)]
                    markers = writer.query(
                        "SELECT seq FROM audit_log WHERE action=? AND seq>? ORDER BY seq",
                        ("reconciliation.native.full_pass", old_marker),
                    )
                    assert len(markers) == 1
                    final_marker = markers[0][0]
                    assert type(final_marker) is int
                    assert old_sequence < old_marker < sequences[1] < final_marker
                    marker = audit.payload(final_marker)
                    assert set(marker) == {
                        "format", "native_pass_sha256", "financial_before_sha256",
                        "financial_after_sha256", "position_absence_effects",
                    }
                    assert marker["financial_before_sha256"] == old_financial
                    publication = source._financial_store._read(writer)
                    assert publication is not None
                    assert marker["financial_after_sha256"] == publication.sha256
                    assert publication.sha256 == inputs.financial.repository._digest
                    snapshots = system_orders_for(journal)
                    assert snapshots is not None
                    current = snapshots.current_pending(writer, system)
                    assert current.state is OrderState.FILLED
                    assert current.cumulative_quantity == quantity

                await asyncio.to_thread(
                    writer_owner.call, final_causes,
                    wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
                )
                assert not inputs._startup.report.aggregate_open
            finally:
                if signed_tool is not None:
                    sys.monitoring.set_local_events(
                        signed_tool, SignedVenueClient.write.__code__, 0
                    )
                    sys.monitoring.register_callback(
                        signed_tool, sys.monitoring.events.PY_START, None
                    )
                    sys.monitoring.free_tool_id(signed_tool)
                inputs.revoke()
                try:
                    await inputs.quiesce()
                finally:
                    await owner.reap()
                    await world.opener.close()
                    await world.profile.close()
                    assert owner.physical_reaped
                    assert owner.disposal_ready

        asyncio.run(scenario())
'''
new += tail
assert 'b2_fault' not in new
assert new.count('test_actual_source_close_adopts_system_fills_from_two_physical_full_intervals_once') == 1
ast.parse(new)
P.write_text(source.rstrip('\n') + '\n\n\n' + new + '\n', encoding='utf-8', newline='\n')
print('Appended exactly one historical two-FULL test; static qualification pending')
