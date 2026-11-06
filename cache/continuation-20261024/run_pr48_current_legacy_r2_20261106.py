from pathlib import Path
import subprocess,runpy,json,hashlib,sys,datetime
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-attestd-runkinds';e=R/'.cache/p6-full-closure/claude-integrated-review-pr48-20261105/current-main-integration-20261106'
h=runpy.run_path(str(R/'.cache/continuation-20261024/record_terminal_20261105.py'),run_name='helpers');c=h['checked']
raw=e/'current-tools.raw.log';text=raw.read_text(encoding='utf-8');assert "invalid choice: 'tools'" in text
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
(e/'FIRST_ORCHESTRATOR_PRENATIVE_STOP.json').write_text(json.dumps({'status':'ORCHESTRATOR_PRENATIVE_STOP','exit':2,'reason':'Wrong outer CLI tools; original parser requires tool all','log_sha256':sha(raw),'source_head':'ca60f1fca7f346b32cf2b055110b5091baaff524','native_container_or_test_started':False,'dependent_pytest_started':False,'product_or_tools_failure_inferred':False},indent=2)+'\n',encoding='utf-8')
lines=(W/'docs/HANDOFF.md').read_text(encoding='utf-8').splitlines();repl=[]
note=(' First controller stopped PREnative: wrong outer CLI tools rejected by originalargparse (exit2, current-tools.raw.log preserved). '
 'No container/Tools/test actually started, dependentpytest stopped; not productRED/notnativeGREEN. Correct originalcommand is tool all. '
 'Root R2 orchestration uses fresh immutable docs-successor/freeze/labels/logs and exactsame validatedselectors/production, imageb04/sourceZIP/HEAD/index guards beforeAFTER. '
 'No test rerun; FIRST actual Tools and selected legacy nativeX86 consumers stillPENDING, originalmax6 semaphore respected.')
for prefix in ['- **P6 integrated HIGH1/HIGH2/HIGH3 CURRENT','| P6 integrated high-priority fixture regressions |']:
 old=next(x for x in lines if x.startswith(prefix));repl.append((prefix,old.rstrip(' |')+note+(' |' if prefix.startswith('|') else '')))
head=h['update'](W,c(W,'git','rev-parse','HEAD'),'docs: preserve pre-native CLI refusal and correct original tool invocation',repl,'- ROOT رفض مشغّل الفحص أمر الأدوات قبل بدء أي حاوية أو اختبار؛ حُفظت النتيجة وصُحح الأمر. لا إخفاق منتج أو إعادة اختبارات؛ أول تشغيل فعلي يبدأ بالمصدر المجمّد نفسه منطقيًا.')
h['update'](R,c(R,'git','rev-parse','HEAD'),'docs: record pre-native orchestration correction for current phase six',[(p,v.rstrip(' |')+' Actual R2 claim '+head+'.'+(' |' if p.startswith('|') else '')) for p,v in repl],'- ROOT صُحح أمر تشغيل فحص الأدوات بعد رفضه قبل التنفيذ. لم تبدأ اختبارات أو يتغيّر مصدر المنتج؛ التحقق الحالي يستأنف بالواجهة الرسمية للمشغّل.')
target=e/'current-legacy-freeze-r2-cli';subprocess.run([sys.executable,'-I','-B','-X','utf8',str(R/'.cache/p6-full-closure/frozen_native.py'),'freeze',str(W),str(target)],cwd=R,check=True)
m=json.loads((target/'manifest.json').read_text(encoding='utf-8'));assert m['head']==head;source=target/'source'
selectors=json.loads((e/'LEGACY_CURRENT_SELECTORS.json').read_text(encoding='utf-8'))['selectors']
def identity():
 bad=[n for n,v in m['files'].items() if not(source/n).is_file() or sha(source/n)!=v]
 if sha(target/'frozen.zip')!=m['archive_sha256']:bad.append('ZIP')
 if c(W,'git','rev-parse','HEAD')!=head:bad.append('HEAD')
 if c(W,'git','status','--porcelain'):bad.append('WORKTREE')
 return bad
before=identity();assert not before;index=c(W,'git','ls-files','--stage')
image_before=c(R,'docker','image','inspect','trader-linux-test:c4c2f8cdce5c','--format','{{.Id}}');assert image_before=='sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba'
label='P6-CURRENT-LEGACY-TOOLS-R2-20261106';log=e/'current-tools-r2.raw.log';assert not log.exists()
command=[sys.executable,'-I','-B',str(source/'scripts/linux_gate.py'),'tool','all','--label',label]
pre={'state':'ACTUAL_TOOLS_RUNNING_OR_SLOT_QUEUED','head':head,'file_count':m['file_count'],'archive_sha256':m['archive_sha256'],'image_before':image_before,'before':before,'argv':command,'started_utc':datetime.datetime.now(datetime.UTC).isoformat()};(e/'R2_CONTROLLER.json').write_text(json.dumps(pre,indent=2)+'\n',encoding='utf-8');print('ACTUAL_TOOL_ALL',head,m['file_count'],flush=True)
with log.open('w',encoding='utf-8',newline='\n') as f: result=subprocess.run(command,cwd=source,stdout=f,stderr=subprocess.STDOUT)
after=identity();image_after=c(R,'docker','image','inspect','trader-linux-test:c4c2f8cdce5c','--format','{{.Id}}');index_held=c(W,'git','ls-files','--stage')==index
runs=sorted((source/'.cache/linux-gate'/label).glob('run-*/summary.json'));summary=json.loads(runs[-1].read_text(encoding='utf-8')) if runs else {}
qualified=(result.returncode==0 and not after and index_held and image_before==image_after and summary.get('verdict')=='GREEN' and summary.get('machine')=='x86_64' and summary.get('python')=='3.14.8' and summary['steps']['snapshot']['files']==m['file_count'] and summary['steps']['snapshot']['skipped']==0)
record={**pre,'exit':result.returncode,'after':after,'image_after':image_after,'index_held':index_held,'summary':summary,'log_sha256':sha(log),'qualified_tools':qualified};(e/'CURRENT_TOOLS_R2_TERMINAL.json').write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8');print('TOOLS_R2_TERMINAL',qualified,record['log_sha256'],flush=True)
result.check_returncode();assert qualified
subprocess.run([sys.executable,'-I','-B','-X','utf8',str(R/'.cache/p6-full-closure/frozen_native.py'),'pytest',str(target),'P6-CURRENT-LEGACY-CONSUMERS-R2-X86','A',*selectors],cwd=R,check=True)
assert not identity() and c(W,'git','ls-files','--stage')==index
