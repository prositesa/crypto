from pathlib import Path
import ast
import datetime
import hashlib
import json
import os
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p5-system-startup-recovery';Q=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/system-startup-recovery-v1/bounded-seed-preparation-v1';Q.mkdir(parents=True,exist_ok=True)
def git(*args):return subprocess.check_output(['git',*args],cwd=W).decode('utf-8').strip()
base=git('rev-parse','HEAD');assert base=='cbeb195ffca7459712ec1d650b9cd0561cf68aee' and not git('status','--porcelain')
F='tests/unit/service/test_system_startup_recovery.py';old=(W/F).read_text(encoding='utf-8')
receipt=json.loads((R/'.cache/integration/receipts/E11-SYSTEM-ORIGINAL-cbeb.json').read_text(encoding='utf-8'));assert receipt['exit']==1 and receipt['identity']=='PROVEN_CLEAN_AND_UNCHANGED' and receipt['before']['head']==base
raw=(W/'.cache/linux-gate/E11-SYSTEM-ORIGINAL-cbeb/run-0001/pytest-A.log').read_bytes();(Q/'ORIGINAL_NATIVE_FAILURE.log').write_bytes(raw);assert b'test_system_startup_recovery.py:276: in scenario' in raw and b'E                   TimeoutError' in raw
a='''                def seed(writer: WriterConnection) -> None:
                    with writer.transaction():
                        for record in historical:
                            journal.reserve_pending(writer, record)
                            journal.close_pending(
                                writer,
                                record.key,
                                state="NOT_SENT",
                                outcome_class="NOT_SENT",
                                exchange_id=None,
                            )
                        for record in (sent, foreign_created, foreign_sent):
                            journal.reserve_pending(writer, record)
                        journal.mark_sent_pending(writer, sent.key)
                        journal.mark_sent_pending(writer, foreign_sent.key)
                    assert writer.query("SELECT COUNT(*) FROM dispatch") == [(_HISTORY_ROWS + 3,)]

                await asyncio.to_thread(
                    writer_owner.call, seed, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
                )
'''
b='''                def seed_history(
                    writer: WriterConnection, *, records: tuple[DispatchRecord, ...]
                ) -> None:
                    with writer.transaction():
                        for record in records:
                            journal.reserve_pending(writer, record)
                            journal.close_pending(
                                writer,
                                record.key,
                                state="NOT_SENT",
                                outcome_class="NOT_SENT",
                                exchange_id=None,
                            )

                def seed_pending(writer: WriterConnection) -> None:
                    with writer.transaction():
                        for record in (sent, foreign_created, foreign_sent):
                            journal.reserve_pending(writer, record)
                        journal.mark_sent_pending(writer, sent.key)
                        journal.mark_sent_pending(writer, foreign_sent.key)
                    assert writer.query("SELECT COUNT(*) FROM dispatch") == [(_HISTORY_ROWS + 3,)]

                # Preparation DATA keeps every original record/method and the
                # fixed per-call wait. The held recovery subject starts below.
                for offset in range(0, len(historical), _SETUP_BATCH_ROWS):
                    await asyncio.to_thread(
                        writer_owner.call,
                        partial(seed_history, records=historical[offset : offset + _SETUP_BATCH_ROWS]),
                        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
                    )
                await asyncio.to_thread(
                    writer_owner.call, seed_pending, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
                )
'''
assert old.count(a)==1
new=old.replace(a,b,1).replace('from dataclasses import dataclass, replace\n','from dataclasses import dataclass, replace\nfrom functools import partial\n',1).replace('_HISTORY_ROWS = 20_000\n','_HISTORY_ROWS = 20_000\n_SETUP_BATCH_ROWS = 128\n',1)
inverse=new.replace(b,a,1).replace('from functools import partial\n','',1).replace('_SETUP_BATCH_ROWS = 128\n','',1);assert ast.dump(ast.parse(inverse),include_attributes=False)==ast.dump(ast.parse(old),include_attributes=False)
cause={'source':base,'native_receipt':receipt,'native_log_sha256':hashlib.sha256(raw).hexdigest(),'grade':'ACTUAL_NATIVE_SETUP_TIMEOUT_BEFORE_TARGET','original_failing_stage':'line276 Writer.call(seed) future30s; no baseline Engine.resume_system or held2s subject reached','remedy':'Only test preparation uses128record checked FULL chunks plus original pending3, every original reserve/close/mark method once per same original20k records. Original single-FULL seed property changes explicitly, never sold as product commit proof. All20k data/state/key/foreign/financial and2s watchdog/product/30sper-call subject unchanged.','original_intended_product_cause':'STILL_UNMEASURED','native_after':'UNRUN'}
(Q/'MEASURED_CAUSE.json').write_text(json.dumps(cause,indent=2)+'\n',encoding='utf-8')
stamp=datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
def handoff(answer,row=None):
    p=W/'docs/HANDOFF.md';prior=p.read_bytes();text=prior.decode('utf-8').replace('\r\n','\n');headers=[x for x in text.splitlines() if x.startswith('## Now (current entries only')];assert len(headers)==1;marker=headers[0]+'\n\n';assert text.count(marker)==1;text=text.replace(marker,marker+f'ANSWER {stamp} TO CLAUDE/ROOT/E11: '+answer+'\n',1)
    if row:
        lines=text.splitlines();existing=[i for i,x in enumerate(lines) if x.startswith('| Native SYSTEM startup recovery diagnostic preparation |')]
        if existing:assert len(existing)==1;lines[existing[0]]=row
        else:
            at=next(i for i,x in enumerate(lines) if x.startswith('| Native pre-dispatch read context and audited baseline |'));lines.insert(at+1,row)
        text='\n'.join(lines)+'\n'
    assert p.read_bytes()==prior;p.write_text(text,encoding='utf-8',newline='\n')
def commit(message,paths):
    for command in [['git','diff','--check'],['git','add','--',*paths],['git','commit','-m',message],['git','push','origin','codex/p5-system-startup-recovery']]:subprocess.run(command,cwd=W,check=True)
handoff('ROOT SUCCESSOR CLAIM beforeedit ONLY SYSTEMnewtest seed preparation. Actual cleanoriginalcbeb diagnosticRED was30sWriterseed futureTIMEOUT beforetarget; rawlog/receipt preserved. Testsetuponly128originalrecordFULL batches withsame20kdata/originalmethods/30scheckedcall; subject2s/Core/foreign/financial/cleanup untouched, no guessedproductfix. OriginaloneFULL fixturechangesexplicitDATA/no commitproof. Rule49newclass samefix, no nativeafter yet.')
commit('docs: claim measured SYSTEM setup seed timeout repair',['docs/HANDOFF.md'])
(W/F).write_text(new,encoding='utf-8',newline='\n')
lesson='  (49) Bound large DATA setup batches independently from the behavior under test. If an original\n  checked Writer call times out before the subject, preserve that setup failure and retain every record,\n  original producer and per-call budget when batching setup; never report a setup timeout as the intended\n  product cause or weaken the subject watchdog, physical-state assertions or cleanup.\n'
p=W/'AGENTS.md';text=p.read_text(encoding='utf-8');assert '  (49)' not in text and '\n- Live coordination' in text;text=text.replace('\n- Live coordination','\n'+lesson+'- Live coordination',1);p.write_text(text,encoding='utf-8',newline='\n');(Q/'LESSON49_EXACT.txt').write_text(lesson,encoding='utf-8')
env=dict(os.environ);env['MYPYPATH']=str(W/'src');checks=[]
for name,args in [('ruff',[str(R/'.venv/Scripts/ruff.exe'),'check',F]),('format',[str(R/'.venv/Scripts/ruff.exe'),'format','--check',F]),('mypy',[str(R/'.venv/Scripts/mypy.exe'),'--strict',F])]:
    run=subprocess.run(args,cwd=W,env=env,capture_output=True,encoding='utf-8');(Q/f'STATIC_{name.upper()}.log').write_text(run.stdout+run.stderr,encoding='utf-8');checks.append({'tool':name,'exit':run.returncode});assert run.returncode==0,(name,run.stdout,run.stderr)
proof={'base':base,'checks':checks,'test_sha256':hashlib.sha256((W/F).read_bytes()).hexdigest(),'inverse':'Entire originalmodule ASTexact after inverseONLY seeding block, newpartialimport and128setupconstant. Every original subject/state/cleanup/assertion/native owner intact. All product bytes unchanged.','change':'Setup DATA nowmultiple checked FULLs, notoriginalsingleFULL; no native/system/runtime acceptance implied.','native_after':'UNRUN; freshdefaultpregate/current samecase next.'}
(Q/'SOURCE_REMEDY_PROOF.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
handoff('Root boundedSYSTEMsetup source repaired128record originalmethod DATA batches +originalpending3. EntiremoduleinverseASTexact outsideexplicitsetup/import/constant; all20kdata,2sactualsubject,30sper-call,foreign/state/financial/cleanup preserved, ALLproducts unchanged. CurrentRuff/format/mypy1GREEN, Rule49samefix, originalactualsetupRED retained. IntendedSYSTEMblockingcauseUNMEASURED; currentPG+samecase nativeafterUNRUN.', '| Native SYSTEM startup recovery diagnostic preparation | E11 source / Root boundedsetup successor / win-naji | Actualcbeb cleanRED1 setupWriter30s beforetarget retained. Root128record checked FULL setupbatches+pending3 keep20kdata/originalmethods/per-call30s/subject2s/alloldstateoracles. WholemoduleinverseAST exactoutsidepreparation, allproducts held; Ruff/format/mypy1GREEN, Rule49samefix. FreshdefaultPG +actualoriginalsamecase afterrepair pending; productblockingcause UNMEASURED, no phaseacceptance. |')
commit('test: bound original SYSTEM history preparation without changing recovery subject',[F,'AGENTS.md','docs/HANDOFF.md'])
proof['head']=git('rev-parse','HEAD');(Q/'SOURCE_COMMIT.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8');print(json.dumps({'head':proof['head'],'checks':checks,'native_after':'UNRUN'}))
