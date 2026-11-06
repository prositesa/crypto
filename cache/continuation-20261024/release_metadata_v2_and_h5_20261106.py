from pathlib import Path
import hashlib
import json
import importlib.util
import subprocess
R=Path('C:/Users/NSDAA/CRYPTO')
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
def save(p,b):
 assert not p.exists(); p.write_text(json.dumps(b,indent=2)+'\n',encoding='utf-8'); return sha(p)
q=R/'.cache/p6-full-closure/sbox-role-installed-cohort-20261106/namespace-preflight-v1/v2'
assert sha(q/'SOURCE_READY.json')=='2a2b228834ebd8a8e86d22782b80f75c30107ff3fcd890c46162b9808aaccc80'
assert sha(q/'probe_native.py')=='8bc6ac8dc8c643ab8176b7ab25e423024c25e20155358646691b76b7bc7da0ea'
assert sha(q/'run_probe_once.py')=='0acdff76c13fea10537fa17be50e04b0905c1a1944d95f2caa9fb58d192e3c5c'
review={
 'status':'ROOT_SAME_FIXED_METADATA_SOURCE_DELTA_REVIEW_CLOSED0',
 'reviewer':'Root independent of UID author',
 'basis':'Original full source review47c36c5d reused; entire actualV1->V2 native+caller diff inspected.',
 'ready_sha256':sha(q/'SOURCE_READY.json'),'probe_sha256':sha(q/'probe_native.py'),'caller_sha256':sha(q/'run_probe_once.py'),
 'checks':['All original predicates/read/open/FD-close/primary error/return caps/120s/RouterLink/target fences retained after exact diagnostic inverse; formatting AST-unparse differences are not source semantics.',
 '33 fixed lexical stage labels, internal exactdict carrier, original independent close attempts and original propagated error retained; cleanup refusal reports its own FD_RETIREMENT stage without inventing a lost inner class.',
 'Failure output contains only literal stage and bounded actual class identifier; no traceback/message/path/locals/metadata/financial payload.',
 'Strict canonical closed failure parser is called ONLY on nativeexit1; failure still raises/returns nonzero, qualifiedfalse and every retirement/phase flag unchanged. Positive success parser unchanged.',
 'V1 source and failed rawc20a8fd6 preserved; sibling output exclusive one attempt, no automatic retry or capability fallback.'],
 'controls_reused':'Author pure 33x3 stage/class controls plus malformed payloads/static results; no redundant run.',
 'findings_remaining':[],'native_UNRUN':True,'phase_accepted':False,
}
review_sha=save(q/'INDEPENDENT_METADATA_V2_DELTA_REVIEW_ROOT.json',review)
release={'status':'ROOT_RELEASE_EXACT_ONE_METADATA_STAGE_DIAGNOSTIC','review_sha256':review_sha,'ready_sha256':sha(q/'SOURCE_READY.json'),'probe_sha256':sha(q/'probe_native.py'),'caller_sha256':sha(q/'run_probe_once.py'),'allowed_attempts':1,'target':'Original fixed .3/native -I-B-S/WindowsSSH/check_target/read-only source and120s. No source/read/target/effect/predicate expansion.','purpose':'Identify native refused metadata stage/class only; any failure unqualified. No cleanup, signals, owner adoption, candidate run, product or namespace/process/capability acceptance.','phase_accepted':False}
release_sha=save(q/'ROOT_ONE_METADATA_V2_DIAGNOSTIC_RELEASE.json',release)
h=R/'.cache/p6-full-closure/p6-safebox-vault-production-binding-20261105/private-source-transition-20261106/h5-authority-anchor-remedy/frozen'
assert sha(h/'SOURCE_READY.json')=='81db20907fc6196a6dfeab5b6c52bf6e4086149bc77e725db2fafff6d222de3e'
work=R/'.claude/worktrees/p6-private-vault-migration-source'
assert sha(work/'tests/hardening/h5/rows/protect.json')=='8fcd0335af7be87d2723dfe17011407330ad00788892f640b2a3538725b3db7f'
assert sha(work/'src/trader/sys/control/authority.py')=='eacd730315be85474ffdab712c3f40fb227fbf1ad979dfbe32f77367a224279d'
hreview={'status':'ROOT_INDEPENDENT_TWO_ROW_H5_SEMANTIC_REVIEW_CLOSED0_PENDING_ACTUAL_KILLS','reviewer':'Root independent of E11 row author','source_head':'8364e47accd69877e64e6f1d377309c40947a287','ready_sha256':sha(h/'SOURCE_READY.json'),'rows_sha256':sha(work/'tests/hardening/h5/rows/protect.json'),'source_unchanged':True,'disposition':['CF02 retargets the identical fresh package comparison under lifetime lock; replacement removes only that freshness guard. Existing kill retains fresh package and bound ceilings assertions.', 'CF03 moves only _lva/live_authorized RAM writes before actual _grant audit; retains RLock and all THREE _require_lifetime checks, including the post-audit check. Existing unreadable-audit test demands AUDIT_FAILED plus live_authorizedFalse and therefore observes the intended premature grant fault.', 'Only these two anchors/replacements/notes changed; IDs/killing selectors/all other raw catalogue rows and production authority unchanged. Unique current anchors/mutated AST parses are source proofs, not native kills. Initial mistaken2-vs3 lifetime proof preserved, corrected before execution.'],'findings_remaining':[],'release':'Proceed meaningful exact two original mutation kill selectors and current affected architecture/H1-H5 native x86 under frozen source/literal preflight/original gates. Not actual GREEN or full/parent/phase acceptance.','phase_accepted':False}
hsha=save(h/'INDEPENDENT_TWO_ROW_SEMANTIC_REVIEW_ROOT.json',hreview)
spec=importlib.util.spec_from_file_location('terminal',R/'.cache/continuation-20261024/record_terminal_20261105.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=R,encoding='utf-8').strip()
ns=('Ordinary19 ARM PASS retained; installed06109782 and metadataV1c20a8fd6 remain unqualified, original process/namespace retirementUNCONFIRMED. '
    'Sibling metadataV2 READY2a2b2288/probe8bc6ac8d/caller0acdff76 now Root source-delta CLOSED0 '+review_sha[:16]+'. '
    'Root releases exactONE fixed read-only .3 stage/class diagnostic, release'+release_sha[:16]+': all original guards/reads/FDcleanup/120s/source/target unchanged; no messages/path/locals/value output or failure-to-PASS conversion. '
    'Original fa7/bf8/V1attempt immutable. Capture actual terminal stage/class before supported-kernel remedy; no automatic retry/candidate/cleanup/adoption/signals/product/RouterOS/power. Full IMAGE/init/slot/startup/gates/merge/deploy/full6 open.')
private=('Current PR142 source8364e47ac includes exact private d907 plus ordinary main81a and actual parent1287d2; actual342file inheritedstack and all parent acceptance explicit/open. '
         'Original Root borrower+repaired2 and ordinary55+failed5-only5PASS retained without replay. '
         'Inherited H5 CF02/03 stale anchors remedied after claim86a436888 in protect.json only; sourceauthority eacd7303 and all other catalogue rows/old killing nodes held. '
         'Root independent two-row semantic review CLOSED0 '+hsha[:16]+': CF02 removes only fresh-package guard; CF03 moves RAM before audit while preserving lock/allTHREE lifetime checks. '
         'Frozen2415 ZIPf7f06750/READY81db2090, every221anchor unique; static is not nativekill. E11 released to actual two kill selectors/current affected architecture/H1-H5 with literal/source safeguards; no new result yet. '
         'Current authoritative wholegate/ARM/source-parentacceptance/verifiedmerge/release/import/init/pins/state/slot/startup/deploy/full5/6 open.')
old=(R/'docs/HANDOFF.md').read_text(encoding='utf-8').splitlines()
coord=next(x for x in old if x.startswith('- **ROOT to Claude85437152 coordination CURRENT'))
coord=coord.replace('eight hardening/App test inputs','seven hardening/App test files').replace('Manual sync73419 stillpending, status59686LOCK_BUSY respected; no mirror-completion claim.','Manual sync73419 EXIT0 at older34fa, up18781/conflicts0,18444 deletionsrefused; status59686LOCK_BUSY respected. Newer cache/memory mirror unconfirmed.')
m.update(R,head,'docs: release fixed metadata diagnostic and reviewed authority mutation repair',[
 ('- **P6 native ARM installed role control CURRENT','- **P6 native ARM installed role control CURRENT (Root01a187fc / UID metadata author / win-naji; PR140 DRAFT):** '+ns),
 ('| P6 native ARM installed role control |','| P6 native ARM installed role control | Root01a187fc / UID metadata author / win-naji; PR140 DRAFT | '+ns+' |'),
 ('- **P6 SI9 authenticated initialization and recovery CURRENT','- **P6 SI9 authenticated initialization and recovery CURRENT (Root01a187fc / E11 author / UID reviewer / win-naji; PR142 DRAFT):** '+private),
 ('| P6 SI9 authenticated initialization and recovery |','| P6 SI9 authenticated initialization and recovery | Root01a187fc / E11 author / UID reviewer / win-naji; PR142 DRAFT | '+private+' |'),
 ('- **ROOT to Claude85437152 coordination CURRENT',coord),
],'- ROOT إصلاح مؤشري التقوية اجتاز مراجعة المعنى وأُطلق لفحصهما الفعلي؛ وتشخيص سبب رفض قراءة الراوتر له محاولة محددة بعد مراجعة التغيير. أقدم النتائج الفاشلة باقية، ولا قبول أو نشر نهائي بعد.',cleanup_root_summaries=True)
print(json.dumps({'metadata_review':review_sha,'metadata_release':release_sha,'h5_review':hsha}))
