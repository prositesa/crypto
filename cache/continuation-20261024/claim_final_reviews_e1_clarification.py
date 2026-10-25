from pathlib import Path
import json,subprocess,hashlib
root=Path('C:/Users/NSDAA/CRYPTO');base=root/'.cache/continuation-20261024';out=base/'feature-final-review-and-e1-clarification-claim';out.mkdir(exist_ok=False)
claim={'owner':'Codex01a16a93 ROOT/win-naji','code_main':'c5661b82808cfd735e65d2aef3b673e831b73be5','tasks':{'foundation_final_review':{'owner':'NEW independent foundation_final_review; authored none','prs':{'10':{'head':'d51333b4320ba9bfad1ec0c77d618d188b1744d5','archive':'KR6-LINUX-MAIN-SOURCE','pins':1308,'gate':'KR6-LINUX-MAIN-ACCEPTANCE/session33790'},'14':{'head':'1f90decf7335fa2b7b3739bedc8eceb65d97092b','archive':'P5-E0-LINUX-MAIN-SOURCE','pins':1300,'gate':'P5-E0-LINUX-MAIN-ACCEPTANCE/session52643'}},'outputs':['.cache/continuation-20261024/foundation-final-integrated-review/'],'mode':'readonly independent completeactualPRscope+evidence review, no source/tests/native'},'provider_final_review':{'owner':'NEW independent provider_final_review; authored none','pr':13,'head':'6f904e4ceafa67999529fe8a4473e56777ce7da5','archive':'P6-FOUNDATIONS-LINUX-MAIN-SOURCE','pins':1379,'gate':'P6-FOUNDATIONS-LINUX-MAIN-ACCEPTANCE/session97452','outputs':['.cache/continuation-20261024/provider-final-integrated-review/'],'mode':'readonly FULLboundedPR13 review including nativequalifiedunion, notfullPhase6acceptance'},'e1_plan_clarification':{'owner':'handoff_audit / ROOTcoord','pr':15,'head':'15f213507a269dfec345ecf5369aff614fbee84f','outputs':['.cache/continuation-20261024/phase5-continuation/E1-remaining-obligations/contract-based-clarification/'],'mode':'CACHEPROPOSALONLY; determineauthority andprepare concrete original-contract-based8faultcatalogue/verification-plan erratum without pretending to recovermissingIDs or waivinggates','binding':'preserveall4knownfaults/allproductrequirements/count>=8; originalM5-14/15/21/87 stayUNRECOVERED, no invented original meanings/equivalences/kills; no plan/source/test edits/native untilROOTdisposition'}},'root_only':['tracked edits','HANDOFF','memory','Git','native dispatch','merge']};(out/'claim.json').write_text(json.dumps(claim,indent=2)+'\n',encoding='utf-8')
assert subprocess.check_output(['git','branch','--show-current'],cwd=root,text=True).strip()=='main';assert not subprocess.check_output(['git','-c','core.fsmonitor=false','status','--porcelain'],cwd=root,text=True).strip();p=root/'docs/HANDOFF.md';old=p.read_bytes();(out/'HANDOFF.before.md').write_bytes(old);s=old.decode('utf-8');h=s.index('## Historical Now checkpoint before');n,tail=s[:h],s[h:];a=n.index('- **Acceptedmain feature propagation:');b=n.index('## Work board (',a)
n=n[:a]+'''- **AcceptedLinux main propagated toALL4 activefeatures with ordinarymerges, sourcepreserved:**
  PR10d51333b4/13uniquepaths, PR13 6f904e4c/97, PR14 1f90decf/5, PR15 15f21350/20.
  Sourceprotectedpaths byteexact; sharedarchitecture semanticunions keepacceptedLinux
  fences +existingfeaturecontracts. Alluseranswers retained, routerdeferral added asstrict
  superset; no wholesaleoracle/grant weakening. Conflictstagebytes/proofs/readyhashes and
  mergeparents saved feature-linux-merge-resolution +feature-linux-merge-finalization.
  PR13singlefile46defs/43tests/115asserts/mypy1GREEN; PR14fivefiles28contracts/Ruffformat4,
  AST/TOMLexact; PR15fivefiles28contracts/mypy4GREEN/352contextpins, narrowE1guards retained.
  PR14riskfixture acceptedLinuxauto-delta now55a76692,359asserts/diagnostic unchanged
  exceptprivatefactorybinding acceptedbyLinuxmain; do notclaim olddfb wholefilebyteidentity.
- **Authoritative integrated gates RUNNING ONCE onfrozencommittednewsource:**
  PR10 KR6-LINUX-MAIN-SOURCE d513/1308/ZIP2444b55d, gate33790;
  PR14 P5-E0-LINUX-MAIN-SOURCE 1f90/1300/ZIP3bd17fe1, gate52643;
  PR13 P6-FOUNDATIONS-LINUX-MAIN-SOURCE 6f90/1379/ZIP3522df9a, gate97452.
  Sameofficialstrictgate447/resources/6slots/limits/profiles/locks; no duplicate/restart.
  PriorPR10sixStageARED andPR14twoR12RED remainhistoricalactualfailures, focusednonrepros
  unchanged; newLinuxdependency/scopeintegration requires theseactualnew-source gates.
- **Final independent reviews CLAIMED (no implementation authors):** foundation_final_review
  reviewsactualPR10 thenPR14 scope/diffs/old+newqualifiedevidence; provider_final_review
  fullboundedPR13 protocol/profile/server/IMAGEkernel scope andqualifiednativeproofs.
  Cache-only claim feature-final-review-and-e1-clarification-claim/claim.json; publishbeforestart.
  No repeatedsource/coregates, no per-slice reviewblocking; ONEfinalbatch peractualPR beforemerge.
- **IMAGE boundedkernel proof ROOTqualifiede7bfdc41:** actualLAST1d065/rootUID0/optimize0/
  nativechildreaped32512exit127/no targetexec +prior15NONTERMINALsource-ordercontrols97c0.
  OldINFRA/0single16packet preserved; no fake16IDs/fresh15PASS claim. Helper1e00/testbe7
  unchangedbymainintegration; ordinary22/server65/profile149 retainedqualified/no repeats.
  WholeIMAGE/SF1/policy/charter/attestation/authorityledger/toolobserver/context/Phase6 OPEN.
- **E1 traceability repair proposal CLAIMED:** missingM5fourdefinitionsnotrecoveredafterbounded
  history75efd810. Handoff_audit preparesCACHEONLY authorityassessment+concreteeightfault
  contract-basedcatalogue/possibleverification-planerratum onactualPR15 source15f21350;
  preserveknown4/allproductrules/count>=8, no guessedoriginalIDs/equivalence orkillcredit.
  No editingexistingPLAN/code/tests/native fromthisclaim. ROOT+independentreviewdisposition
  neededbeforeadoption; fullE1gate stillafterE0dependencyacceptance, no currentE1closure.
- **NEXT:** consumeactual3gates+independentreviews, fixonlyactualnewfindings andmergeeachreadyPR
  expectedheadwithoutnewpermission; prepareE1concreteverificationclarification inparallel.
  Originalcanonical/main/Claude-memory authority, closedPR18WTdd7 frozen; no oldPhase4/
  Linux/nonce/ARM/componentreplay. Accounts/paidcalls/fakecaptures/attest/router/LIVE deferred.

'''+n[b:]
ls=n.splitlines();states={'PR13 Linux dependency conflict resolution':'CLOSED integratedordinarymerge6f904e4c/ready192281e3;97unique featurebytes exact, sourceunion preserves46defs/115assertions/43tests+Linuxfences. Newscopegate97452/finalindependentreviewpending; oldcomponentproofsretained.', 'PR14 Linux dependency conflict resolution':'CLOSED integratedordinarymerge1f90decf/ready9ac71505;5unique featurebytes exact,28contracts/tworegistrations preserved. R12Linuxfactoryauto-deltaqualified55a76692/359asserts. Newscopegate52643/finalindependentreviewpending.', 'PR15 Linux dependency conflict resolution':'CLOSED integratedordinarymerge15f21350/ready45365486;20unique E1bytes exact/mypy4GREENd9a5631f/352pins/28contracts+exactE1narrowgrants. Mutations/unknown4/E0dependency/finalgate+review OPEN.', 'Phase6 IMAGE privileged spawn helper':'BOUNDED qualifiedkernele7bfdc41 accepted:old15NONTERMINALsource-order97c0 +actualLAST1PASSd065/e768/all1362/UID0/optimize0/nativechild127;oldINFRA/0ROOT16packet preserved, nofakefresh16. Sourcehelper1e00/testbe7 exactaftermerge6f90; ordinary22retained. PR13wholeboundedgate97452/finalreviewpending/fullP6OPEN.'}
for task,state in states.items():
 ix=[j for j,x in enumerate(ls) if x.startswith('| '+task+' |')];assert len(ix)==1,task;v=ls[ix[0]].split('|');v[3]=' '+state+' ';ls[ix[0]]='|'.join(v)
n='\n'.join(ls)+'\n';a=n.index('| Task |');b=n.index('\n',n.index('\n',a)+1)+1;newrows=['| PR10+PR14 final independent integrated reviews | win-naji; Codex01a16a93 NEWfoundation_final_review/ROOTcoord | CLAIMED cache-only foundation-final-integrated-review/; completeactualscope eachPR/d513+1f90, gates33790+52643running. No implementation/native/source edits; close independently forGREENexpectedsource. |','| PR13 final independent integrated review | win-naji; Codex01a16a93 NEWprovider_final_review/ROOTcoord | CLAIMED cache-only provider-final-integrated-review/; FULLbounded protocol/profile/server/IMAGEkernel scope6f90, gate97452running. Assess qualified15+actual1 honestly; nofullP6claim/native replay. |','| P5 E1 contract-based verification clarification | win-naji; Codex01a16a93 handoff_audit/ROOTcoord | CLAIMED CACHEPROPOSALONLY on15f21350: authorityassessment/eighttraceablefaults/countpreserved/known4retained; originalM5-14/15/21/87 remainUNRECOVERED/no guessedaliases/kills. No existingPLAN/code/test/native edits; dispositionbeforeadoption. |'];n=n[:b]+'\n'.join(newrows)+'\n'+n[b:];assert p.read_bytes()==old;p.write_bytes((n+tail).encode('utf-8'))
for a in [('diff','--check','--','docs/HANDOFF.md'),('add','--','docs/HANDOFF.md'),('commit','-m','docs: record complete Linux propagation and claim final scoped reviews'),('push','origin','main')]:subprocess.run(['git','-c','core.fsmonitor=false',*a],cwd=root,check=True)
(out/'receipt.json').write_text(json.dumps({'main':subprocess.check_output(['git','rev-parse','HEAD'],cwd=root,text=True).strip(),'claim_sha256':hashlib.sha256((out/'claim.json').read_bytes()).hexdigest(),'3gates':['33790','52643','97452']},indent=2)+'\n',encoding='utf-8');print((out/'receipt.json').read_text(encoding='utf-8'),flush=True)