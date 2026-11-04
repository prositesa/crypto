from pathlib import Path
import json
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO')
path=root/'docs/HANDOFF.md'
raw=path.read_bytes()
lines=raw.decode('utf-8').splitlines()
updates={
'Generated cache cleanup CLAIM':'**Generated cache cleanup CURRENT (ROOT01a187fc / win-naji; user2026-11-04):** Verifiedfinishedtypecache270files/373366123B locallyremoved; SAMEremote28/3206Bdeletedordinarysync-state e9fed2f08. Completedold5f2/24a/9ea duplicatefrozenfiles6117/102343177BremovedONLYaftereachbyte matchedretainedoriginalGitZIP+manifest; uniqueoutputs/logs/reports/nonmanifestfiles/current733+1b+2cf untouched. SAMEremote6024/98472457Bremovedordinarysync-state9189f735,93alreadyabsent/0differentversions; parent/diff/removalverified/nohistoryrewrite. Total6387localfiles475709300B;6052remotecurrentpaths98475663B. Oldfrozenrecordscold-archived: restoretrackedcopiesfromretainedZIP+manifestbeforeanyfuturelookup/rerun. Broadlegacycacheclassification remainsOPEN (do notdeleteunclassified/unmerged/evidence); active5/6continue. Noactive-lockbreak/globalallow-deletions.',
'P5 E11 existing report-wait key promotion CLAIM':'**P5 E11 report-wait key CURRENT (ROOT01a187fc / win-naji):** ExistingP5a370E11H/8000EX03 promoted44ae/source+tests55/static3GREEN/SAME350002codeboundedCLOSED. ActualARM559PASS1FAIL raw9722bc8f onlyobsoletegeneratedtable; source2045ZIP5bd398held. Exactoneevidencerowremoved eaf793/allcode+alltestbytesheld44a; ONLYsamefailedcaseARM1PASS86c99d4b/source2045ZIP6fed/officialpack+removalheld; retain559precisely/nofresh560claim. X86oldscope76028queued/failedcasecurrentX86notyet. No wholefinancialdeadline/defaultvaluechange, finalSIZE/currentgates/SAMEminor/fullmergeOPEN.',
'P5 E17 actual safety/Admin binding CURRENT':'**P5 E17 actual safety/Admin binding CURRENT (ROOT01a187fc / win-naji):** GoalB25010 onordinaryCore21+Safety1b/Kernel29/EJ0fa source733/2063ZIP4af047/static3GREEN/SAMEcurrentunionfe98bcsourceCLOSED0. ActualcurrentARM106PASS7bfdd5d8/full2063pack+job+removedheld, x8664717pending. ExactsameStore/settings/fixedexistingSafety/Authorityread/capturedRAMend+quiescentclose; no effectproducer/defaultauthority. BeforecallbackminorbehaviorARMqualified/currentx86pending. OriginalARMrouterBUSY720c infrastructure-beforetests +earlymissingmanifeststop preserveddistinctfromproductfailure. FinalactualgenuinegoalSIZE/dependencyorder/currentwholegates/main/release/P0/phaseOPEN.',
'P5 E17 native financial writer-wait integration CLAIM':'**P5 E17 native financial read/prepare CURRENT (ROOT01a187fc / p6_helper_runtime / win-naji):** v261e3source206/staticGREEN/old9newcasesUNRUN; SAME9ed41MAJOR mutablejournal500→None/positivewiden bypassesboundedprepare. v2productionUNADOPTED. Currentmain17inputpins EXACT authoredclosure; baselineONLYnewtestd9 committed73a/originalOMSf74e+Repo07dd retained, nativeONEblockedrealwriterNEXT. Helperv3pinreadbudgetrepair+driftcontrols inprogress; zeroargfinancialwrite/postcommitseals stayoriginalunbounded/no newlyfailedpostcommitguard. No wholefinancialoperation/SQLitebusydeadline; asyncownerseparategoal.',
'P5 E17 owned async financial publication CLAIM':'**P5 E17 async financial publication CURRENT (ROOT01a187fc / native_ej_existing / win-naji):** Cacheee170source218+tests328=546SIZE_HELD/all11oraclespreserved/staticGREEN/nativeUNRUN. Wholeoriginalnativefinancialjob staysworker/lock→writer/FULL→RAMcompletion; boundedcallerretainFuture/pending/error/debt/no cancel-as-rollback/retry. Actual44ae key dependency plus explicitremainingdeadlineSAMEClock trustedDATA; genuineEngine/lease/StackbindingOPEN. Genuineworker-lifetime capability vsfinancialfacade decomposition underauthorrevision BEFOREchanges; no minify/assertcuts/artificialpartition. FinalSIZE/currentnative/review/gates/phaseOPEN.',
}
for prefix,body in updates.items():
    matches=[i for i,line in enumerate(lines) if line.startswith('- **'+prefix)]
    assert len(matches)==1,(prefix,matches)
    lines[matches[0]]='- '+body
for index,line in enumerate(lines):
    if line.startswith('- ROOT current2026-11-04:'):
        lines[index]='- ROOT current2026-11-04: 5/6FULLSCOPEOPEN. Actual733ARM106PASS7bfd/x86pending; P6trueBrain+Safety15792cache/staticGREEN/upstreamunioninprogress. Key44ARM559P1F(tableonly)→eafONLYfailedcaseARM1PASS86c99; no fresh560. LivecbaARM11PASS0e10/x86pending; kernel29/EJ0fa wholegatesrunning; Risk3e538 fullB12372running/faulthandlerwarningsNOTterminal. SYNC133sourceclosed/nativecandidateunfinished; financialreadv2mutablewaitMAJOR/v3revision; asyncowner546SIZE_HELDgenuineextraction. Cleanup6387localfiles475709300B +6052remotepaths98475663Bverified; archives/uniqueevidence/workbranchespreserved, broaderlegacycacheOPEN. Then7-through19 afterfull5/6gates/review/main/release/deploy/P0.'
    if line.startswith('| Generated obsolete caches local + GitHub |'):
        lines[index]='| Generated obsolete caches local + GitHub | ROOT01a187fc / win-naji | Firstboundedbatchesverified:6387localfiles475709300B;6052remotepaths98475663B/e9fed+9189f ordinaryhistory. ExactoldGitZIPs/uniqueevidenceheld; broaderunclassifiedlegacycacheOPEN;5/6continue. |'
    if line.startswith('| P5 E11 report wait key promotion |'):
        lines[index]='| P5 E11 report wait key promotion | ROOT01a187fc / win-naji;44ae/eaf | Static3GREEN/SAME350codeclosed; ARM559PASS1tableFAIL→ONLYsamefailedcase1PASS86c99/docs-onlybridge; x86queued/finalSIZE/gates/minorreview/mergeOPEN. |'
    if line.startswith('| P5 E17 actual safety Admin service binding |'):
        lines[index]='| P5 E17 actual safety Admin service binding | ROOT01a187fc / win-naji;source733 | SourceboundedSAMEfe98closed/static3GREEN/ARM106PASS7bfd/sourcepack+cleanupheld; x86pending; finalSIZE/deps/gates/merge/release/phaseOPEN. |'
assert path.read_bytes()==raw
path.write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n')
subprocess.run(['git','add','docs/HANDOFF.md'],cwd=root,check=True)
subprocess.run(['git','commit','-m','docs: record verified cache cleanup and current native service results'],cwd=root,check=True)
subprocess.run(['git','push','origin','main'],cwd=root,check=True)
print('Current results recorded; no full phase closure claimed.')
