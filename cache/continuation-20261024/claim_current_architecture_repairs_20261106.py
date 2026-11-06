from pathlib import Path
import hashlib
import json
import runpy
import shutil

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-attestd-runkinds'
P=R/'.cache/p6-full-closure/p6-account-control-H2-20261105/logout-producer'
A=R/'.cache/continuation-20261024/linux-archives/P6-CURRENT-MAIN-STORAGEFIX-20261106'
label='P6-CURRENT-INPUT-ARCH36-ARM-R2';raw=W/'.cache/linux-gate'/label/'run-0001'
summary=json.loads((raw/'summary.json').read_text(encoding='utf-8'))
result=json.loads((A/(label+'-result.json')).read_text(encoding='utf-8'))
assert summary['verdict']=='RED' and summary['router']['removed'] is True
assert summary['steps']['pytest-B']['report']['outcomes']=={'failed':2,'passed':87}
assert result['source_archive_identity_held_before_after'] is True and result['log_sha256']=='5209528b5e0f1f7523543e5bdaa420c8543a146ebd23409d7e1c1e733a6d4305'
T=P/'current-architecture-repair-20261106';assert not T.exists();T.mkdir()
for f in raw.iterdir():
 if f.is_file():shutil.copy2(f,T/f.name)
paths=['src/trader/sys/service/admin_composition.py','src/trader/sys/service/app.py','src/trader/store/runtime.py',
 'tests/unit/service/test_admin_composition.py','tests/unit/service/test_safety_provision_entry.py','tests/unit/store/test_execution_runtime.py']
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
assert all((W/n).is_file() for n in paths)
claim={'owner':'Root01a187fc / win-naji; no metadata-author path overlap','branch':'claude/p6-attestd-runkinds','source':'f32470978c839e2dc3ec0c548294e58fe0cbd9ea',
 'effective_scope':'Existing P6 High3 boot/init source repair; Brainc588/SI7298/precedenceebf5 unchanged; actual architecture failure first proves defect.',
 'new_six_path_lease':{n:sha(W/n) for n in paths},
 'goal':'Normalize raw SQLite startup/preparation/close failures at genuine Store-owned boundary, remove direct SQL library imports from two Core service modules, retain exact fail-closed health/provision semantics; no alias/grant/broadcatch workaround.',
 'Scope2_already_Root_owned':{'path':'tests/architecture/rules/scope_brain.py','extra_row':'ONE imports socket for src/trader/sys/service/brain_account_operation.py; native SO_PEERCRED only on supplied owned AF_UNIX socket/uid1120, no connect/send/destination/UID/restricted permission.',
  'classification':'PERMISSION_WIDENING >=CORE/TW7/SB/IMAGE asapplicable, required native gates/review preserved; actualnativeKernelUIDcheck not removed to pass.'},
 'native':'Originalf32489=87P2F520952/sourceheld/removedtrue; oldbusy2be waszero tests and retained. Rerunfailed2+actuallychangedboot/store scope only after repair, no87 replay.',
 'Rootmanuals':'2helper+2storage native manual bodies exited0, exactreports/source/imageheld; driver incorrectly requires absent native.complete field in RUN schema; originalsUNQUALIFIED preserved, offline strict RUN-schema rejudge next, no4testreplay.',
 'phase_closed':False}
(T/'ROOT_REPAIR_CLAIM.json').write_text(json.dumps(claim,indent=2)+'\n',encoding='utf-8')
api=runpy.run_path(str(R/'.cache/continuation-20261024/record_terminal_20261105.py'))
ls=(R/'docs/HANDOFF.md').read_text(encoding='utf-8').splitlines();replacements=[]
for prefix in ('- **P6 genuine HUMAN account LOGOUT/REMOVE producer CURRENT','| P6 genuine HUMAN LOGOUT/REMOVE producer |'):
 line=next(x for x in ls if x.startswith(prefix))
 line+=(' ACTUALcurrentarch36selectors=>89cases:87PASS2FAIL520952 onf3242309/ZIPfc0426/pack2308bootstraponly/removedtrue/sourceheld. '
  'SQLboundary directsqlite3 inadmin_composition/app andungrantednativeCoreowner socketimport areactualRED; Rootclaims exact6bootStorepaths+existingRootScopeBrain single import-only row BEFORErepairs. '
  'No SQLrule relaxation/socketUIDcheck removal/87replay. Initialattempt2be wasbusy k61beforecollection, saved+RootremoteattemptABSENT; R2executedactual89. '
  'NativeRoothelper2 andstorage2 bodies nowexit0/exactboundedreports (logsdbcc0/54a284, source/imageheld), driverRUNschema absentcomplete flagcausesUNQUALIFIED; preserveoriginals/rejudgeOFFLINEstrictschema, no4replay. '
  'RootserializedScopeproposal1233/4e74 isnotyetadopted; newpreciseimport-onlyrowpendingexplicitclaim/gates. Lookup31cacheauthorsstillactive/full5/6OPEN.')
 replacements.append((prefix,line))
head=api['update'](R,api['checked'](R,'git','rev-parse','HEAD'),'docs: preserve native architecture failures and claim exact boundary repairs',replacements,
 '- ROOT فحص المعمارية اكتمل87 نجاحًا وإخفاقين محددين؛ حُجز إصلاح حد قاعدة البيانات وتصريح قراءة هوية الطرف المحلي. ضوابط Root الأربعة أنهت التنفيذ بنجاح لكن سائق الاعتماد أخطأ في صيغة الإيصال؛ ستُراجع الإيصالات دون إعادة الفحوص. القبول الكامل والنشر ما زالا مفتوحين.',cleanup_root_summaries=True)
proof={'claim_main_head':head,'claim_sha256':sha(T/'ROOT_REPAIR_CLAIM.json'),'source_authoring':'ROOT_SIX_PATHS+EXACT_SCOPE_IMPORT_ROW_AUTHORIZED','phase_closed':False}
(T/'CLAIM_PUSH_PROOF.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
print(json.dumps(proof),flush=True)
