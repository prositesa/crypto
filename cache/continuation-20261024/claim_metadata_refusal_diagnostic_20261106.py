from pathlib import Path
import hashlib
import json
import importlib.util
import subprocess
R=Path('C:/Users/NSDAA/CRYPTO')
q=R/'.cache/p6-full-closure/sbox-role-installed-cohort-20261106/namespace-preflight-v1'
p=q/'v2'
p.mkdir(exist_ok=True)
raw=q/'attempt-0001/native.log'
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
assert sha(raw)=='c20a8fd63c8a3e0697444f3995f0bca790c4956f7172d7b58422455364f0d397'
claim={
 'status':'ROOT_CLAIMED_FIXED_METADATA_FAILURE_DIAGNOSTIC_DELTA_BEFORE_EDITS',
 'owner':'UID author / Root independent source review+release / win-naji',
 'original_result':str(q/'attempt-0001/RESULT.json'),'original_raw_sha256':sha(raw),
 'actual':'Native exit1 generic REFUSED_OR_UNKNOWN, host ValueError is receipt refusal, not native cause. No feature/config/census qualified. Original retirement UNCONFIRMED.',
 'files':[str(p/'probe_native.py'),str(p/'run_probe_once.py'),str(p/'SOURCE_READY.json')],
 'only_delta':'Fixed lexical whitelisted stage and bounded safe actual exception CLASS in original failure report. Internal diagnostic carrier/data only; no messages/traceback/path/payload/locals/metadata values. Strict host failure parser ONLY on native exit1; remains unqualified.',
 'preservation':'V1 full bytes/freeze/attempt unchanged. Every existing predicate/FD close/primary failure/return/caps/180? no: original120s host transport/source/target boundaries unchanged. No fallback/refusal weakening/new read or effect/candidate/test/cleanup authority.',
 'purpose':'Identify actual refused native metadata stage, not approve feature/config/namespace/process retirement or turn failure into PASS.',
 'execution':'HELD after sibling freeze and Root source+driver review. No automatic second attempt; new exact one-run release required.',
 'phase_accepted':False,
}
claim['preservation']=claim['preservation'].replace('/180? no:',';')
f=p/'CLAIM.json'; assert not f.exists(); f.write_text(json.dumps(claim,indent=2)+'\n',encoding='utf-8')
spec=importlib.util.spec_from_file_location('terminal',R/'.cache/continuation-20261024/record_terminal_20261105.py'); m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=R,encoding='utf-8').strip()
ns=('Native ordinary19 PASS retained. Installed-role failure06109782 and original process/namespace retirement remainUNCONFIRMED. '
    'ONE reviewed metadata observerV1 actually returned nativeexit1 generic REFUSED_OR_UNKNOWN, rawc20a8fd6; no kernel feature/config/census observation qualified and no cause inferred from host receipt ValueError. '
    'V1 source/fa7cea28/callerbf8a2906/review47c36c5d/actualattempt are immutable. Root now claims sibling namespace-preflight-v1/v2 diagnostic-only stage+safe exceptionCLASS and strict exit1 failure parser; every predicate/read/effect/FD cleanup/original120s/target/source guard remains. '
    'No messages/traceback/path/locals/payload/metadata-value output, no new target reads, no fallback or capability/retirement/PASS claim. UID authors/freezes; Root source review and fresh exactONE release required before any next observation. '
    'No automatic retry, cleanup/signal/adoption/owner fabrication/candidate run/product/RouterOS/power action. Corrected remote snapshot/staging producer pins retained. Full source remedy/gates/IMAGE/init/slot/startup/merge/deploy/full6 open.')
private=('Source d907 repaired Root2 PASS and ordinary55+failed5-only5PASS/borrower evidence retained without replay. Current-main81a mergea629 then latest containment parentPR1287d2 mergeddf735a11c; own12exactd907 and exact2parentblobs held, all prior conflicts/evidence saved. '
         'Inherited current342file stack and parent acceptance remain explicit/open. Before native, actualH5 source-anchor preflight found NEW-E16-CF-02/03 missing due inherited authority RLock/end_lifetime producer4b752. '
         'Root releases ONLY protect.json those two rows for exact-intent anchor correction; E11 claims branch before edits, no product guards removed, all other219checkedanchors retained. Root independent semantic review then meaningful kill tests/current H1-H5. '
         'Affected architecture may proceed independently after literal/source freeze, not yet a terminal result. Current authoritative wholegate/ARM/mainmerge/release/import/init/pins/state/slot/startup/deploy/full5/6 open.')
coord=('Claude owns train integration and MV21/MV23/MV24; Root E17/SI9/MV22/order-machine/P6; Kimi ownPhase8 PR143 delivered. Train4 verified merged, bounded fullA/B49806+approvedskip/ARM4146. '
       'Train5Rdc3 wholegate stillRUNNING; Root directly verified native original14947 and repair72 strictGREEN/complete/removedtrue. Original98d->carrier dc3 changes only AGENTS/readme/HANDOFF and eight hardening/App test inputs; product/config/package/lock bytes unchanged. '
       'Native summaries record headunknown, so Claude should link existing external source/ZIP/pack before-after cohort receipts for98d anddc3 before perPR ACK; Root does not infer identity from folder/label or request unchanged GREEN replay. '
       'No perPR MERGE_ACK until current full gate and existing source binding close. Train6 needs released PR1416048/currentarchitecture/ARM/whole, no replay of113x86. '
       'No productiondeploy/RouterOS/signins/paid/LIVE/laptop power action. Manual sync73419 stillpending, status59686LOCK_BUSY respected; no mirror-completion claim.')
m.update(R,head,'docs: preserve native metadata refusal and claim bounded diagnostic',[ 
 ('- **P6 native ARM installed role control CURRENT','- **P6 native ARM installed role control CURRENT (Root01a187fc / UID metadata author / win-naji; PR140 DRAFT):** '+ns),
 ('| P6 native ARM installed role control |','| P6 native ARM installed role control | Root01a187fc / UID metadata author / win-naji; PR140 DRAFT | '+ns+' |'),
 ('- **P6 SI9 authenticated initialization and recovery CURRENT','- **P6 SI9 authenticated initialization and recovery CURRENT (Root01a187fc / E11 author / UID reviewer / win-naji; PR142 DRAFT):** '+private),
 ('| P6 SI9 authenticated initialization and recovery |','| P6 SI9 authenticated initialization and recovery | Root01a187fc / E11 author / UID reviewer / win-naji; PR142 DRAFT | '+private+' |'),
 ('- **ROOT to Claude85437152 coordination CURRENT','- **ROOT to Claude85437152 coordination CURRENT (Root01a187fc / win-naji):** '+coord),
],'- ROOT قراءة الراوتر رفضت القياس ولم تعطي بيانات مقبولة؛ أُبقيت النتيجة غير مؤكدة، ونجهّز تشخيصًا محددًا للشرط الرافض. اكتُشف أيضًا مؤشّران قديمان في اختبارات التقوية ويُصلحان قبل الفحص، مع استمرار تنسيق الدمج مع كلاودي.',cleanup_root_summaries=True)
print('CLAIM_SHA256',sha(f))
