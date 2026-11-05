from pathlib import Path
import subprocess
root=Path('C:/Users/NSDAA/CRYPTO')
result='Actuald4b authoritativefull36480 TERMINAL RED/sourceheld/log3c9dddaf: toolsGREEN, A47108PASS1FAIL and B47109PASS, eachsame documentedSI5router-onlyskip. Exactfailure test_native_oms_outcome::test_actual_sql_failure_rolls_back_order_h1_effects_and_all_financial_steps[fill] occurs in native_fill_rig→journal.mark_sent→DB_WRITE_FAILED BEFORE intended SQLfault injection/OMSbody; innercause UNKNOWN, not proven UID regression or productbug. Original268PASS each/source52bb review retained as boundedonly. Exactfailed1 SAMEfrozen source diagnostic1575running; any focusedPASS is NONREPRODUCTION ONLY, never wholeREDupgrade. Next establish nativewriter/SQL/deadlinecause without raising500ms/limits/droppingassertions, qualify repair/environment then actualrequiredwholegate. PR96DRAFT/no readymerge/full5/6.'
canonical=(root/'docs/HANDOFF.md').read_text(encoding='utf-8')
summary=next(x for x in canonical.splitlines() if x.startswith('- ROOT current2026-11-05:'))
summary=summary.replace('PR96 UIDfull36480 RUNNING/source268PASS each/reviewclosed.','PR96 UIDfull36480 TERMINAL_RED A47108P1F/B47109P+allowedskip/log3c9ddd; failurefixtureDB_WRITE_FAILED beforebody/innercauseUNKNOWN, exactfailed1diagnostic1575running; source268PASS each/reviewclosed remainsbounded.')
for tree in [root/'.claude/worktrees/uid-peer-close',root]:
 p=tree/'docs/HANDOFF.md';lines=p.read_text(encoding='utf-8').splitlines();hits=0
 for i,line in enumerate(lines):
  if line.startswith('- **P5/P6 native UID peer fixture initial-close repair'):
   lines[i]='- **P5/P6 native UID peer fixture initial-close repair CURRENT (Codex successor / win-naji; PR96DRAFT):** '+result+' Original5d25 ARM2FAILb436 preserved; only_sender handles initialBrokenPipe/Reset as transportclosure, allready/EOF/realUID/SO_PEERCRED/reap/protocol/budgets held. Cache .cache/p6-full-closure/uid-peer-ready-race-20261105; frozenUID-PEER-INITIAL-CLOSE-REMEDY.';hits+=1
  elif line.startswith('| Native UID fixture initial peer close |'):
   c=line.split('|');c[3]=' '+result+' ';lines[i]='|'.join(c);hits+=1
  elif line.startswith('- ROOT current2026-11-05:'):lines[i]=summary;hits+=1
  elif line.startswith('- **ROOT priority merge queue CURRENT'):
   lines[i]=line.replace('PR96 UIDd4b native268each/reviewclosed/full36480 RUNNING firstsharedtest prerequisite.','PR96 UIDd4b native268each/reviewclosed/full36480 RED3c9ddd actualnativefinancialfixture DB_WRITE_FAILED/innercauseUNKNOWN; exactfailed1diagnostic1575pending, no queuedmerge.')
 assert hits==3,(tree,hits)
 p.write_bytes(('\n'.join(lines)+'\n').encode('utf-8'))
 subprocess.run(['git','add','docs/HANDOFF.md'],cwd=tree,check=True);subprocess.run(['git','commit','-m','docs: retain terminal whole gate RED and exact native setup failure'],cwd=tree,check=True);subprocess.run(['git','push','origin','HEAD'],cwd=tree,check=True)
