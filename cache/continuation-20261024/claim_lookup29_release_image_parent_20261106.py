from pathlib import Path
import hashlib
import json
import runpy

R=Path('C:/Users/NSDAA/CRYPTO');P=R/'.cache/p6-full-closure/p6-account-control-H2-20261105/logout-producer'
api=runpy.run_path(str(R/'.cache/continuation-20261024/record_terminal_20261105.py'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
assert sha(P/'RETAINED_LOOKUP_CONTRACT_V4.json')=='c4f81dc36ea88f4ddff9e4722c10c45cb38a38ae297c74a7a742704c612b3e7f'
v=json.loads((P/'RETAINED_LOOKUP_CONTRACT_V4.json').read_text(encoding='utf-8'))
paths=[n for names in v['ownership'].values() for n in names]
assert len(paths)==len(set(paths))==29
W=R/'.claude/worktrees/p6-attestd-runkinds'
assert api['checked'](W,'git','rev-parse','HEAD')=='defa168ffc327bd79f5fb27503e0261021c208ef'
current=api['checked'](R,'git','rev-parse','HEAD')
assert set(api['checked'](R,'git','diff','--name-only','4f5f03170a27b13e706e382da2ae5fb9b8016ff2',current).splitlines())=={'docs/HANDOFF.md'}
claim={'status':'ROOT_ENGINEERING_ACK_V4_AND_EXCLUSIVE_29_PATH_LEASE; SOURCE_AUTHORS_WAIT_PUSH_PROOF',
 'owner':'Root01a187fc / E11 Core10 / UID12 / p6Root3 / Rootserialized4 / win-naji',
 'branch':'claude/p6-attestd-runkinds','design_source76ee':'76ee875d79e3eb2f529c5eecc1f0ec8f7c6a788c',
 'contract_sha256':sha(P/'RETAINED_LOOKUP_CONTRACT_V4.json'),'ownership':v['ownership'],
 'effective_plan_hashes':v['effective_plan_hashes'],
 'new_shared_source_rule':'Cache-only disjoint authors; Rootsole actual integrator after current-main ordinary merge/repin. No Claude10released paths. Whole tests retained, no new branch/memory.',
 'engineering_addendum':[
  'ONE owned lookup IO deadline from actual protected IMAGE frame budget across native history/Root/complete stages, all remaining IO capped by it; never renew at loops/stages or revive original effect expiry. Existing cleanup budget only owned lookup transport teardown. Harness separately enforces actual startup frame/cancel bounds.',
  'V3 no runner/harness authority route means native provenance comes from Core1001/Root0; V4 actual runner relay DOES exist and carries DATAonly. Metadata relay/COMMITTED never effect/cleanup/debt authority.',
  'Original Root terminal/request exact; lookup path read-only in Root, no spawn/delete/newclaim/terminal synthesis/RUN retry. UNKNOWN latehistory may append/fsync via verified native prefix/CAS only; provider/debtheld, no APPLIED/activation/TERMINALpromotion/pendingrestore.',
  'Root storage original RED27b9 and source/image/retained84ff preserved; reviewed sole WHOLEfixture e8c3 /IRd880 is predecessor for p6Root newtest author. No ordinary/policy/helper reruns from fixture-only change.',
  'New actual purpose/grants require CORE/TW7/SafeBox/IMAGE authoritative checks, integrated review/verified merge/release/deploy. Source approval is not acceptance.'
 ],
 'Claude31_release':{'status':'RELEASED_FOR_SOURCE_STACKING_ONLY','published_parent':'defa168ffc327bd79f5fb27503e0261021c208ef',
  'actual_operator_context_code_origin':'b715586a7bb497a7b0252e17f74f2edb451bdd94',
  'image_fixture_f0fc_ARM4PASS_log':'e36693a7a72cfd2c1e13f7ed4b59b2cdf37838449f4c2bd68145c1d64a0e330a',
  'scope':'scripts/container_checks.py +WHOLEtests/unit/deploy/test_container_checks.py ONLY; complete source/wheel/bakedalias identity aspreflightf714; full parent/image acceptance remainsOPEN'}
}
dest=P/'ROOT_RETAINED_LOOKUP_V4_ACK_AND_LEASE.json'
assert not dest.exists();dest.write_text(json.dumps(claim,indent=2)+'\n',encoding='utf-8')
doc=R/'docs/HANDOFF.md';lines=doc.read_text(encoding='utf-8').splitlines();replacements=[]
for prefix in ('- **P6 genuine HUMAN account LOGOUT/REMOVE producer CURRENT','| P6 genuine HUMAN LOGOUT/REMOVE producer |'):
 line=next(x for x in lines if x.startswith(prefix))
 line=line.replace('Rootmanual4+publisher7 causal/remedyx86 jobs queuedshared6slots; no ARMRoot/factoryproof.',
 'HelperRoot2+publisher7 causal/remedyx86 queuedshared6slots. FIRSTRootstorage failed27b9/EEXIST mappedAccountHeldError beforelatercontrols; originalsource/imageheld/retained84ff, sourceIRd880 solefixture e8c3 pendingadoption, manual2unqualified; noARMRoot/factoryproof.')
 line+=(' RootACKc4f81V4/exclusive29pathlease ROOT_RETAINED_LOOKUP_V4_ACK_AND_LEASE.json: E11Core10/UID12/p6Root3/Rootserialized4; '
 'actualidenticalHUMAN→distinctLOOKUP→nativeCore/Root→lateUNKNOWNfsync→DATAreport, noRUNretry/clean-debt/APPLIED authority. OneactualprotectedframeIOdeadline, no renewal. '
 'Cacheonlyauthors startafterclaimpush; Rootsoleadopter aftermainqualification/ordinaryintegration. Claude31sourceparentdefa ispublished andRELEASED_FOR_SOURCE_STACKING, notparentacceptance.')
 replacements.append((prefix,line))
prefix='- **P6 RELEASED REPAIRS CLAIM'
line=next(x for x in lines if x.startswith(prefix))
line=line.replace('[31] image input identity stays RESERVED until Root publishes the operator/context parent.',
 '[31] Root NOW RELEASES imageinputidentity forSOURCESTACKING ONLY: publishedPR48parentdefa containsactualb715operator/context and imagefixture4ARMpass e366. Exclusive scripts/container_checks.py+WHOLEtests/unit/deploy/test_container_checks.py; source/wheel/bakedalias preflightf714 remainsactualtask. Parent WIP/gates/acceptance OPEN; no permission/LOCKED waiver.')
replacements.append((prefix,line))
prefix='| P6 released repairs [2][9][26,27][29] |'
line=next(x for x in lines if x.startswith(prefix)).replace('[31] reserved after Root parent','[31] RELEASED_SOURCE_STACKING parentdefa (b715operator/context; actualARMfixture4 e366), imageparentacceptanceOPEN')
replacements.append((prefix,line))
head=api['update'](R,current,'docs: claim actual retained lookup path and release published image parent',replacements,
 '- ROOT حُجز مسار استرجاع نتيجة Root كاملًا في29 ملفًا بملكية منفصلة، بقراءة فقط دون إعادة التنفيذ أو إسقاط التعليق. كلاودي استلم إصلاحاته الأربعة، وأُطلق له إصلاح ربط الصورة على المصدر المنشور. فشل فحص التخزين الإضافي محفوظ وتصحيح توقعه الدقيق تحت الاعتماد؛ بوابات٥/٦ والنشر ما زالت مفتوحة.',cleanup_root_summaries=True)
proof={'claim_main_head':head,'claim_sha256':sha(dest),'contract':sha(P/'RETAINED_LOOKUP_CONTRACT_V4.json'),'source_authoring':'AUTHORIZED_CACHE_ONLY_DISJOINT_NOW','phase_closed':False}
(P/'ROOT_LOOKUP29_CLAIM_PUSH_PROOF.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
print(json.dumps(proof),flush=True)
