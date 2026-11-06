from pathlib import Path
import json
import runpy
import subprocess
import sys
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-attestd-runkinds';C=R/'.claude/worktrees/p6-arch-review-60ab'
api=runpy.run_path(str(R/'.cache/continuation-20261024/record_terminal_20261105.py'))
assert api['checked'](W,'git','rev-parse','HEAD')=='163bab73401e73542a60495acad3c8a82901a545'
canonical=(R/'docs/HANDOFF.md').read_bytes();prior=(W/'docs/HANDOFF.md').read_bytes()
lines=canonical.decode('utf-8').splitlines();repls=[]
for prefix,rowprefix in [('- **P6 installation empty DATA withdrawal fixture CURRENT','| P6 installation empty DATA withdrawal fixture |'),('- **P6 Root SSH management continuity residual CURRENT','| P6 Root SSH management continuity residual |')]:
    line=next(x for x in lines if x.startswith(prefix));state=line.split(':** ',1)[1]
    state+=' BEFOREANYnewfixture/kerneladoption FIRSTactualold4 nativeARMqualificationCLAIMED: immutableactualproduction163bab+existingWHOLEfixtures (nooverlays/newAPIcalls), twoWHOLEfunctions emptyinstallation3cases+ownedprocess1. SourcefullGit/ZIP/physicalbeforeafter strictguard; earlier570P4Fheadunknownnotretroqualified. Actualoldfrozenrunpending; onlyfailedorconcretelyaffectedcontrols, no570replay. NextRootIR/cacheadoptionafterterminal; testsONLYofficialtrader-test .3, no P0replay/productdata/powerchanges.'
    repls.append((prefix,line.split(':** ',1)[0]+':** '+state))
    oldrow=next(x for x in lines if x.startswith(rowprefix));parts=oldrow.split('|',3);repls.append((rowprefix,'|'+parts[1]+'|'+parts[2]+'| '+state+' |'))
summary='- ROOT يُجمّدالمصدرالحالي قبلإصلاحfixtures المشرف، لفحصحالاتالإخفاقالقديمةالمحددةفقطعلىالراوتر ببصمتهالحقيقية. هذايسد نقصربطالمصدر فيالسجلالقديم؛ لن نعيد٥٧٠نجاحًا أو ننقلالنتيجةإلىقبولكامل.'
for prefix,value in repls:
    ids=[i for i,x in enumerate(lines) if x.startswith(prefix)];assert len(ids)==1;lines[ids[0]]=value
mark=lines.index('## ملخص للمستخدم (Arabic summary for the user)');end=next(i for i in range(mark+1,len(lines)) if lines[i].startswith('## '))
lines[mark+1:end]=[x for x in lines[mark+1:end] if not x.startswith('- ROOT ')]
lines.insert(mark+2,summary);lines.insert(mark+3,'')
assert (R/'docs/HANDOFF.md').read_bytes()==canonical and (W/'docs/HANDOFF.md').read_bytes()==prior
(W/'docs/HANDOFF.md').write_bytes(('\n'.join(lines)+'\n').encode('utf-8'))
subprocess.run(['git','diff','--check'],cwd=W,check=True);subprocess.run(['git','add','docs/HANDOFF.md'],cwd=W,check=True)
subprocess.run(['git','commit','-m','docs: freeze actual old supervisor fixture controls before source remedies'],cwd=W,check=True)
branch=api['checked'](W,'git','rev-parse','HEAD');subprocess.run(['git','push','origin','claude/p6-attestd-runkinds'],cwd=W,check=True)
assert api['checked'](W,'git','ls-remote','origin','refs/heads/claude/p6-attestd-runkinds').split()[0]==branch
main=api['update'](R,api['checked'](R,'git','rev-parse','HEAD'),'docs: point to exact current supervisor failed-control baseline',[(k,v+' SourceFreezeDoc'+branch if k.startswith('- **') else v) for k,v in repls],summary,cleanup_root_summaries=True)
assert not api['checked'](C,'git','status','--porcelain')
subprocess.run(['git','checkout','--detach',branch],cwd=C,check=True)
label='P6-SUPERVISOR-ACTUAL-OLD4-20261106';A=R/'.cache/continuation-20261024/linux-archives'/label
subprocess.run([sys.executable,'-I','-B',str(R/'.cache/continuation-20261024/freeze_committed_source.py'),str(C),label],cwd=R,check=True)
selectors=['tests/unit/deploy/test_brain_installation_owner.py::test_empty_operation_requires_independent_absence_and_same_generation',
 'tests/unit/deploy/test_image_supervisor.py::test_actual_owned_process_identity_matches_parent_and_self_kernel_views']
print(json.dumps({'source':branch,'main':main,'selectors':selectors,'phase_closed':False}),flush=True)
subprocess.run([sys.executable,'-I','-B',str(R/'.cache/continuation-20261024/run_existing_tree_router.py'),str(C),str(A),'P6-SUPERVISOR-OLD4-ARM',*selectors],cwd=R,check=True)
