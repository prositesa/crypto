from pathlib import Path
import hashlib
import json
import subprocess
import sys

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-attestd-runkinds'
A=R/'.cache/continuation-20261024/linux-archives/P6-CURRENT-MAIN-STORAGEFIX-20261106'
Q=R/'.cache/p6-full-closure/p6-account-control-H2-20261105/logout-producer/pr48-current-main-qualification-20261106'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
assert sha(Q/'CURRENT_MAIN_QUALIFICATION_UID.json')=='825f67ce8df5c57d845a074577079a3d8f2868736afb3048388a4b504b6e8ed7'
q=json.loads((Q/'CURRENT_MAIN_QUALIFICATION_UID.json').read_text(encoding='utf-8'))
m=json.loads((A/'manifest.json').read_text(encoding='utf-8'))
assert m['head']=='f32470978c839e2dc3ec0c548294e58fe0cbd9ea' and len(m['files'])==2309
assert sha(A/'source.zip')==m['archive_sha256']=='fc0426268054fe0e286153d675dc066405ab3d76b4374bbdd165704b0fe9ab6d'
f=Q/'AFFECTED_ARCHITECTURE_SELECTORS.txt';assert sha(f)=='8ce9aaccf2676cd1e3440b3c97ba8ad96533dc4345d3dd92d6025164070118d1'
nodes=f.read_text(encoding='utf-8').splitlines();assert len(nodes)==len(set(nodes))==36
for n,pin in q['affected_architecture']['AST_prospective_preflight'].items():assert sha(A/'source'/n)==pin['sha256']
record={'head':m['head'],'files':2309,'archive_sha256':m['archive_sha256'],
 'qualification_sha256':sha(Q/'CURRENT_MAIN_QUALIFICATION_UID.json'),'selectors_sha256':sha(f),
 'actual6_architecture_filepins_match_prospective_preflight':True,'literal_AST_reserved_request':'enforced again by original registered-tree wrapper before launch',
 'scope':'36 affected functions, parametrized case count UNASSERTED until actual collection; no oldunit/PR92pass transfer/phaseapproval'}
(A/'CURRENT_36_ARCHITECTURE_INPUT_PREFLIGHT.json').write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8')
subprocess.run([sys.executable,'-I','-X','utf8',str(R/'.cache/continuation-20261024/run_existing_tree_router.py'),str(W),str(A),'P6-CURRENT-INPUT-ARCH36-ARM',*nodes],cwd=R,check=True)
