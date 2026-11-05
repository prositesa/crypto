from pathlib import Path
import subprocess,json,hashlib
root=Path('C:/Users/NSDAA/CRYPTO');tree=root/'.claude/worktrees/stream-delivery-lifetime';archive=root/'.cache/continuation-20261024/linux-archives/P5-STREAM-LIFETIME-f9c92';label='P5-STREAM-LIFETIME-NEW9-OLD3-ARM';r=json.loads((archive/(label+'-result.json')).read_text(encoding='utf-8'));assert r['exit']==0 and r['source_archive_identity_held_before_after']
receipt=tree/'.cache/linux-gate'/label/'run-0001';summary=json.loads((receipt/'summary.json').read_text(encoding='utf-8'));assert summary['verdict']=='GREEN' and summary['router']['removed'] and summary['steps']['pytest-B']['report']['outcomes']=={'passed':97}
out=root/'.cache/p6-full-closure/p5-bybit-position-margin-20261104/lifecycle-delivery-v2-successor-20261105/native-current-ARM-f9c92';out.mkdir(exist_ok=False)
for name in ['summary.json','router-pytest-B.log']:(out/name).write_bytes((receipt/name).read_bytes())
def git(*args):return subprocess.check_output(['git',*args],cwd=tree)
assert git('status','--porcelain')==b'';assert git('rev-parse','HEAD').decode().strip()=='f9c92b4781a26ba055c5d6d949be39d823d4a5f9'
main=subprocess.check_output(['git','rev-parse','HEAD'],cwd=root,text=True).strip();assert git('rev-parse','origin/main').decode().strip()==main
merge=subprocess.run(['git','merge','--no-ff','--no-commit',main],cwd=tree,capture_output=True);(out/'merge-attempt.json').write_bytes(json.dumps({'main':main,'exit':merge.returncode,'stdout':merge.stdout.decode('utf-8'),'stderr':merge.stderr.decode('utf-8')},indent=2).encode('utf-8'));assert merge.returncode in [0,1]
conflicts=git('diff','--name-only','--diff-filter=U').decode().splitlines();assert set(conflicts)<={'docs/HANDOFF.md','docs/spec/readme-answers.md'}
for name in conflicts:
 for stage in [1,2,3]:
  p=out/f'merge-stage-{stage}'/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(git('show',f':{stage}:{name}'))
 (tree/name).write_bytes((root/name).read_bytes())
ready=json.loads((root/'.cache/p6-full-closure/p5-bybit-position-margin-20261104/lifecycle-delivery-v2-successor-20261105/SOURCE_READY.json').read_text(encoding='utf-8'))
for name,row in ready['pins'].items():assert hashlib.sha256((tree/name).read_bytes()).hexdigest()==row['candidate_sha256']
result='PR103 actualf9c92 FIRSTARM4files97PASS973495b8 =new9+old88/3venuefiles, source2046ZIPc91da7/pre-postidentityheld/strictremovedtrue; canonicalreceipt native-current-ARM-f9c92. RootARMfirst disposition avoidsotherDockerjobs whileUID59205; x86same97scope remainsUNRUN/currentfullgatepending. Ordinarycurrentmain coordinationintegration preservesALL3sourcepins23b147/d8466/6b644 andoriginal3AST/static; source381+coord6 dated387 beforefinalmeasurement. Review3a1e9926 CLOSEDbounded0, nativeactualsource supplement/finalbatchreview remains. SourcecontainsoldmainBybitdecoder/fixtures: futureB2integration mustqualifychangedBybitinputs; no positiveaccountfactory/6000Clock/wallet/runtime/full5/6 claim. DRAFT/noautoqueue untilcurrentgates/source/deps/size/verifiedmerge.'
def update(target,do_commit=True):
 p=target/'docs/HANDOFF.md';raw=p.read_bytes();lines=raw.decode('utf-8').splitlines();hits=0
 for i,line in enumerate(lines):
  if line.startswith('- **P5 private-stream lifecycle revision '):lines[i]='- **P5 private-stream lifecycle revision CURRENT (Rootp8 / win-naji; PR103DRAFT):** '+result;hits+=1
  elif line.startswith('| P5 private-stream lifecycle revision |'):
   c=line.split('|');c[3]=' '+result+' ';lines[i]='|'.join(c);hits+=1
  elif line.startswith('- ROOT current2026-11-05:'):
   line=line.replace('PR94 مراجعته مغلقة بلا ملاحظات وفحص بنيته على الراوتر50404 يعمل','PR94 مراجعته مغلقة بلا ملاحظات وبنيته1386 ناجحة على الراوتر').replace('PR103 إصلاح عمر بيانات البث منشور كمسودة387 سطرًا، ينتظر native','PR103 إصلاح عمر بيانات البث اجتاز97 على الراوتر، وينتظر x86 والبوابة الكاملة');lines[i]=line+' '+result;hits+=1
  elif line.startswith('- **ROOT priority merge queue CURRENT'):
   lines[i]=line.replace('currentnativearchitecture50404 RUNNING','currentnativearchitecture1386PASS63bff').replace('PR103lifecycle387Draft/nativeUNRUN prerequisiteonly','PR103lifecycle387Draft/nativeARM97PASS9734/x86UNRUN prerequisiteonly')
 assert hits==3,hits;assert p.read_bytes()==raw;p.write_bytes(('\n'.join(lines)+'\n').encode('utf-8'))
 if do_commit:
  for args in [['git','add','docs/HANDOFF.md','docs/spec/readme-answers.md'],['git','commit','-m','merge: qualify current stream lifetime source with actual native result'],['git','push','origin','HEAD']]:subprocess.run(args,cwd=target,check=True)
update(tree)
head=git('rev-parse','HEAD').decode().strip();delta=git('diff','--name-only','f9c92b4781a26ba055c5d6d949be39d823d4a5f9',head).decode().splitlines();assert set(delta)<={'docs/HANDOFF.md','docs/spec/readme-answers.md'}
num=git('diff','--numstat',main,head).decode();total=sum(int(v) for line in num.splitlines() for v in line.split('\t')[:2]);assert total<=400,total
(out/'source-and-current-main-proof.json').write_bytes(json.dumps({'head':head,'native_source':'f9c92b4781a26ba055c5d6d949be39d823d4a5f9','merged_main':main,'only_coord_delta':delta,'source3_exact':True,'native_passed':97,'log':r['log_sha256'],'all_tracked':total,'numstat':num,'x86':'UNRUN','fullgate':'PENDING','phase_closed':False},indent=2).encode('utf-8'))
update(root);print(json.dumps({'head':head,'ALLtracked':total,'ARM':97,'x86':'UNRUN'}))
