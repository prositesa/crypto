from pathlib import Path
from datetime import datetime, timezone
import hashlib, json, subprocess
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[3]
sha=lambda b: hashlib.sha256(b).hexdigest()
def git(*args): return subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=ROOT).decode().strip()
assert git('rev-parse','HEAD')==git('rev-parse','origin/main')=='8d36ea75b2ca950b2347ff0ed47fef746d491abc'
assert git('status','--porcelain')==''
raw=(HERE/'paper-config-dispatch-fullgate-acceptance-v4.json').read_bytes(); accepted=json.loads(raw)
assert accepted['helper_sha256']=='e269f8200e868dc79548dd1efbe552c16121e5c78445c48c6301e4ab16d8269b'
assert accepted['gateLedgerAccepted'] and accepted['featureAccepted'] and accepted['current945BeforeAfterExact']
assert accepted['wholeR11Accepted'] is False and accepted['entryAccepted'] is False
outer=json.loads((HERE/'paper-config-dispatch-fullgate-reader-v4-execution.json').read_bytes()); assert outer['exit_code']==0
assert outer['acceptance']['sha256']==sha(raw)
fraw=(HERE/'paper-config-dispatch-full-gate-freeze.json').read_bytes(); assert sha(fraw)=='acc859465956201d3629924eda02a00f4a23f8d2be06988ad6bc11ffbd2e2990'
freeze=json.loads(fraw); assert len(freeze['files'])==945
for name,pin in freeze['files'].items(): assert sha((ROOT/name).read_bytes())==pin['sha256'], name
assert accepted['actualFiniteCommonCases']==21 and accepted['actualFiniteNativeCases']==72 and accepted['actualAdditionalPassesEachLeg']==93
assert all(row=={'collect':3,'failed':5,'passed':23358,'skipped':115} for row in accepted['counts'].values())
marker='ACTIVE SAME R11 repaired-dispatch full-gate acceptance checkpoint'
stamp=datetime.now(timezone.utc).isoformat()
note=f'''- {marker} {stamp}; win-naji/main/Codex01a15a21.
  ACTUAL source8d36ea75 repair accepted in its FINITE configured-model custody scope.
  Authoritative R11-PAPER-CONFIG-CUSTODY/run-0002 GREEN/outer0: each leg
  23358PASS/3knowncollect/5knownfail/115knownskip; exact prior ledger retained,
  Ruff/format/imports/locks0 and mypy6 EXACTknown. No ledger or limits relaxed.
  Fullgate reader e269f820 execution0 +acceptance {sha(raw)[:12]} independently
  binds rawtools/A/B/ledger/failures, actual42new native controls, common21/native72,
  and repaired actualHTTP diagnostic healthyACTIVE/attackREJECTED/fake0.
  Current945 before/after EXACT at pinned8d36ea75; original Windows363 and Linux472
  each original945 EXACT. Windows current943 via explicit unselected testbody+HF
  amendment; Linux current944 via lateHF only. Oldproof/XML bytes untouched;
  recordedmaps/selectors/IDs+sourceaudit do NOT claim full sys.modules absence.
  Original320fullgate historicalGREEN remains featureFALSE due real diagnosticRED;
  initial focused470PASS/2testexpectationFAIL and rawregexRuffRED preserved.
  This later finiteGREEN resolves that owner-dispatch defect, not all R11/ENTRY.
  Exactselected current-source/sharedmemory/cache publication PENDING normalSYNC0
  and bounded immutable-origin blob proof. Do not call publication complete yet.
  Next SAME task: finish selected publication, then claim/sync proposed5paths for
  neutral PaperRiskSelection +actual configured limits/controls/origins projection.
  Nextproposalv4 dcc47144 and draft candidates remain CACHEONLY/UNAPPLIED; normal
  model factories validate initial payload offlock; separate private retained copier
  must preserve historical capture/close/duplicate without current factory/registry.
  No changed limits/defaults; method3s and execution5s remain distinct settings.
  FullR11/ENTRY/effective18P/FeeSource/feeage/guard/recheck/durability INCOMPLETE;
  independent signing-negative afterhealthygenesis SAMEloop and genuinepositiveABA
  remain explicit coverageDEBT. Routerdrift5 existing; no routerdeploy/LIVE action.

'''
backup=HERE/('paper-config-dispatch-fullgate-before-'+stamp.replace(':','').replace('.','')); backup.mkdir()
records=[]
def write(path,new,old):
 assert path.read_bytes()==old,'concurrent shared update'
 (backup/(('memory-' if path.parent.name=='memory' else '')+path.name)).write_bytes(old)
 assert path.read_bytes()==old,'concurrent update beforewrite'
 path.write_bytes(new); records.append({'path':str(path),'before':sha(old),'after':sha(new)})
p=ROOT/'docs/HANDOFF.md'; old=p.read_bytes(); assert marker.encode() not in old
anchor=b'- ACTIVE SAME R11 repaired-dispatch finite checkpoint '; assert old.count(anchor)==1
pos=old.index(anchor); new=old[:pos]+note.encode()+old[pos:]
line=next(row for row in new.splitlines() if row.startswith(b'| P4 chunk B ')); start=line.index(b'ACTUAL owner-dispatch repair3paths:'); end=line.index(b' SAME R11:',start)
new=new.replace(line[start:end],b'FINITE owner-dispatch custody ACCEPTED: actualdiagnostic fake0, Windows363/Linux472, fullgate8d run0002 GREEN23358/leg exactknownledger; selectedpublication PENDING then SAME next5path claim+SYNC;',1)
write(p,new,old)
mem=Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory')
for name in ('MEMORY.md','project_ai-trader-desktop.md'):
 p=mem/name; old=p.read_bytes(); assert marker.encode() not in old; pos=old.index(b'CURRENT ')
 write(p,old[:pos]+f'CURRENT {stamp} SAME finite custody accepted; selectedpublicationNEXT.\n'.encode()+note.encode()+old[pos:],old)
receipt={'schema':'same-r11-dispatch-fullgate-checkpoint-v1','at':stamp,'head':git('rev-parse','HEAD'),'files':records,'acceptance_sha256':sha(raw),'current945ExactBeforeLateBookkeeping':True,'source8Unchanged':True,'finiteCustodyAccepted':True,'wholeR11Accepted':False,'entryAccepted':False,'next':'commitHF +normalSYNC0, bounded selectedpublication before next5path claim/adoption'}
with (HERE/'paper-config-dispatch-fullgate-checkpoint.json').open('x',encoding='utf8') as stream: json.dump(receipt,stream,indent=2); stream.write('\n')
print(json.dumps(receipt))
