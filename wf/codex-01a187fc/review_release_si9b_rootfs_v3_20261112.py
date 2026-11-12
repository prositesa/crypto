from pathlib import Path
from datetime import datetime,timezone
import hashlib,json,os,re,subprocess
R=Path('C:/Users/NSDAA/CRYPTO')
D=R/'.cache/p6-full-closure/claude-si9-operating-inventory-20261109/route-b/current-coherent-6a24/postserve-repair/r2/image-data-rebind'
D=Path('\\\\?\\'+str(D))
N=D/'partial-first-mount-20261112/continuation-v1/stopped-v3'
sha=lambda raw:hashlib.sha256(raw).hexdigest()
old=(N.parent/'stopped-v2/03-stopped-containers.rsc').read_bytes()
new=(N/'03-stopped-containers.rsc').read_bytes()
assert sha(old)=='81761954422007ca75a6242145671619fef35723d1344c6c55c7fb05eb86a175'
assert sha(new)=='885efc905a3103931ccca37f2e6a54b67b134bc2df3eeac3377c88ebcb907176'
proof=json.loads((N/'PROOF.json').read_bytes())
assert sha((N/'PROOF.json').read_bytes())=='d1968d33c4f11bb2861190413db9f792eb452f07bcc83c9b17202d2b613d7a1f'
roles=('ws','wsx','sbox','probe')
base='nvme1/test/data/si9b-9d92eeda'
expected={base+'/'+role+'/rootfs' for role in roles}
parents=set(proof['prepared_parent_paths'])
def validate_extract_roots(raw):
    text=raw.decode('utf-8')
    adds=[line for line in text.splitlines() if line.strip().startswith('/container/add ')]
    assert len(adds)==4
    roots=[re.search(r' root-dir=(\S+)',line).group(1) for line in adds]
    assert len(set(roots))==4 and not (set(roots)&parents), 'prepared directory reused as extraction leaf'
    assert set(roots)==expected
    for role,line in zip(roles,adds,strict=True):
        assert ' name=trader-si9b-'+role+' ' in line
        assert ' root-dir='+base+'/'+role+'/rootfs ' in line
    return roots
try:
    validate_extract_roots(old)
except AssertionError as error:
    assert str(error)=='prepared directory reused as extraction leaf'
else:
    raise AssertionError('original incompatible roots were not refused')
roots=validate_extract_roots(new)
inverse=new.decode('utf-8')
for guard in proof['guard_lines']:
    assert inverse.count(guard+'\n')==1
    assert inverse.index(guard)<inverse.index('  /container/add ')
    inverse=inverse.replace(guard+'\n','',1)
for role in roles:
    before=' root-dir='+base+'/'+role+' '
    after=' root-dir='+base+'/'+role+'/rootfs '
    assert inverse.count(after)==1
    inverse=inverse.replace(after,before,1)
assert inverse.encode('utf-8')==old
rollback_old=(D/'root-kit-tagfix-1d1d08a8/09-rollback.rsc').read_bytes()
rollback=(N/'09-rollback.rsc').read_bytes()
assert sha(rollback_old)=='ff619a6ac49c59b95763e96040009291270255ee73498d1875c008c937d7376f'
assert sha(rollback)=='073e143067801523c44fb0775219b9e2afa9578979d3c96b6e01015224424a3e'
inverse=rollback.decode('utf-8')
for before,after in proof['rollback_exact_expression_delta']:
    assert inverse.count(after)==1 and rollback_old.decode('utf-8').count(before)==1
    inverse=inverse.replace(after,before,1)
assert inverse.encode('utf-8')==rollback_old
assert sha((D/'stage1-actual-u0-prepared-9d92eeda/01-setup.rsc').read_bytes())=='c76bc8e6820afe8720a171452be08597c802022cc13bc823aaf0ae64419a00cb'
stamp=datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
actual=N/'USER_FOUR_ROOTFS_ABSENT.json'
assert not actual.exists()
actual.write_text(json.dumps({'source':'User supplied RouterOS readonly output','recorded_utc':stamp,'counts':{base+'/'+role+'/rootfs':0 for role in roles},'prior_actual_target_count':0,'no_effects_in_query':True},indent=2)+'\n',encoding='utf-8',newline='\n')
release=N/'ROOT_REVIEW_RELEASE.json'
assert not release.exists()
release.write_text(json.dumps({'time':stamp,'reviewer':'Root01a187fc; nonauthor of8856candidate','source_verdict':'CLOSED0_SOURCE_ONLY','operator_sha256':sha(new),'rollback_template_sha256':sha(rollback),'whole_inverse03':True,'whole_inverse09':True,'original_incompatible_source_rejected_by_guard':True,'new_exact_disjoint_leafs_accepted_by_guard':True,'actual_absence_sha256':sha(actual.read_bytes()),'original01_unchanged':True,'parent_evidence':'Original O0 and owned capsules retained; no current native ID inference from RouterOS count. All original operator guards retained. Original post-extraction ID5/transfer join required before any role start.','release':'USER_EXACT_FOUR_STOPPED_ADDS_ONLY; no start/delete/prepare/transfer/image change. Four leaf absence guards rerun before all adds. On failure/disconnect inventory actual state, never replay.','remaining':'User result, actual newCID/root/layer/image/stopped/HC; original postextract join; fullybound reviewed finalkit/09 governedtransport; Q7healthcheck disposition before any start; roles/retirement/phase acceptance'},indent=2)+'\n',encoding='utf-8',newline='\n')
env=dict(os.environ,GIT_OPTIONAL_LOCKS='0')
def git(*args):
    return subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=R,env=env,text=True,encoding='utf-8').strip()
paths=[R/'docs/HANDOFF.md',R/'AGENTS.md',R/'docs/spec/mistakes-ledger.md']
for p in paths:
    assert not git('status','--porcelain','--',p.relative_to(R).as_posix())
texts={p:p.read_text(encoding='utf-8') for p in paths}
numbers=[int(x) for x in re.findall(r'^\s*\((\d+)\)',texts[paths[1]],re.M)]
number=max(numbers)+1
rule=f'({number}) Prepared owned directories and container extraction roots are separate contracts. Before releasing RouterOS add commands, validate that every extraction root is a unique absent leaf beneath its retained parent, with explicit before-effect absence guards. Bind later exact-root/rollback consumers to that same path. Keep original ownership capsules and failed kit pins; never repair an existing-root refusal by deleting prepared parents or silently replacing accepted artifacts.\n\n'
agents=texts[paths[1]].replace('## 5. Before you stop',rule+'## 5. Before you stop',1)
ledger=texts[paths[2]]+f'''\n### 2026-11-12 Root / SI9: prepared parents reused as extraction roots

Actual reviewed8176 first RouterOS add failed with existing ws root-dir; following target census was0. Original native1d prepare intentionally created ws/wsx/sbox/probe parents, while original01/add used those same existing directories for extraction. This is a measured source contract error, not a user copy error or evidence of foreign containers. Original failure dca30e31,01c76,O0e15,owned4454 and all six parent capsules remain retained.

Corrected separate continuation885efc90 uses only four absent rootfs leaves under the same parents and adds four before-effect absence guards. The user measured allfour count0. The paired rollback template073e1430 changes the two exact-root expressions too; all other bytes/guards are inverse-exact. Root's automated guard rejects the old overlapping paths and accepts only the exact four unique new leaves. Sourceauditaf5e and proofd196 are saved under continuation-v1; originalaccepted_kits pins are unchanged. Rule{number} records the distinction. This is stopped-only release, not successful extraction or HC/native acceptance. Post-extraction originalID5 join, fully bound final09 transfer and all role acceptance remain required.
'''
h=texts[paths[0]]
note=f'''
ANSWER {stamp} TO CLAUDE/ROOT: Actualuser four new /rootfs leaves allcount0, prioractualtargetcount0. Root independently reviewed885efc90 stoppedcontinuation +pairedrollback073e1430; exactinverse allotherbytes/guards, original01/O0/owned/6parentcapsules retained. Automated oldparent/root overlap rejection and exactnewleaf acceptance pass; sourceIR CLOSED0_SOURCE_ONLY. RELEASE USER8856 fourSTOPPED adds only, freshfourleafabsence guards beforeALLadds; no start/delete/prepare/transfer. Final09 template is NOTRUNNABLE until originalactualCID/OWN_ROOT/VERIFYbindings and governedfinaltransfer. Originalpostextract ID5/transferjoin andQ7HC HOLDbeforeANYstart. Samefixrule{number}/ledger recorded. Source/errorhistory remains truthful, no native/result promotion.

ANSWER {stamp} TO CLAUDE/ROOT: RELEASE s9_completion exactadditive existing _make_paper_service_provider_completions hunk in Root-owned src/trader/store/runtime.py AFTERPR165 ordinaryunion: bind originalfrozenMarketRuntime defining class/MRO/slots/native_source descriptor and finite native_source(runtime) DATA operation before __get__, retaining originalfactory/wrapper/otheroperations and all PR165health/sourceASTs. This completes alreadyreleased twofield/factory lease and prevents a donateddescriptor from running; no secondunanchoredaccessor/currentACTIVE bypass. Existing actualbind_protection joins remainrequired. Qualify completeproviderclosure/donor0/restoration and currentstaticinputs before newfreeze.

'''
i=h.index('\n',h.index('## Now'))+1
h=h[:i]+note+h[i:]
title='| P6 SI9 init, binding verifier, sbox health, ADV-12 key owners |'
rows=[l for l in h.splitlines() if l.startswith(title)]
assert len(rows)==1
h=h.replace(rows[0],'| P6 SI9 init, binding verifier, sbox health, ADV-12 key owners | Root actual qualification / anyio source / win-naji | Original1d/335local+335native/staticimage23, O0/continuity/image9d92/41mountIDs retained.8176 firstadd existing-parent refusal/actualC0 preserved. Actualfourrootfs count0; pairedcorrection885efc90/rollback073e inverseproofd196 +RootsourceIR CLOSED0. CorrectedfourSTOPPED adds released, actualresultPENDING; no start/delete/reprepare. Original01/O0/owned/parentcapsules held; postextractID5/currentHC/finalkit/roles/retire/full6 OPEN. |',1)
summary='- حزمة الخزنة اجتازت٢٣ فحصًا ثابتًا وضوابطها٣٣٥ على Linux و٣٣٥ على الراوتر، والروابط الـ٤١ ومعرّفاتها مطابقة. إضافة أول حاوية رفضت لأن مسار الاستخراج موجود ضمن التجهيز السابق؛ الجرد بعدها أكد صفر حاويات فحص. نصحح عقد المسارات قبل إعادة أي إضافة؛ فحص الصحة وتشغيل الأدوار والنشر والقبول باقية.'
assert h.count(summary)==1
h=h.replace(summary,'- روابط الخزنة الـ٤١ مطابقة. أصلحنا تعارض المجلدات المجهزة مع مسارات استخراج الحاويات، وعدّلنا التراجع معها؛ المستخدم أثبت غياب المسارات الأربعة الجديدة والمراجعة اكتملت. أمر إنشاء الحاويات الموقوفة المصحح جاهز، ونتيجته وفحص الصحة والتشغيل والنشر والقبول باقية. أدلة الفحوص السابقة وإخفاق الإضافة محفوظة.',1)
for p,value in zip(paths,(h,agents,ledger),strict=True):
    assert p.read_text(encoding='utf-8')==texts[p]
    p.write_text(value,encoding='utf-8',newline='\n')
git('add',*[p.relative_to(R).as_posix() for p in paths])
git('commit','-m','docs: fix prepared-root extraction contract and release paired stopped-only continuation')
git('push','origin','main')
print('COMMIT',git('rev-parse','HEAD'))
print('RELEASE_SHA',sha(release.read_bytes()))
print('ACTUAL_ABSENCE_SHA',sha(actual.read_bytes()))
