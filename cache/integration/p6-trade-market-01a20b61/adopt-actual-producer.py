from pathlib import Path
import subprocess,json,hashlib
canon=Path('C:/Users/NSDAA/CRYPTO');repo=canon/'.claude/worktrees/p6-trade-join-01a20b61';area=canon/'.cache/integration/p6-trade-market-01a20b61';packet=area/'delivery-v2'
m=json.loads((packet/'manifest.json').read_text(encoding='utf-8'));paths=[row['path'] for row in m['files']]
if hashlib.sha256((packet/'manifest.json').read_bytes()).hexdigest()!='943ff761685c3752c7eae725c997c5e19c528095a9624d3fe20fa5232df9cabb' or hashlib.sha256((packet/'producer.patch').read_bytes()).hexdigest()!=m['patch_sha256']: raise RuntimeError('Immutable source packet changed')
def git(*args): return subprocess.run(['git','-C',str(repo),*args],check=True,capture_output=True,encoding='utf-8').stdout.strip()
if git('rev-parse','HEAD')!='0a985910645c2cfb47e2a81d2032d58b7e340964' or git('status','--porcelain'): raise RuntimeError('Exact clean source claim changed')
for row in m['files']:
 p=repo/row['path'];before=row.get('before_sha256')
 if before is None:
  if p.exists() or p.is_symlink(): raise RuntimeError('Preserve existing new path '+row['path'])
 elif hashlib.sha256(p.read_bytes()).hexdigest()!=before: raise RuntimeError('Before bytes changed '+row['path'])
(area/'actual-adoption-claim-sync.json').write_text(json.dumps({'claim':'0a985910645c2cfb47e2a81d2032d58b7e340964','status':'LOCK_HELD','lock_preserved':True,'source_not_edited_before_terminal_sync':True},indent=2)+'\n',encoding='utf-8',newline='\n')
subprocess.run(['git','-C',str(repo),'apply','--check','--whitespace=error-all',str(packet/'producer.patch')],check=True,encoding='utf-8')
subprocess.run(['git','-C',str(repo),'apply','--whitespace=error-all',str(packet/'producer.patch')],check=True,encoding='utf-8')
changed=set(git('diff','--name-only').splitlines())
if changed!=set(paths): raise RuntimeError('Unexpected patch scope; preserve actual diff')
for row in m['files']:
 data=(repo/row['path']).read_bytes()
 if hashlib.sha256(data).hexdigest()!=row['sha256'] or b'\r\n' in data: raise RuntimeError('After bytes/LF changed '+row['path'])
p=repo/'docs/HANDOFF.md';s=p.read_text(encoding='utf-8')
line='- **P6-TRADE-PRODUCER-SOURCE-ADOPTED-20261124:** exact immutable delivery-v2 producer.patch applied by checked current hunks after claim0a985910/normal sync terminal LOCK_HELD; all16 existing beforepins and all23 afterpins match manifest943ff761 byte-for-byte, new7 paths were absent. Actual existing Hub ingress/client/shared budget/retained book+candle+universe owners now carry typed all-market ticker seed+stream, selected aggregate prints/OI and bounded display borrowers/notifications; no separate transport or financial authority. DTOv2 remains0e7f7d05; no server/bootstrapdisplay/other P5 owner edit. Static/current-source Linux/runtime/review/qualification UNRUN at adoption; original RED4/5bfe causal input and immutable packet preserved.\n\n'
p.write_text(s.replace('# HANDOFF: current work\n\n','# HANDOFF: current work\n\n'+line,1),encoding='utf-8',newline='\n')
p=repo/'docs/spec/mistakes-ledger.md';s=p.read_text(encoding='utf-8')
s+='''\n\n### 2026-11-24 Phase6 read-only Trade had no real ticker or aggregate-print ingress\n\nActual6b MarketHub already retained genuine universe/book/candles, but its StreamKind/builders/parser did not admit all-symbol24hrTicker or selected aggTrade. Official Linux baseline9a599 with original test bytes5bfe0e0f failed4 exactly UnknownEvent (UM/CM both forms), archivec2d36360; a browser cannot render those missing real observations from the old top/mark-only snapshot. Released adoption on schemaeb84 uses immutable delivery-v2 manifest943ff761 with16 current beforepins and23 afterpins verified, not stale whole-file replacement. It extends the same actual ingress/REST client/request-weight budget/session/physical subscriptions, retains original books/candles, and exposes bounded typed read-only observations/selection borrowers; financial state/limits/history/risk and server/bootstrap caller paths remain untouched. Preserve raw original causal input alongside final PT006-only decorator spelling, measure actual Linux positive/negative/lifecycle controls before qualifying, and never replace absent producer values with fabricated zeros or an independent UI poller. This source adoption is implemented/runtime UNRUN until its own receipts; no Phase6 acceptance from source/cache statics.\n'''
p.write_text(s,encoding='utf-8',newline='\n')
python='C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe';static=[]
commands=[['ruff','check','--no-cache',*paths],['ruff','format','--check','--no-cache',*paths],['mypy','--strict','--cache-dir',str(area/'actual-adoption-mypy-v1'),*paths]]
for i,args in enumerate(commands):
 out=area/f'actual-adoption-static-{i}.stdout.txt';err=area/f'actual-adoption-static-{i}.stderr.txt'
 with out.open('wb') as stdout,err.open('wb') as stderr:
  subprocess.run([python,'-m',*args],cwd=repo,check=True,stdout=stdout,stderr=stderr)
 static.append({'argv':[python,'-m',*args],'exit':0,'stdout_sha256':hashlib.sha256(out.read_bytes()).hexdigest(),'stderr_sha256':hashlib.sha256(err.read_bytes()).hexdigest()})
 print(out.read_text(encoding='utf-8')[-1000:],flush=True)
(area/'actual-adoption-static.json').write_text(json.dumps({'status':'GREEN_STATIC_ONLY','source_claim':'0a985910645c2cfb47e2a81d2032d58b7e340964','paths':paths,'commands':static,'runtime_unrun':True},indent=2)+'\n',encoding='utf-8',newline='\n')
p=repo/'docs/HANDOFF.md';s=p.read_text(encoding='utf-8').replace('Static/current-source Linux/runtime/review/qualification UNRUN at adoption;','Joined Ruff/format23 +strictMypy23 GREEN; current-source Linux/runtime/integrated review/qualification UNRUN at adoption;',1);p.write_text(s,encoding='utf-8',newline='\n')
subprocess.run(['C:/Python314/python.exe','-I',str(canon/'_wf/codex-01a20b61/checked_commit.py'),'--repo',str(repo),'--message','feat(p6): adopt owned read-only trade market producers','--push','HEAD:codex/p6-trade-join-01a20b61','docs/HANDOFF.md','docs/spec/mistakes-ledger.md',*paths],check=True,encoding='utf-8')
