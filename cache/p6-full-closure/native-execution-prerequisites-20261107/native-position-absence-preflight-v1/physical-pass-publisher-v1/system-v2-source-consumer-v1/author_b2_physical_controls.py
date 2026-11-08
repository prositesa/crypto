from __future__ import annotations

import ast
from pathlib import Path

WT = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-reconciliation-runtime')
path = WT / 'tests/unit/service/test_native_system_query_receiver.py'
text = path.read_text(encoding='utf-8')
tree = ast.parse(text)
old_name = 'test_actual_source_system_query_keeps_same_full_and_original_ownership'
node = next(item for item in tree.body if isinstance(item, ast.FunctionDef) and item.name == old_name)
new = ast.get_source_segment(text, node)
assert new is not None


def replace(old: str, updated: str) -> None:
    global new
    assert new.count(old) == 1, (old[:100], new.count(old))
    new = new.replace(old, updated, 1)


replace(old_name, 'test_actual_source_system_trade_fill_close_physical_custody')
replace('tmp_path: Path, monkeypatch: pytest.MonkeyPatch\n',
        'tmp_path: Path, monkeypatch: pytest.MonkeyPatch, b2_fault: str\n')
replace('from decimal import Decimal  # noqa: PLC0415',
        'from decimal import Decimal  # noqa: PLC0415\n    from threading import Event  # noqa: PLC0415')
replace('from trader.execution.protection import CloseRole, close_request  # noqa: PLC0415',
        'from trader.execution.protection import CloseRole  # noqa: PLC0415\n    from trader.store.repos.recon_runtime import NativeTradeFillCloseData  # noqa: PLC0415\n    from trader.sys.service.recon_runtime import NativeLocalStateSource  # noqa: PLC0415')
replace('from trader_domain.guard_wire import GateOrigin  # noqa: PLC0415',
        'from trader_domain.exchange_models import OrderKind  # noqa: PLC0415\n    from trader_domain.exec_machine import TradeState  # noqa: PLC0415')
replace('''            owner = world.factory.create(world.settings, store)
            try:
''', '''            owner = world.factory.create(world.settings, store)
            signed_tool: int | None = None
            fault_tool: int | None = None
            fault_code: CodeType | None = None
            committed, release = Event(), Event()
            unknown_sends: list[CodeType] = []
            try:
''')
replace('''                        assert len(matched) == 1
                        result = matched[0]
''', '''                        if not matched:
                            return sent(request.request_id, {"code": -2013, "msg": "Order does not exist"}, 400)
                        assert len(matched) == 1
                        result = matched[0]
''')
marker = '''                second = await recon.full(
                    "SYSTEM_SOURCE_ORIGINAL_FIRST_COVER", boot=True, execute=False
                )
'''
replace(marker, '''                signed_code = SignedVenueClient.write.__code__

                def lose_write_observation(actual_code: CodeType, _offset: int) -> None:
                    assert actual_code is signed_code
                    unknown_sends.append(actual_code)
                    # A real exception after original TX2; only the original
                    # dispatcher classifies it and the original Desk acts on it.
                    raise OSError("declared post-TX2 observation loss")

                available = tuple(i for i in range(6) if sys.monitoring.get_tool(i) is None)
                assert available
                signed_tool = available[0]
                sys.monitoring.use_tool_id(signed_tool, "source-b2-original-write-loss")
                sys.monitoring.register_callback(signed_tool, sys.monitoring.events.PY_START, lose_write_observation)
                sys.monitoring.set_local_events(signed_tool, signed_code, sys.monitoring.events.PY_START)
''' + marker)
begin = new.index('                quantity = cover.trade.filled_quantity - cover.trade.reduced_quantity\n')
end = new.index('                orders.append(order_body(system, 1002))\n', begin)
new = new[:begin] + '''                quantity = cover.trade.filled_quantity - cover.trade.reduced_quantity
                original_first = cover.trade.first_fill_mono_ns
                original_deadline = cover.trade.protection_deadline_mono_ns
                await desk.emergency(cover.trade.trade_id, CloseRole.KILL)
                assert cover.trade.state in {TradeState.CLOSING, TradeState.UNKNOWN}
                assert cover.closing is not None
                journal = world.engines[0]._journal
                assert type(journal) is DbJournal

                def original_closing_record() -> DispatchRecord:
                    records = tuple(journal.record(key) for key in journal.load_keys())
                    selected = tuple(row for row in records if row is not None
                        and row.client_id == cover.closing.client_id
                        and row.kind is OrderKind.ORDER and row.reduce_only
                        and row.trade_id == cover.trade.trade_id)
                    assert len(selected) == 1
                    return selected[0]

                system = await asyncio.to_thread(original_closing_record)
                assert await asyncio.to_thread(journal.dispatch_state, system.key) in {"SENT", "UNKNOWN"}
                assert system.side is not cover.trade.entry_side
                assert unknown_sends
                sys.monitoring.set_local_events(signed_tool, signed_code, 0)
                sys.monitoring.register_callback(signed_tool, sys.monitoring.events.PY_START, None)
                sys.monitoring.free_tool_id(signed_tool)
                signed_tool = None

                def native_rows(writer: WriterConnection) -> tuple[object, ...]:
                    assert writer is writer_owner._writer
                    assert writer_owner.audit_connection_is_owned(writer)
                    return tuple(tuple(writer.query(query)) for query in (
                        'SELECT * FROM "order" ORDER BY client_id',
                        'SELECT * FROM fill ORDER BY trade_id',
                        'SELECT * FROM dispatch ORDER BY dk',
                        "SELECT seq FROM audit_log WHERE action='reconciliation.native.full_pass' ORDER BY seq",
                    ))

                before_rows = await asyncio.to_thread(writer_owner.call, native_rows,
                    wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
''' + new[end:]
old_third = '''                third = await recon.full("SYSTEM_SOURCE_ACTUAL_QUERY_FULL", boot=True, execute=False)
                assert third is not None
'''
if old_third not in new:
    old_third = '''                third = await recon.full(
                    "SYSTEM_SOURCE_ACTUAL_QUERY_FULL", boot=True, execute=False
                )
                assert third is not None
'''
replace(old_third, '''                if b2_fault != "none":
                    available = tuple(i for i in range(6) if sys.monitoring.get_tool(i) is None)
                    assert available
                    fault_tool = available[0]
                    sys.monitoring.use_tool_id(fault_tool, "source-b2-physical-control")
                if b2_fault == "write-rollback":
                    fault_code = NativeReconRepository._trade_fill_close_checkpoint_pending.__code__

                    def fail_original_write(actual_code: CodeType, _offset: int) -> None:
                        assert actual_code is fault_code
                        raise RuntimeError("declared B2 physical rollback")

                    assert fault_tool is not None
                    sys.monitoring.register_callback(fault_tool, sys.monitoring.events.PY_START, fail_original_write)
                    sys.monitoring.set_local_events(fault_tool, fault_code, sys.monitoring.events.PY_START)
                    with pytest.raises(RuntimeError, match=r"^declared B2 physical rollback$"):
                        await recon.full("SYSTEM_SOURCE_B2_ABORT", boot=True, execute=False)
                    assert await asyncio.to_thread(writer_owner.call, native_rows,
                        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS) == before_rows
                    assert cover.trade.state is not TradeState.CLOSED
                    assert cover.trade.reduced_quantity == 0
                    assert source._observation_failed
                    return
                if b2_fault == "postcommit-cancel":
                    fault_code = NativeLocalStateSource._publish_full_owned.__code__

                    def hold_after_commit(actual_code: CodeType, _offset: int, _result: object) -> None:
                        assert actual_code is fault_code
                        committed.set()
                        assert release.wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)

                    assert fault_tool is not None
                    sys.monitoring.register_callback(fault_tool, sys.monitoring.events.PY_RETURN, hold_after_commit)
                    sys.monitoring.set_local_events(fault_tool, fault_code, sys.monitoring.events.PY_RETURN)
                    observer = asyncio.create_task(recon.full("SYSTEM_SOURCE_B2_CANCEL", boot=True, execute=False))
                    assert await asyncio.to_thread(committed.wait, FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
                    assert desk._locks[cover.trade.trade_id].locked()
                    assert cover.trade.state is not TradeState.CLOSED
                    # A separate original Writer observation sees real COMMIT
                    # before the Source loop may install its final image.
                    assert await asyncio.to_thread(writer_owner.call, native_rows,
                        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS) != before_rows
                    observer.cancel()
                    with pytest.raises(asyncio.CancelledError):
                        await observer
                    completion = source._algo_completion
                    assert completion is not None
                    release.set()
                    await asyncio.shield(completion)
                else:
                    assert b2_fault == "none"
                    third = await recon.full("SYSTEM_SOURCE_B2_ACTUAL_FULL", boot=True, execute=False)
                    assert third is not None
                assert cover.trade.state is TradeState.CLOSED
                assert cover.trade.reduced_quantity == quantity
                assert cover.trade.first_fill_mono_ns == original_first
                assert cover.trade.protection_deadline_mono_ns == original_deadline
                pending = await asyncio.to_thread(source._native._trade_close_pending_owned,
                    RiskBook.LIVE, record.scope.venue_id, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
                completed = tuple(item for item in pending if item.data.image.trade_id == cover.trade.trade_id)
                assert len(completed) == 1
                assert type(completed[0].data) is NativeTradeFillCloseData
                assert completed[0].data.after == cover.trade
                assert completed[0].data.references
                assert completed[0].data.fills.fills[0].client_id == system.client_id
''')
replace('''            finally:
                inputs.revoke()
''', '''            finally:
                release.set()
                if signed_tool is not None:
                    sys.monitoring.set_local_events(signed_tool, SignedVenueClient.write.__code__, 0)
                    sys.monitoring.register_callback(signed_tool, sys.monitoring.events.PY_START, None)
                    sys.monitoring.free_tool_id(signed_tool)
                if fault_tool is not None:
                    if fault_code is not None:
                        sys.monitoring.set_local_events(fault_tool, fault_code, 0)
                    sys.monitoring.register_callback(fault_tool, sys.monitoring.events.PY_START, None)
                    sys.monitoring.register_callback(fault_tool, sys.monitoring.events.PY_RETURN, None)
                    sys.monitoring.free_tool_id(fault_tool)
                inputs.revoke()
''')
assert 'test_actual_source_system_trade_fill_close_physical_custody' not in text
new = '@pytest.mark.parametrize("b2_fault", ["none", "write-rollback", "postcommit-cancel"])\n' + new
ast.parse(new)
path.write_text(text.rstrip() + '\n\n\n' + new + '\n', encoding='utf-8', newline='\n')
new_tree = ast.parse(path.read_text(encoding='utf-8'))
assert len(new_tree.body) == len(tree.body) + 1
assert all(ast.dump(old, include_attributes=False) == ast.dump(current, include_attributes=False)
           for old, current in zip(tree.body, new_tree.body[:-1], strict=True))
print('Appended actual Source B2 healthy/rollback/postCOMMIT-cancel3; every original module node exact. NativeUNRUN.')
