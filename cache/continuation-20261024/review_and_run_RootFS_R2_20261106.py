from pathlib import Path
import hashlib
import json
import runpy
import subprocess
import sys
R=Path('C:/Users/NSDAA/CRYPTO');T=R/'.cache/p6-full-closure/ssh-maintenance-r2-3609'
new=R/'.cache/p6-full-closure/root_supplement_ssh_r2_20261106.py';old=R/'.cache/p6-full-closure/root_supplement_ssh_20261106.py'
api=runpy.run_path(str(R/'.cache/continuation-20261024/record_terminal_20261105.py'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
assert sha(new)=='0e72f0a0b3f8b5e85298ef7df367bb43834cb1c467cfe061079a6e9daa2cb546'
assert sha(old)=='bae94ae9788a1146709b8de1f6419ba3c43eeb8702e83ab85ed162dfb4bbce23'
assert sha(T/'DRIVER_SOURCE_READY.json')=='17746680f1b3e4c9fd3ab2d4b58df24c5c39d90a1812c9ea6213cba5a5b39ab2'
inverse=new.read_bytes()
for a,b in {
 b'ssh-maintenance-r2-3609':b'ssh-maintenance-43e1',
 b'P6-ROOT-SSH-MAINTENANCE-R2-3609':b'P6-ROOT-SSH-MAINTENANCE-43E1',
 b'360938d9a749dd0d439107cf1b481685d6db518e':b'43e1ee00c8f160f0d5c4acf42d4418446a77b063',
 b'75a439dfdc50e20b2b00951ff6a4f4b8b33205d10fb920961b7c49863bb7f194':b'46adfb2795802e71ed899afd4fa51373fbc441c2a4bf9fcb14b980630f71859b',
 b'8f53af43881d97d98d08f7d551f9c10e98202cb10445ff3c13f79af9035ef7e6':b'f27117cf0c6317b6e07777ad914d8f99a08c9faf5ea9444f84af2f2ee2f0147f',
 b'd9d22eecec1942982794abbb6264e4620e326a93cd82f0789a2be0a5398b3e6c':b'40a72015e4ab4180b94b0f28da8d0f62bddba4f2497e5edc40093561d0691431',
}.items():
    assert a in inverse;inverse=inverse.replace(a,b)
assert inverse==old.read_bytes(),'R2 only pinned new source/target/label delta'
review={'reviewer':'Root01a187fc nonauthor','verdict':'CLOSED_0_DRIVER_DELTA','driver_sha256':sha(new),'all_other_bytes_exact_R1':True,'fresh_pureGit_source':'360938d9a749dd0d439107cf1b481685d6db518e','native_pending':True,'limits':'RootFSonly; originalR1failedbeforeothergroups, no ordinarypassedtestreplay/noSSHARMreleaseacceptance'}
(T/'ROOT_INDEPENDENT_DRIVER_REVIEW.json').write_text(json.dumps(review,indent=2)+'\n',encoding='utf-8')
lines=(R/'docs/HANDOFF.md').read_text(encoding='utf-8').splitlines();prefix='- **P6 Root SSH management continuity residual CURRENT';state=next(x for x in lines if x.startswith(prefix)).split(':** ',1)[1]
state+=' RootFS R2 runner0e72/READY1774/Root inverse delta IR CLOSED0 dispatched on immutableactual360938d9/full2309ZIP8f53af43/manifest75a4, WHOLEmanuald9d22 with constructor fixture fix. Kernelc799/image4108 unchanged. Unique P6-ROOT-SSH-MAINTENANCE-R2-3609; require exact genuine module report/RUN5 keys/source/image/ZIP pre-post/census/nlink1/own-label removal, original max6 semaphore. R1oldbae/43e1/3c1 remainsRED/partial, all remaining manual groups still unqualified pendingR2; no synthesized control counts, SSH/ARM/factory/release claim.'
api['update'](R,api['checked'](R,'git','rev-parse','HEAD'),'docs: qualify fresh RootFS source and bounded second dispatch',[(prefix,prefix+' (Root01a187fc / E11 fixture / UID RootFS runner / win-naji):** '+state),
 ('| P6 Root SSH management continuity residual |','| P6 Root SSH management continuity residual | Root01a187fc / E11 fixture / UID RootFS runner / win-naji | '+state+' |')],
 '- ROOT أُغلقت مراجعة سائق RootFS الثاني وثُبت مصدره المصحح. بدأ فحص الحالة التي أوقفت المحاولة الأولى وبقية ضوابط الملفات وكتابة PID، مع حفظ الفشل السابق وعدم إعادة الحالات العادية الناجحة. النتيجة لم تصدر بعد.',cleanup_root_summaries=True)
subprocess.run([sys.executable,'-I','-B',str(new),str(T),'P6-ROOT-SSH-MAINTENANCE-R2-3609','root-ssh-maintenance'],cwd=R,check=True)
