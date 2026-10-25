from pathlib import Path
import hashlib,json,subprocess
root=Path('C:/Users/NSDAA/CRYPTO'); base=root/'.cache/continuation-20261024'; out=base/'direct-work-l7-review-claims'; out.mkdir(exist_ok=False)
roots=[root,Path('C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO'),root/'.claude/worktrees/codex-p5-e1-vocabulary',root/'.claude/worktrees/codex-p5-e0-guardrails',root/'.claude/worktrees/kimi-p6-chatgpt',root/'.claude/worktrees/codex-kr6-public-foundation']
def git(t,*a):return subprocess.check_output(['git','-c','core.fsmonitor=false',*a],cwd=t,text=True,encoding='utf-8').strip()
def sha(b):return hashlib.sha256(b).hexdigest()
for t in roots:assert not git(t,'status','--porcelain'),str(t)
automation=Path('C:/Users/NSDAA/.codex/automations/automation/automation.toml').read_text(encoding='utf-8');assert 'status = "PAUSED"' in automation
claim={'schema':'claimed-cache-review-tasks-v1','owner':'Codex01a16a93 ROOT/win-naji','source_head':'e137094339d4f6484b0c5abc1e84dca97831483a','archive':'linux-archives/L7-ALIAS-FINITE-SOURCE','tasks':{'linux_final_review':{'owner':'new independent linux_final_review agent','outputs':['.cache/continuation-20261024/linux-pr18-final-review/'],'mode':'read-only integrated PR18 source/evidence review; no source edits/tests/review-waivers'},'l7_causal_controls':{'owner':'handoff_audit','outputs':['.cache/continuation-20261024/linux-l7-causal-controls/'],'mode':'recover exact existing two-control authority and prepare bounded frozen archive controls; no tracked edits/native until ROOT source release'}},'root_only':['tracked changes','HANDOFF','shared memory','commits','native dispatch','merge'],'automation':{'id':'automation','status':'PAUSED','verified_from':'API update plus local automation status readback','user_answer':'continue work first hand; direct work after disable-schedule question'}}
(out/'claim.json').write_text(json.dumps(claim,indent=2)+'\n',encoding='utf-8')
current='''## Now (single current state; 2026-10-25; owners remain on the work board)

- **Direct work / schedule:** user answered the ten-minute schedule question with "continue work
  first hand". Heartbeat automation `automation` is PAUSED, confirmed by API and local status
  readback 2026-10-25 11:26 UTC. Active work, native jobs and the CRYPTO sync watcher continue.
- **Runtime and router:** all product runtime belongs on Linux in the CCR2116's separate
  containers. Windows is development/build/Linux-test/sync/browser only. User deferred router
  file synchronization/deploy outside the home network; auto_deploy=false. No router write,
  account activation, paid calls, fabricated captures/attestations or LIVE. A3 keeps the CORE
  Linux vault/KeyManager until SI9 beside SI3, with shared format/KAT DATA only.
- **Phase4 / PR17:** Phase4 complete, published and merged through PR9 bcdf167c247d69bc2fe3efba9015a9eb42b021dc.
  Do not replay R9/H4/R14/H3/KR12 or its gates. PR17 documentation merged on main1fecfae8;
  six branches preserve it. PR18 corrects actual reachable Windows runtime code, still OPEN.
- **L6 accepted bounded scope:** repaired source b29c9524 transition gate GREEN/rawdee4dc9f,
  1301 pins unchanged. Each leg35041PASS/1knownL7FAIL/115knownWindows skips, exact old ledger.
  Qualified ARM1321/sourcef713/raw610a50c0, types51/raw918734ea, recovery70 including6SIGKILL,
  CORE1190+4repaired, CLI13, contract33, import167, integration63+8repaired and ledger11
  retain their exact source qualifications. No repeated cohorts. Original failures remain saved.
  This accepts L6's transition scope, not L7, migration, deployment or a whole phase.
- **L7 actual source and focused results:** 24-action manifest1e859526 applied9a217d70 after
  L6GREEN. Windows backend/test helpers and transition ledger removed. Strict gate447923da,
  scaffold16e913c3, empty skip allowset/floor15800/limits/resources/locks retained. Strictjudge92
  nativePASS/raw14372bd4; actual17target mypyGREEN/raw63da153b. Initial ported batch raw6f514175
  stopped-9 at4GiB/no pytestreport:23dots are UNJUDGED. Finite alias closurebc6da7c7/source-ready
  318ee7e3 appliede1370943 preserves48old controls and adds12 cycle/sink/long-chain controls.
  Actual guard60PASS0skip/raw02311c9c and other16selectors28PASS0skip/rawebb4fcc4 on e137/all1296
  pins unchanged; separate cohorts, no guard replay. Newguard shadowmypy1GREEN/347context pins
  qualifies the earlier17-target proof, rather than claiming a fresh17 run.
- **L7 acceptance RUNNING:** SAME e137 archive `linux-archives/L7-ALIAS-FINITE-SOURCE`,1296pins,
  ZIPd732073e. Official strict L7-STRICT-ACCEPTANCE session60586 (both legs, no old ledger)
  and required L7-NATIVE-ARM session45423 are active. Do not launch duplicates or stop them.
  Required causal controls and ONE final independent integrated PR18 review remain OPEN.
  New claim `direct-work-l7-review-claims/claim.json`: linux_final_review owns cache-only
  integrated source/evidence report; handoff_audit owns cache-only existing-control authority
  and preparation. ROOT alone edits tracked files/coordinates native jobs. Publish claim first.
- **P5 / PR15:** models148 qualified143+5, IDs94, writes426 and oldOP4x2actual10k retained.
  UserEvent c46eb815/a574dfb6 committed971245a1; actual133PASS/rawb8bbad93. V3 scope56PASS/rawf0743da1
  plus whole scanner1PASS/raw86bb0ea1 on56a28555. VenueEvents dfa4bcae/d8ba78df appliedf99ec4b5:
  actual newABI+importfence2PASS/raw45044f67, all1294pins unchanged. New cross-book property
  source4d278a85:1PASS,100valid/0failing/0invalid registeredmax_examples100, raw0b62f1bd; NOT10k.
  Old properties/Read18/Write7/roles/deadlines unchanged. E1 eight required mutations OPEN;
  M5-14/15/21/87 definitions unrecovered, no guessed kills (lookup receiptb3ba2443).
  ONE E1 strict finalgate follows accepted dependencies; full E1/P5/private lifecycle OPEN.
- **P5 / PR14:** original fullE0 RED raw4b1b5beb has2uniqueR12 failures. V3/V4 profiled
  failed diagnostics rawd9911277/d180e2da retained; overhead observations are not original cause.
  V5 lighter input retention dfb5993a applied74a6475e: actual original2 legA PASS/rawcd3473cd,
  all1283pins. NONREPRODUCTION ONLY; original cause remains UNKNOWN. Original359assertions,
  identity/root/scope checks, product limits/clocks unchanged. Two old console type errors remain
  until accepted Linux prerequisite integration. No focused autoretries or fullE0 acceptance.
- **Phase6 / PR13:** server65 actualLinuxPASS/all1360/raw7d379cc0 and prior149/8/70/145/97/2327
  proofs retained. IMAGE helper exactNEW2 under released claimea070000/8c179b90; KR4 authors
  V3 cache-only after ROOT found post-fork setup failure could orphan a child. V3 must own
  positive pid through rollback, KILL/reap safely and preserve primary/cleanup truth; V2 clock
  cleanup and binary proc parsing fixes stay. Ordered16 root-native controls forecast, native0.
  No source applied or production IMAGE/SF1 claim yet. Root supplemental harnessdc4d5a6c ready,
  exact head/pins/ordered IDs plan required; ordinary gate uid1000 unchanged. SF1/charter/
  attestation/authorityledger/toolobserver/context/remaining providers/fullP6 OPEN.
- **PR10:** original whole gate six StageA failures/raw02377b77 remains RED; focused6PASS/
  rawda5b9e7a is NONREPRODUCTION only. No retry or invented clock fix.
- **Workflow:** existing user decision893-907 cancels per-slice independent-review blocking.
  Claimed routine work/checks advance with review debt, ONE integrated review before merge.
  AGENTS clarification2d5161fb on allsix. Required authoritative gates/source identity unchanged.
  Ready reviewed GREEN PRs merge directly with expected-head/actual GitHub merged verification;
  allow_auto_merge=false due known account-plan restriction, do not repeat PATCH/purchase.
- **Encoding:** use explicit UTF8 reads/writes and host `python -I -X utf8`. Old implicitcp1256
  helper corrupted the previous Arabic summary; source bytes/native proofs unaffected.
  Six current summaries repaired with independent readback798196f8/historysuffixf3892898.
  Historical checkpoints below are not unfinished tasks or a reason to repeat passed checks.
- **NEXT:** finish IMAGE V3 adoption/native; close actual L7 strict/ARM plus existing causal
  controls and final integrated review, then verified PR18 merge if GREEN. Integrate accepted
  dependencies before E0/E1 whole gates; preserve all original failures and branch work.

'''
answer='''\n\n## 2026-10-25 - Continue directly; pause the ten-minute continuation schedule

User asked why completing phases5/6 and merging ready PRs was scheduled every ten minutes.
Asked whether to stop that follow-up and continue the current work directly, user answered:
"\u0648\u0627\u0635\u0644 \u0627\u0644\u0639\u0645\u0644 \u0627\u0648\u0644 \u0628\u0627\u0648\u0644".
Continue the authorized active work and record handoffs after meaningful steps. Heartbeat
`automation` was PAUSED through the app API, verified from its saved status at11:26UTC.
This only pauses that recurring continuation schedule; active Linux checks and the existing
CRYPTO sync watcher continue. Resume this recurring schedule only on a later user request.
No phase gate, router deferral, production placement or account-activation decision changes.
'''
updates=[]
for n,t in enumerate(roots):
 p=t/'docs/HANDOFF.md';old=p.read_bytes();text=old.decode('utf-8');(out/f'{n}.HANDOFF.before.md').write_bytes(old)
 a=text.index('## Now (');b=text.index('## Work board (');tab=text.index('| Task |',b);end=tab
 for line in text[tab:].splitlines(keepends=True):
  if not line.startswith('|'):break
  end+=len(line)
 prefix=text[:a];ls=prefix.splitlines();ls=[('- PR17 \u0645\u062f\u0645\u0648\u062c. L6 \u0646\u0627\u062c\u062d \u0628\u0646\u0637\u0627\u0642\u0647\u061b L7: \u0646\u062c\u062d\u062a 92 \u062d\u0627\u0644\u0629 \u0644\u0644\u0628\u0648\u0627\u0628\u0629 \u0648\u0641\u062d\u0635 \u0627\u0644\u0623\u0646\u0648\u0627\u0639\u060c \u0648\u0625\u0635\u0644\u0627\u062d \u0627\u0644\u062d\u0627\u0631\u0633 60 \u0648\u0627\u0644\u062d\u0627\u0644\u0627\u062a \u0627\u0644\u0645\u062a\u0623\u062b\u0631\u0629 28. \u0627\u0644\u0628\u0648\u0627\u0628\u0629 \u0627\u0644\u0635\u0627\u0631\u0645\u0629 \u0648ARM \u062c\u0627\u0631\u064a\u0627\u0646\u061b PR18 \u0644\u0645 \u064a\u062f\u0645\u062c \u0628\u0639\u062f.') if x.startswith('- PR17 ') else x for x in ls];prefix='\n'.join(ls)+'\n';prefix=prefix.rstrip()+'\n- \u0645\u062a\u0627\u0628\u0639\u0629 \u0627\u0644\u0639\u0634\u0631 \u062f\u0642\u0627\u0626\u0642 \u0645\u062a\u0648\u0642\u0641\u0629\u061b \u0627\u0644\u0639\u0645\u0644 \u0648\u0627\u0644\u0641\u062d\u0648\u0635 \u0627\u0644\u062c\u0627\u0631\u064a\u0629 \u0645\u0633\u062a\u0645\u0631\u0627\u0646.\n\n'
 states={
 'Linux L7 strict gate retirement':' Actual strictjudge92PASS14372bd4; types17GREEN63da qualified with newguardtype1. Strictfullgate60586 andARM45423 RUNNING on e137/all1296; causal controls/final independentbatch OPEN. No ledger/skip waivers/duplicates. ',
 'Linux L7 legacy backend retirement':' Applied24-action9a plus finiteclosurebc6da7/e137. Actualguard60PASS02311c9c andother16selectors28PASSebb4fcc4/all1296pins. OldOOM6f514/noReport retained,23dotsUNJUDGED. Strictfullgate/ARM/causal/finalbatch OPEN. ',
 'Linux-only runtime reconciliation (Windows remnants)':' L6transitionGREENb29/dee4 accepted; L7sourcee137 removedWindows+ledger, strict92/guard60/ported28/types17qualified PASS. Officialstrict60586/ARM45423 active; causal/finalbatchOPEN. PR18 unmerged/routerDEFERRED. ',
 'Linux L6 proven ledger retirement':' BOUNDED accepted L6transitionGREENb29/dee4 with11native65696/bc998263 retained. OldL7ledger since removed in L7source9a, alloriginalbytes/evidence preserved. Not pendingL6 gates; current strictL7 gate running. ',
 'Linux L6 924 deterministic integration failures':' BOUNDED sixcauses repaired59e+NOTEb29; qualified7+1focused proof thenactualL6transitionGREENdee4. Historical original924/f713RED preserved, no replay. Current strictL7source e137 independently running. ',
 'Phase6 IMAGE privileged spawn helper':' ACTIVE KR4V3 cache-only exactNEW2 claim ea070000/8c179b90; postforkpositivePID rollback+ordered16rootcontrols. V2cleanup/proc fixes preserved. Root harnessdc4d5a6c ready; source/native stillpending. Existing65/149unchanged, nofullIMAGE/SF1 acceptance. '
 }
 rows=text[tab:end].splitlines()
 for task,state in states.items():
  ids=[i for i,x in enumerate(rows) if x.startswith('| '+task+' |')];assert len(ids)==1,task
  v=rows[ids[0]].split('|');v[3]=state;rows[ids[0]]='|'.join(v)
 added=[
 '| Direct active work / ten-minute automation | win-naji; Codex01a16a93 ROOT | App automation automation PAUSED11:26UTC afteruserresponse; API+savedstatus verified. Continue active work/checks/handoffs; CRYPTOsync watcher unaffected. Resume only later userrequest. |',
 '| PR18 final integrated independent review | win-naji; Codex01a16a93 linux_final_review / ROOTcoord | CLAIMED cache-only linux-pr18-final-review against e137/all1296; no authored implementation. Read complete current PR18 diff and source/evidence qualifications, one final batch. Claim mustpublish before start; ROOTtracked/native/merge only. |',
 '| L7 required causal controls | win-naji; Codex01a16a93 handoff_audit / ROOTcoord | CLAIMED cache-only linux-l7-causal-controls against e137. Recover exact existing two-control authority and prepare frozen controls, no guessed acceptance obligations; no tracked edits/native untilROOTrelease. Do not replay60/28/92 or activegates. |'
 ]
 assert all(not any(x.split('|')[1]==y.split('|')[1] for x in rows[2:]) for y in added)
 rows=rows[:2]+added+rows[2:]
 historical='\n## Historical Now checkpoint before 2026-10-25 direct-work update (superseded)\n\nRetained verbatim for evidence provenance; not a current task list. The Now above replaces it.\n\n'+text[a:b].replace('## Now (','### Superseded Now (',1)
 new=prefix+current+text[b:tab]+'\n'.join(rows)+'\n'+historical+text[end:]
 assert sum(x.startswith('## Now (') for x in new.splitlines())==1
 assert p.read_bytes()==old;p.write_bytes(new.encode('utf-8'))
 ap=t/'docs/spec/readme-answers.md';ab=ap.read_bytes();(out/f'{n}.answers.before.md').write_bytes(ab);assert 'Continue directly; pause the ten-minute' not in ab.decode('utf-8');ap.write_bytes(ab+answer.encode('utf-8'))
 for args in [('diff','--check','--','docs/HANDOFF.md','docs/spec/readme-answers.md'),('add','--','docs/HANDOFF.md','docs/spec/readme-answers.md'),('commit','-m','docs: record direct continuation and current Linux proof status')]:subprocess.run(['git','-c','core.fsmonitor=false',*args],cwd=t,check=True)
 branch=git(t,'branch','--show-current');rec={'tree':str(t),'branch':branch,'head':git(t,'rev-parse','HEAD'),'before_handoff':sha(old),'after_handoff':sha(p.read_bytes()),'previous_now_preserved':True};updates.append(rec);(out/'receipt.json').write_text(json.dumps({'updates':updates,'claim':sha((out/'claim.json').read_bytes()),'automation':'PAUSED_verified','source_tested':'e137094339d4f6484b0c5abc1e84dca97831483a'},indent=2)+'\n',encoding='utf-8');subprocess.run(['git','-c','core.fsmonitor=false','push','origin',branch],cwd=t,check=True)
print(json.dumps({'updates':updates,'claim':str(out/'claim.json'),'automation':'PAUSED'}),flush=True)