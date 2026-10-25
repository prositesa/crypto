from pathlib import Path
import json,subprocess,hashlib
root=Path('C:/Users/NSDAA/CRYPTO');base=root/'.cache/continuation-20261024';out=base/'e0-native-gate-fix-and-next-work-claim';out.mkdir(exist_ok=False);e0=root/'.claude/worktrees/codex-p5-e0-guardrails';names=['tests/architecture/rules/exec_static.py','tests/architecture/test_exec_static.py'];sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
claim={'owner':'Codex01a16a93/win-naji','ROOTowns':['HANDOFF/readmeanswers/memory','allGitwrites/native/merge','existinggates33790/52643/97452'],'tasks':{'e0_native_phasegate_fix':{'owner':'kr4_review','tree':str(e0),'head':'1f90decf7335fa2b7b3739bedc8eceb65d97092b','direct_edit_only':names,'before':{n:sha(e0/n) for n in names},'cache':str(base/'phase5-continuation/E0/native-phase-gate-repair'),'finding':'PR14-F01 wrong trader_domain.phase_gate vs actual trader.config.phase_gate.live_lock_open','constraints':'nativephasegate/config/sourceunchanged; fixexactidentity/realpositive+independentorigin+lookalikerejection, preserveallotheroracles; no Git/native/docs/memory'},'e1_verification_erratum_review':{'owner':'foundation_final_review','cache':str(base/'phase5-continuation/E1-remaining-obligations/contract-based-clarification/independent-review'),'mode':'readonly concreteproposal81d58cd7 authority/8distinctsourcefaults+currentindependentoracles; no adoption/source/plan/native'},'p6_next_disjoint_programming_plan':{'owner':'provider_final_review','cache':str(base/'p6-next-disjoint-programming-plan'),'mode':'readonly primaryplan/code inventory for unfinishedSF1/RootPolicy/charter/observer/authority; proposefirstdisjointboundedsourceclaim only, reuseexistingcode/no duplicate implementation','constraints':'do notadvancefrozenPR13scope/head6f90 orfakeGrokS09/captures/pins/attestations; no realCLIcalls/accounts/installs/paidcalls/router'}}};(out/'claim.json').write_text(json.dumps(claim,indent=2)+'\n',encoding='utf-8')
assert subprocess.check_output(['git','branch','--show-current'],cwd=root,text=True).strip()=='main';assert not subprocess.check_output(['git','-c','core.fsmonitor=false','status','--porcelain'],cwd=root,text=True).strip();p=root/'docs/HANDOFF.md';old=p.read_bytes();(out/'HANDOFF.before.md').write_bytes(old);s=old.decode('utf-8');h=s.index('## Historical Now checkpoint before');n,tail=s[:h],s[h:];a=n.index('- **Final independent reviews CLAIMED');b=n.index('- **IMAGE boundedkernel',a)
n=n[:a]+'''- **Final independent source dispositions actual:** PR10 CLOSED50924602/head d513, zero
  findings; full13non-doc delta/native sourcepins/capture5bytes/StageAassertions exact.
  PR14 CHANGES_REQUIRED oneP2 PR14-F01/report2bf6d86c: exec_static.py347 accepts nonexistent
  trader_domain.phase_gate.live_lock_open instead of real trader.config.phase_gate.live_lock_open.
  Positivefixture usedmissingmodule. ROOTclaims exact2files repairKR4 below; native/config/
  risk/clocks/limits untouched. Oldscopegate52643 continues onfrozen1f90, notsourcefix acceptance.
  SourcePR13 CLOSED59e2b621/head6f90/zero newconcretefindings, all1379pins/99files exact;
  boundedkernel15NONTERMINAL+actualLAST1 adequatee7bf, nofake16packet/fullP6claim.
  Nativegatesremainseparate: PR10toolsmypy964/23contracts/Ruff/988format/lockGREEN;
  PR14oldsource toolsmypy963/28contracts/Ruff/986format/lockGREEN, DOESNOTcloseP2.
- **PR13 real corpus debt (no waiver):** independentprimary17000e3f confirms111 required
  cells=4xS01-S26+7controls;110present/nomissingexceptgrok_cliS09/noextrasduplicates.
  111 includesS09 andisnotclerical; S09isnotminimumCAPTURED subset (requiredCAPTUREDminimum
  metadataalreadyexists). Trustedobserver/unverifiedGrokshape isunfinished; no enum/event/
  capture/pin may be fabricated. Code workSF1/policy/charter/custody/receiver/ledger/context
  independent; anyactualCLI/accountcaptureacceptance staysuserDEFERRED. Keepgate111intact.
'''+n[b:]
a=n.index('- **E1 traceability repair proposal CLAIMED:**');b=n.index('## Work board (',a)
n=n[:a]+'''- **E1 concreteverification clarification ready81d58cd7/catalogue33332623/report39cae187:**
  preserveknown4faults +NEWdistinctbookhash/scopeowner/Decimalquantity/untrustedSnapshot faults,
  exactcurrentproducer+independentexistingoracles, syntax-only/native0. Originalmissing4IDs
  remainUNRECOVERED, no aliases/equivalence/kills. ActualP5PLAN363d7567 (LinuxPLAN e6e503 is
  differentfile), existingPLAN/code/tests untouched. Oneinsertionproposed preservingoldrow;
  independentauthority/adequacy reviewCLAIMEDfoundation_final_review beforeROOTdisposition.
- **New parallel claims e0-native-gate-fix-and-next-work-claim/claim.json:** KR4 DIRECTONLY
  PR14 tests/architecture/rules/exec_static.py +tests/architecture/test_exec_static.py,
  exactnativeidentityfix/realoriginpositive+wrongnamespacelookalikes; no otherfiles/Git/native.
  Foundationreviewer readonlyE1erratumassessment. Providerreviewer readonly primarynextP6
  sourceinventory/firstdisjointprogrammingproposal, frozenPR13scope6f90 unchanged. ROOTowns
  docs/memory/Git/native. Publishclaimfirst. Current3gates finishnaturally, preserveallraw.
- **NEXT:** repairactualE0bug thenaffectedchecks andSAMEfinalbatch findingresolution before
  newcorrected-sourceacceptance; sourcegatesalone cannotoverrideopenreview. Consumeexisting
  PR10gate+closedreview andmergereadyexpectedhead; assessPR13actualcorpusdebt honestly.
  ClarifyE1verificationproperly andadvanceindependentP6code withoutrealaccounts/captures.
  No repeatedoldPhase4/Linux/nonce/ARM/component work; router/accounts/LIVE deferred.

'''+n[b:]
ls=n.splitlines();states={'PR10+PR14 final independent integrated reviews':'PR10SOURCECLOSED50924602/d513/0findings; gate33790pending. PR14CHANGES_REQUIRED2bf6d86c/oneP2 wrongactualphasegate namespace; exact2filefixKR4claimed, samefinalbatchresolutionafteractualfix. No native/oldgates byreviewer.', 'PR13 final independent integrated review':'SOURCECLOSED59e2b621/6f90/1379pins+99files exact; qualifiedkernel15nonterminal+actual1 accepted honestly. Wholegate97452/111cellcorpusdebt(grokS09missing) stillOPEN/no merge-ready/fullP6claim.', 'P5 E1 contract-based verification clarification':'CACHEPROPOSALREADY81d58cd7/33332623 syntax8/native0/source0; known4+NEW4traceablenamedscope/book/Decimal/trustfaults, originalmissing4remainUNRECOVERED. ActualP5PLAN363d untouched; independentauthority/adequacyreviewCLAIMEDbeforeROOTadoption.'}
for task,state in states.items():
 ix=[j for j,x in enumerate(ls) if x.startswith('| '+task+' |')];assert len(ix)==1;v=ls[ix[0]].split('|');v[3]=' '+state+' ';ls[ix[0]]='|'.join(v)
n='\n'.join(ls)+'\n';a=n.index('| Task |');b=n.index('\n',n.index('\n',a)+1)+1;rows=['| P5 E0 native phase-gate identity repair | win-naji; Codex01a16a93 kr4_review/ROOTcoord; PR14 | CLAIMED DIRECTONLYexec_static.py+test_exec_static.py on1f90; PR14-F01/report2bf6 wrongnamespace. Bindreal trader.config.phase_gate.live_lock_open +independentrealoriginpositive/lookalikenegatives, no prod/config/risk/clock/oraclerelax. ROOTGit/docs/native. |','| P5 E1 verification clarification independent review | win-naji; Codex01a16a93 foundation_final_review/ROOTcoord | CLAIMED cache-only proposal81d58cd7/33332623 authority+8cases/oracles on15f21350; originalopaqueIDsnotrecovered/no waiver/native. Sourceproposalreview/disposition only. |','| Phase6 next disjoint programming plan | win-naji; Codex01a16a93 provider_final_review/ROOTcoord | CLAIMED readonly primaryPLAN/currentcode inventory, proposefirstspecificunfinishedSF1/RootPolicy/charter/observer/authority sourceclaim; reuseexistingwork/frozenPR13scope6f90 unchanged. No fakeS09/CLIcalls/accounts/installs/native/router. |'];n=n[:b]+'\n'.join(rows)+'\n'+n[b:];assert p.read_bytes()==old;p.write_bytes((n+tail).encode('utf-8'))
for a in [('diff','--check','--','docs/HANDOFF.md'),('add','--','docs/HANDOFF.md'),('commit','-m','docs: record final review findings and claim precise E0 correction'),('push','origin','main')]:subprocess.run(['git','-c','core.fsmonitor=false',*a],cwd=root,check=True)
(out/'receipt.json').write_text(json.dumps({'main':subprocess.check_output(['git','rev-parse','HEAD'],cwd=root,text=True).strip(),'claim_sha256':sha(out/'claim.json')},indent=2)+'\n',encoding='utf-8');print((out/'receipt.json').read_text(encoding='utf-8'),flush=True)