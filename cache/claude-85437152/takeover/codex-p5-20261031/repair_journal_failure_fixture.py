from pathlib import Path
import hashlib
import json

ROOT=Path('C:/Users/NSDAA/CRYPTO');WORK=ROOT/'.claude/worktrees/project-status-remaining-dd262f';HERE=Path(__file__).resolve().parent/'e17-read-service-composition-20261031/native-boundary-repair-v1/journal-fixture-v2';HERE.mkdir(exist_ok=False)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
result_path=ROOT/'.cache/p5-read-boundary1/P5-READ-BOUNDARY-FAILED-NEW-AFFECTED-result.json';r=json.loads(result_path.read_text(encoding='utf-8'));assert r['summary']['steps']['pytest-B']['report']['outcomes']=={'failed':1,'passed':36}
path=WORK/'tests/unit/service/test_admin_reads.py';before=path.read_bytes();(HERE/'before-test_admin_reads.py').write_bytes(before)
pins={n:sha(WORK/n) for n in ['src/trader/store/repos/admin.py','src/trader/sys/service/admin_reads.py','src/trader/sys/service/admin_composition.py','src/trader/admin/api/api.py']}
(HERE/'CLAIM.json').write_text(json.dumps(dict(format='p5.e17-journal-real-select-failure-fixture.v2',owner='ROOT01a187fc/win-naji',source='384ca3c3731bc4869f9db34f75fb6217e2bc2633',result_sha256=sha(result_path),raw_sha256=r['log_sha256'],actual='36PASS1FAIL; all prior12/affected6+othernew18 passed; journal fixture blocked correctly before SELECT by audit immutability guard',existing_only=['tests/unit/service/test_admin_reads.py'],protected_product_pins=pins,scope='Only journal fixture: native SQLite progress interruption AFTER real owner.run require_full, inside wrapped same operation on owning thread. Trace observes actual audit_log SELECT before interruption; finally restores progress+trace handlers before leaving thread, later normal journal read must succeed. No authorizer/require_full/production/guard/assertion weakening. Preserve previous36, retry only changed literal journal case.',phase_closed=False),indent=2)+'\n',encoding='utf-8')
text=before.decode('utf-8');text=text.replace('import asyncio\n','import asyncio\nfrom collections.abc import Callable\n',1)
start=text.index('def test_native_sqlite_read_failure_is_translated_only_by_store(');end=text.index('\n\n@pytest.mark.parametrize(',start)
old=text[start:end]
new='''def test_native_sqlite_read_failure_is_translated_only_by_store(
    owner: WriterThread, statement: str, kind: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Journal is immutable: do not disable its authorizer just to remove its table.
    if kind != "journal":
        owner.call(lambda writer: writer.execute(statement))
    before = changes(owner)
    repository = AdminReadRepository(owner)
    observed: list[str] = []
    native_run = owner.run

    async def interrupted[T](operation: Callable[[WriterConnection], T]) -> T:
        def guarded(writer: WriterConnection) -> T:
            # The genuine owner.run already passed require_full on this same thread.
            connection = writer._connection()

            def trace(sql: str) -> None:
                if sql.lstrip().upper().startswith("SELECT") and "audit_log" in sql.lower():
                    observed.append(sql)

            connection.set_trace_callback(trace)
            connection.set_progress_handler(lambda: int(bool(observed)), 1)
            try:
                return operation(writer)
            finally:
                connection.set_progress_handler(None, 0)
                connection.set_trace_callback(None)

        return await native_run(guarded)

    async def query() -> None:
        if kind == "orders":
            await repository.orders(RiskBook.LIVE, 1)
        elif kind == "fills":
            await repository.fills(RiskBook.LIVE, 1)
        else:
            await repository.journal(1)

    requests: dict[str, AdminRequest] = {
        "orders": orders(),
        "fills": fills(),
        "journal": JournalTailRequest(v=1, request_id="j", verb="journal.tail", limit=1),
    }
    with monkeypatch.context() as patch:
        if kind == "journal":
            patch.setattr(owner, "run", interrupted)
        with pytest.raises(AdminReadError, match=r"^ADMIN_READ_DATABASE_UNAVAILABLE$"):
            asyncio.run(query())
        assert read(StoreAdminReads(owner, timeout_ms=500), requests[kind]) is None
    if kind == "journal":
        assert len(observed) == 2
        assert read(StoreAdminReads(owner, timeout_ms=500), requests[kind]) is not None
    assert changes(owner) == before
'''
assert text.count(old)==1;text=text.replace(old,new);assert text.count('("DROP TABLE audit_log", "journal")')==1;text=text.replace('("DROP TABLE audit_log", "journal")','("INTERRUPT SELECT", "journal")')
assert path.read_bytes()==before;path.write_text(text,encoding='utf-8',newline='\n')
assert all(sha(WORK/n)==pin for n,pin in pins.items())
print('Journal test-only fixture updated; no native or readiness claim')
