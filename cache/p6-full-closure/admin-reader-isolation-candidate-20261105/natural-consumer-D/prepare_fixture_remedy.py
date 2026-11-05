"""Cache-only fixture edits; no collection or execution."""
from pathlib import Path
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
out = Path(__file__).parent / 'old-fixture-remedy'
for name in ['reads','fills','journal']:
    rel = 'tests/unit/service/test_admin_' + name + '.py'
    raw = subprocess.check_output(['git','show','ba6d53adf:'+rel],cwd=root)
    for group in ['originals','files']:
        p = out / group / rel
        p.parent.mkdir(parents=True,exist_ok=True)
        p.write_bytes(raw)
    text = raw.decode('utf-8').replace('AdminReadRepository(owner)', 'AdminReadRepository(owner, timeout_ms=500)')
    if name != 'journal':
        start = text.index('def test_read_wait_budget_and_cancellation_do_not_turn_late_reads_into_writes(' if name == 'reads' else 'def test_fill_timeout_and_cancellation_leave_single_writer_read_without_effect(')
        end = text.index('\n\n',text.index('    assert changes(owner) == before',start)) if name=='reads' else text.index('\n\ndef test_full_frame_cap',start)
        old = text[start:end]
        func = old[:old.index('    started, release')]
        func = func.replace('    owner: WriterThread,\n','    owner: WriterThread, monkeypatch: pytest.MonkeyPatch,\n')
        service = '' if name == 'reads' else 'service.'
        request = 'orders()' if name == 'reads' else 'fills()'
        new = func + '''    from trader.store.connection import Params, ReaderConnection, Row  # noqa: PLC0415

    started, release = Event(), Event()
    original = ReaderConnection.query

    def block(reader: ReaderConnection, sql: str, params: Params = ()) -> list[Row]:
        result = original(reader, sql, params)
        if "FROM audit_log WHERE seq>" in sql:
            started.set()
            assert release.wait(timeout_s())
        return result

    monkeypatch.setattr(ReaderConnection, "query", block)

    async def retired() -> None:
        async with asyncio.timeout(timeout_s()):
            while owner._reader._admission.locked():  # noqa: ASYNC110
                await asyncio.sleep(0)

    async def scenario() -> None:
        try:
            assert await SERVICEStoreAdminReads(owner, timeout_ms=1).read(REQUEST) is None
        finally:
            release.set()
            await retired()
        # No old worker or admission may lend BUSY to the next actual read.
        started.clear()
        release.clear()
        pending = asyncio.create_task(SERVICEStoreAdminReads(owner, timeout_ms=500).read(REQUEST))
        try:
            assert await asyncio.to_thread(started.wait, timeout_s())
            assert not pending.done()
            pending.cancel()
            with pytest.raises(asyncio.CancelledError):
                await pending
        finally:
            release.set()
            try:
                if not pending.done():
                    await pending
            finally:
                await retired()

    before = changes(owner)
    asyncio.run(scenario())
    assert changes(owner) == before'''.replace('SERVICE',service).replace('REQUEST',request)
        text = text[:start]+new+text[end:]
    (out/'files'/rel).write_text(text,encoding='utf-8',newline='\n')
print(out)
