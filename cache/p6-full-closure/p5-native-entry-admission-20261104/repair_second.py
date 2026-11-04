from pathlib import Path
out=Path('C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/p5-native-entry-admission-20261104')
p=out/'files/src/trader/sys/service/entry_admission.py';t=p.read_text(encoding='utf-8').replace('''    def __init__(self, owner: NativeEntryAdmission, prepared: PreparedEntry) -> None:
        self._owner, self._prepared = owner, prepared
''','''    def __init__(self, owner: NativeEntryAdmission, prepared: PreparedEntry) -> None:
        if type(owner) is not NativeEntryAdmission or type(prepared) is not PreparedEntry:
            raise InvalidCommit("ACTUAL_NATIVE_PREPARED_ENTRY_REQUIRED")
        self._owner, self._prepared = owner, prepared
''').replace('engine._repository,\n            publication._writer,','publication._repository,\n            publication._writer,')
# Ruff formatted the tuple; require the actual durable publisher repository without casts.
assert 'publication._repository,\n            publication._writer,' in t
p.write_bytes(t.encode('utf-8'))
p=out/'files/tests/unit/service/test_entry_admission.py';t=p.read_text(encoding='utf-8');start=t.index('        for table, state in [');end=t.index('        assert writer.call(lambda connection: AuditLog',start)
t=t[:start]+'''        assert set(writer.call(lambda connection: connection.query(
            "SELECT 'intent',state FROM trade_intent UNION ALL "
            "SELECT 'dispatch',state FROM dispatch UNION ALL SELECT 'order',state FROM \\\"order\\\""
        ))) == {("intent", "DISPATCHED"), ("dispatch", "CREATED"), ("order", "CREATED")}
'''+t[end:]
start=t.index('    task = asyncio.create_task(body())');end=t.index('    admitted, record = leaked[0]',start)
t=t[:start]+'''    task = asyncio.create_task(body())
    try:
        if fault == "cancel":
            async with asyncio.timeout(10):  # Test signal guard; never a product budget.
                await entered.wait()
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
        else:
            await task
    finally:
        if not task.done():
            task.cancel()
        await asyncio.gather(task, return_exceptions=True)
'''+t[end:]
p.write_bytes(t.encode('utf-8'))
s=(out/'static_first.py').read_text(encoding='utf-8').replace('ruff-first.json','ruff-second.json').replace('mypy-first.log','mypy-second.log').replace('mypy-first.json','mypy-second.json').replace('mypy-cache-first','mypy-cache-second');(out/'static_second.py').write_bytes(s.encode('utf-8'))
