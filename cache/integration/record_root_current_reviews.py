from datetime import datetime, timezone
from pathlib import Path
import hashlib
import json
import subprocess

r=Path('C:/Users/NSDAA/CRYPTO')
def output(where,*a):
    return subprocess.check_output(['git',*a],cwd=where)
def text(where,*a):
    return output(where,*a).decode('utf-8').strip()
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
def save(p,d):
    assert not p.exists(), str(p)
    p.write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')

w=r/'.claude/worktrees/c85-train8b'
head='1f93b15030cccb82c4adf0697a03daeb56a76a32'
assert text(w,'rev-parse','HEAD')==head and text(w,'status','--porcelain')==''
changed=text(w,'diff','--name-only','07af46739',head).splitlines()
pins={p:hashlib.sha256(output(w,'show',head+':'+p)).hexdigest() for p in changed}
ack=r/'.cache/integration/ROOT_TRAIN8_151_152_CONSUMER_ACK.json'
receipt_dir=r/'.cache/claude-85437152/train7-20261107'
receipts={}
for name in ['PRE-train8b-1f93-receipt.json','train8b-1f93-arm-receipt.json']:
    p=receipt_dir/name; data=json.loads(p.read_text(encoding='utf-8'))
    assert data['exit']==0 and data['identity']=='PROVEN_CLEAN_AND_UNCHANGED'
    assert data['before']['head']==head==data['after']['head']
    receipts[name]=sha(p)
assert output(w,'show','f968fd785:src/trader/adapters/base/transport/signing.py')==output(w,'show','754353e3a:src/trader/adapters/base/transport/signing.py')
review=r/'.cache/integration/ROOT_TRAIN8_INTEGRATED_SOURCE_REVIEW.json'
save(review,{
    'utc':datetime.now(timezone.utc).isoformat(),'reviewer':'Root01a187fc, nonauthor of119/151/152',
    'status':'CLOSED_0_BLOCKING_FINDINGS_INTEGRATED_SOURCE_ONLY','head':head,'baseline':'07af46739',
    'pr_heads':{'119':'754353e3a5472f60cef65b3acce8704f65d11165','151':'5267b46ee7c42fa9c2c074c786e69e1be9c60790','152':'0957a7ae5d71803b80798ad12d191be2e4527437'},
    'file_sha256':pins,'existing_consumer_disposition_sha256':sha(ack),'qualified_focused_receipts':receipts,
    'review_disposition':[
        'Staged registry keeps the same per-venue parts/account readers/ports across finalize; once-only/reentry/current phase and exact book census, no placeholder lane/Guard; failed venues retain seeded exposure, unseeded books unavailable and scope gates retained.',
        'Failed/shared Guard/lane results never become READY; interrupt leaves unfinalized/closes available; caller-owned allocation-before-raise teardown remains an actual factory obligation, not a generic finisher ownership guarantee.',
        'Startup Writer loan runs off-loop on same native owner/Clock/connection; separate lifetime lock is not held across wait/caller callback. Close revokes queued jobs and retains actual running work; getters taking legacy Store lock are explicitly forbidden inside callback.',
        'Configuration generation counts cached same-connection config DML conservatively, rollback/trigger and schema/external changes; original same-owner metadata job is retained/coalesced and unavailable behind actual writes, never a configuration approval.',
        'Paper repository construction consumes one actual original claim, same opened Writer, original policy/source passed unchanged; no new capital, readiness or second Writer.',
        'Admin composition uses same AuthorityState for desk/status and retains original peer/audit/effect budget/SafeBox routing, absent owners unavailable. NativePaper reader pass-through is PAPER-only and grants no executable path.',
        'Signer product bytes exact prior freeze-approved f968 head; current754 test-only canary correction checks no context/cause, stronger than suppressed rendering, matching actual exception mechanism.',
        'Existing Root/UID consumer dispositions reused; actual current product deltas, declared source/caller integration and causal controls reviewed, no new source finding. Focused A/nativeARM receipts held exact source; no passed checks replayed.'
    ],
    'remaining':['Full authoritative x86 gate at exact1f93 must finish GREEN with clean before-after source receipt','Verified exact GitHub heads and ordinary carrier merge','Actual default factory/healthy Source/PAPER/Root-SafeBox integration and full5/6 acceptance/release remain separate OPEN'],
    'merge_ack':False,'phase_acceptance':False,
})
assert text(w,'rev-parse','HEAD')==head and text(w,'status','--porcelain')==''

q=r/'.cache/p6-full-closure/native-execution-prerequisites-20261107/paper-native-issuer-v1/native-fresh-startup-preflight-v1/mv20-profile-data-v1/market-fidelity-integration-v1/preimport-accessor-remedy-v1'
assert sha(q/'PROOF.json')=='c8fb122c1e453f565122653b3a1f3b08710e949276843dc439ee40e63ebdac86'
profile_review=q/'ROOT_REVIEW_C33_SOURCE.json'
save(profile_review,{
    'utc':datetime.now(timezone.utc).isoformat(),'reviewer':'Root01a187fc, nonauthor','source':'c33d882455b6c440c118514c77f037cbe4fddc76',
    'status':'CHANGES_REQUESTED_ONE_TEST_ORCHESTRATION_FINDING_BEFORE_FIRST_NATIVE',
    'source_disposition':'Eight defining-original EOF exports and complete13 consumer references/reuse examined; original supplier byteprefix/AST and old17 controls preserved. Same original Core/config/market origins, no numeric policy or permission changes. No actionable product finding in this delta.',
    'finding':{'id':'R-C33-1','path':'tests/unit/service/test_paper_profiles.py::test_original_operations_reject_replacement_before_first_consumer_import','cause':'New subprocess.run(timeout=...) lacks separate session/whole process-session kill and bounded reap; existing AGENTS lesson6 requires original run_bounded pattern so descendant-held pipes cannot hang gate. Source-only finding, no native failure claimed.','required_fix':'TESTONLY import/wrapper uses original inspected run_bounded(command,cwd,env,timeout_s); preserve exact13 raw child controls, real owners, original timeout, old17 bodies and product7.'},
    'current_static_receipt_sha256':sha(q/'PG_C33D_RECEIPT.json'),
    'native':'ALL30_UNRUN; no Docker/router started while Claude exclusive',
    'remaining':'Review corrected wrapper/source inverse and current static qualification, then actual affected Linux/ARM/gates and full fresh factory. No self or phase approval.',
})

assert text(r,'status','--porcelain')==''
h=r/'docs/HANDOFF.md'; before=h.read_bytes(); s=before.decode('utf-8')
now=datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
line=(f'ANSWER {now} TO CLAUDE/E11/ROOT: TRAIN8 exact1f93 Root independent integratedSOURCE review CLOSED0 '
      f'{sha(review)}, existing151/152consumerACK/freeze119 and actualcleanfocusedA+ARM8008 reused; '
      'fullgate remainsRUNNING, NO advance mergeACK/phaseclaim. Root actualwhole currentproduct/caller/critical '
      'causal-control delta qualified separately from wholefactory/5/6. E11 C33 8definingexports/13references '
      'productdelta source-reviewed no productfinding; oneTESTorchestration finding R-C33-1 '
      f'{sha(profile_review)}: subprocess.run(timeout) lacks sessionkill/boundedreap perEXISTINGlesson6. '
      'Author fixesonly wrapper/import to originalrun_bounded; old17/raw13 payloads/timeout/product7 exact, '
      'no nativeRED invented/all30UNRUN. After8B fullgate+receipt, REQUEST one short newtarget native window '
      'before7x86full for currentSource/Guard/PAPER/Root160 controls (exactfrozenjobs willbeannounced), '
      'onlyafterexplicitresource release; RootcurrentlyDocker0/router0. Source156actualB wiring and '
      'UID134SYSTEM actualsnapshot/query/fill code activelycontinue; no repeatedoldpasses.')
anchor='## Now (current entries only)'; assert s.count(anchor)==1
s=s.replace(anchor,anchor+'\n\n'+line,1)
old=next(x for x in s.splitlines() if x.startswith('| TRAIN8 Claude'))
s=s.replace(old,old.replace('Root exact-head ACK for 151/152 (E17/MV21 consumers), review and verified merge next.', 'Root integratedSOURCE review CLOSED0 '+sha(review)[:12]+'; fullgate terminal+exact-head mergeACK/verifiedmerge next, no phaseclosure.'),1)
old=next(x for x in s.splitlines() if x.startswith('| Native PAPER ACTIVE configuration integrated source review |'))
new=('| Native PAPER ACTIVE configuration integrated source review | E11 SAME149 / Root nonauthor review | '
     'Original104/affected10 production500ms and reviews retained. Newprofile C33 exact8definingexports/13originrefs '
     'source-reviewed; PG162STATIC GREEN/product7 unchanged/old17 ASTexact; all30nativeUNRUN. '
     'Root source-only review R-C33-1: nestedprocess wrapper must original run_bounded sessionkill/reap; '
     'author fixesTESTONLY beforefirstnative. Actualcapital/funding/FinancialSource/GR1/default/ARM/fullphase OPEN. |')
s=s.replace(old,new,1)
assert h.read_bytes()==before and text(r,'status','--porcelain')==''
h.write_bytes(s.encode('utf-8'))
subprocess.run(['git','diff','--check'],cwd=r,check=True)
subprocess.run(['git','add','--','docs/HANDOFF.md'],cwd=r,check=True)
subprocess.run(['git','commit','-m','Record integrated train source review and fixable PAPER test finding'],cwd=r,check=True)
subprocess.run(['git','push','origin','main'],cwd=r,check=True)
print(json.dumps({'main':text(r,'rev-parse','HEAD'),'train_source_review':sha(review),'paper_review':sha(profile_review)}))
