from pathlib import Path
import datetime
import hashlib
import json
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO'); W=R/'.claude/worktrees/p6-public-core-healthz'
H=R/'.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-http-runtime-next-v1'
E=H/'public-healthz-author-v1/h5-actual-arch2-repair-v1'; assert not E.exists()
sha=lambda b:hashlib.sha256(b).hexdigest()
def git(*args):return subprocess.run(['git',*args],cwd=W,capture_output=True,check=True).stdout.decode('utf-8').strip()
assert git('branch','--show-current')=='codex/p6-public-core-healthz'
assert git('rev-parse','HEAD')=='2f8f616235b873d544ffc254e9a4406e21fd4ff5'
assert git('status','--porcelain')==''
claim_path=H/'healthz-h5-and-actual-arch2-claim-v1/CLAIM.json'
assert sha(claim_path.read_bytes())=='3328ffa3ef494ea4fca645bd6cae4a7aa8c8e5e2a2790b4ced8063720c508d43'
claim=json.loads(claim_path.read_text(encoding='utf-8')); paths=list(claim['source_paths3_before'])
raw={p:(W/p).read_bytes() for p in paths+['AGENTS.md']}
assert all(sha(raw[p])==v for p,v in claim['source_paths3_before'].items())
assert all(sha((W/p).read_bytes())==v for p,v in claim['other7_SOURCE10_held'].items())
E.mkdir()
for p,b in raw.items():
    dest=E/'before'/p;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(b)
proposal={'rootclaim_sha256':sha(claim_path.read_bytes()),'before_head':git('rev-parse','HEAD'),
 'scope':'ONLYsecurity healthappend+newhealthtests+exact2archhelpers/newcausalcontrols, AGENTS/HFcompanion; other7held',
 'strategy':'Local origin verification retained beforeyield within original sealedhealthz; verify actualclass andinstance rawfunction/code/globals/bindings/closure ofcurrent/check/refuse beforedispatch. No late globalguard helper or Definition.check dispatch inside the verifier. SafeHOLD invokes only reauthenticated original unboundrefuser; ifunavailable raises existingretained CustodyHeldError fixedreason. Primary identity+postchecknotes unchanged.',
 'finite_samefile_helper_origins':['PortalSecurity._health_current','PortalSecurity._check','PortalSecurity._refuse','_Definition.check','_status','SecurityEvent.__init__','AdmissionRefusedError.__init__','_SourceHeldError.__init__'],
 'why_helpers':'Actual original_check consumes Definition.check; original_refuse consumes status+event/errorconstructors. Preserveoldbodybytes; finite metadata only, no packagecrawler.',
 'arch2':'healthz exactsinglecontextmanager purpose retrieval without oldgenericdecoratorwaiver; originalMETHOD7prefix/order +exacthealth_current/healthzsuffix=9, sameoldtableidentity/grants',
 'new_selectors':{'test_health_post_start_nested_delegate_drift_refuses_without_foreign_dispatch':6,'test_health_primary_send_failure_survives_nested_delegate_drift':6,'test_health_resumed_delegate_guard_refuses_same_raw_origin_mutants':5},
 'planned_new_cases':17,'failed2_plus_new17':19,'no_original195_orfirst2_blanket_replay':True,
 'history':{'first2_source9d':'PASS/CLEAN520a','remaining197_source9d':'195PASS2FAIL/CLEAN7c60575c8e22ca01673d8160fae7dda3f71fa37c797f615accb62a22dbfd1e23','H5':'SOURCE_IR finding, not an observed runtime donor failure'}}
(E/'PROPOSAL_AND_BEFORE_EDIT_CLAIM.json').write_text(json.dumps(proposal,indent=2)+'\n',encoding='utf-8')
hf=W/'docs/HANDOFF.md'; before=hf.read_bytes(); lines=before.decode('utf-8').splitlines(keepends=True)
idx=[i for i,line in enumerate(lines) if 'TO ROOT / CODEX-P5: PORTALHEALTHZ10 ' in line]
row=[i for i,line in enumerate(lines) if line.startswith('| P6 original Core public healthz consumer |')]
assert len(idx)==len(row)==1
lines[idx[0]]=(f'ANSWER {datetime.datetime.now(datetime.UTC).isoformat()} TO ROOT / CODEX-P5: PORTALHEALTHZ10 H5_AND_ACTUAL_ARCH2_BEFOREEDIT_SOURCE3; '
 'SBox sameHealthW source3+AGENTS/HF underRootclaim3328/mainbf8d explicitreleaseAFTERterminal197archive/HF2f8/labelabsence29393. ThisownHFclaim/pushprecedessourceedit. '
 'Originalsource9d/PG652c/first2PASS520a andremaining197RED195P2F/CLEAN7c60 retainedonoriginalsource; no syntheticwholepass. H5 isproductionSOURCE_IRdb74, not measuredruntimeforeigndonor. '
 'Plan purpose-local retainedcurrent/check/refuse class+instance/function/code/bindings/closure verification beforepostyielddispatch; safeHOLD reauthenticatesoriginalunbound_refuse orraisesexistingretainedCustodyHeldError, neverchangedself._refuse. Samefilefinitehelper/errororigins neededbyactualpaths metadataonly; oldcheck/refuse/read-write/bootstrapbodies fixed. '
 'Exact2actualarchrepairs: purposehealthzexactonecontextmanager retrieval, oldgenericdecoratorbanfixed; METHODSOURCE old7prefix+health2suffix9 exact/tableidentity. Newruntime12+arch5=17cases planned, failed2+new17=19focused, original67payloads/oracles+old12channelmutantsheld. '
 'Proposal/beforepins atpublic-healthz-author-v1/h5-actual-arch2-repair-v1; other7source10/canonical/wire/app/core/grants/fixturesheld. NEXT implement3/static/full10inverse/ASTcensus/CP/ordinarysourceHFcommit/push thenHOLDreturnRoot; no per-sliceIRwait. '
 'No imports/pytest/Docker/native/currentPG/router/main/sharedmemory/deploybyauthor, no newprotocol/framework/crawler/role/permission. Full6/default/TLS/cohort/gates/review/merge/releaseOPEN; realaccountsBLOCKEDP7P8.\n')
lines[row[0]]=('| P6 original Core public healthz consumer | RootCodex01a1d35d-6f16 / SBox H5+actualarch2 source3 / win-naji; [Draft198](https://github.com/prositesa/crypto/pull/198) | '
 'BEFOREEDIT Root3328/mainbf8d; retained9d first2PASS520a/197RED195P2F7c60. Finitepostyieldnesteddelegates+safeoriginalrefusal, exactcontextmanager/METHOD7+2 inputrepairs; plannednew17/failed2scope19, old67fixed. NEXT source3static/full10proof/CP/push; full6OPEN. |\n')
text=''.join(lines); old='حُفظت نتيجة فحص الصحة الفعلية وإخفاقاتها؛ يُعالج السبب المحدد قبل متابعة ما يعتمد عليه.'
new='نجح فحص الصحة الأول في حالتين، وانتهى النطاق التالي بـ١٩٥ نجاحًا وإخفاقين معماريين محفوظين. أُسند إصلاحهما مع تقوية التحقق من أصل الاستدعاء بعد الإرسال؛ النسخة المعدلة تنتظر فحصها.'
assert text.count(old)==1;text=text.replace(old,new)
assert hf.read_bytes()==before;hf.write_text(text,encoding='utf-8',newline='')
git('add','--','docs/HANDOFF.md');assert git('diff','--cached','--name-only')=='docs/HANDOFF.md'
git('commit','-m','docs: claim resumed health origins and measured architecture repair')
git('push','origin','HEAD:refs/heads/codex/p6-public-core-healthz')
head=git('rev-parse','HEAD');assert git('ls-remote','origin','refs/heads/codex/p6-public-core-healthz').split()[0]==head
assert all((W/p).read_bytes()==b for p,b in raw.items())
record={'head':head,'proposal_sha256':sha((E/'PROPOSAL_AND_BEFORE_EDIT_CLAIM.json').read_bytes()),'before_source_edit':True,'remote_verified':True,'clean':git('status','--porcelain')==''}
(E/'CLAIM_PUBLISHED.json').write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8');print(json.dumps(record,indent=2))
