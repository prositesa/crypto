from pathlib import Path
import json,subprocess,hashlib
root=Path('C:/Users/NSDAA/CRYPTO');base=root/'.cache/continuation-20261024';out=base/'l6-nonce-10000-claim';out.mkdir(exist_ok=False)
claim={'owner':'Codex01a16a93 ROOT/win-naji','authority':'.cache/linux-design/PLAN.md L6:316 10000 writes with no nonce reuse','source':'e137094339d4f6484b0c5abc1e84dca97831483a','archive':'linux-archives/L7-ALIAS-FINITE-SOURCE','ownership':['.cache/continuation-20261024/linux-l6-nonce-10000/'],'mode':'source-pinned native acceptance witness; no product/entropy/clock/IO mocks; no tracked code edits','evidence_debt':'No exact prior CORE10000receipt found; SI31429 not CORE credit','selection':'10000 realpublicFileVault.store+g1..g10001; changedvalueeachwrite; rawheadernonce and independently decryptedJSON entrynonce sets perkeydomain; finalreadback','reviewer_adequacy':'independent linux_final_review says proposal sufficient with actualUID1000/SystemClock/private scratch/original resources; source+native pending'}
(out/'claim.json').write_text(json.dumps(claim,indent=2)+'\n',encoding='utf-8')
roots=[root,Path('C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO'),root/'.claude/worktrees/kimi-p6-chatgpt',root/'.claude/worktrees/codex-p5-e1-vocabulary',root/'.claude/worktrees/codex-p5-e0-guardrails',root/'.claude/worktrees/codex-kr6-public-foundation'];updates=[]
for i,t in enumerate(roots):
 assert not subprocess.check_output(['git','-c','core.fsmonitor=false','status','--porcelain'],cwd=t,text=True).strip();p=t/'docs/HANDOFF.md';old=p.read_bytes();s=old.decode('utf-8');hist=s.index('## Historical Now checkpoint before');now=s[:hist];tail=s[hist:];(out/f'{i}.HANDOFF.before.md').write_bytes(old)
 a=now.index('- **L7 actual source and focused results:**');now=now[:a]+'''- **L6 exact plan acceptance debt found by final reviewer:** PLAN316 requires10000 writes
  with no nonce reuse. No exact source-bound CORE receipt recovered; oldSI31429 is not credit.
  Prior L6 authoritative transitiongate/component proofs remain valid in their stated scope,
  but the unproved stress obligation is OPEN. ROOT claimed cache-only native witness
  linux-l6-nonce-10000 against unchanged e137, real publicstore10000/g1..g10001 and independent
  rawindex/entrynonce uniqueness perkeydomain/finalreadback, UID1000/private scratch/SystemClock,
  original image/resources/slots. No entropy/clock/IO mocks, no source/gate relaxation or replay.
  Claim l6-nonce-10000-claim/claim.json must sync before native dispatch.
'''+now[a:]
 now=now.replace('firstnative21+UTF8 NEXT','ordinary21+UTF8 actual22PASS/0skip on21053ed5/all1362pins/rawe2b64524')
 now=now.replace('ordinary21+UTF8 actual run. This is not a failed or passed pytest cohort.','ordinary21+UTF8 actual run CLOSED:22PASS0skip/21053ed5/all1362 unchanged,\n  rawe2b645246d0c07c9ecadf20a6f199fee2f77a678efa2603ad6d52ef16799d81d.\n  Earlier pre-Docker refusal is not a failed or passed pytest cohort; no successful21replay.')
 now=now.replace('native21+UTF8 NEXT. First root supplement','Ordinary21+UTF8 now22nativePASS0skip/e2b64524/21053ed5/all1362. First root supplement')
 ix=now.index('| Task |');lineend=now.index('\n',now.index('\n',ix)+1)+1
 row='| L6 10000 actual writes / nonce acceptance | win-naji; Codex01a16a93 ROOT; PR18 sourcee137 | CLAIMED cache-only linux-l6-nonce-10000/; finalreviewfound exactPLAN316 gap/no old COREreceipt. Publicstore10000,actualg1..g10001,rawindex+decryptedentrynonce independent sets/finalreadback; originalUID/resources/no mocks. Publishclaimthenfirstnative, unchangedsource/no passedcohort replay. |\n'
 now=now[:lineend]+row+now[lineend:];s=now+tail;assert p.read_bytes()==old;p.write_bytes(s.encode('utf-8'))
 for a in [('diff','--check','--','docs/HANDOFF.md'),('add','--','docs/HANDOFF.md'),('commit','-m','docs: record IMAGE ordinary pass and claim missing vault stress proof')]:subprocess.run(['git','-c','core.fsmonitor=false',*a],cwd=t,check=True)
 branch=subprocess.check_output(['git','branch','--show-current'],cwd=t,text=True).strip();head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=t,text=True).strip();updates.append({'branch':branch,'head':head});(out/'receipt.json').write_text(json.dumps({'updates':updates,'ordinary22':'e2b64524/actualPASS21053/all1362','newdebt':'L6PLAN316 stress receipt missing'},indent=2)+'\n',encoding='utf-8');subprocess.run(['git','-c','core.fsmonitor=false','push','origin',branch],cwd=t,check=True)
print(json.dumps({'updates':updates,'claim':str(out/'claim.json')}),flush=True)