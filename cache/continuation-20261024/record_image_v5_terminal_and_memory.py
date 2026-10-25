from pathlib import Path
import json,hashlib,subprocess
root=Path('C:/Users/NSDAA/CRYPTO');base=root/'.cache/continuation-20261024';out=base/'image-v5-terminal-last-control-checkpoint';out.mkdir(exist_ok=False);roots=[root,Path('C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO'),root/'.claude/worktrees/kimi-p6-chatgpt',root/'.claude/worktrees/codex-p5-e1-vocabulary',root/'.claude/worktrees/codex-p5-e0-guardrails',root/'.claude/worktrees/codex-kr6-public-foundation'];updates=[]
for i,t in enumerate(roots):
 assert not subprocess.check_output(['git','-c','core.fsmonitor=false','status','--porcelain'],cwd=t,text=True).strip();p=t/'docs/HANDOFF.md';old=p.read_bytes();s=old.decode('utf-8');hist=s.index('## Historical Now checkpoint before');n=s[:hist];tail=s[hist:];(out/f'{i}.before.md').write_bytes(old)
 n=n.replace('ROOT16run63056RUNNING.','ROOT16run63056 CONSUMED terminalINFRA/97c0d72d atlastparentdeathrace control.')
 a=n.index('- **Phase6 / PR13:**');b=n.index('- **PR10:**',a)
 n=n[:a]+'''- **Phase6 / PR13:** existing server65/raw7d379cc0/all1360/prior149/8/70/145/97/2327 retained.
  Actualordinary21+UTF8=22PASS0skip/21053ed5/all1362/rawe2b64524 retainedqualified.
  V3root9a712326 protectedsource issue fixedV4; V4root5a6968e8 waitstatus failure diagnosed
  by realfirstcontrol279a1cdf: syntheticCLI enumerated0711parent. V5fakeCLI exactknown3paths
  fixd863aa5c/sourcef35ea266 applied, helper1e00 unchanged; no productpermission relaxation.
  V5root actual63056 CONSUMED terminalINFRA/raw97c0d72d4d6886aa226a7ebd6231bdec55d4e03cb249bdb4f2c732e7db9e0e3f,
  all1362+ZIP655fe0b5/planunchanged. It reaches main808 finalparentdeathrace then _read_all
  pipe deadline. No unique16terminalwitness, no16PASS or fabricated15PASS credit.
  MV owns V6 fixture-only prep: stopped pre-wrapper child inherits fixturePID writer;
  parent waitsEOF before it can continue. Close onlythatfixturewriteFD beforeSIGSTOP,
  originalrealwrapper/parentdeath/timing/limits unchanged. Propose last-only native plus
  honestV5source-orderqualification of precedingassertions, not emitting16IDs from1run.
  Existingdc4dharness/ordinary21AST/producthelper1e00 untouched, no blind15/22/65/149 replay.
  FinalIMAGE/SF1/charter/attestation/authorityledger/toolobserver/context/P6 OPEN;
  fourproductionpinsUNKNOWN/publicentryHELD/accounts/router/LIVE deferred.
'''+n[b:]
 n=n.replace('Source review awaits that witness to close its one finding;','Reviewer source-witnessV2 adequacy a9fb1b0b CLOSED; terminalnative notyetavailable.\n  Source review awaits actual witness to close its one finding;')
 n=n.replace('Runonce afterready.','Actual10000witness60339RUNNINGonce; no terminalcount yet.')
 n=n.replace('Freeze V5 IMAGE andrun failedroot16 aftercausalfixturefix.','V5lastcontrol INFRA, MVV6fixture-only/last-only proposalNEXT, no blind16repeat.')
 states={'Phase6 IMAGE privileged spawn helper':' V5fakeCLIcorrectsourcef35ea266/testd863aa5/helper1e00. Actual63056terminalINFRA97c0d72d/all1362/ZIPplanunchanged atLASTpre-setprivparentdeathrace/PIDpipeEOFdeadline. No16terminalPASScount; MVV6fixturewriteFDclosebeforeSIGSTOP+last-onlynative prepACTIVE. Source-order15qualification proposedhonestly, no synthetic16IDs/no old22/65/149 replay. ', 'L6 10000 actual writes / nonce acceptance':' V2witness1159f621/ready071a060d/staticGREEN/legitimate managedlinkgraph oracle; actual60339RUNNING e137/all1296/UID1000/defaultimage/limits. Independentreviewer adequacy a9fb1b0b CLOSEDsourceonly, no actualnativePASSyet; P2acceptancefindingOPEN. ', 'P5 E1 original mutation definition recovery':' ACTIVE handoff_audit cache-only history-recovery; claim8f66061b RELEASEDsync-state23fabb3a. OriginalP5authority Gitpathhistory only/M5-14/15/21/87, no currentlookuprepeat/wholecache/transcripts/credentials/checkout sync-state/guessedkills. '}
 ls=n.splitlines()
 for task,state in states.items():
  ix=[j for j,x in enumerate(ls) if x.startswith('| '+task+' |')];assert len(ix)==1,task;v=ls[ix[0]].split('|');v[3]=state;ls[ix[0]]='|'.join(v)
 n='\n'.join(ls)+'\n';assert p.read_bytes()==old;p.write_bytes((n+tail).encode('utf-8'))
 for a in [('diff','--check','--','docs/HANDOFF.md'),('add','--','docs/HANDOFF.md'),('commit','-m','docs: record IMAGE final race fixture blocker and current native jobs')]:subprocess.run(['git','-c','core.fsmonitor=false',*a],cwd=t,check=True)
 branch=subprocess.check_output(['git','branch','--show-current'],cwd=t,text=True).strip();head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=t,text=True).strip();updates.append({'branch':branch,'head':head});(out/'receipt.json').write_text(json.dumps({'updates':updates,'IMAGEV5':'terminalINFRA97c0d72d/lastcontrol/no16credit','nonce':'60339running','strict':'60586running','required2':'accepteda652178a','E1history':'activeclaim8f66061b/23fabb3a'},indent=2)+'\n',encoding='utf-8');subprocess.run(['git','-c','core.fsmonitor=false','push','origin',branch],cwd=t,check=True)
mem=Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_pr-workflow.md');old=mem.read_bytes();tail=old[old.index(b'name: pr-workflow'):];(out/'project_pr-workflow.before.md').write_bytes(old);current=(root/'docs/HANDOFF.md').read_text(encoding='utf-8');a=current.index('## Now (');b=current.index('## Work board (');prefix='---\n\n## 2026-10-25 current: direct work, final Linux acceptance and P5/P6 parallel\n\nSAMEcanonical/cache/existingmemory. Automation automationPAUSED peruserdirectwork answer;\nno scheduled10mincontinuations. CRYPTOsync watcher alive, no lockbreak/stop/cachedeletions.\nAllhostPython -I-Xutf8/explicitUTF8. Actualcurrent HANDOFF wins, oldhistoricalnotesbeloware\nnotnewtodo/permissionblocks. No routerwrite/accountlogin/paidcalls/fakecaptures/attest/LIVE.\n\n'+current[a:b]+'\n---\n';assert mem.read_bytes()==old;mem.write_bytes(prefix.encode('utf-8')+tail);(out/'memory-receipt.json').write_text(json.dumps({'before':hashlib.sha256(old).hexdigest(),'after':hashlib.sha256(mem.read_bytes()).hexdigest(),'historical_tail_byteexact':mem.read_bytes().endswith(tail)},indent=2)+'\n',encoding='utf-8');print(json.dumps({'updates':updates,'memory_updated':True}),flush=True)