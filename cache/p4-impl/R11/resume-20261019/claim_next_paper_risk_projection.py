from pathlib import Path
from datetime import datetime,timezone
import hashlib,json,subprocess
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[3]
sha=lambda b:hashlib.sha256(b).hexdigest()
def git(*a):return subprocess.check_output(['git','-c','core.fsmonitor=false',*a],cwd=ROOT).decode().strip()
assert git('rev-parse','HEAD')==git('rev-parse','origin/main')=='4c3a1340b09af438ca7ed90cc5b7737766a8d4f1'
assert git('status','--porcelain')==''
freeze=json.loads((HERE/'paper-config-dispatch-full-gate-freeze.json').read_bytes());assert len(freeze['files'])==945
for name,pin in freeze['files'].items():
 if name!='docs/HANDOFF.md':assert sha((ROOT/name).read_bytes())==pin['sha256'],name
proofs=[];unique=set()
for part,count in [('a',64),('b',61),('c',48)]:
 p=HERE/f'paper-config-final-publication-part-{part}-proof-v1.json';raw=p.read_bytes();d=json.loads(raw)
 assert d['allExact'] and d['error'] is None and len(d['objects'])==count
 assert d['referenceHeads']['main']==git('rev-parse','HEAD')
 for row in d['objects']:
  assert row['exact'] and row['localUnchanged'];assert sha(Path(row['input']['localPath']).read_bytes())==row['localAfter']['sha256']
  unique.add((row['input']['referenceKind'],row['input']['gitPath']))
 proofs.append({'part':part,'count':count,'sha256':sha(raw)})
assert len(unique)==171
araw=(HERE/'paper-config-dispatch-fullgate-acceptance-v4.json').read_bytes();assert sha(araw)=='761f5be1d7632881a52c27417ad4f76760737afda96b86d91473107882cb52ec'
assert json.loads(araw)['featureAccepted']
marker='ACTIVE SAME R11 next configured-risk projection claim'
stamp=datetime.now(timezone.utc).isoformat()
claimed=('src/trader_domain/paper_config.py','src/trader/risk/paper_config.py','src/trader/admin/ctl/virtual_account.py','tests/unit/risk/test_paper_config_source.py','tests/unit/ctl/test_paper_config_wiring.py')
note=f'''- {marker} {stamp}; win-naji/main/Codex01a15a21 successor SAME unfinished R11.
  Prior finite owner-dispatch configured-model custody ACCEPTED: fullgate8d36ea75
  R11-PAPER-CONFIG-CUSTODY/run0002 GREEN23358PASS/leg exactknownledger,
  Windows363/Linux472 and actualHTTP healthyACTIVE/attackREJECTED/fake0.
  Final reader e269f820 acceptance761f5be1 current945exact at8d; lateHF-only commit4c3a1340.
  NormalSYNC0 then bounded selected publication A64/B61/C48 ALLexact (173checks,
  171unique files) at originmain4c3a1340/originstate94e65652; source8, HANDOFF,
  SAME2memory and selected raw failed/accepted evidence preserved. No blanket
  ignored-cache publication claim; original REDs/history and epoch amendments retained.
  NOW claim SAME next5paths before any productwrite: domainpaper_config.py,
  riskpaper_config.py, native admin/ctl/virtual_account.py, common risk source test,
  native wiring test. No new lane/branch/worktree/memory; only this Codex session writes.
  Proposalv4 dcc47144/design58ffe5c7 +cached amendmenta205415f adopted DESIGNONLY.
  Five candidates/cache statics and final root actual-adoption review still pending;
  commit this claim+normalSYNC0 BEFORE copying any candidate into these actual paths.
  Next: rootreview final5/API/static receipts, apply exactcandidatebytes with old5
  preimages+new945freeze, canonical statics/HYG, meaningful Windows/Linux proofs,
  authoritative gate and exact readback/publication. Do not reuse prior runtime
  proofs for changed source. Existing completed checks remain saved, not repeated.
  Scope: neutral required PaperRiskSelection, actual original configured limits/method,
  eight controls and typed row origins; sameSettings/seed/genesis/fee pairing.
  No new defaults/limit changes; method3s differs from exec5s. Historical copies
  use private held-original raw structural detach of owned validated evidence;
  initial copies still validate OFFLOCK. Explicit named _Limits dispatch fenced.
  SameRoot7/Book5, tiny finalU/financialCAS/ns cap/duplicate-first/stickyclose retained.
  FullR11/ENTRY/effective18P/FeeSource/feeage/guard/recheck/durability INCOMPLETE;
  same-loop signing-negative afterhealthygenesis and genuinepositiveABA stillDEBT.
  Routerdrift5 existing; no deploy/LIVE. Exact next step: finalcandidate rootreview.

'''
backup=HERE/('paper-config-next-risk-claim-before-'+stamp.replace(':','').replace('.',''));backup.mkdir();records=[]
def write(p,new,old):
 assert p.read_bytes()==old,'concurrent shared update';(backup/(('memory-' if p.parent.name=='memory' else '')+p.name)).write_bytes(old)
 assert p.read_bytes()==old,'concurrent update beforewrite';p.write_bytes(new);records.append({'path':str(p),'before':sha(old),'after':sha(new)})
p=ROOT/'docs/HANDOFF.md';old=p.read_bytes();assert marker.encode() not in old
anchor=b'- ACTIVE SAME R11 repaired-dispatch full-gate acceptance checkpoint ';assert old.count(anchor)==1;pos=old.index(anchor);new=old[:pos]+note.encode()+old[pos:]
line=next(row for row in new.splitlines() if row.startswith(b'| P4 chunk B '));start=line.index(b'FINITE owner-dispatch custody ACCEPTED:');end=line.index(b' SAME R11:',start)
new=new.replace(line[start:end],b'ACTIVE SAME configured-risk projection5claimedpaths/Codex01a15a21: prior finitecustody ACCEPTED gate23358/leg+selected171files exact; final5candidate rootreview/APPLY pending afterclaimcommit+SYNC; fullR11/ENTRY incomplete;',1);write(p,new,old)
mem=Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory')
for name in ('MEMORY.md','project_ai-trader-desktop.md'):
 p=mem/name;old=p.read_bytes();assert marker.encode() not in old;pos=old.index(b'CURRENT ')
 write(p,old[:pos]+f'CURRENT {stamp} SAME next riskprojection5path claim; priorfinite accepted/published.'.encode()+bytes([10])+note.encode()+old[pos:],old)
receipt={'schema':'same-r11-next-risk-projection-claim-v1','at':stamp,'machine':'win-naji','assistant_session':'Codex01a15a21','headBeforeClaim':git('rev-parse','HEAD'),'claimedPaths':claimed,'files':records,'selectedPublication':proofs,'uniquePublishedFiles':171,'source944Unchanged':True,'actualNextCandidatesApplied':False,'next':'commitHF+normalSYNC0, finalrootreview/adoption BEFORE product5writes'}
with (HERE/'paper-config-next-risk-projection-claim.json').open('x',encoding='utf8') as s:json.dump(receipt,s,indent=2);s.write(chr(10))
print(json.dumps(receipt))
