from pathlib import Path
import subprocess
root=Path('C:/Users/NSDAA/CRYPTO');p=root/'docs/HANDOFF.md';lines=p.read_text(encoding='utf-8').splitlines()
claim='SuccessorRoot delegated p6_parent_failure_cleanup / win-naji BEFOREedits: continue SAMEparentkernelcontrolgoal, cache-onlyproposal lease tests/unit/deploy/test_brain_worker_parent_death.py existing325line module on codex/p6-worker-parent-death/current3db. Original4bodyassertions/UID1000/fork/prctl/5000?actualbudgets MUSTbe read/preserved; helpercd242 productionUNCHANGED. Concreteknownfailure-path debt: unavailableproc census +unknownunreportedlive adoptedchild yieldsstrictECHILDfailure butcannotidentify/kill/reapchild. Investigate REUSE existingowned-process/group/subreaper testharness first; propose bounded genuineOS cleanup for exclusivelyowned descendants while preservingoriginalfailure/nonzero, no numericPID/groupidentityguess/unrelatedchildrenkill/empty-success andno passingfakeRoot/P0claim. No nativeexecution/router/production edits untilRootreviews scopes/size, no newbranch/memory/checkout. Actualwholegoal alltracked325+coord+newcode/tests <=400 orhonestSIZE_HELD; neverminify/droporiginalasserts orartificialpartition. Existing4nativePASS each/reviewb2b5 remain onoldsourceonly; newchanged/failed/uncollected scope later. Currentmain genuinehelperdependency is publishedPR48@4c1386f1; preserve newer9b703ownerfixture ifintegratingparentbranch later. Rootnewauthor sourceproposal only, criticalindependentreview/gates/currentinput/factory/Rootbirth/UIDdrop/P0/release/full6 stayOPEN.'
hits=0
for i,line in enumerate(lines):
 if line.startswith('- **P6 connection-worker parent-death primitive checks CURRENT'):lines[i]=line+' '+claim;hits+=1
 elif line.startswith('| P6 connection-worker parent death kernel controls |'):
  c=line.split('|');c[2]=' ROOTp8 successor / authorp6_parent_failure_cleanup / win-naji ';c[3]=c[3].rstrip()+' '+claim+' ';lines[i]='|'.join(c);hits+=1
 elif line.startswith('- ROOT current2026-11-05:'):lines[i]=line+' P6knownparentfixturefailurecleanup debt separatelydelegated BEFOREcacheedits; no producthelper/factory/P0claim orrouterrun.';hits+=1
assert hits==3,hits
p.write_bytes(('\n'.join(lines)+'\n').encode('utf-8'));subprocess.run(['git','add','docs/HANDOFF.md'],cwd=root,check=True);subprocess.run(['git','commit','-m','docs: claim preserved Phase 6 parent failure cleanup proposal'],cwd=root,check=True);subprocess.run(['git','push','origin','main'],cwd=root,check=True)
print(subprocess.check_output(['git','rev-parse','HEAD'],cwd=root,text=True))
