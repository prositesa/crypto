from pathlib import Path
import ast
import hashlib
import json
import re
import subprocess

ROOT=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
OUT=Path(__file__).resolve().parent
BASE='b5ca93a31c0249d96d196c17d74c89c1da0955a8'
NAMES=['tests/unit/service/test_default_paper_execution.py','tests/unit/service/test_default_paper_full_path.py']

def git(*args):
    return subprocess.run(['git','-C',str(ROOT),*args],capture_output=True,check=True).stdout

rows=[]
for name in NAMES:
    raw=git('show',BASE+':'+name)
    assert (ROOT/name).read_bytes().replace(b'\r\n',b'\n')==raw
    old=raw.decode();new=old
    if name.endswith('test_default_paper_execution.py'):
        new=new.replace('from trader.execution import dispatch as original_dispatch\n','from trader.config.settings import Settings\nfrom trader.execution import dispatch as original_dispatch\n')
        new=new.replace('from trader.store.audit_db import AuditLog\n','from trader.store import core_database_settings, paper_database_settings\nfrom trader.store.audit_db import AuditLog\n')
        new=new.replace('from trader.store.repos.paper_risk import PAPER_RISK_EVENT_KIND, PaperRiskEvent\n','from trader.store.repos.paper_risk import PAPER_RISK_EVENT_KIND, PaperRiskEvent\nfrom trader.store.runtime import ExecutionStoreRuntime\n')
        anchor='@contextmanager\ndef _stop_original_primary_boundary('
        helper='''@asynccontextmanager
async def _reopened_recovery_service(
    initial: initial_cases.InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> AsyncIterator[NativePaperService]:
    """Original public graph over the retained Settings and reopened same Core files."""
    rig, streams, settings, store = initial
    async with service_cases._public(rig, streams, monkeypatch) as (source, parts, wiring):
        service = NativePaperService(
            settings,
            store,
            public_source=source,
            public_parts=parts,
            wiring=wiring,
            keys=(service_cases.BTC,),
        )
        try:
            yield service
        finally:
            await service.close()


'''
        assert new.count(anchor)==1
        new=new.replace(anchor,helper+anchor)
        oldsave='''        saved.update(
            key=key,
            order=order,
            owner=owner,
'''
        newsave='''        settings = owner._runtime._settings
        directory = settings.bootstrap.data_path()
        files = (
            core_database_settings(directory).path,
            paper_database_settings(directory, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS).path,
        )
        saved.update(
            settings=settings,
            database_ids=tuple(
                (str(path), path.stat().st_dev, path.stat().st_ino) for path in files
            ),
            key=key,
            order=order,
            owner=owner,
'''
        assert new.count(oldsave)==1
        new=new.replace(oldsave,newsave)
        sig='''async def _resume_original_service_files(
    directory: Path, monkeypatch: pytest.MonkeyPatch, state: str, saved: dict[str, object]
) -> None:
'''
        fixed='''async def _resume_original_service_files(
    initial: initial_cases.InitialInputs,
    monkeypatch: pytest.MonkeyPatch,
    state: str,
    saved: dict[str, object],
) -> None:
'''
        assert new.count(sig)==1
        new=new.replace(sig,fixed)
        # Only this reopen caller changes; fresh _unstarted_recovery_service is untouched.
        tree=ast.parse(new)
        node=next(n for n in tree.body if isinstance(n,ast.AsyncFunctionDef) and n.name=='_resume_original_service_files')
        lines=new.splitlines(keepends=True);block=''.join(lines[node.lineno-1:node.end_lineno])
        assert block.count('_unstarted_recovery_service(directory, monkeypatch)')==1
        block=block.replace('_unstarted_recovery_service(directory, monkeypatch)','_reopened_recovery_service(initial, monkeypatch)')
        new=''.join(lines[:node.lineno-1])+block+''.join(lines[node.end_lineno:])
        olddriver='''    run_async(_resume_original_service_files(tmp_path, monkeypatch, state, saved))
'''
        newdriver='''    settings = saved["settings"]
    assert type(settings) is Settings
    directory = settings.bootstrap.data_path()
    files = (
        core_database_settings(directory).path,
        paper_database_settings(directory, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS).path,
    )
    with loopback_rig() as rig, peer.LoopbackStreams() as streams:
        store = ExecutionStoreRuntime(rig.clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        try:
            # Reopen outside asyncio with no fresh paths, bootstrap writes or configuration seed.
            store.open_writer(
                core_database_settings(directory, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS),
                wait_for_dead_holder=True,
            )
            assert tuple(
                (str(path), path.stat().st_dev, path.stat().st_ino) for path in files
            ) == saved["database_ids"]
            initial = rig, streams, settings, store
            run_async(_resume_original_service_files(initial, monkeypatch, state, saved))
        finally:
            store.close()
'''
        assert new.count(olddriver)==1
        new=new.replace(olddriver,newdriver)
    else:
        new=new.replace('from trader_domain.clock import NS_PER_MS, SystemClock\n','from trader_domain.clock import NS_PER_MS, SystemClock\nfrom trader_domain.exec_ids import DispatchKey, DispatchPurpose\n')
        prior='''                            assert report.order_state.value == "EXPIRED"
'''
        after='''                            assert report.order_state.value == "ACKED"
                            # The committed reply is the initial ACK. Actual public-market
                            # arrivals drive the original receiver to its durable terminal state.
                            execution = service._execution
                            assert execution is not None
                            key = DispatchKey(intent.intent_id, DispatchPurpose("PRIMARY"), 0, 0)
                            initial_order = execution._records.order(key)
                            assert initial_order is not None
                            assert initial_order.client_id == report.client_id
                            assert initial_order.order_id is not None
                            while True:
                                assert rig.clock.monotonic_ns() < deadline, (
                                    "original IOC terminal state did not arrive before first deadline"
                                )
                                terminal = execution._records.order(key)
                                assert terminal is not None
                                assert terminal.client_id == initial_order.client_id
                                assert terminal.order_id == initial_order.order_id
                                assert terminal.cumulative_quantity == 0
                                assert terminal.state is not None
                                if terminal.state.value == "EXPIRED":
                                    break
                                assert terminal.state.value == "ACKED"
                                await asyncio.sleep(0.01)
                            assert terminal.state.value == "EXPIRED"
'''
        assert new.count(prior)==1
        new=new.replace(prior,after)
        prior='''                            assert before_close.financial is not None
                            machine = runtime.require_started_repository().machine_snapshot()
'''
        after='''                            assert before_close.financial is not None
                            (saved,) = before_close.latest
                            actual = tuple(
                                order
                                for engine in saved.transition.state.engines
                                for order in engine.orders
                                if order.request.client_id == terminal.client_id
                            )
                            assert len(actual) == 1
                            assert actual[0].order_id == terminal.order_id
                            assert actual[0].status.value == "EXPIRED"
                            assert not actual[0].fills
                            assert not saved.transition.fills
                            assert all(not engine.fills for engine in saved.transition.state.engines)
                            machine = runtime.require_started_repository().machine_snapshot()
'''
        assert new.count(prior)==1
        new=new.replace(prior,after)
    ast.parse(new)
    for folder,text in [('before',old),('candidate',new)]:
        p=OUT/folder/name;p.parent.mkdir(parents=True,exist_ok=True)
        assert not p.exists();p.write_text(text,encoding='utf-8',newline='\n')
    rows.append({'path':name,'before_sha256':hashlib.sha256(raw).hexdigest(),'candidate_sha256':hashlib.sha256(new.encode()).hexdigest(),'changed':True})
stdout=Path('C:/Users/NSDAA/CRYPTO/.cache/integration/receipts/DIAG-P5-IOC-RECOVERY-b5ca93-CAUSAL-B.stdout.txt')
raw=stdout.read_bytes();text=raw.decode();headers=list(re.finditer(r'^_+ (.+?) _+$',text,re.M));failures=[]
for i,h in enumerate(headers):
    end=headers[i+1].start() if i+1<len(headers) else len(text)
    body=text[h.end():end]
    failures.append({'id':h[1],'character_span':[h.start(),end],'errors':[line[:400] for line in body.splitlines() if line.startswith(('tests/','src/','E '))]})
assert len(failures)==3
(OUT/'measured-failures.json').write_text(json.dumps({'base':BASE,'stdout':str(stdout),'stdout_sha256':hashlib.sha256(raw).hexdigest(),'result':'3FAIL92PASS/53.48s DIAG only; all 92 planner passes reused','archive_sha256':'53d0b67d0aec73d1515cd6507fa5e66cfab057b191e658dbf3c06df432e2c730','failures':failures},indent=2)+'\n',encoding='utf-8')
(OUT/'candidates.json').write_text(json.dumps({'base':BASE,'files':rows,'product_edits':[],'decision':'D-P5-IOC-ACK-THEN-DURABLE-TERMINAL-20261125','runtime':'UNRUN'},indent=2)+'\n',encoding='utf-8')
print(json.dumps(rows,indent=2))
