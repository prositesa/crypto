from pathlib import Path
import hashlib
import json
import runpy
import shutil
import subprocess
import sys
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-attestd-runkinds';C=R/'.claude/worktrees/p6-arch-review-60ab'
A=R/'.cache/continuation-20261024/linux-archives/P6-SUPERVISOR-ACTUAL-OLD4-20261106'
T=R/'.cache/p6-full-closure/claude-integrated-review-pr48-20261105/brain-installation-empty-fixture-remedy-20261106'
api=runpy.run_path(str(R/'.cache/continuation-20261024/record_terminal_20261105.py'))
def sha(b):return hashlib.sha256(b).hexdigest()
assert sha((T/'SOURCE_READY.json').read_bytes())=='8fac84bc44f4adcf3a43ed683b5a75bb3fa07864a65d1bef9bcb626ba2b57901'
assert sha((T/'INDEPENDENT_SOURCE_REVIEW_UID.json').read_bytes())=='6a8c58ff685867152089fd6e3fb81b5fb70e2a39c05327308dffdb83ec9786c3'
result=json.loads((A/'P6-SUPERVISOR-OLD4-ARM-result.json').read_text(encoding='utf-8'));assert result['exit']==1 and result['source_archive_identity_held_before_after']
assert result['log_sha256']=='01a89c480ef404e0ab7fa9817267a7573676b86b0a705beda0b1f1b1c428af3c'
raw=C/'.cache/linux-gate/P6-SUPERVISOR-OLD4-ARM/run-0001';s=json.loads((raw/'summary.json').read_text(encoding='utf-8'))
assert s['router']['removed'] and s['complete'] and s['steps']['pytest-B']['report']['outcomes']=={'failed':3,'passed':1}
dest=A/'router-receipts';dest.mkdir(exist_ok=True)
for f in raw.iterdir():
    if f.is_file():
        target=dest/f.name
        if target.exists():assert target.read_bytes()==f.read_bytes()
        else:shutil.copyfile(f,target)
name='tests/unit/deploy/test_brain_installation_owner.py';old=(W/name).read_bytes();candidate=(T/'files'/name).read_bytes()
assert sha(old)=='6604594c7cf7f793bf5c45a8229ad3ad6d354ea70e093e931bc6a253c1c1d2b6'
assert sha(candidate)=='3046a8d4144c65d620663bafbcf1ec680f66a7b5b88433d544471af368b4b9b5'
assert api['checked'](W,'git','rev-parse','HEAD')=='5a03b4f3f15bdca00eb4bdcdb46ae37001ec0f41' and not api['checked'](W,'git','status','--porcelain')
assert name.encode('utf-8') not in (W/'src/trader_safebox/data/MANIFEST.toml').read_bytes()
canonical=(R/'docs/HANDOFF.md').read_bytes();prior=(W/'docs/HANDOFF.md').read_bytes();lines=canonical.decode('utf-8').splitlines()
state=('CURRENT THISFIXTURECOMMIT adoptsONEWHOLEtest_brain_installation_owner.py 660459→3046a8 afterREADY8fac/FREEZE0dc5/independentUIDIR6a8c CLOSED0SOURCE. ProductionEXACT163bab/kernel125df4448, nativeRootguards/UID/FSauthority untouched. '
 'All67oldAssertAST/order/othernamedfunctions exact; onlyclosedDATAwithdrawalportstub+separateimmutabletuple(events) evidence and3newasserts (exactowner/samegeneration/withdrawbetweenabsenceandfinalcommon; presentNOwithdraw). No fakeRoot/nativeapproval. AuthorRuff/format/strictmypyWHOLE1GREEN. '
 'FIRSTactualold4 nativeARM onrealGit5a03b4f3f/full2309ZIPe2883d0d ACTUAL1PASS3FAIL/log01a89c480ef404e0ab7fa9817267a7573676b86b0a705beda0b1f1b1c428af3c, source+archivebeforeAFTERheld/complete/removedtrue. TwoDATAfixturefails beforefinalcommon viaunmockednewwithdrawRootport; ownedPIDprobechildstdoutEMPTY separateloosenamespaceissueunderRoot7author. Earlier570P4Frawheadunknown NOTretroqualified; actualcurrentthreefailuresnowbound. '
 'FIRSTsamefunction3affectedcases remedyARM next (failed2+sharedpresentnegative/newwithdrawasserts), no570replay. Rootpublication/withdrawnativeFScontrols remainseparate. No sourcebudget/guard/deadline/PID/liveness/Rootprivilegechanges/fullphaseclaim/power/RouterOS/productdata acts.')
pfx='- **P6 Root SSH management continuity residual CURRENT';ssh=next(x for x in lines if x.startswith(pfx)).split(':** ',1)[1]
ssh+=' ACTUALCURRENTOLD4FINISHED5a03/full2309ZIPe288 nativeARM1P3F01a89c480ef404e0ab7fa9817267a7573676b86b0a705beda0b1f1b1c428af3c/sourceheld/removedtrue. Currentthreebasefailsboundwithoutretroqualifyingold570raw. SeparateONEWHOLEinstallationDATAfixture3046sourceadoptedTHISFIXTURECOMMIT (productionheld); ownedprobe1 belongsRoot7cache(namespacefix), remedytestsafterIR. ActualRoot7kernel/image/entrypointnativecausal/RootFS/fullgatesstillOPEN.'
repls=[('- **P6 installation empty DATA withdrawal fixture CURRENT','- **P6 installation empty DATA withdrawal fixture CURRENT (Root01a187fc / p6_parent_failure_cleanup / win-naji):** '+state),
 ('| P6 installation empty DATA withdrawal fixture |','| P6 installation empty DATA withdrawal fixture | Root01a187fc / p6_parent_failure_cleanup / win-naji | '+state+' |'),
 (pfx,pfx+' (Root01a187fc / e11_integrated_review / win-naji):** '+ssh),
 ('| P6 Root SSH management continuity residual |','| P6 Root SSH management continuity residual | Root01a187fc / e11_integrated_review / win-naji | '+ssh+' |')]
for key,value in repls:
    ix=[i for i,x in enumerate(lines) if x.startswith(key)];assert len(ix)==1;lines[ix[0]]=value
mark=lines.index('## ملخص للمستخدم (Arabic summary for the user)');end=next(i for i in range(mark+1,len(lines)) if lines[i].startswith('## '))
lines[mark+1:end]=[x for x in lines[mark+1:end] if not x.startswith('- ROOT ')]
summary='- ROOT الفحصالمثبتللمصدرالحاليعلىالراوتر أعادالإخفاقاتالثلاثةمعنجاحالضابطالرابع. اعتُمدإصلاحfixture بياناتواحدفقطبعدمراجعةمستقلة؛ حمايةRootومصدرالإنتاجلميتغيرا. التاليالحالاتالثلاثالمتأثرةنفسها، وإصلاحفحصالهويةالمنفصلينتظرمراجعةحزمةSSH.'
lines.insert(mark+2,summary);lines.insert(mark+3,'')
assert (R/'docs/HANDOFF.md').read_bytes()==canonical and (W/'docs/HANDOFF.md').read_bytes()==prior
(W/name).write_bytes(candidate);(W/'docs/HANDOFF.md').write_bytes(('\n'.join(lines)+'\n').encode('utf-8'))
subprocess.run(['git','diff','--check'],cwd=W,check=True);subprocess.run(['git','add',name,'docs/HANDOFF.md'],cwd=W,check=True)
assert set(api['checked'](W,'git','diff','--cached','--name-only').splitlines())=={name,'docs/HANDOFF.md'}
subprocess.run(['git','commit','-m','test: bind closed installation withdrawal port in DATA fixture'],cwd=W,check=True)
head=api['checked'](W,'git','rev-parse','HEAD');subprocess.run(['git','push','origin','claude/p6-attestd-runkinds'],cwd=W,check=True)
assert api['checked'](W,'git','ls-remote','origin','refs/heads/claude/p6-attestd-runkinds').split()[0]==head
main=api['update'](R,api['checked'](R,'git','rev-parse','HEAD'),'docs: retain bound supervisor failures and one-file DATA fixture repair',[(k,v.replace('THISFIXTURECOMMIT',head)) for k,v in repls],summary,cleanup_root_summaries=True)
(T/'ACTUAL_SOURCE_ADOPTION.json').write_text(json.dumps({'source':head,'main':main,'production_exact':'163bab73401e73542a60495acad3c8a82901a545','native_remedy_pending':True},indent=2)+'\n',encoding='utf-8')
assert not api['checked'](C,'git','status','--porcelain');subprocess.run(['git','checkout','--detach',head],cwd=C,check=True)
label='P6-INSTALLATION-DATA-FIXTURE-20261106';F=R/'.cache/continuation-20261024/linux-archives'/label
subprocess.run([sys.executable,'-I','-B',str(R/'.cache/continuation-20261024/freeze_committed_source.py'),str(C),label],cwd=R,check=True)
subprocess.run([sys.executable,'-I','-B',str(R/'.cache/continuation-20261024/run_existing_tree_router.py'),str(C),str(F),'P6-INSTALLATION-DATA-AFFECTED3-ARM','tests/unit/deploy/test_brain_installation_owner.py::test_empty_operation_requires_independent_absence_and_same_generation'],cwd=R,check=True)
