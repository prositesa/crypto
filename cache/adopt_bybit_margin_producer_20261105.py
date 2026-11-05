from pathlib import Path
import hashlib,json,subprocess,sys
root=Path('C:/Users/NSDAA/CRYPTO');tree=root/'.claude/worktrees/bybit-margin-facts';packet=root/'.cache/p6-full-closure/p5-bybit-position-margin-20261104';archive=root/'.cache/continuation-20261024/linux-archives/P5-BYBIT-MARGIN-BASELINE-cca9'
ready=json.loads((packet/'SOURCE_READY.json').read_text(encoding='utf-8'))
def report(text):return json.loads(next(l[len('LINUX-GATE-RESULT '):] for l in text.splitlines() if l.startswith('LINUX-GATE-RESULT ')))['steps']['pytest-B']['report']
x=report((archive/'P5-BYBIT-MARGIN-OLD-API23-X86/run.log').read_text(encoding='utf-8'));a=report((archive/'P5-BYBIT-MARGIN-OLD-API23-ARM.log').read_text(encoding='utf-8'))
assert x['outcomes']==a['outcomes']=={'failed':20,'passed':3}
assert {f['id'] for f in x['failures']}=={f['id'] for f in a['failures']}
xr=json.loads((archive/'P5-BYBIT-MARGIN-OLD-API23-X86/result.json').read_text(encoding='utf-8'));ar=json.loads((archive/'P5-BYBIT-MARGIN-OLD-API23-ARM-result.json').read_text(encoding='utf-8'));assert xr['source_unchanged'] and ar['source_archive_identity_held_before_after'] and xr['exit']==ar['exit']==1
assert not subprocess.check_output(['git','status','--porcelain'],cwd=tree,text=True).strip()
for name,row in ready['files'].items():
 if row['before_sha256']=='ABSENT':assert hashlib.sha256((tree/name).read_bytes()).hexdigest()==row['sha256']
 else:
  assert hashlib.sha256((tree/name).read_bytes()).hexdigest()==row['before_sha256'],name
  data=(packet/'files'/name).read_bytes();assert hashlib.sha256(data).hexdigest()==row['sha256'];(tree/name).write_bytes(data)
(packet/'causal-baseline-cca9-qualified-20261105.json').write_bytes(json.dumps({'head':xr['head'],'outcomes_each':x['outcomes'],'same20failure_ids':True,'source_identity_held':True,'x86_log':xr['log_sha256'],'ARM_log':ar['log_sha256'],'new_api_unrun':1,'phase_closed':False},indent=2).encode('utf-8'))
out=packet/'root-actual-static-20261105';out.mkdir(exist_ok=False)
files=list(ready['files']);commands=[[sys.executable,'-I','-m','ruff','check',*files],[sys.executable,'-I','-m','ruff','format','--check',*files],[sys.executable,'-I','-m','mypy','--no-incremental',*files]];checks=[]
for i,command in enumerate(commands):
 done=subprocess.run(command,cwd=tree,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,encoding='utf-8');(out/f'check-{i}.log').write_bytes(done.stdout.encode('utf-8'));checks.append({'command':command,'exit':done.returncode})
 if done.returncode:break
(out/'result.json').write_bytes(json.dumps(checks,indent=2).encode('utf-8'));green=len(checks)==3 and all(c['exit']==0 for c in checks)
result='Actualcca9 OLDsource23 cases qualified20FAIL3PASS EACH x8628466c80/ARM8741d695, same20failures/sourceheld/ZIPef81; x86 strict21findings includes20casefailures+failedstep status, NOT21productcases. AFTERcausalRED copied EXACT3 reviewedsource231 packetpins, whole152test1e71 unchanged/ALLoldtests untouched; source reviewd956CLOSED0 bounded. '+('ActualRootRuff/format8+mypy4 GREEN oncurrentbranch; NEW24 meaningfulcases next (all23functions changed+newactualAPI1), no new24PASS inferred.' if green else 'ACTUALSTATIC_FAILED_WIP: see root-actual-static-20261105/result.json; nativechecks STOP until exactstatictool failure resolved, no readiness inferred.')+' Firstgoal genuineSignedReads/accountmargin+RESTfreshpercall/WSUNKNOWNNone interim; no mode/default/cache/wallet invention. Account→position observation NOTatomic; fullpositiveWS/freshness/epoch/currentruntimebudget/genuinewallet/servicebinding/gates/merge/fullB2/full5/6 remainOPEN. ScopeP5a370/MVc3cc/FV6240/currentAM5 held. Manualsync69478 endedLOCK_BUSY onlivewatcher175264, no lock/deletionoverride; directpushes only/no mirrorcomplete claim.'
p=tree/'docs/HANDOFF.md';lines=p.read_text(encoding='utf-8').splitlines();hits=0
for i,line in enumerate(lines):
 if line.startswith('- **P5 Bybit position margin correctness B2 CLAIM'):lines[i]='- **P5 Bybit position margin correctness B2 CURRENT (Codex successor p8-gemini / win-naji; PR102DRAFT):** '+result;hits+=1
 elif line.startswith('| P5 Bybit position margin correctness B2 |'):
  c=line.split('|');c[3]=' '+result+' ';lines[i]='|'.join(c);hits+=1
 elif line.startswith('- ROOT current2026-11-05:'):lines[i]=line+' '+result;hits+=1
assert hits==3
p.write_bytes(('\n'.join(lines)+'\n').encode('utf-8'))
subprocess.run(['git','add','docs/HANDOFF.md',*files],cwd=tree,check=True);subprocess.run(['git','commit','-m','Bybit: use actual account margin facts after native causal RED' if green else 'WIP: preserve Bybit source and actual static failure before native checks'],cwd=tree,check=True)
for name,row in ready['files'].items():assert hashlib.sha256(subprocess.check_output(['git','show','HEAD:'+name],cwd=tree)).hexdigest()==row['sha256']
subprocess.run(['git','push','origin','HEAD'],cwd=tree,check=True)
head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=tree,text=True).strip();base=subprocess.check_output(['git','rev-parse','origin/main'],cwd=tree,text=True).strip();num=subprocess.check_output(['git','diff','--numstat',base,'HEAD'],cwd=tree,text=True);total=sum(int(v) for l in num.splitlines() for v in l.split('\t')[:2]);assert total<=400,total
(packet/'actual-adoption-20261105.json').write_bytes(json.dumps({'head':head,'base':base,'actual_ALLtracked':total,'candidate_source_test_pins_exact':True,'oldtests_unchanged':True,'actual_static_green':green,'native':'PENDING' if green else 'STOPPED_STATIC_FAILURE','phase_closed':False},indent=2).encode('utf-8'))
print(json.dumps({'head':head,'ALLtracked':total,'static_green':green,'native_pending':green}))
if not green:raise SystemExit(1)
