from pathlib import Path
import hashlib
import json
import runpy
import subprocess
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-attestd-runkinds'
Q=R/'.cache/p6-full-closure/claude-integrated-review-pr48-20261105/claude125-current-qualification-20261106';Q.mkdir(exist_ok=True)
api=runpy.run_path(str(R/'.cache/continuation-20261024/record_terminal_20261105.py'))
def git(*a):return api['checked'](W,'git',*a)
def sha(b):return hashlib.sha256(b).hexdigest()
head='0b07be7908cae8c55cd89003badc326c6a8bb0f6';base='defa168ffc327bd79f5fb27503e0261021c208ef'
paths=['deploy/router/supervisor.py','tests/unit/deploy/test_supervisor.py'];pins=['deploy/router/supervisor_image.py','tests/unit/deploy/test_brain_clock_daemon_relay.py']
assert not git('status','--porcelain') and git('rev-parse','HEAD')=='7b0f2ecc93af5fda82d5b89bd5da8a574b955070'
subprocess.run(['git','fetch','origin','claude/p6-supervisor-ssh'],cwd=W,check=True)
assert git('ls-remote','origin','refs/heads/claude/p6-supervisor-ssh').split()[0]==head
assert set(git('diff','--name-only',base,head).splitlines())==set(paths)
for name in paths:assert (W/name).read_bytes()==subprocess.check_output(['git','show',base+':'+name],cwd=W)
parent=git('rev-parse','HEAD');subprocess.run(['git','merge','--no-ff','--no-commit',head],cwd=W,check=True)
assert git('rev-parse','MERGE_HEAD')==head and set(git('diff','--cached','--name-only').splitlines())==set(paths)
for name in paths:assert (W/name).read_bytes()==subprocess.check_output(['git','show',head+':'+name],cwd=W)
actual=sha((W/paths[0]).read_bytes());assert actual=='df4448cc8f63444eb7af00ab07ed6db423c8f5602d7fc8451957e6a9e594beca'
beforepins={}
for name in pins:
    raw=(W/name).read_bytes();beforepins[name]=sha(raw)
    assert raw.count(b'e9aa036273214a4932883cea8b8300589e45e9ab1b922c58ef611241e8b65594')==1
    (W/name).write_bytes(raw.replace(b'e9aa036273214a4932883cea8b8300589e45e9ab1b922c58ef611241e8b65594',actual.encode('ascii')))
results=[];python=R/'.venv/Scripts/python.exe'
for command in [[str(python),'-I','-B','-m','ruff','check',*paths,*pins],[str(python),'-I','-B','-m','ruff','format','--check',*paths,*pins],
    [str(python),'-I','-B','-m','mypy','--strict','--cache-dir',str(Q/'mypy-cache'),*paths,*pins]]:
    done=subprocess.run(command,cwd=W,capture_output=True)
    results.append({'command':command,'exit':done.returncode,'output':(done.stdout+done.stderr).decode('utf-8')});(Q/'ACTUAL_ASSEMBLY_STATICS4.json').write_text(json.dumps(results,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({'exit':done.returncode,'output':results[-1]['output'][:5000]}),flush=True)
    if done.returncode:raise SystemExit(done.returncode)
canonical=(R/'docs/HANDOFF.md').read_bytes();prior=(W/'docs/HANDOFF.md').read_bytes();lines=canonical.decode('utf-8').splitlines()
state=('CURRENT THISMERGECOMMIT ordinarysourceassemblyparents['+parent+','+head+'] SAMEPR48reviewbranchONLY/notMAIN/notphasecomplete. ExactClaude125twofiles+ONLYtwoKERNEL_SHApins image+relay e9aa→df4448 together; Ruff/format/strictmypy4GREEN. '
 'AuthorreviewACCEPT_WITH_FIXES allapplied; local570P4F preserved (pin+3alsobasefail), causalold11F6986+7F983a retained; no newnativeGREENtransfer. FIRSTactualpin/affectedcurrentnative qualification stillrequired. '
 'Claude125sourcefrozenreturned integratedforSOURCE_ONLY WIP, actualGitHubMERGEDresultmustverify; no readyPR/mainmerge/phaseacceptance. '
 'RootNEW7pathresidualclaim16de0 afterfrozen125: cacheauthorE11 root-ssh-continuity-v1 onexactcomposed125+oldRootbase. GenuineSSHmaintenance/output-onlyLogSink/nativeRootstate vsCoredatafail contract preflight70549/design1bf3. '
 'ActualunsafeRootRUN/trustedkernel/SSHauth remainINFRA_HELD, CoredatafaultproductHELD, PIDIOhonestUNCONFIRMED/no stalePIDhealth; no fakeNone/Directory/UIDfacade/rawspawn/dynamicadmission. CacheproposalnotREADYuntilwhole7tests/statics/freeze/RootIR; actualcausal/nativegates/review/merge/deployOPEN. Claude29/31releasedexclusiveunchanged, no P0/RouterOS/power/LIVEacts.')
prefix='- **P6 Root SSH management continuity residual CURRENT';repls=[(prefix,prefix+' (Root01a187fc / e11_integrated_review / win-naji):** '+state),
 ('| P6 Root SSH management continuity residual |','| P6 Root SSH management continuity residual | Root01a187fc / e11_integrated_review / win-naji | '+state+' |')]
pfx='- **P6 genuine HUMAN account LOGOUT/REMOVE producer CURRENT';human=next(x for x in lines if x.startswith(pfx)).split(':** ',1)[1]
human='CURRENT THISMERGECOMMIT addsClaude125source+twoRootkernelpins, boundedSQLfixture2PASS364882 retained; assembledARM424fce501 pertainsPRIOR6215 inputs, currentkernelneedsaffectedqualification. '+human[human.index('CURRENT assembledproduction source6215'):]
human=human.replace('Supervisor125KERNEL_SHA/entrypoint/PIDwrite+basefixturefailures remainRootqueue.','Supervisor125twofilesordinaryintegratedTHISMERGECOMMIT +KERNEL_SHAimage/relaydf4448 together; Root7pathresidualcacheWIP, basefixturefailures/actualnewkernel qualificationremainOPEN.')
repls +=[(pfx,pfx+' (Root01a187fc / win-naji; PR48DRAFT):** '+human),('| P6 genuine HUMAN LOGOUT/REMOVE producer |','| P6 genuine HUMAN LOGOUT/REMOVE producer | Root01a187fc / win-naji | '+human+' |')]
for p,v in repls:
    ix=[i for i,x in enumerate(lines) if x.startswith(p)];assert len(ix)==1;lines[ix[0]]=v
mark=lines.index('## ملخص للمستخدم (Arabic summary for the user)');end=next(i for i in range(mark+1,len(lines)) if lines[i].startswith('## '))
lines[mark+1:end]=[x for x in lines[mark+1:end] if not x.startswith('- ROOT ')]
summary='- ROOT ضُم مصدر إصلاح كلاودي125 بدمج عادي داخل فرعPR48 للمراجعة، وحُدثت بصمتاالنواة معًا. اجتازت الفحوصالثابتة الأربعة؛ هذا ليس دمجًا إلىmain أو قبولًا للمرحلة. بقايا بدءSSH منفذةفيcache وتحتالتحقق، وإصلاحSQL المحدد مغلق باجتياز الحالتين علىالراوتر.'
lines.insert(mark+2,summary);lines.insert(mark+3,'')
assert (R/'docs/HANDOFF.md').read_bytes()==canonical and (W/'docs/HANDOFF.md').read_bytes()==prior
(Q/'HANDOFF_BEFORE_ASSEMBLY.bin').write_bytes(prior);(W/'docs/HANDOFF.md').write_bytes(('\n'.join(lines)+'\n').encode('utf-8'))
subprocess.run(['git','diff','--check'],cwd=W,check=True);subprocess.run(['git','add',*paths,*pins,'docs/HANDOFF.md'],cwd=W,check=True)
assert set(git('diff','--cached','--name-only').splitlines())==set(paths+pins+['docs/HANDOFF.md'])
subprocess.run(['git','commit','-m','Merge frozen Claude supervisor repair into P6 review assembly with coupled kernel pins'],cwd=W,check=True)
merge=git('rev-parse','HEAD');assert git('rev-list','--parents','-n','1','HEAD').split()==[merge,parent,head]
subprocess.run(['git','push','origin','claude/p6-attestd-runkinds'],cwd=W,check=True)
assert git('ls-remote','origin','refs/heads/claude/p6-attestd-runkinds').split()[0]==merge
main=api['update'](R,api['checked'](R,'git','rev-parse','HEAD'),'docs: point to coupled supervisor source assembly and explicit remaining native debt',[(p,v.replace('THISMERGECOMMIT',merge)) for p,v in repls],summary,cleanup_root_summaries=True)
pr=json.loads(subprocess.check_output(['C:/Program Files/GitHub CLI/gh.exe','pr','view','125','--repo','prositesa/crypto','--json','state,mergeCommit,headRefOid,baseRefName,mergedAt'],cwd=R,encoding='utf-8'))
assert pr['state']=='MERGED' and pr['headRefOid']==head and pr['mergeCommit']['oid']==merge and pr['baseRefName']=='claude/p6-attestd-runkinds'
(Q/'ORDINARY_SOURCE_ASSEMBLY_RECORD.json').write_text(json.dumps({'source_merge':merge,'parents':[parent,head],'main_pointer':main,'GitHub':pr,'kernel_sha256':actual,'pinpaths':pins,'scope':'SOURCE_WIP_ONLY_NOT_MAIN_ACCEPTANCE','native_current_unrun':True},indent=2)+'\n',encoding='utf-8')
print(json.dumps({'merge':merge,'main':main,'verified_GitHub_merged_into_review_only':True}),flush=True)
