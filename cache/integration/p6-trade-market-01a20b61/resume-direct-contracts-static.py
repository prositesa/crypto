from pathlib import Path
import subprocess,json,hashlib
canon=Path('C:/Users/NSDAA/CRYPTO');repo=canon/'.claude/worktrees/p6-trade-join-01a20b61';area=canon/'.cache/integration/p6-trade-market-01a20b61'
changes=json.loads((area/'direct-contract-repair.json').read_text(encoding='utf-8'))['changes']
p=repo/'tests/unit/binance_market/test_parse_stream_rejections.py';text=p.read_text(encoding='utf-8')
old=')\n\nfrom trader_domain.trade_display import AggregateTradeEvent, Ticker24hEvents'
if text.count(old)!=1: raise RuntimeError('Exact import-blank anchor changed')
p.write_text(text.replace(old,')\nfrom trader_domain.trade_display import AggregateTradeEvent, Ticker24hEvents',1),encoding='utf-8',newline='\n')
paths=[c['path'] for c in changes];python='C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe'
subprocess.run([python,'-m','ruff','format','--no-cache',*paths],cwd=repo,check=True,encoding='utf-8')
commands=[['ruff','check','--no-cache',*paths],['ruff','format','--check','--no-cache',*paths],['mypy','--strict','--cache-dir',str(area/'direct-contract-mypy-v1'),*paths]]
for i,args in enumerate(commands):
 out=area/f'direct-contract-static-v2-{i}.stdout.txt';err=area/f'direct-contract-static-v2-{i}.stderr.txt'
 with out.open('wb') as o,err.open('wb') as e: subprocess.run([python,'-m',*args],cwd=repo,check=True,stdout=o,stderr=e)
 print(out.read_text(encoding='utf-8')[-800:],flush=True)
for row in changes: row['after_sha256']=hashlib.sha256((repo/row['path']).read_bytes()).hexdigest()
p=area/'direct-contract-repair.json';record=json.loads(p.read_text(encoding='utf-8'));record['changes']=changes;record['static']='Ruff/format4 + strictMypy4 GREEN';p.write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8',newline='\n')
p=repo/'docs/HANDOFF.md';text=p.read_text(encoding='utf-8').replace('Product15 unchanged; static/Linuxevidence pending.','Product15 unchanged; Ruff/format4 +strictMypy4 GREEN, changed-input Linux retry pending.',1);p.write_text(text,encoding='utf-8',newline='\n')
subprocess.run(['C:/Python314/python.exe','-I',str(canon/'_wf/codex-01a20b61/checked_commit.py'),'--repo',str(repo),'--message','test(p6): align closed read-only trade contracts with admitted frames','--push','HEAD:codex/p6-trade-join-01a20b61','docs/HANDOFF.md','docs/spec/mistakes-ledger.md',*paths],check=True,encoding='utf-8')
