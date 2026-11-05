from pathlib import Path
import json,hashlib,subprocess
root=Path('C:/Users/NSDAA/CRYPTO');tree=root/'.claude/worktrees/bybit-margin-facts';archive=root/'.cache/continuation-20261024/linux-archives/P5-BYBIT-MARGIN-ARCH-77c9';label='P5-BYBIT-MARGIN-ARCH11-ARM'
r=json.loads((archive/(label+'-result.json')).read_text(encoding='utf-8'));assert r['exit']==0 and r['source_archive_identity_held_before_after'];assert r['log_sha256']=='d6f21a435cb5ce2502392bc3eebd8cb3df9fe865c0758dbfc98cbb89679c9639'
receipt=tree/'.cache/linux-gate'/label/'run-0001';summary=json.loads((receipt/'summary.json').read_text(encoding='utf-8'));assert summary['verdict']=='GREEN' and summary['findings']==[]
out=root/'.cache/p6-full-closure/p5-bybit-position-margin-20261104/native-architecture-77c9';out.mkdir(exist_ok=False)
pins={}
for name in ['summary.json','router-pytest-B.log']:
 raw=(receipt/name).read_bytes();(out/name).write_bytes(raw);pins[name]=hashlib.sha256(raw).hexdigest()
(out/'receipt-pins.json').write_bytes(json.dumps({'head':r['head'],'pins':pins,'outer_source_identity':True,'phase_closed':False},indent=2).encode('utf-8'))
result='Current77c9 architecture11literalfiles ARM1386PASS d6f21a43/source2046ZIP36da6/sourceheldbefore-after/strictGREEN; receiptcanonicalnative-architecture-77c9. Production3/new152/oldfixtures exactf242 (onlyHANDOFFdelta). Original24PASS EACH8946/1eb6, old6ARM196PASSa5b1; oldx86194P2F673b thenONLYcorrected2PASS9ef6, no fresh196x86. Scopedstatic/IRc9b currentinputs held; old20FAIL3PASS EACHbaseline and formatting/consolefailures preserved. Firstproducer scopedgoal only, positiveWS/SIpeeraccountbinding/runtime/openers/genuinewallet/currentfullgate/integratedreview/finalsize/verifiedmerge/fullB2/full5/6 OPEN. DockerexclusiveUID59205 continues; no otherDockerchecks.'
for target in [tree,root]:
 assert subprocess.check_output(['git','status','--porcelain'],cwd=target)==b''
 p=target/'docs/HANDOFF.md';raw=p.read_bytes();lines=raw.decode('utf-8').splitlines();hits=0
 for i,line in enumerate(lines):
  if line.startswith('- **P5 Bybit position margin correctness B2 '):lines[i]='- **P5 Bybit position margin correctness B2 CURRENT (Codex successor / win-naji; PR102DRAFT):** '+result;hits+=1
  elif line.startswith('| P5 Bybit position margin correctness B2 |'):
   c=line.split('|');c[3]=' '+result+' ';lines[i]='|'.join(c);hits+=1
  elif line.startswith('- ROOT current2026-11-05:'):lines[i]=line+' '+result;hits+=1
 assert hits==3,hits;assert p.read_bytes()==raw
 p.write_bytes(('\n'.join(lines)+'\n').encode('utf-8'))
 for args in [['git','add','docs/HANDOFF.md'],['git','commit','-m','docs: record current Bybit native architecture acceptance and remaining runtime debt'],['git','push','origin','HEAD']]:subprocess.run(args,cwd=target,check=True)
print(json.dumps({'native_architecture_passed':1386,'log':r['log_sha256'],'phase_closed':False}))
