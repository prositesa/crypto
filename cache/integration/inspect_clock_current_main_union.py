from pathlib import Path
import hashlib
import json
import subprocess
import tomllib

r=Path('C:/Users/NSDAA/CRYPTO');w=r/'.claude/worktrees/p5-native-paper-clock'
def git(*a):return subprocess.check_output(['git',*a],cwd=w)
head=git('rev-parse','HEAD').decode().strip();main=git('rev-parse','origin/main').decode().strip()
assert git('status','--porcelain')==b''
path='src/trader_safebox/data/MANIFEST.toml'
read=lambda ref,p:git('show',f'{ref}:{p}')
maps=[]
for ref in [head,main]:
    rows=tomllib.loads(read(ref,path).decode('utf-8'))['file']
    mapping={x['path']:x for x in rows};assert len(mapping)==len(rows);maps.append(mapping)
ours,theirs=maps
changed=[{'path':p,'head':ours[p],'main':theirs[p]} for p in sorted(ours.keys() & theirs.keys()) if ours[p]!=theirs[p]]
unique_head=sorted(ours.keys()-theirs.keys());unique_main=sorted(theirs.keys()-ours.keys())
agents_head=read(head,'AGENTS.md').decode('utf-8').splitlines();agents_main=read(main,'AGENTS.md').decode('utf-8').splitlines()
unique_agent=[s for s in agents_head if s.strip() and s not in set(agents_main)]
result={'head':head,'main':main,'manifest_shared_different':changed,'manifest_head_unique':unique_head,'manifest_main_unique':unique_main,'agents_head_unique_lines':unique_agent,'qualification':'read-only exact Git-object union preflight; no merge or source/gate acceptance'}
q=r/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-clock-bundle-v1/integration-current-main-v1';q.mkdir(exist_ok=True)
(q/'UNION_PREFLIGHT.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'manifest_changed_common':changed,'head_unique_rows':len(unique_head),'main_unique_rows':len(unique_main),'head_unique_AGENT_lines':unique_agent},indent=2))
