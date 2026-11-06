from pathlib import Path
import subprocess,runpy,json,hashlib,re,tomllib,ast,sys
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-claimed-unknown-interop'
packet=R/'.cache/p6-full-closure/p6-account-control-H2-20261105/logout-producer/claimed-unknown-notstarted-preflight-20261106/candidate-v1'
e=packet.parent/'actual-integration-20261106';e.mkdir(exist_ok=True)
h=runpy.run_path(str(R/'.cache/continuation-20261024/record_terminal_20261105.py'),run_name='helpers');c=h['checked']
assert not W.exists();assert not c(R,'git','branch','--list','codex/p6-claimed-unknown-interop')
base='1f5be5b6b77b94aeb0dcfe52df4c94b8703fa30a'
subprocess.run(['git','worktree','add','-b','codex/p6-claimed-unknown-interop',str(W),base],cwd=R,check=True)
doc=R/'docs/HANDOFF.md';current=doc.read_bytes();(W/'docs/HANDOFF.md').write_bytes(current)
lines=current.decode('utf-8').splitlines();own=(' Actual reviewbranch codex/p6-claimed-unknown-interop from PR48 exact1f5; Root successor owns current integration, sourceauthorp6/independentRootIR54d638. '
 'Branch claim recorded BEFORE source. Native oldDomain4 baseline first, with all3production files original; tests-only5WHOLE +onlyaffectedMF FILEhashes, no missingAPI/factory/Rootauth claims. '
 'Source/physical/index/ZIP beforeAFTER and originalstrictcleanup required. Parent PR48currentgate untouched; targetreviewassembly notMAIN; imageoracle conditional suppliedbyUIDowner, not edited concurrently.')
for prefix in ['- **P6 genuine HUMAN account LOGOUT/REMOVE producer CURRENT','| P6 genuine HUMAN LOGOUT/REMOVE producer |']:
 i=next(i for i,v in enumerate(lines) if v.startswith(prefix));lines[i]=lines[i].rstrip(' |')+own+(' |' if prefix.startswith('|') else '')
i=lines.index('## ملخص للمستخدم (Arabic summary for the user)');lines.insert(i+2,'- ROOT بدأ فرع مراجعة محدد لتمثيل النتيجة المجهولة، قبل تغيير مصدر الإنتاج؛ الفحص الأول يثبت رفض القارئ القديم للحالات المعروفة. فرع٦ وفحوصه الجارية لم يتغيرا.')
(W/'docs/HANDOFF.md').write_bytes(('\n'.join(lines)+'\n').encode('utf-8'))
subprocess.run(['git','add','docs/HANDOFF.md'],cwd=W,check=True);subprocess.run(['git','commit','-m','docs: claim actual negative account metadata integration'],cwd=W,check=True);subprocess.run(['git','push','-u','origin','codex/p6-claimed-unknown-interop'],cwd=W,check=True)
claim=c(W,'git','rev-parse','HEAD');assert c(W,'git','ls-remote','origin','refs/heads/codex/p6-claimed-unknown-interop').split()[0]==claim
d=json.loads((packet/'SOURCE_READY.json').read_text(encoding='utf-8'));testfiles=[n for n in d['files'] if n.startswith('tests/')]
for n in d['originals']:
 assert hashlib.sha256((W/n).read_bytes()).hexdigest()==d['originals'][n],n
for n in testfiles:
 assert hashlib.sha256((packet/'files'/n).read_bytes()).hexdigest()==d['files'][n];(W/n).write_bytes((packet/'files'/n).read_bytes())
mf=W/'src/trader_safebox/data/MANIFEST.toml';oldmf=mf.read_bytes();(e/'BASELINE_MANIFEST_BEFORE.toml').write_bytes(oldmf);text=oldmf.decode('utf-8');mo=tomllib.loads(text);changed=[]
for row in mo['file']:
 if row['path'] in testfiles:
  assert row['kind']=='FILE',row
  pin=hashlib.sha256((W/row['path']).read_bytes()).hexdigest()
  needle='path = "'+row['path']+'"';at=text.index(needle);end=text.find('[[file]]',at+len(needle));end=len(text) if end<0 else end;chunk=text[at:end];oldhash='sha256 = "'+row['sha256']+'"';assert chunk.count(oldhash)==1
  text=text[:at]+chunk.replace(oldhash,'sha256 = "'+pin+'"')+text[end:];changed.append({'path':row['path'],'old':row['sha256'],'new':pin})
mf.write_bytes(text.encode('utf-8'));mn=tomllib.loads(text)
assert len(mn['file'])==len(mo['file'])
for a,b in zip(mo['file'],mn['file'],strict=True):
 if a!=b:assert a['path'] in testfiles and {k:v for k,v in a.items() if k!='sha256'}=={k:v for k,v in b.items() if k!='sha256'}
for n in list(d['files'])[:3]:assert hashlib.sha256((W/n).read_bytes()).hexdigest()==d['originals'][n]
selector='tests/unit/brain/test_account_operation_wire.py::test_claimed_not_started_is_only_unknown_metadata'
tree=ast.parse((W/selector.split('::')[0]).read_text(encoding='utf-8'));fn=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name==selector.split('::')[1]);params=[]
for n in fn.decorator_list:
 if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr=='parametrize':params.append([ast.literal_eval(a) for a in n.args[:2]])
assert len(params)==2 and {p[0] for p in params}=={'purpose','reason'} and all(len(p[1])==2 for p in params)
(e/'BASELINE_PREFLIGHT.json').write_text(json.dumps({'claim_head':claim,'base':base,'prod3_original_exact':True,'testfiles':testfiles,'manifest_FILE_hash_changes_only':changed,'selector':selector,'literal_params':params,'expected_cases_from_literal_AST':4,'Root_native_factory':False},indent=2)+'\n',encoding='utf-8')
doc=W/'docs/HANDOFF.md';old=doc.read_bytes();ll=old.decode('utf-8').splitlines();note=(' Actual tests-only stage adopts5WHOLE reviewedtestfiles; alloriginal390Assert AST andoldnamednodes retained. '+str(len(changed))+' MF existingFILEsha only updated for testsource, all3production stilloriginald9fb/3dba/eed3. '
 'FIRST exactoldDomainpositive4 (purpose2×reason2) usespublicexistingAccountOperationResultV1; expectsrealstrictoldrelationrefusal, no AttributeError/newAPI/Rootfactory proof. '
 'Originalrouter-pytest executesordinaryUID1000/aarch64 only, nosecret/CLI/network. Codecremedy3source remainsPENDINGuntilbaseline terminal.')
for prefix in ['- **P6 genuine HUMAN account LOGOUT/REMOVE producer CURRENT','| P6 genuine HUMAN LOGOUT/REMOVE producer |']:
 i=next(i for i,v in enumerate(ll) if v.startswith(prefix));ll[i]=ll[i].rstrip(' |')+note+(' |' if prefix.startswith('|') else '')
i=ll.index('## ملخص للمستخدم (Arabic summary for the user)');ll.insert(i+2,'- ROOT حُفظت اختبارات التوافق الجديدة وحدها وبصماتها، ومصدر الإنتاج القديم ما زال كما هو. نثبت رفضه الفعلي للحالات الأربع قبل اعتماد العلاج؛ لا موافقة أو تنفيذ يُمنح من هذه البيانات.')
assert doc.read_bytes()==old;doc.write_bytes(('\n'.join(ll)+'\n').encode('utf-8'))
subprocess.run(['git','diff','--check'],cwd=W,check=True);subprocess.run(['git','add',*testfiles,'src/trader_safebox/data/MANIFEST.toml','docs/HANDOFF.md'],cwd=W,check=True);subprocess.run(['git','commit','-m','test: expose old claimed-not-started metadata refusal on the public codec'],cwd=W,check=True);subprocess.run(['git','push','origin','codex/p6-claimed-unknown-interop'],cwd=W,check=True)
head=c(W,'git','rev-parse','HEAD');assert c(W,'git','ls-remote','origin','refs/heads/codex/p6-claimed-unknown-interop').split()[0]==head
(e/'BASELINE_SOURCE_RECORD.json').write_text(json.dumps({'head':head,'branch_claim':claim,'base':base,'production_old_exact':True},indent=2)+'\n',encoding='utf-8')
label='P6-CLAIMED-NOTSTARTED-OLD-DOMAIN-20261106'
subprocess.run([sys.executable,'-I','-B','-X','utf8',str(R/'.cache/continuation-20261024/freeze_committed_source.py'),str(W),label],cwd=R,check=True)
archive=R/'.cache/continuation-20261024/linux-archives'/label
subprocess.run([sys.executable,'-I','-B','-X','utf8',str(R/'.cache/continuation-20261024/run_existing_tree_router.py'),str(W),str(archive),label,selector],cwd=R,check=True)
