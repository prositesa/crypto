from pathlib import Path
import subprocess,runpy,json,hashlib,tomllib,ast,sys
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-claimed-unknown-interop'
p=R/'.cache/p6-full-closure/p6-account-control-H2-20261105/logout-producer/claimed-unknown-notstarted-preflight-20261106/candidate-v1';e=p.parent/'actual-integration-20261106'
pinpacket=R/'.cache/p6-full-closure/p6-safebox-vault-production-binding-20261105/image-context-operator-pin26-fa503-20261106'
h=runpy.run_path(str(R/'.cache/continuation-20261024/record_terminal_20261105.py'),run_name='helpers');c=h['checked']
assert not c(W,'git','status','--porcelain')
raw=R/'.cache/continuation-20261024/linux-archives/P6-CLAIMED-NOTSTARTED-OLD-DOMAIN-20261106/P6-CLAIMED-NOTSTARTED-OLD-DOMAIN-20261106-result.json';baseline=json.loads(raw.read_text(encoding='utf-8'));assert baseline['exit']==1 and baseline['source_archive_identity_held_before_after']
sr=W/'.cache/linux-gate/P6-CLAIMED-NOTSTARTED-OLD-DOMAIN-20261106/run-0001/summary.json';s=json.loads(sr.read_text(encoding='utf-8'));assert s['complete'] and s['router']['removed'] and s['steps']['pytest-B']['report']['outcomes']=={'failed':4}
assert all('not-started consistency' in '\n'.join(v['lines']) for v in s['steps']['pytest-B']['report']['failures'])
(e/'BASELINE_TERMINAL_QUALIFICATION.json').write_text(json.dumps({'status':'OLD_DOMAIN4_ACTUAL_REFUSAL_CONFIRMED','head':baseline['head'],'log_sha256':baseline['log_sha256'],'source_identity_held':True,'strict_removed':True,'outcomes':{'failed':4},'native_scope':'ordinaryaarch64DATAcodec, notRootfactory','official_summary_sha256':hashlib.sha256(sr.read_bytes()).hexdigest()},indent=2)+'\n',encoding='utf-8')
d=json.loads((p/'SOURCE_READY.json').read_text(encoding='utf-8'));prod=list(d['files'])[:3]
for name in prod:
 assert hashlib.sha256((W/name).read_bytes()).hexdigest()==d['originals'][name]
 assert hashlib.sha256((p/'files'/name).read_bytes()).hexdigest()==d['files'][name]
 (W/name).write_bytes((p/'files'/name).read_bytes())
image='tests/unit/deploy/test_image_context.py';pp=json.loads((pinpacket/'SOURCE_READY.json').read_text(encoding='utf-8'))
assert hashlib.sha256((W/image).read_bytes()).hexdigest()==pp['whole_original_sha256'];assert hashlib.sha256((pinpacket/'test_image_context.py').read_bytes()).hexdigest()==pp['whole_candidate_sha256'];(W/image).write_bytes((pinpacket/'test_image_context.py').read_bytes())
assert hashlib.sha256((W/prod[0]).read_bytes()).hexdigest()==pp['exact_expected_operator_sha256']
mf=W/'src/trader_safebox/data/MANIFEST.toml';before=mf.read_bytes();text=before.decode('utf-8');mo=tomllib.loads(text);changes=[]
for row in mo['file']:
 if row['path'] in d['files']:
  actual=hashlib.sha256((W/row['path']).read_bytes()).hexdigest()
  if actual==row['sha256']:continue
  assert row['kind']=='FILE';at=text.index('path = "'+row['path']+'"');end=text.find('[[file]]',at+1);end=len(text) if end<0 else end;chunk=text[at:end];old='sha256 = "'+row['sha256']+'"';assert chunk.count(old)==1
  text=text[:at]+chunk.replace(old,'sha256 = "'+actual+'"')+text[end:];changes.append({'path':row['path'],'old':row['sha256'],'new':actual})
assert len(changes)==1 and changes[0]['path']=='src/trader_safebox/attestd/account_protocol.py'
mf.write_bytes(text.encode('utf-8'));mn=tomllib.loads(text);assert len(mo['file'])==len(mn['file'])
for a,b in zip(mo['file'],mn['file'],strict=True):
 if a!=b:assert a['path']==changes[0]['path'] and {k:v for k,v in a.items() if k!='sha256'}=={k:v for k,v in b.items() if k!='sha256'}
selectors=(p/'ORDINARY_SELECTORS.txt').read_text(encoding='utf-8').splitlines();selectors=[v for v in selectors if v]
extra='tests/unit/deploy/test_image_context.py::test_account_modules_enter_exact_closed25_context_with_original_pins_and_wheels'
selectors.append(extra)
for v in selectors:
 name,fn=v.split('::');tree=ast.parse((W/name).read_text(encoding='utf-8'));assert len([n for n in tree.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==fn])==1,v
note=(' ActualoldDomain4 baseline on f047/2345GitZIPe2d9 TERMINAL4FAIL/logb7ec4e26c04ace0e73943991a96e71977c219ead83f1c4164a6032e5d408e326; '
 'allnativeaarch64Py3148 source/physical/index/archiveheld/complete+removedtrue. Exactnot-startedconsistency oldstrictmodelrefusal, no missingAPI; zeropass floor issecondaryfinding/notextratest. '
 'Reviewed3production now adopted exact Rootfa503/UID16c62/Domain123c73; allRootoperator.run/Core/helper_client/account_execution productionheld, Homeuncertaintyunchanged. '
 'OneMF existingprotocolFILEsha refreshed (test2FILErowsalreadyexact), PIN/INVAR/deps/rowcount unchanged. RootUID-supplied26-memberWHOLEimageoracle219054/pinIR342d only f789→exactfa503; all61asserts/20router/4wheels/target/strictclosedset unchanged. '
 'RootmetadataSourceIR54d638 CLOSED0, version1 semanticnegative relationACK9411; actualold37newordinary +1affectedimageoracle native next, no freshwholephase/Rootfactory/captureclaim. '
 'Old390asserts/oldnamedtestAST retained. RootFS12/protectedeligiblefactory/fullcohortgates/finalreview/verifiedMAINmerge/release remainOPEN; no retry/activation/cleanACK/debtclear/paid/LIVE/credentials.')
doc=W/'docs/HANDOFF.md';rawdoc=doc.read_bytes();ll=rawdoc.decode('utf-8').splitlines();repl=[]
for prefix in ['- **P6 genuine HUMAN account LOGOUT/REMOVE producer CURRENT','| P6 genuine HUMAN LOGOUT/REMOVE producer |']:
 i=next(i for i,v in enumerate(ll) if v.startswith(prefix));old=ll[i];old=old.replace('Codecremedy3source remainsPENDINGuntilbaseline terminal.','Codecremedy3source adopted afteractual4FAILbaseline; changednativeintegration nowPENDING.')
 ll[i]=old.rstrip(' |')+note+(' |' if prefix.startswith('|') else '');repl.append((prefix,ll[i]))
i=ll.index('## ملخص للمستخدم (Arabic summary for the user)');ll.insert(i+2,'- ROOT ثبت رفض القارئ القديم فعليًا في الحالات الأربع، ثم اعتُمد العلاج المحدد مع بصمات مطابقة ومراجعة مستقلة. نبقي النتيجة مجهولة والدَّين محجوزًا؛ يبدأ فحص العلاج والمتأثر بالصورة، لا تفويض أو إعادة تنفيذ.')
assert doc.read_bytes()==rawdoc;doc.write_bytes(('\n'.join(ll)+'\n').encode('utf-8'))
subprocess.run(['git','diff','--check'],cwd=W,check=True);subprocess.run(['git','add',*prod,image,'src/trader_safebox/data/MANIFEST.toml','docs/HANDOFF.md'],cwd=W,check=True);subprocess.run(['git','commit','-m','fix: transport claimed not-started account outcomes as held unknown metadata'],cwd=W,check=True);subprocess.run(['git','push','origin','codex/p6-claimed-unknown-interop'],cwd=W,check=True)
head=c(W,'git','rev-parse','HEAD');assert c(W,'git','ls-remote','origin','refs/heads/codex/p6-claimed-unknown-interop').split()[0]==head
# Update only the canonical current task pointers; retain every other assistant's entries.
ml=(R/'docs/HANDOFF.md').read_text(encoding='utf-8').splitlines();mr=[]
for prefix in ['- **P6 genuine HUMAN account LOGOUT/REMOVE producer CURRENT','| P6 genuine HUMAN LOGOUT/REMOVE producer |']:
 v=next(x for x in ml if x.startswith(prefix));mr.append((prefix,v.rstrip(' |')+note+' Actualmetadata branch source '+head+'.'+(' |' if prefix.startswith('|') else '')))
main=h['update'](R,c(R,'git','rev-parse','HEAD'),'docs: preserve old metadata refusal and record reviewed exact codec cohort',mr,'- ROOT فشل المصدر القديم أربع مرات لنفس قيد التوافق، والأدلة محفوظة. اعتُمدت قراءة النتيجة المجهولة فقط دون تنظيف الدَّين أو السماح بإعادة التنفيذ؛ فحص العلاج الفعلي هو الخطوة الحالية.')
(e/'ACTUAL_CODEC_ADOPTION.json').write_text(json.dumps({'head':head,'main':main,'prod_pins':{n:d['files'][n] for n in prod},'manifest_onlychanges':changes,'imageoracle':pp['whole_candidate_sha256'],'source_review':'54d638','pin_review':'342d563','selectors':selectors},indent=2)+'\n',encoding='utf-8')
label='P6-CLAIMED-NOTSTARTED-CURRENT37-IMAGE1-20261106'
subprocess.run([sys.executable,'-I','-B','-X','utf8',str(R/'.cache/continuation-20261024/freeze_committed_source.py'),str(W),label],cwd=R,check=True)
archive=R/'.cache/continuation-20261024/linux-archives'/label
subprocess.run([sys.executable,'-I','-B','-X','utf8',str(R/'.cache/continuation-20261024/run_existing_tree_router.py'),str(W),str(archive),label,*selectors],cwd=R,check=True)
