from pathlib import Path
import subprocess
root=Path('C:/Users/NSDAA/CRYPTO')
financial='CURRENT actual866fd originalpositive5001PASS EACH e63d/7b41 +docsonly a505 affected43PASS EACH x869eeedaa7/ARM1a5d7112, source/archive2049ZIPf4009eaa held, routerstrictcleanup. These are1+43 distinct qualified cases, no invented fresh44run. Pureb863 broader3478PASS x864b3249eb/current4d26 includesexactUIDd4b/full76502RUNNING/351ALLtracked vsMain; native6/review76eb qualified unchangedsource. Snapshot95ff13each/reviewactual2cdefclosed; full346vsb863/currentdeps pending. PR91combined927SIZE_HELD until genuineproducerPR99/PR100 dependencies merge; outerzeroargfence/actualfiniteEngine/runtimebinding/architecture/currentfull/verifiedmerge/full5/6 remainOPEN. Historical93709ARM11P1F/b79 andalloldFRVcausalRED preserved.'
def update(tree,kind):
 p=tree/'docs/HANDOFF.md';lines=p.read_text(encoding='utf-8').splitlines();hits=0
 for i,line in enumerate(lines):
  if kind in ('financial','main') and line.startswith('- **P5 financial decode/read-wait composition'):
   lines[i]='- **P5 financial decode/read-wait composition CURRENT (Codex successor / win-naji; PR91DRAFT):** '+financial+' ScopeP5a370/AM3/AM5 held; fullstructural/canonical/reencode/cashfield/publicDomain validators remain. Native results are not LIVE/runtimeinstallation proof.';hits+=1
  elif kind in ('financial','main') and line.startswith('| P5 fresh anchored financial replay producer |'):
   c=line.split('|');c[3]=' '+financial+' ';lines[i]='|'.join(c);hits+=1
  elif kind in ('uid','main') and line.startswith('- **P5/P6 native UID peer fixture initial-close repair'):
   lines[i]=line.replace('Exactfailed1 SAMEfrozen source diagnostic1575running; any focusedPASS is NONREPRODUCTION ONLY, never wholeREDupgrade.','Exactfailed1 SAMEfrozen d4b now1PASS/logb0841e5b, NONREPRODUCTION ONLY/no cause resolution/no wholeREDupgrade. Next sanitized hiddenexception-context diagnostic; no sourcefix/budgetchange inferred.');hits+=1
  elif kind in ('uid','main') and line.startswith('| Native UID fixture initial peer close |'):
   c=line.split('|');c[3]=c[3].replace('Exactfailed1 SAMEfrozen source diagnostic1575running; any focusedPASS is NONREPRODUCTION ONLY, never wholeREDupgrade.','Exactfailed1 SAMEd4b now1PASSb0841e5b NONREPRODUCTION ONLY; underlyingcause UNKNOWN, diagnostic next/no fullREDupgrade.');lines[i]='|'.join(c);hits+=1
  elif line.startswith('- ROOT current2026-11-05:'):
   lines[i]=line+' Latestqualified: financiala505 affected43PASS EACH9eee/1a5d, pureb863 broader3478PASSx864b32/currentUID-integrated4d26full76502RUNNING. UIDexactfailed1 PASSb084 NONREPRODUCTION ONLY/whole3c9ddd staysRED.';hits+=1
  elif kind=='main' and line.startswith('- **P6 actual Brain/Core safety-owner integration CLAIM'):
   lines[i]='- **P6 actual Brain/Core safety-owner integration CURRENT (Codex successor / win-naji):** Continuity audit9fd23b32 proves genuinepublishedPR48 claude/p6-attestd-runkinds@4c1386f1 alreadycontains2cf→ordinaryE3withP5safety733→fixture9b703→docs4c. Exactappbbf36/server3cb704/ownertest are COMMITTED/PUBLISHED, previouscache-onlyclaim superseded. Retained changedfixture2PASS each x86c9c85615/ARM3ee6e937 and nativeRole73ab qualified onproduct3ab901 ancestor;11criticalproductfiles exact3ab→4c, target_or_factory=false. PR25@9df ancestor buthelper1e00 lacksworkerfunctions, genuinecd242 firstidentity7f99/shutdownc809 inPR48. Parent532branch lacks newer9b703fixture: preserve9b703 onintegration. ActualGitHubALLtracked PR25=12959/34files, PR48=106837/284files SIZE_HELD/DRAFT, not ready. No sourcework lost; resumeEXISTINGPR48branch andqualify currentmain package/grant/config/dependency inputs before affectedgates; actualfactory/HELLO/RootUIDbirth/P0/2vendorSafeBoxreview/release/requireddeploy/full6 OPEN. Plan854c/3991/fef0+laterQSI/precedence retained. No architecture/fullgate/sourceperf evidence blankettransfer.'
  elif kind=='main' and line.startswith('| P6 actual Brain + Core safety owner integration |'):
   c=line.split('|');c[3]=' ActualE3+fixture9b703 alreadypublishedPR48@4c1386f1, sourceapp/server/owneroriginals retained; changed2PASS each previouslyqualified. Continuityaudit9fd confirms11roleproductpins/native73abowninput. Currentmain dependencies/106837stackSIZE_HELD/currentgates/actualfactory/P0/release/full6 OPEN. ';lines[i]='|'.join(c)
  elif kind=='main' and line.startswith('- **ROOT priority merge queue CURRENT'):
   lines[i]=line.replace('exactfailed1diagnostic1575pending','exactfailed1PASSb084 NONREPRODUCTION_ONLY/underlyingcauseUNKNOWN').replace('affectedbroad77751RUNNING','affectedbroad3478PASSx864b32/current4d26full76502RUNNING').replace('affected43x8682607+ARM95236 RUNNING','affected43PASS EACH9eee/1a5d')
 assert hits>=3,(kind,hits)
 p.write_bytes(('\n'.join(lines)+'\n').encode('utf-8'))
 subprocess.run(['git','add','docs/HANDOFF.md'],cwd=tree,check=True);subprocess.run(['git','commit','-m','docs: record qualified affected cases and preserve unresolved full gate RED'],cwd=tree,check=True);subprocess.run(['git','push','origin','HEAD'],cwd=tree,check=True)
update(root/'.claude/worktrees/financial-read-wait','financial')
update(root/'.claude/worktrees/uid-peer-close','uid')
update(root,'main')
