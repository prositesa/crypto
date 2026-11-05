from pathlib import Path
import subprocess
root=Path('C:/Users/NSDAA/CRYPTO');p=root/'docs/HANDOFF.md'
assert subprocess.check_output(['git','rev-parse','HEAD'],cwd=root)==subprocess.check_output(['git','rev-parse','origin/main'],cwd=root)
lines=p.read_text(encoding='utf-8').splitlines()
summary='Full5/6 only. PR96 UID d4b native268each/reviewclosed, full36480 RUNNING. PR99 fresh replay b863 causal4FAIL→new6PASS each/reviewclosed, affectedbroad77751 RUNNING; composedPR91 ARM500 remains11PASS1FAIL/b79. Dependent snapshot-owner95ff new13PASS x86/log4414, ARMpending, full346vsb863/combinedSIZE_HELD. GateTimeoutPR98 source20PASS each/reviewclosed; current11923 includes exactUIDdependency, full68413 RUNNING. Risk.statusPR97 source191PASS each/reviewclosed, currentwholegate/runtimebinding pending. E11PR95 retries99/1002PASS each/reviewclosed/currentfullpending. ActualEngine271 source revieweecb CLOSED0, nativeunproven/combined645SIZE_HELD. All priorRED preserved; no fullphase accepted, laterphases/cleanup deferred.'
for i,line in enumerate(lines):
 if line.startswith('- ROOT current2026-11-05:'):lines[i]='- ROOT current2026-11-05: '+summary
 elif line.startswith('- **P5 owned snapshot replay scope CLAIM'):lines[i]=line+' ADOPTED actual95ff independentreview008fc7 CLOSED0, source339/full346vsb863. Actualnew13 x86PASS4414c050/sourceheld; ARM60522 running, original500 notrerun yet. CombinedvsMain dependencySIZE_HELD; no wholeacceptance.'
 elif line.startswith('| P5 owned full-snapshot replay scope |'):
  c=line.split('|');c[3]=' Actual95ff adopted339source/346ALLvsb863; review008fc7CLOSED0/new13x86PASS4414, ARM60522 running. Original500 targetRED preserved; dependentcombinedSIZE_HELD/currentgates/merge OPEN. ';lines[i]='|'.join(c)
 elif line.startswith('- **P5 AM5 actual gate timeout producer'):lines[i]=line+' CURRENT11923806 ordinarymain+UIDd4b dependency integrated; only2UID sourcepaths exactd4b/allgate source exactf570. Stageconflicts preserved under main-integration-eb236/uid-integration-bb5. Frozen2048ZIPd25fac0d, authoritativefull68413 RUNNING; native20each and review5814 qualified by unchangedsource. No prerequisite/currentfullGREEN/merge inferred.'
 elif line.startswith('| P5 actual gate timeout producer |'):
  c=line.split('|');c[3]=' Current11923806 includes exactUIDd4b prerequisite +main; source20PASS EACH/review5814CLOSED0 retained, authoritativefull68413 RUNNING frozen2048ZIPd25fac0d. ActualBybitruntimebinding/prerequisiteGREEN/ownfull/verifiedmerge pending. ';lines[i]='|'.join(c)
 elif line.startswith('- **ROOT priority merge queue CURRENT'):lines[i]=line+' UPDATE current: freshproducer nowPR99/actualb863 new6PASS each/review76ebCLOSED0/affectedbroad77751 running; snapshot95ff dependentnative13x86PASS/ARMpending; PR98 current11923 UID-integratedfull68413 running. These are unfinished dependent checks, not readyauto-merge.'
 elif line.startswith('- **P5 actual prepared-entry integration causal repair'):lines[i]=line+' Proposalv2 actual3pins/271source independentlyreviewedeecb36c1 CLOSED0; original21Exec+31Risk othermethodAST held. Nativebaseline7/remedy notrun, full645SIZE_HELD. History-sized syncchain/_prior and finiteEngine/Source/TX1 waits remainOPEN; no sourceadoption/nativeproof inferred.'
p.write_bytes(('\n'.join(lines)+'\n').encode('utf-8'))
subprocess.run(['git','add','docs/HANDOFF.md'],cwd=root,check=True)
subprocess.run(['git','commit','-m','docs: update dependent snapshot checks and current full gate queue'],cwd=root,check=True)
subprocess.run(['git','push','origin','main'],cwd=root,check=True)
