from pathlib import Path
from datetime import datetime,timezone
import hashlib,json,subprocess,os,uuid
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[3]
sha=lambda b:hashlib.sha256(b).hexdigest()
def git(*a):return subprocess.check_output(['git','-c','core.fsmonitor=false',*a],cwd=ROOT).decode().strip()
assert git('rev-parse','HEAD')==git('rev-parse','origin/main')=='586659c266d63133ecf1373b62e784654d696980'
assert not git('status','--porcelain')
fraw=(HERE/'next-risk-projection-full-gate-freeze-v1.json').read_bytes();assert sha(fraw)=='aca98a07c0644537e629a905437679d9d685c0b08c3a51a8d629a10daca75adf';f=json.loads(fraw)
for n,m in f['files'].items():assert sha((ROOT/n).read_bytes())==m['sha256'],n
redraw=(HERE/'next-risk-projection-enum-origin-known-red-v1.json').read_bytes();assert sha(redraw)=='1ff4bbc0da2556f7e215b7c7ac233a262de98a11c53d27e8945ecd05e2e0f844';red=json.loads(redraw)
assert red['featureAccepted'] is False and all(x['donor_call_count']==1 for x in red['actualDiagnostic']['attacks'])
finite=json.loads((HERE/'next-risk-projection-finite-checkpoint.json').read_bytes());expected={Path(r['path']):r['after'] for r in finite['files']}
mem=Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory');paths=[ROOT/'docs/HANDOFF.md',mem/'MEMORY.md',mem/'project_ai-trader-desktop.md']
olds=[p.read_bytes() for p in paths];assert all(sha(b)==expected[p] for p,b in zip(paths,olds,strict=True))
stamp=datetime.now(timezone.utc).isoformat();marker='ACTIVE SAME R11 enum-origin dispatch repair claim'
note=('''- '''+marker+''' '''+stamp+'''; win-naji/main/Codex01a15a21, SAME unfinished5path claim.
  Source586659c2/945aca98; authoritative R11-PAPER-RISK-PROJECTION/run0001
  GREEN23434PASS/leg, exact3collect/5fail/115skip and known6mypy. Historical
  healthy suite result is NOT finite feature acceptance: new actual enum-origin
  diagnostic run0001 RED1ff4bbc0 has KeyClass.value +ActorKind.value donor1 each
  and returned ACTIVE. Healthy actual CONFIG_ROW/version1/HUMAN control ACTIVE,
  real HTTP1 each/open transport/all945 source+runtime exact; no false actor-label
  or authentication finding claimed. Original rawGREEN/RED preserved unchanged.
  Existing Windows396PASS/Linux548PASS/oldIDs+33common+43native remain historical
  exact a700 before lateHFe819. Both prior owner/property regressions also genuine
  GREEN on e73, but do not discharge new enum donor. Oldreader102669 and pub283
  inputs/helpers remain UNEXECUTED/UNACCEPTED drafts for the superseded e73 epoch.
  CLAIM SAME repair2 existingownedpaths ONLY: src/trader/admin/ctl/virtual_account.py
  and tests/unit/ctl/test_paper_config_wiring.py; other3originalprojectionpaths unchanged.
  Cache nativecc8f4095/test7dc626a3 UNAPPLIED; API4b08a4f4/handoffa1a1479b/
  statics55ff0b51/peer ae787bb0. Source only2 existing guard-table declarations:
  named ActorKind/KeyClass ownvalueabsence plus six original ordinary dispatch slots.
  No new ownerstate/API/defaults/limits/history/fee policy or broad enum internals.
  All23native/53existingtestdefinitions and322assertions exact; appended4real-loader
  cases are UNRUN. Actual preimages e73/954 and initial staticformat/infra failures kept.
  NEXT committhis existingclaim+normalSYNC0 BEFORE applying exact2candidatebytes;
  rootadopt/preserveactual2, new945freeze/flat, actualchanged2statics/HYG;
  meaningful fresh bothOS finite proofs +owner/property/enum actual diagnostics;
  sourcecheckpoint+SYNC/new945/fullauthoritative gate run2 and reviewed readerV3,
  then bounded selected publication. Preserve rawFAILED/healthy historical epochs.
  SameRoot7/Book5/tinyU/financialCAS/match[2]<cap_ns/duplicate-first/stickyclose stay.
  FullR11/ENTRY/effective18P/FeeSource/feeage/guard/recheck/durability INCOMPLETE;
  independent same-loop posthealthygenesis signing-negative/positiveexactABA DEBT.
  Nextguard proposal76af/fieldmap4d69 DESIGNONLY/UNCLAIMED until thisprojection accepted
  and published; no invented offline origins, defaults, scalar band policy or feeasof.
  Routerdrift5 existing; no deployment/LIVE. Same checkout/main/shared Claude memory.

''').encode()
assert all(marker.encode() not in b for b in olds)
p=olds[0].index(b'\n## Now (');pos=olds[0].index(b'\n',p+1)+1;hf=olds[0][:pos]+b'\n'+note+olds[0][pos:]
line=next(x for x in hf.splitlines(keepends=True) if x.startswith(b'| P4 chunk B '));a=line.index(b'ACTIVE SAME configured-risk projection5applied+repair2');z=line.index(b' SAME R11:',a)
hf=hf.replace(line,line[:a]+b'ACTIVE SAME enum-origin repair2/Codex01a15a21: source5866 fullgate23434GREEN historicalonly, actualEnumRED1ff4 donor1+ACTIVE blocksfeature; nativecc8/test7dc CACHEONLY/UNRUN4cases; claimcommit+SYNC thenapply2/newproofs/newgateV3; fullR11/ENTRY INCOMPLETE;'+line[z:],1)
news=[hf]
for old in olds[1:]:
 p=old.index(b'CURRENT ');news.append(old[:p]+('CURRENT '+stamp+' SAME enum-origin repair; oldgateGREEN/newactualRED featureblocked.\n').encode()+note+old[p:])
backup=HERE/('enum-origin-claim-before-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ'));backup.mkdir()
def exclusive(p,b):
 with p.open('xb') as s:s.write(b);s.flush();os.fsync(s.fileno())
 assert p.read_bytes()==b
records=[]
for i,(p,b,n) in enumerate(zip(paths,olds,news,strict=True)):
 q=backup/(str(i)+'-'+p.name);exclusive(q,b);records.append({'path':str(p),'before':sha(b),'after':sha(n),'backup':str(q)})
exclusive(backup/'manifest.json',(json.dumps(records,indent=2)+'\n').encode())
assert all(p.read_bytes()==b for p,b in zip(paths,olds,strict=True))
for i,(p,old,new) in enumerate(zip(paths,olds,news,strict=True)):
 assert all(q.read_bytes()==(news[j] if j<i else olds[j]) for j,q in enumerate(paths))
 tmp=p.with_name(p.name+'.checkpoint-'+uuid.uuid4().hex+'.tmp');exclusive(tmp,new)
 assert p.read_bytes()==old;os.replace(tmp,p);assert p.read_bytes()==new
 exclusive(backup/('progress-'+str(i+1)+'.json'),(json.dumps({'completed':i+1})+'\n').encode())
receipt={'schema':'same-r11-enum-origin-repair-claim-v1','at':stamp,'head':git('rev-parse','HEAD'),'files':records,'knownRedSha256':sha(redraw),'prior945Sha256':sha(fraw),'actualSourceUnchanged':True,'featureAccepted':False,'next':'commit claim+SYNC0 then rootapply exactnativecc8/test7dc2 and new945/fresh functionalproofs/gateV3'}
exclusive(HERE/'next-risk-projection-enum-origin-repair-claim-v1.json',(json.dumps(receipt,indent=2)+'\n').encode());print(json.dumps(receipt))
