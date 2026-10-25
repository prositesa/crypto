from pathlib import Path
import json,hashlib,subprocess
root=Path('C:/Users/NSDAA/CRYPTO');base=root/'.cache/continuation-20261024';out=base/'e0-source-review-resolution-checkpoint';out.mkdir(exist_ok=False);sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest();resolution=base/'foundation-final-integrated-review/PR14-F01-resolution.json';assert sha(resolution)=='194070408209e082db7880c7627c5500a4b8166259629e1c9888f80bba47c02c'
reviewblock='''- **Final source reviews:** PR10 CLOSED0findings50924602 on d513; gate pending, original six
  StageA RED/raw02377 and diagnostic6PASS/da5b NONREPRODUCTION retained, no guessedclockfix.
  PR13 CLOSED0newfindings59e2b621 on6f90/all1379/99files; whole gate and corpus debt separate.
  PR14 SAMEFINALBATCH CLOSED0open sourcefindings after resolution19407040, original2bf6
  preserved. Actual correctedhead5bea504cc4796f5d1d2349bb8ef75c3a71121d4c/rule24718a90/
  test33224507/source-readyc362b17c pushed. ONLY actualnativeidentity literal changes inrule,
  genuine configuredint fixtures/6nativealiases/6lookalikerejections/independentactualorigin;
  35oldassertAST retained/41total/335src unchanged, syntax/Ruff/format/mypy2 GREEN.
  Newsource archiveP5-E0-NATIVE-GATE-FIX-SOURCE/all1300/ZIPd64f96ae frozenbyteexact.
  ActualaffectedLinuxselection5selectors/18source-expectedcases session91352 QUEUED behind
  original6slotjobs, notcollected/PASS. Oldgate52643 continues on immutable1f90, not acceptance
  of correctedsource. Requiredcorrectedsourceacceptance pending; propagate accepted E0 toPR15.
'''
updates=[]
for label,t in [('PR14',root/'.claude/worktrees/codex-p5-e0-guardrails'),('main',root)]:
 p=t/'docs/HANDOFF.md';old=p.read_bytes();(out/(label+'-HANDOFF.before.md')).write_bytes(old);s=old.decode('utf-8');hist=s.index('## Historical Now checkpoint before');cur,tail=s[:hist],s[hist:];a=cur.index('- **Final source reviews:**');b=cur.index('- **P5 retained evidence',a);cur=cur[:a]+reviewblock+cur[b:]
 for heading in ['- **THIS PR14 source correction APPLIED','- **PR14 source correction APPLIED']:
  if heading in cur:
   a=cur.index(heading);b=cur.index('- **',a+4);cur=cur[:a]+cur[b:]
 lines=cur.splitlines();states={'P5 E0 native phase-gate identity repair':'COMMITTED5bea504c/rule24718/test332245/static2GREEN/335srcunchanged; SAMEfinalreviewCLOSED19407040/0open. Nativeaffected91352 QUEUED source18expected/uncollected; correctedsourceacceptance pending, oldgate52643 stays1f90.', 'PR10+PR14 final independent integrated reviews':'PR10CLOSED50924602/d513/0findings gate33790pending. PR14original2bf6 preserved; samebatchfindingresolved19407040 onactual2filepins/committed5bea, zeroopen sourcefindings. Actualaffected91352/correctedsourceacceptance pending.', 'PR14 Linux dependency conflict resolution':'CLOSED integrated1f90/9ac71505/5unique featurepaths/28contracts/359riskpredicates. Lateractualguardfix5bea/staticGREEN/finalsource resolution19407040 CLOSED; oldgate52643 immutable1f90, actualcorrectedsource91352+requiredacceptance pending.'}
 for task,state in states.items():
  ix=[j for j,x in enumerate(lines) if x.startswith('| '+task+' |')];assert len(ix)==1;v=lines[ix[0]].split('|');v[3]=' '+state+' ';lines[ix[0]]='|'.join(v)
 cur='\n'.join(lines)+'\n';assert p.read_bytes()==old;p.write_bytes((cur+tail).encode('utf-8'))
 for args in [('diff','--check','--','docs/HANDOFF.md'),('add','--','docs/HANDOFF.md'),('commit','-m','docs: close E0 source review finding and record affected Linux queue'),('push','origin','codex/p5-e0-guardrails' if label=='PR14' else 'main')]:subprocess.run(['git','-c','core.fsmonitor=false',*args],cwd=t,check=True)
 updates.append({'task':label,'head':subprocess.check_output(['git','rev-parse','HEAD'],cwd=t,text=True).strip()})
# Cache/memory update is in-place and keeps original metadata/history suffix byteexact.
mem=Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_pr-workflow.md');old=mem.read_bytes();(out/'memory.before.bytes').write_bytes(old);mi=old.index(b'name: pr-workflow');s=(root/'docs/HANDOFF.md').read_text(encoding='utf-8');a=s.index('## Now (');b=s.index('## Work board (');prefix=('---\n\n## 2026-10-25 current: source review E0 resolved, native queued, SF1 claimed\n\nCanonicaloriginal ONmain, same sharedmemory/cache; closedPR18branchdd7a frozen, do notuseold sixrootcheckpoint writer. Runtime productLinuxonly; router/accounts deferred.\n\n'+s[a:b]+'\n## Historical metadata/content retained bytes\n\n').encode('utf-8');assert mem.read_bytes()==old;mem.write_bytes(prefix+old[mi:]);(out/'receipt.json').write_text(json.dumps({'updates':updates,'resolution_sha256':sha(resolution),'memory_sha256':sha(mem),'old_source_full_gates':'continue naturally/none stopped'},indent=2)+'\n',encoding='utf-8');print((out/'receipt.json').read_text(encoding='utf-8'),flush=True)