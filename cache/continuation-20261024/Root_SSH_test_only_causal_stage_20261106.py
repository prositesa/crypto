from pathlib import Path
import hashlib
import json
import runpy
import subprocess
import sys
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-attestd-runkinds';C=R/'.claude/worktrees/p6-arch-review-60ab'
T=R/'.cache/p6-full-closure/claude-integrated-review-pr48-20261105/root-ssh-continuity-v2'
api=runpy.run_path(str(R/'.cache/continuation-20261024/record_terminal_20261105.py'))
def sha(b):return hashlib.sha256(b).hexdigest()
name='tests/unit/deploy/test_image_supervisor.py';candidate=(T/'files'/name).read_bytes()
assert sha(candidate)=='3619aac56fb0dc40177de74212b4d4914d7b3055b846d342fdad8200dbf1f149'
assert sha((W/name).read_bytes())=='1394e24d5ec80df4de33f7a4a18b047cfe3e3d308b08dacf858f1081911c5243'
assert api['checked'](W,'git','rev-parse','HEAD')=='3e18d635f76ba93d70d35cd80ea6d8ba91d2bc4b' and not api['checked'](W,'git','status','--porcelain')
# The production repair is not adopted: only its independently reviewed causal
# fixture is staged, against unchanged actual125/163 production.
assert sha((W/'deploy/router/supervisor.py').read_bytes())=='df4448cc8f63444eb7af00ab07ed6db423c8f5602d7fc8451957e6a9e594beca'
assert sha((W/'deploy/router/supervisor_image.py').read_bytes())=='a106345c25ea79f7ffe7edcf237ae5a98d8eb0b880c177d9c6abd97339e648bf'
canonical=(R/'docs/HANDOFF.md').read_bytes();prior=(W/'docs/HANDOFF.md').read_bytes();lines=canonical.decode('utf-8').splitlines()
pfx='- **P6 Root SSH management continuity residual CURRENT';state=next(x for x in lines if x.startswith(pfx)).split(':** ',1)[1]
state=('CURRENT THISTESTONLYCOMMIT TEST_ONLY_CAUSAL_STAGE_NOT_READY: adoptsONLY WHOLEtest_image_supervisor.py1394→3619 fromfrozenV2, NOTproductionV2/V3/kernel/sourceadoption; productionEXACT163bab/125df4448+coupledpins, separateinstallationfixture3046held. '
 'RootcriticalIR6658 otherwiseboundsall7+317oldasserts; OPEN1P2 postreplacePIDsource repairstillE11V3cache. FIRSTofficialARM oldpublicIMAGErun_services sixDATAfaultcases+existingmissingPIDdenialcontrol+changedownedPIDprobe (countsfromactualcollection) pending onactualGitfullsource. No missingfactoryAttributeError baseline: selectedrealoldIMAGE onlyusesoriginalAPIs/DataKernel methodsavailable; newactualKernelfactory/RootFS testsNOTselected. '
 'Datafaults arecall-orderonly/notnativeRoot/SSHavailabilityproof; missingPIDdenial isexistingnegativecontrol, ownedprobe fixonlydevelopmentimportnamespace/allnativePIDparentticks5sasserts held. No old570replay/no productauthority/phaseacceptance. '+state)
repls=[(pfx,pfx+' (Root01a187fc / e11_integrated_review / win-naji):** '+state),
 ('| P6 Root SSH management continuity residual |','| P6 Root SSH management continuity residual | Root01a187fc / e11_integrated_review / win-naji | '+state+' |')]
for key,value in repls:
    ix=[i for i,x in enumerate(lines) if x.startswith(key)];assert len(ix)==1;lines[ix[0]]=value
mark=lines.index('## ملخص للمستخدم (Arabic summary for the user)');end=next(i for i in range(mark+1,len(lines)) if lines[i].startswith('## '))
lines[mark+1:end]=[x for x in lines[mark+1:end] if not x.startswith('- ROOT ')]
summary='- ROOT أُضيفملفاختبارSSH وحده كخطوةسببيةعلىمصدرالإنتاجالقديمالمثبت؛ إصلاحالإنتاجمازالينتظرتصحيحالمراجعة. سنفحصحالاتIMAGE المحددةوضابطالهوية، دونتشغيلمنتجبديلأواعتبارمحاكاةمنفذDATA إثباتSSH فعليًا.'
lines.insert(mark+2,summary);lines.insert(mark+3,'')
assert (R/'docs/HANDOFF.md').read_bytes()==canonical and (W/'docs/HANDOFF.md').read_bytes()==prior
(W/name).write_bytes(candidate);(W/'docs/HANDOFF.md').write_bytes(('\n'.join(lines)+'\n').encode('utf-8'))
subprocess.run(['git','diff','--check'],cwd=W,check=True);subprocess.run(['git','add',name,'docs/HANDOFF.md'],cwd=W,check=True)
assert set(api['checked'](W,'git','diff','--cached','--name-only').splitlines())=={name,'docs/HANDOFF.md'}
subprocess.run(['git','commit','-m','test: stage public SSH continuity counterfactual controls before production repair'],cwd=W,check=True)
head=api['checked'](W,'git','rev-parse','HEAD');subprocess.run(['git','push','origin','claude/p6-attestd-runkinds'],cwd=W,check=True)
assert api['checked'](W,'git','ls-remote','origin','refs/heads/claude/p6-attestd-runkinds').split()[0]==head
main=api['update'](R,api['checked'](R,'git','rev-parse','HEAD'),'docs: pin test-only SSH counterfactual stage without adopting pending production',[(k,v.replace('THISTESTONLYCOMMIT',head)) for k,v in repls],summary,cleanup_root_summaries=True)
(T/'ACTUAL_TEST_ONLY_ADOPTION.json').write_text(json.dumps({'source':head,'main':main,'production_exact':'163bab73401e73542a60495acad3c8a82901a545','adopted_only':name,'not_production_V2_adoption':True,'native_pending':True},indent=2)+'\n',encoding='utf-8')
assert not api['checked'](C,'git','status','--porcelain');subprocess.run(['git','checkout','--detach',head],cwd=C,check=True)
label='P6-SSH-PUBLIC-CAUSAL-OLD-20261106';A=R/'.cache/continuation-20261024/linux-archives'/label
subprocess.run([sys.executable,'-I','-B',str(R/'.cache/continuation-20261024/freeze_committed_source.py'),str(C),label],cwd=R,check=True)
selectors=[name+'::test_product_data_or_pid_io_refusal_selects_only_maintenance',name+'::test_liveness_never_accepts_a_failed_pid_receipt',name+'::test_actual_owned_process_identity_matches_parent_and_self_kernel_views']
subprocess.run([sys.executable,'-I','-B',str(R/'.cache/continuation-20261024/run_existing_tree_router.py'),str(C),str(A),'P6-SSH-PUBLIC-CAUSAL-OLD-ARM',*selectors],cwd=R,check=True)
