from pathlib import Path
import hashlib
import json
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO')
B=ROOT/'.cache/p6-full-closure/p6-account-control-H2-20261105/logout-producer'
Q=ROOT/'.cache/p6-full-closure/p5-e17-current-continuity-20261105/pr92-current-main-inputqualification-20261106'
def checked(*args):return subprocess.check_output(args,cwd=ROOT,encoding='utf-8').strip()
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
published=json.loads((B/'integration-WIP-20261106/PUBLISHED_WIP.json').read_text(encoding='utf-8'))
assert published['head']=='b715586a7bb497a7b0252e17f74f2edb451bdd94' and published['branch_push_verified'] is True
statics=json.loads((B/'integration-WIP-20261106/host-integrated-static/RESULT.json').read_text(encoding='utf-8'))
assert statics['exit']==0 and statics['all_source_HEAD_pins_held'] is True
assert sha(Q/'CURRENT_INPUT_QUALIFICATION.json')=='8df97c48222a77af9737a7e3aa5fbb024b0e298ef11361e5d3cfe5b2f6622af8'
qual=json.loads((Q/'CURRENT_INPUT_QUALIFICATION.json').read_text(encoding='utf-8'))
head=checked('git','rev-parse','HEAD')
assert not checked('git','status','--porcelain')
diff=checked('git','diff','--name-only',qual['pinned_actual_canonical_main'],head).splitlines()
assert all(n=='docs/HANDOFF.md' for n in diff),diff
root92=ROOT/'.claude/worktrees/retained-native-job-current'
assert not root92.exists()
assert checked('git','rev-parse','codex/p5-retained-native-job')==qual['head']
claim={'status':'ROOT_CLAIM_BEFORE_CHECKOUT_OR_ORDINARY_INTEGRATION','owner':'Root01a187fc/E11 child/win-naji',
       'PR':92,'branch':'codex/p5-retained-native-job','existing_head':qual['head'],'target_worktree':str(root92),
       'qualified_main':qual['pinned_actual_canonical_main'],'claimed_main_before_doc':head,
       'delta_since_qualification_docs_only':True,'qualification_sha256':sha(Q/'CURRENT_INPUT_QUALIFICATION.json'),
       'own_pins':qual['exact_own_pins'],'actual_native8_each_reused':'ARM13dc4866/x86d192ddd2, review74a63d66; never rerun without concrete changed scope',
       'full_original':'RED1e16812e; isolated1PASS7bf is nonreproduction/causeUNKNOWN',
       'allowed':'Register this exact absent isolated review worktree on EXISTING branch only; no cache/memory restore. Continue same uncompletedPR92. Commit claim pointer then ordinary --no-ff merge actualclaimed main AFTER all non-HANDOFF inputs equal qualifiedd823. Preserve HANDOFF all3stages; STOP production conflict. Preserve own2 exact and every accepted main source. Source/manifest/selector qualification after merge.',
       'gate_queue':'No fullgate or rerun8 now. Root serializes slots after existing busy6 and queued5/6 short targets. After merge select ONLY prequalified24functions/6archfiles; sourcechanges/failures stopdependentreadiness. No auto-mainmerge.',
       'scope':'Same Phase5 E17 prerequisite only. No claim actualRisk asyncbinding, finiteNativeOms check, Engine/shim/Stack, full5/6 or release complete.'}
out=Q/'ROOT_PR92_INTEGRATION_CLAIM.json';assert not out.exists();out.write_text(json.dumps(claim,indent=2)+'\n',encoding='utf-8')
path=ROOT/'docs/HANDOFF.md';old=path.read_bytes();lines=old.decode('utf-8').splitlines()
branch_lines=(ROOT/'.claude/worktrees/p6-attestd-runkinds/docs/HANDOFF.md').read_text(encoding='utf-8').splitlines()
for prefix in ('- **P6 genuine HUMAN account LOGOUT/REMOVE producer CLAIM','| P6 genuine HUMAN LOGOUT/REMOVE producer |'):
    source=[x for x in branch_lines if x.startswith(prefix)];target=[i for i,x in enumerate(lines) if x.startswith(prefix)]
    assert len(source)==len(target)==1
    lines[target[0]]=source[0]+' Published WIP head b715586a7bb497a7b0252e17f74f2edb451bdd94, GitHubpushverified; FIRSTactualintegratedhostRuff/format/mypy41allGREEN/sourceHEADheld. Hoststaticonly/notLinuxauthoritative; native/fullphaseOPEN.'
prefix='- **P6 helper known-no-start repair CLAIM'
i=next(i for i,x in enumerate(lines) if x.startswith(prefix))
lines[i]=('- **P6 helper known-no-start repair CURRENT (Root01a187fc / p6 child / win-naji):** SourceWIP adopted intoPR48b715, helperV2READY73b6/FREEZE900e/helper5cd4/testd3ad; deltaIR380e0source. '
 'V1 f186/e545 +IR7096 archived STATUS-only. V2 adds private typed actualCALL/LOGIN mismatch sites, sameownedpending+exactexceptionpre-send; genericHeld/OSError/auth/partial/postsend/unowned/cleanup debt strict, no clearingheld/newwire. '
 'All39V1AST+12oldpublicAPI DATAcases=51ordinary+2Rootmanual UNRUN; Rootmanualpeer/socket/no-byteboundary only, notCALL/LOGIN/backend/UID1120/CLIapproval. Per-providerdebt/wholefinding[3] integrationOPEN. '
 'MANIFEST1b7775a7 onlyFILEhashes nowhelperV2; kinds/PIN/INVAR/deps held. Actualcausal/remedy/affectedoldscope/currentnativearchitecture/fullgates/integratedreview/verifiedmerge remainOPEN. No claimednativeclosure.')
i=next(i for i,x in enumerate(lines) if x.startswith('| P6 helper known-no-start repair |'))
lines[i]='| P6 helper known-no-start repair | Root01a187fc / p6 child / win-naji | WIPb715 helperV273b6/900e/5cd4/d3ad; boundedsourceIR380e0,51ordinary+2Root UNRUN. All39V1ASTheld; scopedtyped CALL/LOGIN/STATUS localpreSend only; no generic/auth/partial/cleanup waiver. Per-providerbackenddebt/wholefindingintegration/native/gates/merge/full5/6OPEN. |'
prefix='- **P5 E17 retained native-job owner exclusive lease'
i=next(i for i,x in enumerate(lines) if x.startswith(prefix))
status=('**P5 E17 retained native-job owner exclusive lease (Root01a187fc / E11 successor / win-naji; SAME PR92):** '
 'ActualPR92existing1a8af5fa/sourceaa965/testb5bc, native8PASS EACH ARM13dc4866/x86d192ddd2 +sourceIR74aCLOSED0 alreadycomplete; oldcanonical/cache86bd nativeNEXT superseded, doNOTrepeat8/re-review74a. '
 'Originalfull1a8 RED1/log1e168 A47096P/B47095P1F+exacttargetskip; failedreal-writerfixture beforeownerstarts, isolated1PASS7bf onlynonrepro/causeUNKNOWN. '
 'BEFORE checkout/merge Root claims exact .claude/worktrees/retained-native-job-current on SAMEexistingbranch codex/p5-retained-native-job (no registeredcopy exists); originalcanonicalowns allcache/memory. '
 'Current-main qualification8df97c48 pinsd823;41actualupstream+own2absentmain, notdocs-only vsbranch. AcceptedPurePR99 financialfrontier4 exact/reviewreused; actualpyproject/contracts/scope/UID/L0/obs/power inputs qualified;24literalfunctions/6architecturefiles selected,8notrerun. '
 'OnlyRootnewdocs sincequalifiedmain allowed; E11 verifiescurrentcodebeforeordinary--no-ff merge, savesall3HANDOFFstages/resolvesonlycoorddocs; productionconflictSTOP. Preserveown2 exact+allmainbytes; source/ZIP/ASTidentitybeforeaffectednative. '
 'No newimplementation/fullgate now; Rootqueues short5/6criticaltargets ahead newwholejobs, max6Docker/officialsingleARMlock. Afteractualcurrentintegration+affectedchecks thenrequiredcurrentfullgate; no originalREDpromotion/automainmerge. '
 'SOURCE claim ROOT_PR92_INTEGRATION_CLAIM.json. GenuineRiskasyncCorebinding/NativeOms zeroargverify/FinancialB native7/actualservicewiring/report-key95/Engine/Stack/fullE17/SI9/5/6 stillOPEN.')
lines[i]='- '+status
assert not any(x.startswith('| P5 retained native job current integration |') for x in lines)
i=next(i for i,x in enumerate(lines) if x.startswith('| P5 actual admin read isolation |'))
lines.insert(i+1,'| P5 retained native job current integration | Root01a187fc / E11 successor / win-naji; PR92DRAFT | '+status+' |')
prefix='- **ROOT priority merge queue CURRENT'
i=next(i for i,x in enumerate(lines) if x.startswith(prefix))
lines[i]=('- **ROOT priority merge queue CURRENT2026-11-06 (Root01a187fc / win-naji):** Closefull5/6 beforelaterexpansion. '
 '1 actualPR106 source0a7 fullR2 controllerpending: lastmeasuredB running, Tools/Aqueued; actualaffected1443EACH held, oldfullREDff7 unchanged. '
 '2 RootPR48WIPb715 source44+hoststatic41GREEN nowpreserved, authoritative/nativeUNRUN; queuedcorrectedpublisher32132/3684/63170, p6ordering18060,imagefixture4402 have priority fornextfree slots. Invalidoldfixtureb185queued63894 interrupted afterconcretepretargetfixturefail, notnativeacceptance. '
 '3 PR108actualfullb44RED3/log8e76 andPR100full94173RED3 retainedcauseUNKNOWN; limitedpassivetelemetrynext, no blindfullreplay. '
 '4 PR92currentinputqualification8df +exactordinaryintegrationE11claimed before24affectedselectors; reuse8EACH/74a sourceIR. PR95actualreportkey beforefinancialB/native7; riskasyncCore/NativeOms check/servicewiringstillrequired. '
 'Claude H1-H5 andactualdefects/SI8/E18/E19/B3/O4/Kimi/V claims exclusive; his5releasedP6repairgoals/10paths disjoint. Imageidentitygoalmaydevelop againstnewWIPoperator/contextparentb715, neverclaimparentready. '
 'ExistingH1/H2/Phase17fullcontrollers androuterlock preserved. SharedDockerMAX6 actualcontainers, no newduplicatewholegate ahead queuedshort5/6targets. '
 'All42/8/6Root/144/1443boundedGREEN/actualP0accepted reused onlyqualifiedinputs; componentpasses/emptyCI/mergeable are notwholeapproval. No unfinishedautomerge. '
 'Actualauthoritativecurrentgates/mutations/oneintegratedreview/expectedheadverifiedordinarymerge/release/deploy/fullscope remainmandatory. No5/6complete/deployedclaim.')
i=lines.index('## ملخص للمستخدم (Arabic summary for the user)')
lines[i+2:i+2]=['- ROOT المصدر44 محفوظ على GitHub كـWIP وفحصه الساكن المجمّع ناجح؛ التحقق الفعلي لم يكتمل. توزيع كلاودي محفوظ بلا تداخل. استأنفت خطوة PR92 المحفوظة بتأهيل التحديثات؛ اختباراته الثمانية ناجحة أصلًا على الجهازين ولن نعيدها. إغلاق٥/٦ لم يتحقق قبل نهاية اليوم، والعمل مستمر على نفس المتبقي والأدلة.','']
assert checked('git','rev-parse','HEAD')==head and path.read_bytes()==old
path.write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n')
assert checked('git','diff','--name-only')=='docs/HANDOFF.md'
for args in [('git','diff','--check'),('git','add','docs/HANDOFF.md'),('git','commit','-m','docs: record preserved account WIP and claim existing PR92 current integration'),('git','push','origin','main')]:subprocess.run(args,cwd=ROOT,check=True)
actual=checked('git','rev-parse','HEAD');assert checked('git','ls-remote','origin','refs/heads/main').split()[0]==actual
print(json.dumps({'head':actual,'push_verified':True,'PR92_claimed_main':actual,'sourceWIP':published['head'],'phase_accepted':False}),flush=True)
