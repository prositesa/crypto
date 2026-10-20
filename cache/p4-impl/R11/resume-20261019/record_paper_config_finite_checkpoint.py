"""Record actual finite custody evidence in the existing handoff and SAME two notes."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib,json,subprocess
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[3]
sha=lambda b:hashlib.sha256(b).hexdigest()
def git(*args):return subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=ROOT).decode().strip()
assert git('rev-parse','HEAD')==git('rev-parse','origin/main')=='f080700c2e38834b60a6c24805c1f75776023745'
freeze=json.loads((HERE/'paper-config-actual-freeze.json').read_bytes())
canonical=json.loads((HERE/'paper-config-canonical945.json').read_bytes());assert len(canonical)==945
for name,digest in canonical.items():assert sha((ROOT/name).read_bytes())==digest,name
owned=set(freeze['owned8']);assert len(owned)==8
changed=set(git('diff','--name-only').splitlines())|set(git('ls-files','--others','--exclude-standard').splitlines());assert changed==owned,sorted(changed)
evidence_raw=(HERE/'paper-config-root-finite-runtime-evidence.json').read_bytes();assert sha(evidence_raw)=='18ef34b217dbccbf5b38a6ca9b7d3e2501cb55f7a8850e9f38cd382582ea2b24'
evidence=json.loads(evidence_raw);assert evidence['all945BeforeAfterCurrentExact'] and evidence['windows']['passed']==363 and evidence['linux']['passed']==430 and evidence['linux']['gateVerdict']=='GREEN'
assert json.loads((HERE/'paper-config-finite-windows-first-result.json').read_bytes())['exit']==0
assert json.loads((HERE/'paper-config-finite-linux-second-result.json').read_bytes())['exit']==0
stamp=datetime.now(timezone.utc).isoformat();marker='ACTIVE SAME R11 paper-config finite checkpoint'
note=f'''- {marker} {stamp}; win-naji/main/Codex01a15a21.
  ACTUAL5source/3test implementation after claim f080700c+normalSYNC0+rootadoption.
  Windows363PASS/1exact known Proactor DESELECT; authoritative
  R11-PAPER-CONFIG-FOCUSED/run-0002 Linux430PASS/noFAIL/ERROR/SKIP/DESELECT.
  Exact363shared+30newnative+31oldnative+5architecture+1Windowsdebt=430.
  New common21 +native30 actualcases; original oldnative10functions/31cases PASS.
  Root finite evidence18ef34b2 proves all945canonical before/after/current EXACT
  BEFORE this late HF/SAME2 bookkeeping;937protected oldinputs and54 otherold
  functionbytes/whole2normalizedAST exact. Actual37/45source origins+6/7aux;
  both actualHypothesis100/random/database enabled, no invented500/profile claim.
  APIv5 ca5ec05b/sourcefreeze792e9670/canonicala7e25248/rootreviewc784c7f6.
  SameRoot7/Book5; required configchild onlyOwnedVirtual. Native owns actual
  rawcopy/build_settings/bundle/probe/privategenesis and exactoriginal binding.
  Distinctmaker/taker defaults/selected/history origins; actor labels are metadata.
  Local activation has actual finalM0/U/M1+selectedoffset, independent signing
  guard/exactns cap and wholeRootCAS; exchange fee observation remainsNone.
  No mutable native seal/globalstatement/importbarecall: pure immutable canonical
  composition plus private original11loadrefs/3sealrefs/rowfield cutset snapshot.
  Heavycopies/validator OFFLOCK; finalcutset beforeU, pinned tiny shells afterU.
  Duplicate-first historical recovery, stickyclose/reloadunsupported, no time
  reads for capture/close/reload; currentfinancial coordinate fromSAMEroot.
  HistoricalACTIVE survives real later clock/financial publications.
  All8 Ruff/format/mypy PASS and whole-sourceHYG PASS. First27type errors and
  genuine firstHYG-1/HYG-3 findings retained; minimal repairs, no ledger/limit relaxations.
  FirstLinuxrun1 INFRA/RED: supplementary option misselected /src pytestroot;
  no acceptedcases/report. Originalraw retained; v2explicit/workroot/config
  and equals custom options fixed HARNESS ONLY, source945 unchanged.
  Real clonedseal/moduleconstant/shortenedtable+descriptor source attacks refused.
  Runtime readers and XML/phases/imports exact; rawreadbacks in
  paper-config-windows-readback-v1 and paper-config-linux-readback-v2.
  NEXT committhis finitecheckpoint+normalSYNC, freeze current945 atthatcommit,
  run authoritative full gate --label R11-PAPER-CONFIG-CUSTODY. Fullgate pending;
  this is NOT fullR11 or phase acceptance. Keep initial posthealthygenesis
  independent signing-negative SAMEloop +genuine positiveABA as coverageDEBT;
  dedicated loadclock/producer/validator recordfield cases not separately run.
  Then exact selected evidence/SAME2 publication proof and SAME R11 original
  effectiveconfig/guard/full-source integration after new claim. No FeeSource
  bridge/current fee age/effective18P/ENTRY/routerdeploy/newLIVE grant.
  QualityUTC/limits/method/guard/lifecycle/preludes/compiler/mandatoryENTRY/
  recheck/durability/fullR11gate+mutations remain INCOMPLETE.

'''
backup=HERE/('paper-config-finite-checkpoint-before-'+stamp.replace(':','').replace('.',''));backup.mkdir()
records=[]
def write(p,data,expected):
 assert p.is_file() and p.read_bytes()==expected,'concurrent shared update'
 (backup/(('memory-' if p.parent.name=='memory' else '')+p.name)).write_bytes(expected)
 assert p.read_bytes()==expected,'concurrent shared update beforewrite'
 p.write_bytes(data);records.append({'path':str(p),'before':sha(expected),'after':sha(data)})
p=ROOT/'docs/HANDOFF.md';old=p.read_bytes();assert marker.encode() not in old
anchor=b'- ACTIVE SAME R11 paper-config custody claim ';assert old.count(anchor)==1
pos=old.index(anchor);new=old[:pos]+note.encode()+old[pos:]
phrase=b'ACTIVE SAME R11 five-source/two-new+one-existing-test native paper-config custody claim, API7aaecb73; claim/sync/rootadopt before edits;'
assert new.count(phrase)==1
new=new.replace(phrase,b'ACTUAL native configured-model custody5source/3tests finiteWindows363PASS/Linux430PASS,945exact/APIv5; full R11-PAPER-CONFIG-CUSTODY gate NEXT then selected publication and same-task original effectiveconfig/guard integration;',1)
write(p,new,old)
mem=Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory')
for name in ('MEMORY.md','project_ai-trader-desktop.md'):
 p=mem/name;old=p.read_bytes();assert marker.encode() not in old
 pos=old.index(b'CURRENT ')
 write(p,old[:pos]+f'CURRENT {stamp} SAME native paper-config finitecheckpoint; fullgateNEXT.\n'.encode()+note.encode()+old[pos:],old)
receipt={'schema':'same-r11-paper-config-finite-checkpoint-v1','at':stamp,'baselineMain':git('rev-parse','HEAD'),'all945ExactBeforeLateBookkeeping':True,'runtimeEvidenceSha256':sha(evidence_raw),'files':records,'sourceFilesUnchanged':True,'next':'Commit8source/test+HANDOFF, normalSYNC, freeze945andfullauthoritativegate.'}
with (HERE/'paper-config-finite-checkpoint.json').open('x',encoding='utf8') as stream:json.dump(receipt,stream,indent=2);stream.write('\n')
print(json.dumps({'recorded':True,'files':records,'fullgate':'PENDING'}))
