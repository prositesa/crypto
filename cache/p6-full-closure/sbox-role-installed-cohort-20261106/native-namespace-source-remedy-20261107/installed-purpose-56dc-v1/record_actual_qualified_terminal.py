from pathlib import Path
import hashlib
import importlib.util
import json
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO'); Q=Path(__file__).resolve().parent
p=Q/'ACTUAL_CANONICAL_REPORT_QUALIFICATION.json'; assert hashlib.sha256(p.read_bytes()).hexdigest()=='947afff7c5e7b78db9493160cc0f7ca1494873b873b87bf92fc728d6553adf59'
r=json.loads(p.read_text(encoding='utf-8')); assert r['status']=='QUALIFIED_ACTUAL_INSTALLED_ARM_MAINTENANCE_COMPONENT_ONLY' and r['namespace_removed'] is True
status=('Actual official installed ARM maintenance component is GREEN and delivered on exact56dc0bb0e, native Root0/aarch64/Python3.14.8,18 oracle assertions/wait0, actual owned1010 bootstrap/FD3/caps/groups/NNP/root-only behavior and cleanup COMPLETE. '
 'This actual namespace role-aee50ba1e8b710dc993be5f15985e8cc and owned runtime prefixes were retired. Original source/index/all physical files/ZIP07c1c168/packet97231f20/callerfb931172 held before and after. '
 'Independent actual-report disposition947afff7 validates original official summary278c2e9a and reuses every original caller predicate with zero findings. It additionally validates actual RETAINED source tar79eb4052, every2409 source entry against frozen Git, payload tarbac74e4e/every7 payload bytes, binding01885504, native source map4f8cd929 and original source-guard held. '
 'Original caller RESULT remains RED_OR_HELD/raw0f55e95e because it looked in the worktree cache; original pinned router_role_main intentionally writes canonical Git-common cache. The actual unique official summary there is GREEN. No raw rewrite or native replay occurred; future callers must use that original canonical producer. '
 'Source/cohort integrated review424035a7 CLOSED0; census review5847998c and actual9 each remain separate valid evidence, historical35 not replayed/relabelled. '
 'Evidence .cache/p6-full-closure/sbox-role-installed-cohort-20261106/native-namespace-source-remedy-20261107/installed-purpose-56dc-v1/ACTUAL_CANONICAL_REPORT_QUALIFICATION.json; original report .cache/linux-gate/P6-ROLE-CENSUS-56DC-ARM/run-0001/summary.json. '
 'Runtime fixture was precreated; actual private mount creation, Root ciphertext import/init/pins/genesis/STATE/active slot/normal factory/final image are NOT accepted. Previous three failed installed namespaces still have UNCONFIRMED retirement and need separately qualified recovery, never deletion/adoption by inference. '
 'Afterguards release this exact source for docs result/integration; no unchanged component replay. Current full gates/integrated acceptance/verified merge/release/deploy/full5/6 remain open.')
infra=('Original PR142 full gate on immutable4b4ca48c9 is terminal INFRA/exit3: both pytest A/B exceeded the original timeout, duration10882.98s; Tools GREEN only, no whole passed counts or acceptance. '
 'Rawb6d52b2558bc9fc9e7c4966177b701a4513167917927d3da4a12bdf94a7718e1, all source/index/physical/ZIP2515b4/image afterguards held and own containers absent/check_errors[]. '
 'Both progress tails end around77 percent with no retained node/stack; Claude train5 seeded-test cause is NOT established for this run. No timeout change, fixture edit or replay. '
 'E11 recorded exact failure on branch4b11c066d; ACTUAL_TERMINAL_INFRA_RECORD.json SHA07c2d2712b796477b170e1df731c1386a0978c948b25a408ec35be95a981f7b9. '
 'Next: ordinary integrate exact same-SI9 proc successor1dcd5592d now that original afterguards are terminal; retain original INFRA, qualify affected inputs and diagnose actual full-gate blocking scope before any expensive rerun. '
 'Delivered focused/native components are not this whole gate. Actual Root import/init/pins/genesis/STATE/slot/normal startup, integrated whole review/verified merge/image/release/deploy and full5/6 remain open.')
spec=importlib.util.spec_from_file_location('record',ROOT/'.cache/continuation-20261024/record_terminal_20261105.py'); mod=importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
work=ROOT/'.claude/worktrees/p6-arm-installed-role'; head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=work,text=True).strip()
branch=mod.update(work,head,'docs: record genuine installed ARM maintenance acceptance and preserved collector fault',[
 ('- **P6 native ARM installed role control CURRENT','- **P6 native ARM installed role control CURRENT (E11 author / Root01a187fc reviewer / win-naji; PR140 DRAFT):** '+status),
 ('| P6 native ARM installed role control |','| P6 native ARM installed role control | E11 author / Root01a187fc reviewer / win-naji; PR140 DRAFT | '+status+' |')],
 '- ROOT فحص التشغيل والصلاحيات نجح رسميًا على الراوتر ونُظفت جولته، وثبتنا تطابق المصدر والحمولة الفعليين. خطأ جامع الأدلة محفوظ ولم نكرر الفحص. التهيئة والتشغيل الكامل والقبول النهائي ما زالت مطلوبة.',True)
head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
main=mod.update(ROOT,head,'docs: reconcile actual native maintenance pass and terminal private-source full gate INFRA',[
 ('- **P6 native ARM installed role control CURRENT','- **P6 native ARM installed role control CURRENT (E11 author / Root01a187fc reviewer / win-naji; PR140 DRAFT):** '+status+' Branch record '+branch+'.'),
 ('| P6 native ARM installed role control |','| P6 native ARM installed role control | E11 author / Root01a187fc reviewer / win-naji; PR140 DRAFT | '+status+' |'),
 ('- **P6 SI9 authenticated initialization and recovery CURRENT','- **P6 SI9 authenticated initialization and recovery CURRENT (Root01a187fc proc author / E11 integration and gate / win-naji; PR142 DRAFT):** '+infra),
 ('| P6 SI9 authenticated initialization and recovery |','| P6 SI9 authenticated initialization and recovery | Root01a187fc proc author / E11 integration and gate / win-naji; PR142 DRAFT | '+infra+' |')],
 '- ROOT فحص التشغيل والصلاحيات نجح رسميًا على الراوتر ونُظفت جولته. البوابة الكاملة للحزمة الخاصة توقفت بمهلة في الساقين؛ الأدلة محفوظة والسبب غير محسوم، ولا قبول كامل أو إعادة فحص بلا تشخيص.',True)
(Q/'QUALIFIED_TERMINAL_RECORDS.json').write_text(json.dumps({'branch_result':branch,'main_record':main,'qualification_sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'whole_phase_accepted':False},indent=2)+'\n',encoding='utf-8')
