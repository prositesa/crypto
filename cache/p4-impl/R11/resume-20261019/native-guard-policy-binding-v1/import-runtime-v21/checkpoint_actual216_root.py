"""Close focused actual3 checkpoint in SAME records before clean whole recheck."""
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import re
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO');here=Path(__file__).resolve().parent
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
assert sha(here/'actual216-root-completed-audit.json')=='b9485e99d9f9d4b4072ad70040fd0fdfa5e40e99695a7fa4871bd590b7d24202'
assert sha(here/'actual216-independent-completed-peer-r11-v1.json')=='4bc745da28c76a43b66d1b43bcce2e744e83c41d478034d3484949a6c270791e'
freeze=json.loads((here/'actual216-before.json').read_bytes())
assert all(sha(root/n)==d for n,d in freeze['actual_expected969_pins'].items())
assert all(sha(Path(n))==d for n,d in freeze['shared_memory_pins'].items())
memory=Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory')
hf,index,note=root/'docs/HANDOFF.md',memory/'MEMORY.md',memory/'project_ai-trader-desktop.md'
old={p:p.read_bytes() for p in (hf,index,note)}
stamp=datetime.now(timezone.utc).astimezone(timezone(timedelta(hours=3))).strftime('%Y-%m-%d %H:%M')
entry=f'''
- {stamp} Riyadh SAME win-naji/Codex01a16039; ACTIVE parallel continuation.
  Claimed repair3 under18c7e3b6 normalSYNC0 is now ACTUAL v21/adoption812022b6:
  paper_guard.py, memory_store.py, existing native_guard_policy_binding test only.
  Bare import binder removed; genuine owner constructor first checks original
  positive composition, then binds original metadata before native source work.
  Factory-local nativeLock serializes bind/read; exactsame3identities reuse same
  tuple, changed/preseeded tuples still refuse without donor invocation. No
  architecture exemption, assignment disguise, ledger/risk/source limit waiver.
  Preseed test now refuses actual owner construction after pure import. Four new
  cases cover importpure, repeatPAPER/SIM and first concurrentPAPER/SIM owners.
  Cache v19NON_CLEAR race9d628ae6 retained; v20 lock closes0e237dc0. v20 CACHE9
  RED7PASS+2FAIL: isolated child could not import tests; ONLY Pathimport+2explicit
  same-snapshot fixture-root prefixes in v21. Full oldtestAST/assertions preserved
  by normalization; production2 byteexact20. Repaired2GREEN then union9 disjoint
  root1d2d570f/peerb0bc36aa; no invented final9 run. Original whole HYG failure
  reused as causal with unchanged architecture test; no duplicate oldsource run.
  ACTUAL statics3all0 ac2591ef; authoritative normal CLI
  R11-GUARD-IMPORT-RUNTIME-ACTUAL216/run0001 GREEN216,0fail/error/skip/deselect.
  Raw647.90s/step649.7s/RSS152708KiB. Host79086039, rootb9485e99 +independent
  4bc745da CLOSED before these edits: all969/SAME2/snapshot970/hash-only ignored
  appsetting/head/status exact. Actual3+other966 rawbytes exact; no config contents
  read/mirrored. Full R11/guardcomponent not accepted yet.
  NEXT commit actual3+thisHF, ordinarysync, cleanpublishedHEAD, then fresh969/
  SAME2/970 freeze and normal whole R11-GUARD-BINDING/run0002. Expected24169/EACH
  A/B (=oldexpected24165+4), NOT observed. Original whole run0001 RED24164/6fail/
  3collect/115skip each and allraw/fingerprints retained. Ledger0e2b8548 and
  baseline41f3dfa9 unchanged; original5fail3collect115skip/leg+6mypy remain debt.
  Prepared run_whole2_root.py, actual216/source211/RED receipts all in samecache.
  Parallel nativequality5+2 remains CACHE ONLY. v5bundle7eb45eac/AST8c77cdf1,
  statics7+mypy7 all0, actual45RED44PASS+1FAIL wildcard repair breach retained.
  v6 rejects QUALITY('*') before raw/M0 and before controllercopy; legacyhelper
  unchanged. Peer initial wildcard statement withdrawn via7decfc17; v6NON_CLEAR
  194eb77a finds late currentdescriptor and instancevalid callback underCAS lock.
  Genuine latecausal2 functionalRED2/0errors/skip onexactsource6/7, currentdonor2
  (outside+inside lock), valid1inside; host44005168. Worker fixes native-only held
  dispatch/predicate/rawslots, no legacySourceOps rewrite or new owner; fresh
  regressions/source/runtime/independent clearance pending. Root bounded raw/math/
  time read f2aeb95d is NOT authority/runtime clearance. NativeUTC-dependent session/
  candles remain unavailable beforeM0, no observationT==UTC(M1) fallback.
  Top-down B2grounding CACHE now CLOSED roota317525b/packet342fde30: existing
  EvidencePack+parse_output,75/EACH A/B x64+ARM/statics3/fresh10baseline+10functional
  mutants. Original75RED73PASS+2 pricefixturegeometry failures retained, fixture
  only repair keeps allasserts; sourcebb382 unchanged. Rootaudit first assumed
  allmutants AssertionError; preserved initialhelper, corrected only G06/G07
  expectedDIDNOTRAISE functionalFAIL, no source/test/runtime rerun. Future owner
  still must capture original context BEFORE transport; Parsed grants no READY/
  source-time/STRONG/quorum/risk/ENTRY/economic authority. Exact role-visible hash
  is separate from existing marketSHA; internal repair messages can quote samples.
  Calibration firstslice cache grantbea65763 afterproposal08b29677+independent
  01d890f3: NEW pure originalrecord chain/join/coverage reducer+focusedtest only.
  FullGENESIS stream/head, conflicts BEFORE filters includinglabelkind collisions,
  originalacceptedattempt/cycle/pack/climatology refs, allpackvariants, explicit
  unsupported900/orphans/denominators. ALL TIMING_UNQUALIFIED and CLI_MAJOR_UNQUALIFIED;
  no version/time manifest, UTCconversion, n_eff/scoring/fit/prior/activation.
  Early statics clear, focusedruntime/source review pending; not measuredcalibration.
  Rolecards/eval peer2d4a73b5 remain reviewed prose only; vaultcomposition133,
  coremail55unique and dispatch87 earlier cache acceptance unchanged. FileIO/
  durableorders/protection/full69/effective18P/evaluate-recheck/nonflat/SMTP/
  offrouterheartbeat/provider production/economic evidence remain unfinished.
  v6 providerFAILED/causeUNKNOWN/no retry/deploy/account/model unchanged.
  Userquality decisions+8provider progress already saved in18c; no new answer
  fabricated from implementationchoices. NormalSYNC then selected ADDITIVE new
  evidence readback next; prior116/116+410/422/recoveryrecipe remain their epochs.

'''
text=old[hf].decode('utf-8');at=re.search(r'(?m)^## Now .*\n',text);assert at
text=text[:at.end()]+entry+text[at.end():]
summary='  نجحت211 حالة مركزة للحارس، لكن البوابة الشاملة RED بسبب استدعاء وقت الاستيراد؛\n  إصلاحه محدد في ثلاثة ملفات، ولا اعتماد شامل بعد. خزنة Linux داخل cache:'
assert text.count(summary)==1
text=text.replace(summary,'  أُصلح استدعاء الاستيراد في ثلاثة ملفات ونجحت216 حالة مركزة بعد تدقيقين؛\n  إعادة البوابة الشاملة تالية، ولا اعتماد شامل بعد. خزنة Linux داخل cache:')
lines=text.splitlines(keepends=True)
for i,line in enumerate(lines):
    if line.startswith('| P4 chunk B (R8-R14'):
        cells=line.split('|');cells[3]=' ACTIVE SAME R11. Exact3 claim18c applied21/adoption812022b6; localLock/runtime constructor binding, actualstatics3all0+normalactual216GREEN; rootb9485e99+peer4bc745da CLOSED969/SAME2/970. NEXT commit/sync/freshcleanfreeze then normalwhole R11-GUARD-BINDING/run0002 expected24169/leg, not observed. OriginalRED retained/noledgerwaiver. Quality5+2 CACHE45RED44/1 and latecausal2 functionalRED, native-only dispatch repair pending; fullR11/ENTRY/economic incomplete. ';lines[i]='|'.join(cells)
    elif line.startswith('| Official provider account/subscription login'):
        cells=line.split('|');cells[3]=' ACTIVE SAME. All8 formalplan table above B13/B14/B15. Fake dispatchv2 CACHE87x4/root7a67c7aa and pure B2grounding CACHE75x4/roota317525b accepted within scope; actual production adapters/READY/account checks pending. Provider v6FAILED/version15s/0output/noinstall/causeUNKNOWN; no retry/deploy/tuning/account/model. ';lines[i]='|'.join(cells)
index_text=old[index].decode('utf-8');first=index_text.splitlines()[0]
index_text=index_text.replace(first,'- [AI trader desktop app](project_ai-trader-desktop.md) - SAME: actualguard216GREEN/root+peer, whole24169 pending; qualitysource45RED+latecausal2 repair; B2grounding75 reviewed, calibration lineage audit active; v6 FAILED/causeUNKNOWN (2026-10-22)',1)
note_text=old[note].decode('utf-8');ends=list(re.finditer(r'(?m)^---\r*$',note_text));assert len(ends)>=2
at=ends[1].end()
memory_entry=f'''

CURRENT {stamp} SAME win-naji/Codex01a16039, ACTIVE all-independent parallel work.
Exactguard3 claim18c7e3b6 ADOPTED21/812022b6. Runtime constructor binding after
originalcorecheck; native localLock protects oncepublication/read; same3identities
reuse tuple, changed/preseedtuple refuses beforedonor. Actualstatics3 ac2591ef0;
normalLinux ACTUAL216/run0001 GREEN216/0skip/deselect,649.7s/RSS152708. Rootb9485e99
andpeer4bc745da CLOSED969/SAME2/snapshot970/head/status before docs. Original
wholeRED2c60 HYGbarecall andcache9RED7+2childimport retained; only testPath+2child
prefixrepair then2GREEN, old7+new2disjoint9 notinventedfull9. Actual216freshfinal.
NEXT commitactual3+HF,normalSYNC,cleanfresh969/SAME2/970 then ONE normalwhole
R11-GUARD-BINDING/run0002 expected24169/leg. NOTobserved/accepted; originalknown
5fail3collect115skip/leg+6mypy ledgerunchanged. FullR11/ENTRY remains incomplete.
Nativequality5+2 CACHE:45v5RED44+1wildcard, v6guardsfixedbutlatecurrentdescriptor/
instancevalidunderlock gapNONCLEAR194eb77a. Genuinecausal2FAIL2host44005168 proves
donors; originalSourceOps/legacymath unchanged. Native-onlyfixeddispatch/predicate
repair/source/regression/peer pending; rootmathreadf2aeb95d notclearance. NoUTCguess.
B2grounding CACHE75x4/statics3/mutants10 independentlyCLOSED roota317525b/packet
342fde30; originalfixturesRED retained/sourcebb382unchanged. Only actualparse_output
with originalcapturedcontext; noREADY/time/quality/quorum/ENTRY/economic authority.
Calibrationauditor cachegrantbea65763: chain/join/coverageonly ALLTIMING_UNQUALIFIED/
CLI_MAJOR_UNQUALIFIED;noScoring/n_eff/fit/manifest/activation. Newtests pending.
Userqualitydecisions+DQs/8provider formalplan table already18c; rolecards reviewed
proseonly. Vaultcomposition133/coremail55/dispatch87 cache reviewed;FileIO/sender/
outsideheartbeat/effective18P/durableprotection/economic debt remains. Provider v6
FAILED/01858dfd/causeUNKNOWN/SSHreturned, noretry/deploy/model/account action.
Exact next/current claims/proofs in SAME docs/HANDOFF.md. Commit/sync/additive
publication beforepause; no parallel memory/checkout, no repeated acceptedoldchecks.
'''
note_text=note_text[:at]+memory_entry+note_text[at:]
updates={hf:''.join(lines).encode('utf-8'),index:index_text.encode('utf-8'),note:note_text.encode('utf-8')}
assert all(p.read_bytes()==data for p,data in old.items())
backup=here/'actual216-checkpoint-preimages';backup.mkdir(exist_ok=False)
for i,(p,data) in enumerate(old.items()):(backup/f'{i}-{p.name}').write_bytes(data)
for p,data in updates.items():p.write_bytes(data)
out=here/'actual216-checkpoint.json';assert not out.exists()
out.write_text(json.dumps({'stamp':stamp,'before':{str(p):hashlib.sha256(v).hexdigest() for p,v in old.items()},
    'after':{str(p):sha(p) for p in updates},'actual216_root_sha256':sha(here/'actual216-root-completed-audit.json'),
    'actual216_peer_sha256':sha(here/'actual216-independent-completed-peer-r11-v1.json'),
    'whole_or_full_R11_acceptance':False,'same_existing_memory_in_place':True},indent=2)+'\n',encoding='utf-8')
print(json.dumps({'receipt':str(out),'sha256':sha(out),'stamp':stamp}))
