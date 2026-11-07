from pathlib import Path
import hashlib
import importlib.util
import json
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO'); q=Path(__file__).resolve().parent
tree=root/'.claude/worktrees/p6-arm-installed-role'
observed=root/'.cache/p6-full-closure/sbox-role-installed-cohort-20261106/namespace-preflight-v1/v3/attempt-0001/RESULT.json'
facts=json.loads(observed.read_text(encoding='utf-8'))['observation']['kernel_metadata']['boot_id']
assert facts['fstatfs_type']==0x9fa0 and facts['identity'][3:5]==[65534,65534]
source=(tree/'deploy/router/supervisor.py').read_text(encoding='utf-8')
assert 'or os.fstat(descriptor).st_uid != 0' in source
claim={'status':'CONCRETE_NEXT_NATIVE_FRONTIER_CLAIMED_BEFORE_EDITS',
 'owner':'E11 author / Root independent review / win-naji',
 'branch':'codex/p6-arm-installed-role-control / SAME PR140 actual installed goal',
 'source_checkpoint':subprocess.check_output(['git','rev-parse','HEAD'],cwd=tree,text=True).strip(),
 'source_files':['deploy/router/supervisor.py (only image_role_identity fixed public boot metadata)','deploy/router/supervisor_image.py (coupled KERNEL_SHA only on PR140)','NEW tests/unit/deploy/test_image_role_kernel_view.py'],
 'actual_metadata_receipt_sha256':hashlib.sha256(observed.read_bytes()).hexdigest(),
 'actual_public_boot_metadata':facts,
 'source_sha256':hashlib.sha256(source.encode('utf-8')).hexdigest(),
 'finding':'image_role_identity requires kernel public boot_id st_uid0, but already measured real native procfs boot_id UID/GID65534. This would reject actual IMAGE Role and the new expected-peer policy producer. Do not spend a native retry to rediscover it.',
 'effective_scope':'Narrow public kernel-proc boot metadata compatibility, not ordinary Root file/process custody. Preserve _ProcCensus/native procfs magic/anchored fixed nofollow path, held/named stability, single link/read-only regular mode, canonical bounded UUID and native same Root PID/birth/namespace/pidfd checks. Actual Root process directory remains UID0. Do not hardcode65534 or infer CONFIG/time/global-clock/slot approval.',
 'sequence':'Existing b42 focused real-job-leaf source check must finish all source afterguards before any branch HEAD/source edit. Then commit this supplemental claim on the branch before source. PR131 has the same E11 author in a different tree: preserve its actual WIP first, ordinary merge genuine new kernel/coupled pin dependency without losing its new IMAGE policy source. No edits to frozen running PR142.',
 'tests':'Meaningful syscall metadata DATA controls for mapped public boot metadata, wrong fs/type/link/replacement and mandatory Root process custody; DATA is no Root authority. Actual installed native case later must still prove itself. Original35/19 unchanged tests are not replayed merely for the new fixed kernel input.',
 'native_release':False,'phase_accepted':False}
(q/'PUBLIC_BOOT_KERNEL_COMPATIBILITY_CLAIM.json').write_text(json.dumps(claim,indent=2)+'\n',encoding='utf-8')
spec=importlib.util.spec_from_file_location('record',root/'.cache/continuation-20261024/record_terminal_20261105.py')
record=importlib.util.module_from_spec(spec); spec.loader.exec_module(record)
head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=root,text=True).strip()
lines=(root/'docs/HANDOFF.md').read_text(encoding='utf-8').splitlines()
old=next(x for x in lines if x.startswith('- **P6 native ARM installed role control CURRENT'))
status=old.split('** ',1)[1]+' Root also traced a second concrete native prerequisite before another attempt: measured public procfs boot_id is UID/GID65534, while Kernel.image_role_identity demands UID0 for that kernel-owned file. Actual local Root process custody remains UID0 and is not relaxed. E11 owns the narrow kernel/public-metadata remedy plus coupled IMAGE pin and new whole DATA controls, under PUBLIC_BOOT_KERNEL_COMPATIBILITY_CLAIM.json. Existing job-path check finishes its source guards first; no new native attempt until the coherent source/dependency is reviewed and qualified. No repeated native run to rediscover the already measured mismatch.'
record.update(root,head,'docs: claim measured native public-boot compatibility before another role attempt',[
('- **P6 native ARM installed role control CURRENT','- **P6 native ARM installed role control CURRENT (E11 author / Root01a187fc reviewer / win-naji; PR140 DRAFT):** '+status),
('| P6 native ARM installed role control |','| P6 native ARM installed role control | E11 author / Root01a187fc reviewer / win-naji; PR140 DRAFT | '+status+' |'),
],'- ROOT التصحيح الفعلي لمسار التشغيل جارٍ. وفحص المصدر كشف تعارضًا آخر مع بيانات النظام التي قسناها مسبقًا على الراوتر، فأسندت إصلاحه قبل محاولة جديدة؛ لا إعادة لفحوص ناجحة ولا إعلان إغلاق.',True)
