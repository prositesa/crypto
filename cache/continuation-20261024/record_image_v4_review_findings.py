from pathlib import Path
import json,hashlib,subprocess
root=Path('C:/Users/NSDAA/CRYPTO');base=root/'.cache/continuation-20261024';out=base/'image-v4-red-and-final-review-checkpoint';out.mkdir(exist_ok=False);roots=[root,Path('C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO'),root/'.claude/worktrees/kimi-p6-chatgpt',root/'.claude/worktrees/codex-p5-e1-vocabulary',root/'.claude/worktrees/codex-p5-e0-guardrails',root/'.claude/worktrees/codex-kr6-public-foundation'];updates=[]
for i,t in enumerate(roots):
 assert not subprocess.check_output(['git','-c','core.fsmonitor=false','status','--porcelain'],cwd=t,text=True).strip();p=t/'docs/HANDOFF.md';old=p.read_bytes();s=old.decode('utf-8');(out/f'{i}.before.md').write_bytes(old);hist=s.index('## Historical Now checkpoint before');n=s[:hist];tail=s[hist:]
 n=n.replace('retry only genuinelyfailed rootfixture on frozen V4/newplan. ROOTsupplement16 stillPENDING.','V4 actualroot retry now TERMINAL RED5a6968e8/source5068088/all1362unchanged,\n  beforeterminal16witness: protectedsource loading succeeded; original _inspect_native\n  wait_status==0 assertion failed, actualstatus/stderr not retained. MV owns cache-only\n  first-control diagnostic proposal; source-supported possible fakeCLI enumeration of0711\n  parent is not a causal verdict. No productdirectorypermission relaxation or blind16retry.')
 n=n.replace('Claim l6-nonce-10000-claim/claim.json must sync before native dispatch.','Claim l6-nonce-10000-claim/claim.json RELEASED9af96d60/fbcc26ae; KR4cacheauthor\n  witness/plan/sourceprep ACTIVE; ROOT sole native/sourcecoord. No old COREproof donation.')
 n=n.replace('linux_final_review ACTIVE owns cache-only','linux_final_review source audit completed, conditional oneP2; report8e6eff02 owns cache-only')
 a=n.index('- **NEXT:**');n=n[:a]+'''- **Integrated PR18 source review terminal:** report linux-pr18-final-review/review.json
  8e6eff02cf621e4094c857d3ee9293eff59b782b04bc4d53e935717216b76b89 reviews whole70files/
  sourcee137/all1296pins+ZIP. OneP2: exact10000write/nonce proof missing; no additional
  confirmed product defect. Source review awaits that witness to close its one finding;
  whole acceptance also needs strict60586 and two actualL7mutations. No false fullGREEN.
  Required2 catalogueeea1817e preparedbundle87d26c3f; frozenbundle's own host run24402 ACTIVE,
  onlytwo named baseline/mutant/restored selectors. Prior wronghost/bundlepath invocation
  refused BEFOREnative/0tests. Historicalenumh4 names reusable runner, not Phase4 replay.
- **NEXT:** run once source-pinned CORE10000witness afterready; audit actualrequired2 results;
  finish IMAGE first-failed-control diagnostic and causal fix before root16 retry. Keep active
  strict60586; ARM1321/ordinary22/previous components accepted qualified, no replay.

'''+n[a:].split('## Work board (',1)[1].join(['## Work board (','']) if False else n
 # Replace NEXT paragraph only, preserving the board and all history.
 a=n.index('- **NEXT:**');b=n.index('## Work board (',a)
 n=n[:a]+'''- **Integrated PR18 source review terminal:** report linux-pr18-final-review/review.json
  8e6eff02cf621e4094c857d3ee9293eff59b782b04bc4d53e935717216b76b89 reviews whole70files/
  sourcee137/all1296pins+ZIP. OneP2: exact10000write/nonce proof missing; no additional
  confirmed product defect. Source review awaits that witness to close its one finding;
  whole acceptance also needs strict60586 and two actualL7mutations. No false fullGREEN.
  Required2 catalogueeea1817e preparedbundle87d26c3f; frozenbundle's own host run24402 ACTIVE,
  onlytwo named baseline/mutant/restored selectors. Prior wronghost/bundlepath invocation
  refused BEFOREnative/0tests. Historicalenumh4 names reusable runner, not Phase4 replay.
- **NEXT:** run once source-pinned CORE10000witness afterready; audit actualrequired2 results;
  finish IMAGE first-failed-control diagnostic and causal fix before root16 retry. Keep active
  strict60586; ARM1321/ordinary22/previous components accepted qualified, no replay.

'''+n[b:]
 states={'Phase6 IMAGE privileged spawn helper':' V3ordinary22PASS e2b64524 retained; V4fixture5068088/test3492895/helper1e00 correctprotectedload, actualrootRED5a6968e8/all1362/0terminalwitness: wait_status==0 failed. MVcache-only first-control diagnosticACTIVE; actualstatus/causeUNKNOWN, no blind16retry or productpermissionrelaxation. ', 'PR18 final integrated independent review':' TERMINAL70file-sourceaudit8e6eff02/e137/all1296+ZIP: oneP2missing10000write/nonceproof, noadditionalconfirmedproductdefect. Reviewerfinding OPEN untilactualwitness; wholeacceptance also strict60586/required2. No sourcereviewreplay. ', 'L6 10000 actual writes / nonce acceptance':' Claimedfbcc26ae RELEASED9af96d60; ROOTcoord/KR4cacheauthor witness/planprepACTIVE e137. Public10000store/g1..g10001/two independentnonce-domainsets/finalreadback nativeonce afterready; no source/limits/mock changes or oldcohortreplay. ', 'L7 required causal controls':' Source/proposalCLOSEDreportbbf57b73/requiredeeacatalogue; preparedbundle87d26c3f, actualfrozenhost24402RUNNING only2baseline/mutant/restored selectors. Pre-nativewronghostpath refused0tests. Exactwin32cred+secondLinuxgrant obligations, optionalstrict5parked/noPhase4replay. '}
 lines=n.splitlines()
 for task,state in states.items():
  ix=[j for j,x in enumerate(lines) if x.startswith('| '+task+' |')];assert len(ix)==1,task;v=lines[ix[0]].split('|');v[3]=state;lines[ix[0]]='|'.join(v)
 n='\n'.join(lines)+'\n';assert p.read_bytes()==old;p.write_bytes((n+tail).encode('utf-8'))
 for a in [('diff','--check','--','docs/HANDOFF.md'),('add','--','docs/HANDOFF.md'),('commit','-m','docs: record final review finding and actual IMAGE child failure')]:subprocess.run(['git','-c','core.fsmonitor=false',*a],cwd=t,check=True)
 branch=subprocess.check_output(['git','branch','--show-current'],cwd=t,text=True).strip();head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=t,text=True).strip();updates.append({'branch':branch,'head':head});(out/'receipt.json').write_text(json.dumps({'updates':updates,'review':'8e6eff02 oneP2 OPEN','V4root':'5a6968e8 RED0terminalwitness/sourceunchanged','required2':'24402running/bundle87d26'},indent=2)+'\n',encoding='utf-8');subprocess.run(['git','-c','core.fsmonitor=false','push','origin',branch],cwd=t,check=True)
print(json.dumps({'updates':updates}),flush=True)