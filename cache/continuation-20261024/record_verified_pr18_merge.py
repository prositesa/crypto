from pathlib import Path
import hashlib,json,subprocess
root=Path('C:/Users/NSDAA/CRYPTO');base=root/'.cache/continuation-20261024';out=base/'pr18-verified-merge-canonical';out.mkdir(exist_ok=False)
def git(*a):return subprocess.check_output(['git','-c','core.fsmonitor=false',*a],cwd=root,text=True,encoding='utf-8').strip()
merge='adffa3d8e29c4346436a2461e11c7c1bc230c9a1';assert git('rev-parse','origin/main')==merge and not git('status','--porcelain')
assert not git('diff','--name-only','origin/main','HEAD'),'Canonical tree changed beyond accepted main; inspect before metadata push'
beforehead=git('rev-parse','HEAD');p=root/'docs/HANDOFF.md';old=p.read_bytes();(out/'HANDOFF.before.md').write_bytes(old);s=old.decode('utf-8');h=s.index('## Historical Now checkpoint before');n,tail=s[:h],s[h:]
n=n.replace('PR18 جاهز للدمج بعد التحقق من الرأس.','PR18 مدموج رسميًا في main، ووصل كود Linux المقبول إلى النسخة الأصلية.')
a=n.index('- **PR18 full scoped acceptance GREEN;');b=n.index('- **P5 / PR15:**',a)
n=n[:a]+'''- **PR18 CLOSED/MERGED verified GitHub 2026-10-25 12:40:57UTC:**
  expectedhead dd7a8e62f4be1eda7bf7598efe1f09fee51a491f mergedwithordinarymerge,
  GitHubmerged=true/stateclosed/merge adffa3d8e29c4346436a2461e11c7c1bc230c9a1.
  Strict e137/all1296/ZIPd732 raw5623a6d0: A35082PASS+B35082PASS/0failerrorSkip.
  Types959/23contracts/Ruff/format/locks, ARM1321/e511, required2/a652 and actual10000nonce/
  234ae4a8 plus ONEindependentfinalreview0a4f6350/resolutionbdb550bd allaccepted.
  Later source-branch changes were HANDOFF/workflowanswersDOCONLY; runtime/test/gate exact.
  Originalcanonical received actualmain via existingwatcher's ordinarysync1578d9ce;
  beforethismerge-record commit its WHOLEtree exactlymatchesGitHubmainadffa, no duplicate
  source merge/replay. This follow-up changes ONLY HANDOFF torecordactualmerge/result.
  Linux taskworktree/closedPR18branch dd7a is now FROZENREVIEWCOPY, notanactivewriter;
  don'tadvanceclosedPRbranch/rewriteitsacceptedhead. Main+original arecoordinationauthority.
  Other4activefeaturebranches need acceptedmain propagation/verification next; preserve
  all P5/P6/PR10 source and originalRED proofs. Router/accounts/LIVE remainDEFERRED.
'''+n[b:]
a=n.index('- **Integrated PR18 review and gates CLOSED');b=n.index('- **E1 original-history',a)
n=n[:a]+'''- **Integrated PR18 review/gates/merge CLOSED foractualscope:** sourcee137+independentreview
  0a4f6350/resolutionbdb550bd and requiredstrict/ARM/mutations/10000write proofs ACCEPTED.
  ActualGitHubmergedadffa3d8 (head dd7a8e62), no queue/CI/mergeable assumption. Original
  REDs/review8e6eff02/history immutable. Phase4alreadymerged; P5/P6 and L8/SI9/fullproduct/
  routerdeployment are separate unfinishedscope, never claimedcompletebythisPR.
'''+n[b:]
a=n.index('- **NEXT:**');b=n.index('## Work board (',a)
n=n[:a]+'''- **NEXT:** propagateacceptedmain intoexistingP5E0/P5E1/P6/KR6branches viaordinarymerges,
  preserveuniquechanges/resolveactualconflicts/updateeachclaimwithsource/evidence. Source
  checks/finalgates aftertheir realdependencies, no unchangedcohortreplay. Audit IMAGE
  honestqualified15source-order+actualLAST1d065 union, thenfreeze boundedPR13scope forone
  independentfinalreview. No newroot16PASSmetadata/fakeIDs. Router/accounts/LIVE deferred.

'''+n[b:]
states={'Linux-only runtime reconciliation (Windows remnants)':'CLOSED/MERGED GitHubPR18 head dd7a8e62 ->mainadffa3d8 actualmerged=true12:40:57UTC. Strict35082each/0skip+types959/ARM1321/required2/10000nonce+finalreviewaccepted. Canonicalautosync1578 sourceWHOLEtreeexactmainbeforethisDOCONLYmerge-record. FeaturepropagationNEXT/routerDEFERRED.',
'Linux L7 strict gate retirement':'CLOSED/MERGED PR18adffa. ActualstrictGREEN5623a6d0/e137/all1296/A35082+B35082/0failureerrorSkip/noledgerwaivers. Types959/23contracts/locks/Ruffformat/ARM1321/required2+finalreviewaccepted; no replay.',
'Linux L7 legacy backend retirement':'CLOSED/MERGED PR18adffa/e137accepted; Windowsbackend+ledgerretired/strict35082each0skip/raw5623a6d0. Closedtaskworktree dd7a frozenreviewcopy; continuecanonicalmain/activefeatures, notnewcommitstoclosedPR.',
'PR18 final integrated independent review':'CLOSED accepted0a4f6350/resolutionbdb550bd/zeroopenfindings plusallgatesGREEN. Actualexpectedhead dd7a ordinaryMERGEDadffa/GitHubreadbacktrue. Originalreview/RED receipts retained; no reopeningmicro-review or oldgates.'}
ls=n.splitlines()
for task,state in states.items():
 ix=[j for j,x in enumerate(ls) if x.startswith('| '+task+' |')];assert len(ix)==1,task;v=ls[ix[0]].split('|');v[3]=' '+state+' ';ls[ix[0]]='|'.join(v)
assert p.read_bytes()==old;p.write_bytes(('\n'.join(ls)+'\n'+tail).encode('utf-8'))
subprocess.run(['git','-c','core.fsmonitor=false','diff','--check','--','docs/HANDOFF.md'],cwd=root,check=True)
subprocess.run(['git','-c','core.fsmonitor=false','add','--','docs/HANDOFF.md'],cwd=root,check=True)
subprocess.run(['git','-c','core.fsmonitor=false','commit','-m','docs: record verified PR18 merge and accepted Linux continuation'],cwd=root,check=True)
head=git('rev-parse','HEAD');assert git('diff','--name-only',merge,'HEAD')=='docs/HANDOFF.md'
branch=git('branch','--show-current');subprocess.run(['git','-c','core.fsmonitor=false','push','--atomic','origin','HEAD:main','HEAD:'+branch],cwd=root,check=True)
(out/'receipt.json').write_text(json.dumps({'github_merge':merge,'expected_PRhead':'dd7a8e62f4be1eda7bf7598efe1f09fee51a491f','canonical_before':beforehead,'canonical_tree_exact_mergedmain_before_doc_record':True,'followup':head,'delta_to_acceptedmain':['docs/HANDOFF.md'],'atomic_normal_fastforward_push':['main',branch],'runtime_code_unchanged':True},indent=2)+'\n',encoding='utf-8')
print(json.dumps({'PR18':'MERGED','merge':merge,'main_doc_record':head,'code_changes':0}),flush=True)
