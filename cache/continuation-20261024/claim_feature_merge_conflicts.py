from pathlib import Path
import json,subprocess,hashlib
root=Path('C:/Users/NSDAA/CRYPTO');base=root/'.cache/continuation-20261024';out=base/'feature-linux-merge-resolution-claim';out.mkdir(exist_ok=False)
claim={'owner':'Codex01a16a93/win-naji','acceptedmain':'c5661b82808cfd735e65d2aef3b673e831b73be5','sourcePR18merge':'adffa3d8e29c4346436a2461e11c7c1bc230c9a1','rootowns':['all HANDOFF/readme-answers conflicts in fourfeatureworktrees','PR10doc-only merge','canonicalcoordination','Gitstage/commit/push/native/merge'],'agents':{'kr4_review':{'pr':13,'tree':str(root/'.claude/worktrees/kimi-p6-chatgpt'),'files':['tests/architecture/test_tripwires.py'],'cache':str(base/'feature-linux-merge-resolution/PR13')},'mv14c_review':{'pr':15,'tree':str(root/'.claude/worktrees/codex-p5-e1-vocabulary'),'files':['pyproject.toml','tests/architecture/rules/contracts.py','tests/architecture/rules/linter.py','tests/architecture/test_import_contracts.py','tests/architecture/test_tripwires.py'],'cache':str(base/'feature-linux-merge-resolution/PR15')},'handoff_audit':{'pr':14,'tree':str(root/'.claude/worktrees/codex-p5-e0-guardrails'),'files':['pyproject.toml','tests/architecture/rules/contracts.py','tests/architecture/rules/linter.py','tests/architecture/test_import_contracts.py','tests/architecture/test_tripwires.py'],'cache':str(base/'feature-linux-merge-resolution/PR14')}},'rules':'edit ONLY listed absoluteworktree paths, combine oursfeature invariants with acceptedmainLinux invariants; no scope broadening/oracle deletion/wholefileours-or-theirs; no Gitstage/commit/native/HANDOFF/memory; ROOTfinaldisposition','all_original_feature_bytes':'committed/pushed and cache/pr18-accepted-main-feature-propagation/PRn/before.json unique-path pins','scope_rows':'scope.py merged automatically; readonly validate allowed, no edit until rootreclaim'}
(out/'claim.json').write_text(json.dumps(claim,indent=2)+'\n',encoding='utf-8')
assert subprocess.check_output(['git','branch','--show-current'],cwd=root,text=True).strip()=='main';assert not subprocess.check_output(['git','-c','core.fsmonitor=false','status','--porcelain'],cwd=root,text=True).strip();p=root/'docs/HANDOFF.md';old=p.read_bytes();(out/'HANDOFF.before.md').write_bytes(old);s=old.decode('utf-8');h=s.index('## Historical Now checkpoint before');n,tail=s[:h],s[h:];a=n.index('- **NEXT:**');b=n.index('## Work board (',a)
n=n[:a]+'''- **Acceptedmain feature propagation: actual conflicts preserved and CLAIMED.** Original now
  runs on mainc5661b82 afternormalfastforward/refswitch; formercoordbranch retained.
  Fourmerges --no-ff/--no-commit fromacceptedmainc566 are open, no lostwork. PR13 conflicts
  tripwires+docs; PR15/PR14 conflicts fivearchitecture/configfiles+docs; PR10docsonly.
  ROOT owns HANDOFF/readmeanswers forALL4 +PR10docmerge/Git/native; KR4 owns ONLYPR13
  test_tripwires.py; MV owns ONLYPR15 listed5files; handoff_audit ONLYPR14 listed5files.
  Absoluteownership/newclaimfeature-linux-merge-resolution-claim/claim.json; publishfirst.
  Agents maywriteONLYtheirlistedbranchfiles/cache, noGitstage/native/docs/memory. Combine
  actualfeaturecontracts withacceptedLinuxfences, nooracle/grant weakening/blindours/theirs.
  Protecteduniquefeaturebytepins +beforeHEADs savedpr18-accepted-main-feature-propagation.
- **NEXT:** resolveactualconflicts inparallel, ROOTaudit/preserveuniquehashes/updateHANDOFF
  inSAMEordinarymergecommit, push existingPRbranches. Thenfinalindependentreviews/gates on
  integratedscope. KeepoldcompletedPhase4/L6/L7/nonce/ARM/component proofs, no reruns.
  IMAGEactualLAST1d065PASS +old15source-orderqualification pendingboundedunionaudit.
  Router/accounts/LIVE deferred; no returntooldclosedPR18 taskbranch.

'''+n[b:]
a=n.index('| Task |');b=n.index('\n',n.index('\n',a)+1)+1;rows=[]
for agent,v in claim['agents'].items():rows.append('| PR'+str(v['pr'])+' Linux dependency conflict resolution | win-naji; Codex01a16a93 '+agent+' / ROOTcoord; SAMEPR'+str(v['pr'])+' | CLAIMED ONLY '+', '.join(v['files'])+' in '+v['tree']+'. ROOTownsdocs/Git/native; combineacceptedLinux+featurecontracts, preserveuniqueoriginals. No weakening/sourcebroadening/oldgatesreplay. |')
n=n[:b]+'\n'.join(rows)+'\n'+n[b:];assert p.read_bytes()==old;p.write_bytes((n+tail).encode('utf-8'))
for a in [('diff','--check','--','docs/HANDOFF.md'),('add','--','docs/HANDOFF.md'),('commit','-m','docs: claim parallel feature dependency conflict resolution'),('push','origin','main')]:subprocess.run(['git','-c','core.fsmonitor=false',*a],cwd=root,check=True)
print(json.dumps({'claim':str(out/'claim.json'),'head':subprocess.check_output(['git','rev-parse','HEAD'],cwd=root,text=True).strip()}),flush=True)