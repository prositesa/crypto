from pathlib import Path
import subprocess,json,hashlib
canon=Path('C:/Users/NSDAA/CRYPTO');repo=canon/'.claude/worktrees/p6-trade-join-01a20b61';packet=canon/'.cache/integration/p6-trade-market-01a20b61/delivery-v2'
p=repo/'docs/spec/mistakes-ledger.md';s=p.read_text(encoding='utf-8')
start='<<<<<<< HEAD\n';mid='=======\n';end='>>>>>>> cbc015c4f7696af22d1f382f0e68a3956cf8d83a\n'
if s.count(start)!=1 or s.count(mid)!=1 or s.count(end)!=1: raise RuntimeError('Preserve unexpected merge conflicts')
a,rest=s.split(start,1);ours,rest=rest.split(mid,1);theirs,b=rest.split(end,1)
p.write_text(a+ours.rstrip()+'\n\n'+theirs+b,encoding='utf-8',newline='\n')
m=json.loads((packet/'manifest.json').read_text(encoding='utf-8'))
for row in m['files']:
 if hashlib.sha256((repo/row['path']).read_bytes()).hexdigest()!=row['sha256']: raise RuntimeError('Producer bytes changed during metadata test merge')
path='tests/unit/service/test_admin_reads.py'
expected=subprocess.run(['git','-C',str(repo),'show','cbc015c4f7696af22d1f382f0e68a3956cf8d83a:'+path],check=True,capture_output=True).stdout
if (repo/path).read_bytes().replace(b'\r\n',b'\n')!=expected: raise RuntimeError('Root metadata test bytes changed')
p=repo/'docs/HANDOFF.md';s=p.read_text(encoding='utf-8')
if 'P6-TRADE-PRODUCER-ADOPTION-CLAIM' not in s or 'P6-SCHEMA-METADATA-CONTRACT-CORRECTION' not in s: raise RuntimeError('Both current leases/metadata evidence must remain')
line='- **P6-TRADE-METADATA-TEST-INHERITED-20261124:** ordinary merge of Root cbc015c4f7696af22d1f382f0e68a3956cf8d83a inherits only its corrected test_admin_reads metadata/cancel contract plus HF/ledger. Root-owned test bytes match cbc015 exactly; all23 producer source/test afterpins remain immutable943ff761. The sole append-only ledger conflict keeps both complete lessons; current producer lease and Root metadata correction both retained. Product15 unchanged; no test_admin_reads authorship/source lease expansion or schema financial-audit acceptance. Producer current-source Linux/runtime/review/full qualification remains pending.\n\n'
p.write_text(s.replace('# HANDOFF: current work\n\n','# HANDOFF: current work\n\n'+line,1),encoding='utf-8',newline='\n')
subprocess.run(['C:/Python314/python.exe','-I',str(canon/'_wf/codex-01a20b61/checked_commit.py'),'--repo',str(repo),'--message','merge(p6): inherit corrected Root schema metadata controls','--push','HEAD:codex/p6-trade-join-01a20b61','docs/HANDOFF.md','docs/spec/mistakes-ledger.md','tests/unit/service/test_admin_reads.py'],check=True,encoding='utf-8')
