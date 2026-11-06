from pathlib import Path
import ast,json,hashlib,subprocess,runpy,sys
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-claimed-unknown-interop';e=R/'.cache/p6-full-closure/p6-account-control-H2-20261105/logout-producer/claimed-unknown-notstarted-preflight-20261106/actual-integration-20261106'
h=runpy.run_path(str(R/'.cache/continuation-20261024/record_terminal_20261105.py'),run_name='helpers');c=h['checked'];assert not c(W,'git','status','--porcelain')
label='P6-CLAIMED-NOTSTARTED-CURRENT37-IMAGE1-20261106';sr=W/'.cache/linux-gate'/label/'run-0001/summary.json';d=json.loads(sr.read_text(encoding='utf-8'));assert d['complete'] and d['router']['removed'];report=d['steps']['pytest-B']['report'];assert report['outcomes']=={'failed':2,'passed':36}
p=W/'tests/unit/brain/test_account_operation_journal.py';before=p.read_bytes();s=before.decode('utf-8');(e/'core-journal-fixture-v1-before.py').write_bytes(before)
name='test_claimed_not_started_unknown_persists_debt_without_account_effects';a=s.index('def '+name+'(');prefix=s[:a];part=s[a:]
needle='        history = owner.history(request.operation_id, "f" * 32)';assert part.count(needle)==1
replacement='''        # Retained lookup must refuse a still-admitted native context, even for UNKNOWN.
        with pytest.raises(RuntimeRefusedError, match="ACCOUNT_CONTEXT_UNAVAILABLE"):
            owner.history(request.operation_id, "f" * 32)
        owner.contexts.retire_operation(request, expected=pending.witness)
        assert not _context.exists()
        assert not _current.exists()
        history = owner.history(request.operation_id, "f" * 32)'''
part=part.replace(needle,replacement);new=prefix+part
oldtree=ast.parse(s);newtree=ast.parse(new);oldfn={n.name:n for n in oldtree.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))};newfn={n.name:n for n in newtree.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))}
for fn in oldfn:
 if fn!=name:assert ast.dump(oldfn[fn],include_attributes=False)==ast.dump(newfn[fn],include_attributes=False),fn
oldasserts=[ast.dump(n,include_attributes=False) for n in ast.walk(oldfn[name]) if isinstance(n,ast.Assert)];newasserts=[ast.dump(n,include_attributes=False) for n in ast.walk(newfn[name]) if isinstance(n,ast.Assert)];assert all(v in newasserts for v in oldasserts)
assert p.read_bytes()==before;p.write_bytes(new.encode('utf-8'))
for cmd in [['ruff','check',str(p)],['ruff','format','--check',str(p)],['mypy','--follow-imports=silent','--cache-dir',str(e/'fixture-mypy'),str(p)]]:
 r=subprocess.run([str(R/'.venv/Scripts/python.exe'),'-I','-B','-m',*cmd],cwd=W,encoding='utf-8',text=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE);key='-'.join(cmd[:2]);(e/(key+'.stdout')).write_text(r.stdout,encoding='utf-8');(e/(key+'.stderr')).write_text(r.stderr,encoding='utf-8');print(key,r.returncode,r.stdout[-1400:],r.stderr[-300:],flush=True);r.check_returncode()
note=(' Actual firstchanged37+image1 on b2d5/2345GitZIP70379a TERMINAL36PASS2FAIL/log571e71a13de56887af70d96db997901d087bbc4939d29f2aa84b754cc6e9909f; '
 'nativeaarch64/sourcephysical/index/archiveheld/complete+removedtrue. AllDomain4oldcausal nowPASS, strictUID/Helper/debtshape andimageoracle pass; no full38GREEN. '
 'OnlynewCorejournal2 fail at history→check_operation_retired becausefixture left its actual context/current admitted afterdirectUNKNOWN append. Existingproduction correctly refuseslookup; no codec/Coreguard defect inferred. '
 'WHOLEtest onlynewfunction now firstasserts this exactrefusal, then usesactual guarded retire_operation(expected=realwitness), assertsbothownedpathsabsent, andperformsalloriginalUNKNOWNhistory/book/outbox/debt/noeffectassertions. '
 'Alloriginal390+newfunctionasserts retained, everyotherfunctionAST/source3 unchanged. HostRuff/format/mypy1GREEN. Failed2-onlynext; previous36notreplayed/no syntheticfresh38; nativeRootfactory/capture/RootFS12/fullgates remainOPEN.')
doc=W/'docs/HANDOFF.md';old=doc.read_bytes();ll=old.decode('utf-8').splitlines();repl=[]
for prefix in ['- **P6 genuine HUMAN account LOGOUT/REMOVE producer CURRENT','| P6 genuine HUMAN LOGOUT/REMOVE producer |']:
 i=next(i for i,v in enumerate(ll) if v.startswith(prefix));ll[i]=ll[i].rstrip(' |')+note+(' |' if prefix.startswith('|') else '');repl.append((prefix,ll[i]))
i=ll.index('## ملخص للمستخدم (Arabic summary for the user)');ll.insert(i+2,'- ROOT نجح36 فحصًا وفشل اثنان في fixture جديدة لأن سياقها بقي مفتوحًا؛ الحظر في الإنتاج صحيح. صُحح تسلسل الاختبار بإثبات الحظر ثم إنهاء السياق الحقيقي، مع حفظ كل تأكيداته. نعيد الاثنين فقط.')
assert doc.read_bytes()==old;doc.write_bytes(('\n'.join(ll)+'\n').encode('utf-8'))
subprocess.run(['git','diff','--check'],cwd=W,check=True);subprocess.run(['git','add','tests/unit/brain/test_account_operation_journal.py','docs/HANDOFF.md'],cwd=W,check=True);subprocess.run(['git','commit','-m','test: retire the actual account context before retained metadata lookup'],cwd=W,check=True);subprocess.run(['git','push','origin','codex/p6-claimed-unknown-interop'],cwd=W,check=True)
head=c(W,'git','rev-parse','HEAD');assert c(W,'git','ls-remote','origin','refs/heads/codex/p6-claimed-unknown-interop').split()[0]==head
ml=(R/'docs/HANDOFF.md').read_text(encoding='utf-8').splitlines();mr=[]
for prefix in ['- **P6 genuine HUMAN account LOGOUT/REMOVE producer CURRENT','| P6 genuine HUMAN LOGOUT/REMOVE producer |']:
 v=next(x for x in ml if x.startswith(prefix));mr.append((prefix,v.rstrip(' |')+note+' Actualfixture-onlysource '+head+'.'+(' |' if prefix.startswith('|') else '')))
h['update'](R,c(R,'git','rev-parse','HEAD'),'docs: preserve metadata native result and exact context fixture correction',mr,'- ROOT نتائج التوافق الحالية36 نجاحًا واثنان أوقفهما حظر صحيح لسياق لم يُنهه الاختبار. صُححت fixture فقط مع إبقاء الحظر وكل الأدلة، والتشغيل التالي للاثنين وحدهما؛ لا إعادة تصنيف البوابة الكاملة.')
(e/'FIXTURE_DELTA_QUALIFICATION.json').write_text(json.dumps({'source':head,'old_result':{'passed':36,'failed':2},'log_sha256':'571e71a13de56887af70d96db997901d087bbc4939d29f2aa84b754cc6e9909f','only_new_function_changed':name,'all_old_asserts_retained':True,'production_unchanged':True,'whole_test_sha256':hashlib.sha256(p.read_bytes()).hexdigest()},indent=2)+'\n',encoding='utf-8')
label='P6-CLAIMED-NOTSTARTED-FAILED2-RETIRE-20261106';subprocess.run([sys.executable,'-I','-B','-X','utf8',str(R/'.cache/continuation-20261024/freeze_committed_source.py'),str(W),label],cwd=R,check=True);archive=R/'.cache/continuation-20261024/linux-archives'/label
subprocess.run([sys.executable,'-I','-B','-X','utf8',str(R/'.cache/continuation-20261024/run_existing_tree_router.py'),str(W),str(archive),label,'tests/unit/brain/test_account_operation_journal.py::'+name],cwd=R,check=True)
