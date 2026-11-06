from pathlib import Path
import hashlib
import importlib.util
import json
import subprocess
R=Path('C:/Users/NSDAA/CRYPTO')
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
q=R/'.cache/p6-full-closure/p5-native-order-machine-20261106/functional-wait-rule-20261106/unknown-hold-contract-remedy-v2/v2'
assert sha(q/'SOURCE_READY.json')=='ba642ebb950eedf4756638d98b19ad4bff629345ebee4de8a47cf9f583514ee1'
review=q/'INDEPENDENT_CONTRACT_SOURCE_AND_DRIVER_REVIEW_UID_41799.json'
assert sha(review)=='b6cb5715871ccbe416d2c80f33717bace4f8b32607f974509fe83fa8a6fad8a7'
b=json.loads((q/'SOURCE_READY.json').read_text(encoding='utf-8'))
assert sha(Path(b['driver']))==b['driver_sha256']
old=q.parent/'native-peer-contract-v2-driver'
text=Path(b['driver']).read_text(encoding='utf-8')
for a,z in reversed(list(b['outer_only8pins'].items())): text=text.replace(z,a)
assert text==(old/'run_peer_contract_v2_checked.py').read_text(encoding='utf-8')
release={
 'status':'ROOT_RELEASED_ONE_EXACT_UNMONITORED_CONTRACT_V2_NATIVE_GROUP',
 'source_head':b['head'],'source_files':b['source_files'],'zip_sha256':b['zip_sha256'],
 'ready_sha256':sha(q/'SOURCE_READY.json'),'review_sha256':sha(review),
 'driver_sha256':b['driver_sha256'],'inner_sha256':b['inner_sha256'],
 'allowed_attempts':1,'owner':'P6 executes and records branch results; Root source/run disposition; UID independent same batch closed0.',
 'purpose':'All five literal native Root-to-UID1010 peer public DATA cases under corrected explicit contract.v2. No earlier qualified closed group exists, so these are not unchanged GREEN replays. Old impossible B approval semantics remain superseded, not accepted.',
 'preservation':'Original SDK snapshot/install/run0; fixed public image,180s,MAX6, full source/ZIP/image/own-CID/scratch/peer physical retirement. No monitoring or error-expected judge. No product/financial facts/budget changes.',
 'oracles':'Actual B refusal/no approval/dispatch/machine/grant before and after A QUERY NEW->ACKED. A held coverage/sign/time, genuine owner read retirement, same A claimFalse/no resend/horizon unchanged. Four other cases unchanged;155+two final assertions retained,18 old impossible assertions explicitly superseded.',
 'limits':'Contract DATA only. No actual production Guard/Core1001/default factory/Clock/ARM/full gate/merge/deployment/phase acceptance. Preserve all earlier failures.',
 'phase_accepted':False,
}
f=q/'ROOT_EXACT_CONTRACT_V2_NATIVE_RELEASE.json';assert not f.exists();f.write_text(json.dumps(release,indent=2)+'\n',encoding='utf-8')
p=R/'.cache/p6-full-closure/sbox-role-installed-cohort-20261106/proc-directory-facts-20261107'
p.mkdir(exist_ok=True)
claim={
 'status':'ROOT_CLAIMED_NARROW_READ_ONLY_PROC_DIRECTORY_FACTS_BEFORE_AUTHORING',
 'owner':'Root01a187fc / win-naji',
 'files':['observe_proc.py','run_once.py','SOURCE_READY.json'],
 'cause':'Metadata V2 native exit1 at PROC_DIRECTORY with RuntimeError, raw557a6c06. No actual feature/config/census observation. Do not guess which predicate failed.',
 'scope':'Only fixed native Root self credentials, root / and /proc directory fstat/lstat identities and libc fstatfs result. Output closed numeric public filesystem metadata and predicate booleans; no directory listing, process scan, namespaces/config/staging reads, payload, credentials, cmdline, environment or candidate imports.',
 'transport':'Fixed original committed adbd RouterLink/check_target/WindowsSSH .3/Python3.14.8 -I-B-S/original120s. Captured reviewed caller definitions may supply captured_gate only, no overrides/monkeypatch/general command interface.',
 'effects':'Only read-only O_NOFOLLOW/CLOEXEC directory opens, stat/fstatfs, bounded JSON, independent closes. No target writes/uploads/fork/exec inside observer/signals/cleanup/RouterOS/product or power actions.',
 'execution':'One fixed metadata observation after local byte/AST/read-only checks and freeze. This reversible metadata read does not impose per-slice peer approval; integrated evidence debt remains explicit. No test/capability/retirement acceptance.',
 'old_evidence':'Installed/V1/V2 failures and original process/namespace retirement remain UNCONFIRMED. No existing guard is changed by this observation.',
 'phase_accepted':False,
}
f2=p/'CLAIM.json';assert not f2.exists();f2.write_text(json.dumps(claim,indent=2)+'\n',encoding='utf-8')
spec=importlib.util.spec_from_file_location('terminal',R/'.cache/continuation-20261024/record_terminal_20261105.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=R,encoding='utf-8').strip()
ns=('The ordinary 19 ARM checks passed on adbd. The installed role attempt and both metadata attempts remain unqualified. '
    'Metadata V2 stopped at PROC_DIRECTORY with RuntimeError (raw 557a6c06); it revealed no accepted kernel/configuration/census facts. Original process and namespace retirement remain UNCONFIRMED. '
    'Root now owns the claimed proc-directory-facts-20261107 observer. It will read only public native / and /proc directory identities and fstatfs through the original fixed .3 transport. '
    'There will be one observation after local source checks. It cannot change guards, clean files, adopt processes, approve capabilities or run candidate code. The earlier sources and receipts stay intact. '
    'Next: identify the actual failed predicate, then implement a supported source remedy. Full role, IMAGE, startup, gates, merge and release acceptance remain open.')
peer=('The corrected contract is frozen at 41799c8d in PR134. Its unknown-hold case uses the actual RiskGate refusal and proves no second grant, machine row or signature before and after the first order is acknowledged. '
      'All genuine held-risk, native peer, cleanup and no-resend obligations remain. The 18 impossible old assertions are explicitly superseded; the current whole test has 157 assertions. '
      'UID review b6cb5715 is closed with no blocking findings. Root verified the driver inverse and releases one exact five-case contract-v2 native group (2149 files, ZIP 21bba6ad, driver ffb4ad21). '
      'This uses the original SDK, 180-second limit, MAX6 and source/image/container retirement guards. P6 executes and records the result. It is public DATA evidence, not production factory, ARM, full phase or deployment acceptance.')
coord=('Claude owns integration trains and MV21/MV23/MV24; Root owns E17, SI9, MV22, the native order machine and Phase6. Kimi delivered PR143 for the Phase8 CLI bundle. '
       'Train4 is verified merged. Train5R is still running its full gate; the original 14947 ARM checks and repaired 72 ARM checks are strict GREEN. Their summaries say head unknown, so Claude should link the existing external source/pack receipts before the per-PR merge ACK. Do not replay unchanged GREEN. '
       'The original-to-repaired train diff changes only three instruction/status documents and seven hardening/App test files; product, config, package and lock bytes are unchanged. '
       'PR139 repaired the measured DB_WRITE_FAILED test class. Keep older RED evidence as pre-PR139 and qualify it in the integration trains. PR141 source6048 is delivered for train6 integration. '
       'Manual sync completed on older34fa with no conflicts and18781 uploads;18444 deletions were refused. Newer cache/memory mirroring is unconfirmed. No production, RouterOS, LIVE, paid, sign-in or laptop power action occurred.')
m.update(R,head,'docs: release corrected peer contract and claim narrow proc metadata read',[
 ('- **P6 native ARM installed role control CURRENT','- **P6 native ARM installed role control CURRENT (Root01a187fc / win-naji; PR140 DRAFT):** '+ns),
 ('| P6 native ARM installed role control |','| P6 native ARM installed role control | Root01a187fc / win-naji; PR140 DRAFT | '+ns+' |'),
 ('- **P5 native E2 persisted order machine CURRENT','- **P5 native E2 persisted order machine CURRENT (Root01a187fc / P6 author / UID reviewer / win-naji; PR134 DRAFT):** '+peer),
 ('| P5 native E2 persisted order machine |','| P5 native E2 persisted order machine | Root01a187fc / P6 author / UID reviewer / win-naji; PR134 DRAFT | '+peer+' |'),
 ('- **ROOT to Claude85437152 coordination CURRENT','- **ROOT to Claude85437152 coordination CURRENT (Root01a187fc / win-naji):** '+coord),
],'- ROOT حالة المخاطر المصححة اجتازت المراجعة وأُطلقت للفحص الفعلي. تعثر قراءة الراوتر صار محددًا عند التحقق من مجلد النظام؛ نقرأ بياناته العامة فقط لمعرفة الشرط الرافض، دون تخفيفه أو تغيير الراوتر.',cleanup_root_summaries=True)
print(json.dumps({'native_release_sha256':sha(f),'proc_claim_sha256':sha(f2)}))
