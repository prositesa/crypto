from pathlib import Path
import ast
import hashlib
import json
import runpy
import subprocess
import sys
R=Path('C:/Users/NSDAA/CRYPTO');T=R/'.cache/p6-full-closure/ssh-maintenance-43e1';driver=R/'.cache/p6-full-closure/root_supplement_ssh_20261106.py'
api=runpy.run_path(str(R/'.cache/continuation-20261024/record_terminal_20261105.py'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
assert sha(driver)=='bae94ae9788a1146709b8de1f6419ba3c43eeb8702e83ab85ed162dfb4bbce23'
assert sha(T/'DRIVER_SOURCE_READY.json')=='888d84a12d860369e9d8d9b928e6fe57bf526c067e9e724bc86d37cb64769dec'
assert sha(R/'.cache/p6-full-closure/root_supplement_lookup29_20261106.py')=='0d797cd4ee8ca8985919b18c41e457601b41e2b4cbaf7c47dd76f85aef074ad7'
ready=json.loads((T/'DRIVER_SOURCE_READY.json').read_text(encoding='utf-8'));assert ready['old_cases_guards_exact_inverse_bytes']
text=driver.read_text(encoding='utf-8');ast.parse(text)
assert text.count("CASES['root-ssh-maintenance'] =")==1
assert "and set(native)=={'started_utc','machine','python','max_rss_kib','steps'}" in text
assert "and set(report)=={'status','ssh_or_release_accepted'}" in text
assert "qualified = qualified and owned_after == ''" in text
assert sha(T/'manifest.json')=='46adfb2795802e71ed899afd4fa51373fbc441c2a4bf9fcb14b980630f71859b'
source=T/'source';old=ast.parse((source/'tests/unit/deploy/test_supervisor.py').read_text(encoding='utf-8'))
current=ast.parse((R/'.claude/worktrees/p6-attestd-runkinds/tests/unit/deploy/test_supervisor.py').read_text(encoding='utf-8'))
for name in ('_root_maintenance_native_case','_root_pid_write_fault_case'):
    a=next(n for n in old.body if isinstance(n,ast.FunctionDef) and n.name==name);b=next(n for n in current.body if isinstance(n,ast.FunctionDef) and n.name==name)
    assert ast.dump(a)==ast.dump(b)
assert sha(source/'deploy/router/supervisor.py')==sha(R/'.claude/worktrees/p6-attestd-runkinds/deploy/router/supervisor.py')=='c799874b734d84b96604ac82fa98d6e9b66acc3aba2d7ef13571edea938818f7'
assert sha(source/'deploy/router/supervisor_image.py')==sha(R/'.claude/worktrees/p6-attestd-runkinds/deploy/router/supervisor_image.py')=='4108765e08b0270ee1630243024710b1cf03c45dc9ad11e2626b2eeec109daa9'
review={'reviewer':'Root01a187fc nonauthor','verdict':'CLOSED_0_DRIVER_SOURCE_ONLY','driver_sha256':sha(driver),'base_inverse_proof':ready['inverse_proof_sha256'],'exactone_closed_case':True,'genuine_report_no_synthesized_count':True,'original_RUN_five_keys_snapshot_install_run_strict':True,'own_label_empty_before_after':True,'source_manifest_ZIP_nlink_image_before_after':True,'original_max6_semaphore':True,'current_manual_AST_and_production_exact_frozen43':True,'limits':'x86RootFSonly; noSSH/ARM/factory/release/phaseacceptance'}
(T/'ROOT_INDEPENDENT_DRIVER_REVIEW.json').write_text(json.dumps(review,indent=2)+'\n',encoding='utf-8')
lines=(R/'docs/HANDOFF.md').read_text(encoding='utf-8').splitlines();prefix='- **P6 Root SSH management continuity residual CURRENT'
state=next(x for x in lines if x.startswith(prefix)).split(':** ',1)[1]
state+=' RootFS runner bae94a/READY888d/Root independent source review CLOSED0_DRIVER now dispatched: unique P6-ROOT-SSH-MAINTENANCE-43E1, immutable pureGit43e1/2309ZIPf271/manifest46ad/private nlink1. Later6614 fixtures differ only ordinary expectations; actual production and both manual functions/main are held, no false HEAD-held claim. Original semaphore queues one native x86 Root container without exceeding6. Result pending; require genuine ROOT_MAINTENANCE_FS_ONLY_PASS only, strict source/image/RUN/label-removal proofs. Not actual SSH, ARM or release acceptance.'
api['update'](R,api['checked'](R,'git','rev-parse','HEAD'),'docs: qualify bounded SSH RootFS runner before native dispatch',[(prefix,prefix+' (Root01a187fc / e11 source / UID RootFS runner / win-naji):** '+state),
 ('| P6 Root SSH management continuity residual |','| P6 Root SSH management continuity residual | Root01a187fc / e11 source / UID RootFS runner / win-naji | '+state+' |')],
 '- ROOT أُغلقت مراجعة سائق RootFS المحدد، وبدأ تشغيله المعزول على مصدر مجمد مطابق للإنتاج الحالي في هذا النطاق. ينتظر دوره بموزع الحاويات الرسمي عند امتلائها؛ لا نتيجة بعد، ولا قبول لتشغيل SSH أو للنشر من هذا الفحص.',cleanup_root_summaries=True)
subprocess.run([sys.executable,'-I','-B',str(driver),str(T),'P6-ROOT-SSH-MAINTENANCE-43E1','root-ssh-maintenance'],cwd=R,check=True)
