from pathlib import Path
import hashlib
import importlib.util
import json
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO'); Q=Path(__file__).resolve().parent; ATTEMPT=Q/'native-arm-current-17e86-v1'
assert hashlib.sha256((ATTEMPT/'run_once.py').read_bytes()).hexdigest()=='5f1925570b3f2489468b69234b5f3017ba604da1b73c353d459b1b0614105993'
assert hashlib.sha256((Q/'ROOT_CENSUS_SOURCE_REVIEW.json').read_bytes()).hexdigest()=='5847998c9b1c48405207c53150f5df58283659a2a5bc2d65a8396e50cdeda40a'
assert not (ATTEMPT/'ATTEMPT_STARTED.json').exists()
r={'status':'ROOT_SOURCE_REVIEW_CLOSED_ZERO_FINDINGS_ONE_ARM9_CALLER_RELEASED','current_head':'17e86d23221752ab2bddcdad597b763c54ec4948','source':'0ee9d5b226d8975f5cb24a81048ab14f0b7b224c','caller_sha256':'5f1925570b3f2489468b69234b5f3017ba604da1b73c353d459b1b0614105993','source_review_sha256':'5847998c9b1c48405207c53150f5df58283659a2a5bc2d65a8396e50cdeda40a','purpose':'ONE original official ordinary router-pytest B, actual affected9 on trader-test only','literal_AST_and_reserved_preflight':'PASS; five real selectors, nine cases, original Gate/source projection2410->2409 with only bootstrap.toml refusal','before_and_after':'All physical current/frozen Git files, HEAD/index/ZIP/caller/original source chain remain mandatory','old_installed_namespaces':'All three UNCONFIRMED, no deletion/adoption/replay','installed_attempt_released':False,'phase_accepted':False}
(ATTEMPT/'ROOT_RELEASE.json').write_text(json.dumps(r,indent=2)+'\n',encoding='utf-8')
status=('The native child-census remedy is source0ee9d5b22, current docs17e86d232, exact product9911ab69/testbb4e714a. '
 'Root ONE independent whole component review is CLOSED0, receipt5847998c9b1c48405207c53150f5df58283659a2a5bc2d65a8396e50cdeda40a. '
 'Only _RoleChildren plus four constants changes; inverse recovers exact original whole252 module, and all old tests plus waitpid-before-signal/final ECHILD/retire methods remain exact. '
 'Native ECHILD prevents adopting existing/hidden children before enabling subreaper. Full native procfs/self namespace/status/PID/PPID/birth census rechecks actual identities; missing/denied/malformed/changed data never becomes empty, disappearing foreign entries require both ECHILD and pidfd ESRCH. '
 'Actual x86 affected9 strict PASS/no skips, raw46c0bd75 on full2410/ZIP3218a9ad with held source/image; no old35/19 replay. '
 'Root now RELEASES ONE official current-head ordinary ARM9 caller5f192557, current full2410/ZIPe7db8a9d and original snapshot projection2409, label P6-ROLE-CENSUS-17E86-ARM. '
 'Source stays immutable through native afterguards. Evidence: .cache/p6-full-closure/sbox-role-installed-cohort-20261106/native-namespace-source-remedy-20261107/child-census-remedy-v1. '
 'This is changed-platform census qualification BEFORE any installed retry, not Root/Role acceptance. Last installed raw49a09d28 and two earlier failures remain RED, all three namespaces retirement UNCONFIRMED; no cleanup/adoption/replay. '
 'Next: actual ARM9 terminal, then only a source-bound genuine installed packet/caller if qualified. Current whole gates, integrated acceptance, verified merges, final image/release/deploy and full5/6 remain open.')
spec=importlib.util.spec_from_file_location('record',ROOT/'.cache/continuation-20261024/record_terminal_20261105.py'); mod=importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
mod.update(ROOT,head,'docs: close native census source review and release exact router platform check',[
 ('- **P6 native ARM installed role control CURRENT','- **P6 native ARM installed role control CURRENT (E11 author / Root01a187fc reviewer / win-naji; PR140 DRAFT):** '+status),
 ('| P6 native ARM installed role control |','| P6 native ARM installed role control | E11 author / Root01a187fc reviewer / win-naji; PR140 DRAFT | '+status+' |')],
 '- ROOT نجح تصريح الاتصال المحلي وسُلّم للدمج. أُغلقت مراجعة تصحيح حصر العمليات بلا ملاحظات؛ فحصه على نواة الراوتر هو التالي قبل محاولة التشغيل.',True)
